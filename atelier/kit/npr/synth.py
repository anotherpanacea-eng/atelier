"""Guided example-based synthesis: PatchMatch search and voting, coarse to fine.

After StyLit (Fišer et al., "StyLit: Illumination-Guided Example-Based Stylization of 3D
Renderings", SIGGRAPH 2016) and Image Analogies' texture by numbers (Hertzmann et al. 2001): the
target is drawn by copying patches of an exemplar ("style") whose guide channels match the
target's guide channels. PatchMatch (Barnes et al. 2009) finds the patches; overlapping patches
are averaged (voting); a uniformity penalty on overused source patches keeps the result from
washing out into a few flat patches (StyLit's concern, handled here as a soft occupancy cost as in
later EbSynth-style implementations).

Everything is vectorised over the whole image; one candidate field is scored per pass with one
gather per patch offset.
"""
from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi


@dataclass
class Synthesis:
    image: np.ndarray        # (H, W, C) float32 style channels for the target
    nnf: np.ndarray          # (H, W, 2) int source patch centre (y, x) per target pixel
    cost: np.ndarray         # (H, W) final patch cost


def _as3(a, name):
    a = np.asarray(a, np.float32)
    if a.ndim == 2:
        a = a[..., None]
    if a.ndim != 3 or not np.isfinite(a).all():
        raise ValueError(f"{name} must be a finite (H, W) or (H, W, C) array")
    return a


def _down(a):
    a = ndi.gaussian_filter(a, (.85, .85, 0))
    return a[::2, ::2]


def _offsets(patch, stride):
    r = patch // 2
    ks = list(range(-r, r + 1, stride))
    if ks[-1] != r:
        ks.append(r)
    scored = [(dy, dx) for dy in ks for dx in ks]
    if (0, 0) not in scored:                 # the centre is what "copy" output keeps
        scored.append((0, 0))
    return scored, [(dy, dx) for dy in range(-r, r + 1) for dx in range(-r, r + 1)]


class _Level:
    def __init__(self, style, sguide, tguide, patch, style_weight):
        self.S = style
        self.hs, self.ws, self.cs = style.shape
        self.ht, self.wt = tguide.shape[:2]
        self.r = patch // 2
        self.sw = np.sqrt(style_weight)
        self.Gs = sguide
        self.Gt = tguide
        self.Sf = style.reshape(-1, self.cs)
        self.lo = np.array((self.r, self.r))
        self.hi = np.array((self.hs - 1 - self.r, self.ws - 1 - self.r))
        self.set_target(None)

    def set_target(self, T):
        # Source features: weighted style + guides; target features likewise, edge padded.
        r = self.r
        if T is None:
            self.use_style = False
            Fs, Ft = self.Gs, self.Gt
        else:
            self.use_style = True
            Fs = np.concatenate((self.sw * self.S, self.Gs), -1)
            Ft = np.concatenate((self.sw * T, self.Gt), -1)
        self.C = Fs.shape[-1]
        self.Fs = np.ascontiguousarray(Fs).reshape(-1, self.C)
        self.Ft = np.pad(Ft, ((r, r), (r, r), (0, 0)), mode="edge")

    def clip(self, nnf):
        return np.clip(nnf, self.lo, self.hi)

    def cost(self, nnf, offsets):
        r, ht, wt = self.r, self.ht, self.wt
        base = nnf[..., 0] * self.ws + nnf[..., 1]
        total = np.zeros((ht, wt), np.float32)
        for dy, dx in offsets:
            s = np.take(self.Fs, base + (dy * self.ws + dx), axis=0)
            t = self.Ft[r + dy:r + dy + ht, r + dx:r + dx + wt]
            d = s - t
            total += np.einsum("ijk,ijk->ij", d, d)
        return total / len(offsets)

    def vote(self, nnf, all_offsets, cost=None):
        """Average the overlapping source patches. With `cost`, each patch is weighted by
        exp(-cost / median cost), so a poor match blurs its neighbours less."""
        r, ht, wt = self.r, self.ht, self.wt
        pad = np.pad(nnf, ((r, r), (r, r), (0, 0)), mode="edge")
        if cost is not None:
            scale = max(float(np.median(cost)), 1e-6)
            # Floor the weight so a pixel whose every patch matched badly still gets a vote.
            wpad = np.pad(np.maximum(np.exp(-np.minimum(cost / scale, 60)), 1e-12).astype(np.float32),
                          r, mode="edge")
        acc = np.zeros((ht, wt, self.cs), np.float32)
        norm = np.zeros((ht, wt, 1), np.float32)
        for dy, dx in all_offsets:
            nn = pad[r - dy:r - dy + ht, r - dx:r - dx + wt]
            sy = np.clip(nn[..., 0] + dy, 0, self.hs - 1)
            sx = np.clip(nn[..., 1] + dx, 0, self.ws - 1)
            w = 1.0 if cost is None else wpad[r - dy:r - dy + ht, r - dx:r - dx + wt, None]
            acc += w * np.take(self.Sf, sy * self.ws + sx, axis=0)
            norm += w
        return acc / norm

    def copy(self, nnf):
        """Each target pixel takes its own patch centre: crisp, seams where the field breaks."""
        return np.take(self.Sf, nnf[..., 0] * self.ws + nnf[..., 1], axis=0)


def _usage_penalty(level, nnf, weight):
    if weight <= 0:
        return None
    flat = (nnf[..., 0] * level.ws + nnf[..., 1]).ravel()
    usage = np.bincount(flat, minlength=level.hs * level.ws).astype(np.float32)
    valid = (level.hs - 2 * level.r) * (level.ws - 2 * level.r)
    expected = max(level.ht * level.wt / max(valid, 1), 1.0)
    # Smooth the occupancy a little so neighbouring source pixels share the load.
    usage = ndi.uniform_filter(usage.reshape(level.hs, level.ws), 3) * 9 / expected
    return weight * usage.ravel()


def _patchmatch(level, nnf, cost, offsets, iters, radii, jumps, rng, uniformity):
    shape = nnf.shape[:2]
    for it in range(iters):
        pen = _usage_penalty(level, nnf, uniformity)

        def score(cand):
            c = level.cost(cand, offsets)
            if pen is not None:
                c = c + pen[cand[..., 0] * level.ws + cand[..., 1]]
            return c

        def take(cand):
            nonlocal nnf, cost
            cand = level.clip(cand)
            c = score(cand)
            better = c < cost
            nnf = np.where(better[..., None], cand, nnf)
            cost = np.where(better, c, cost)

        if pen is not None:
            cost = level.cost(nnf, offsets) + pen[nnf[..., 0] * level.ws + nnf[..., 1]]
        sign = 1 if it % 2 == 0 else -1
        for j in jumps:
            for dy, dx in ((sign * j, 0), (0, sign * j)):
                # Candidate from the neighbour at q - d, shifted by d.
                shifted = np.roll(nnf, (dy, dx), axis=(0, 1))
                take(shifted + np.array((dy, dx)))
        for R in radii:
            jitter = rng.integers(-R, R + 1, size=shape + (2,))
            take(nnf + jitter)
    return nnf, cost


def synthesize(style, source_guide, target_guide, *, patch=5, levels=None, em_iters=None,
               pm_iters=3, style_weight=1.0, uniformity=.004, cost_stride=None, min_size=40,
               seed=0, init_nnf=None, output="weighted"):
    """Draw the target by copying exemplar patches. Returns a `Synthesis`.

    style: (hs, ws, cs) exemplar appearance (0..1). source_guide: (hs, ws, k) its guides;
    target_guide: (ht, wt, k) the same guides for the target (weight channels before passing).
    patch: odd patch size. levels: pyramid levels (default: down to `min_size` px).
    em_iters: search/vote rounds per level, coarse first (default 6, 4, ... , 2).
    style_weight: weight of the appearance term against the guides.
    uniformity: penalty per unit of over-use of a source patch.
    cost_stride: patch offsets scored with this stride (default 1 for patch <= 5, else 2).
    output: "vote" (plain average of overlapping patches), "weighted" (average weighted by match
    quality) or "copy" (each pixel copies its own patch centre: crispest, may show seams).
    """
    if output not in ("vote", "weighted", "copy"):
        raise ValueError("output must be 'vote', 'weighted' or 'copy'")
    S = _as3(style, "style")
    Gs = _as3(source_guide, "source_guide")
    Gt = _as3(target_guide, "target_guide")
    if Gs.shape[:2] != S.shape[:2]:
        raise ValueError("style and source_guide must have the same size")
    if Gs.shape[2] != Gt.shape[2]:
        raise ValueError("source and target guides must have the same channels")
    if patch < 3 or patch % 2 == 0:
        raise ValueError("patch must be an odd integer of at least 3")
    if min(S.shape[:2]) < 2 * patch + 1:
        raise ValueError("exemplar is too small for the patch size")
    rng = np.random.default_rng(seed)
    if levels is None:
        levels = 1
        while min(min(S.shape[:2]), min(Gt.shape[:2])) / 2 ** levels >= max(min_size, 4 * patch):
            levels += 1
    pyr = [(S, Gs, Gt)]
    for _ in range(levels - 1):
        s, gs, gt = pyr[-1]
        pyr.append((_down(s), _down(gs), _down(gt)))
    if em_iters is None:
        em_iters = [max(2, 6 - 2 * i) for i in range(levels)]
    em_iters = list(em_iters)
    if len(em_iters) != levels:
        raise ValueError("em_iters needs one count per level")
    stride = (1 if patch <= 5 else 2) if cost_stride is None else int(cost_stride)
    offsets, all_offsets = _offsets(patch, stride)

    nnf = T = None
    for li in range(levels - 1, -1, -1):
        s, gs, gt = pyr[li]
        level = _Level(s, gs, gt, patch, style_weight)
        ht, wt = gt.shape[:2]
        if nnf is None:
            if init_nnf is not None and li == levels - 1:
                f = 2 ** li
                nnf = level.clip(np.asarray(init_nnf)[::f, ::f][:ht, :wt] // f)
            else:
                nnf = np.stack((rng.integers(level.lo[0], level.hi[0] + 1, (ht, wt)),
                                rng.integers(level.lo[1], level.hi[1] + 1, (ht, wt))), -1)
            level.set_target(None)
        else:
            up = np.repeat(np.repeat(nnf, 2, 0), 2, 1)[:ht, :wt] * 2
            up = np.pad(up, ((0, max(0, ht - up.shape[0])), (0, max(0, wt - up.shape[1])), (0, 0)), mode="edge")
            yy, xx = np.mgrid[0:ht, 0:wt]
            nnf = level.clip(up + np.stack((yy % 2, xx % 2), -1))
            T = level.vote(nnf, all_offsets)
            level.set_target(T)
        cost = level.cost(nnf, offsets)
        big = max(s.shape[:2])
        coarse = li == levels - 1
        radii = [R for R in (big // 2, big // 4, big // 8, big // 16, 8, 4, 2, 1) if R >= 1]
        if not coarse:
            radii = [R for R in radii if R <= 16]
        jumps = (8, 4, 2, 1) if coarse else (2, 1)
        for _ in range(em_iters[levels - 1 - li]):
            nnf, cost = _patchmatch(level, nnf, cost, offsets, pm_iters, radii, jumps, rng, uniformity)
            T = level.vote(nnf, all_offsets)
            level.set_target(T)
            cost = level.cost(nnf, offsets)
    if output == "weighted":
        T = level.vote(nnf, all_offsets, cost)
    elif output == "copy":
        T = level.copy(nnf)
    return Synthesis(T.astype(np.float32), nnf.astype(np.int64), cost.astype(np.float32))
