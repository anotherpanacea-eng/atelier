"""
linen_oil.py -- an oil-on-linen medium a coding painter wrote from scratch in an empty folder
(Gemini Neon, November 2026), kept as reading. The owner rated its third round highly. See
linen_oil.md for what to study in it. The original docstring follows.

medium.py — From-scratch physical oil-on-linen painting engine (v2).

Implements an irregular organic linen & gesso canvas with impasto height field,
accumulated paint coverage (so loaded paint hides canvas tooth while thin dry
scumbles catch it), wet-paint mixing, and five physical painting tools whose
grain lives inside each brushstroke:
  1. flat_hog        — Broad flat hog-bristle brush with ragged bristle ends &
                       stroke-local paint breakup
  2. palette_knife   — Flexible steel painting knife with tapered lift-off,
                       organic paint chatter, and raised impasto edge bead
  3. wet_squeegee    — Wet-in-wet directional drag with uneven filament lengths
                       and liquid ripple tremor
  4. filbert_round   — Soft tapered filbert/round brush (including curved paths)
                       for human figures, coat drapery, halos, and canopies
  5. sgraffito_rigger— Organic broken knife-edge scratch & fine rigger liner

Every pixel is synthesized procedurally in Python (NumPy + SciPy); Pillow is
used only to write final PNG/JPEG files.
"""

from __future__ import annotations

import math
from typing import Dict, Optional, Sequence, Tuple

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, zoom


# ---------------------------------------------------------------------------
# Oil painter's limited tube palette (working RGB in [0, 1])
# ---------------------------------------------------------------------------
PIGMENTS: Dict[str, np.ndarray] = {
    "ivory_black": np.array([0.030, 0.034, 0.046], dtype=np.float32),
    "prussian_blue": np.array([0.036, 0.102, 0.218], dtype=np.float32),
    "ultramarine": np.array([0.082, 0.132, 0.345], dtype=np.float32),
    "paynes_grey": np.array([0.132, 0.174, 0.242], dtype=np.float32),
    "slate_violet": np.array([0.218, 0.212, 0.312], dtype=np.float32),
    "muted_teal": np.array([0.142, 0.295, 0.352], dtype=np.float32),
    "raw_umber": np.array([0.178, 0.142, 0.104], dtype=np.float32),
    "burnt_umber": np.array([0.228, 0.126, 0.082], dtype=np.float32),
    "burnt_sienna": np.array([0.515, 0.215, 0.100], dtype=np.float32),
    "venetian_red": np.array([0.595, 0.175, 0.125], dtype=np.float32),
    "yellow_ochre": np.array([0.760, 0.550, 0.215], dtype=np.float32),
    "cadmium_amber": np.array([0.930, 0.568, 0.132], dtype=np.float32),
    "naples_yellow": np.array([0.958, 0.845, 0.565], dtype=np.float32),
    "apricot_glow": np.array([0.962, 0.725, 0.435], dtype=np.float32),
    "lavender_mist": np.array([0.608, 0.635, 0.740], dtype=np.float32),
    "warm_white": np.array([0.978, 0.952, 0.888], dtype=np.float32),
    "cool_white": np.array([0.878, 0.918, 0.968], dtype=np.float32),
}


def mix_pigments(
    recipe: Dict[str, float],
    rng: Optional[np.random.Generator] = None,
    jitter: float = 0.015,
) -> np.ndarray:
    """Mix tube pigments with subtle subtractive realism and organic hand jitter."""
    total = float(sum(max(0.0, w) for w in recipe.values()))
    if total <= 1e-8:
        return np.array([0.5, 0.5, 0.5], dtype=np.float32)

    lin = np.zeros(3, dtype=np.float32)
    log_acc = np.zeros(3, dtype=np.float32)
    for name, w in recipe.items():
        if w <= 0.0:
            continue
        wn = w / total
        c = PIGMENTS[name]
        lin += wn * c
        log_acc += wn * np.log(np.clip(c, 0.015, 1.0))

    geom = np.exp(log_acc)
    col = 0.72 * lin + 0.28 * geom

    if rng is not None and jitter > 0.0:
        val_shift = rng.normal(0.0, jitter * 0.75)
        temp_shift = rng.normal(0.0, jitter * 0.55)
        col = col + np.array(
            [val_shift + temp_shift, val_shift, val_shift - temp_shift],
            dtype=np.float32,
        )

    return np.clip(col, 0.0, 1.0).astype(np.float32)


def smooth_noise_2d(
    h: int,
    w: int,
    grid_h: int,
    grid_w: int,
    rng: np.random.Generator,
    sigma: float = 0.0,
) -> np.ndarray:
    """Fast smooth 2D organic noise via bicubic zoom of a coarse random grid."""
    gh = max(2, int(grid_h))
    gw = max(2, int(grid_w))
    coarse = rng.random((gh, gw), dtype=np.float32)
    arr = zoom(coarse, (h / gh, w / gw), order=3).astype(np.float32)
    # Guarantee exact (h, w) even under floating-point rounding
    if arr.shape[0] < h or arr.shape[1] < w:
        pad_h = max(0, h - arr.shape[0])
        pad_w = max(0, w - arr.shape[1])
        arr = np.pad(arr, ((0, pad_h), (0, pad_w)), mode="edge")
    arr = arr[:h, :w]
    if sigma > 0.0:
        arr = gaussian_filter(arr, sigma=sigma)
    lo, hi = float(arr.min()), float(arr.max())
    if hi - lo > 1e-6:
        arr = (arr - lo) / (hi - lo)
    return arr


def fbm_2d(
    h: int,
    w: int,
    octaves: Sequence[Tuple[int, int, float]],
    rng: np.random.Generator,
) -> np.ndarray:
    """Multi-scale smooth organic noise in [0, 1]."""
    acc = np.zeros((h, w), dtype=np.float32)
    wt_sum = 0.0
    for gh, gw, wt in octaves:
        acc += wt * smooth_noise_2d(h, w, gh, gw, rng)
        wt_sum += wt
    if wt_sum > 0:
        acc /= wt_sum
    return np.clip(acc, 0.0, 1.0)


def smooth_noise_1d(n: int, knots: int, rng: np.random.Generator) -> np.ndarray:
    """Smooth 1D curve in [-1, 1] for bristle profiles, hand tremor, and chatter."""
    k = max(3, min(n, int(knots)))
    raw = rng.normal(0.0, 1.0, size=k).astype(np.float32)
    x_src = np.linspace(0.0, 1.0, k, dtype=np.float32)
    x_dst = np.linspace(0.0, 1.0, n, dtype=np.float32)
    out = np.interp(x_dst, x_src, raw).astype(np.float32)
    if n > 8:
        out = gaussian_filter(out, sigma=max(0.8, n / (k * 2.5)))
    m = float(np.max(np.abs(out))) + 1e-6
    return out / m


def sample_grid_bilinear(grid: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Bilinearly sample 2D float32 grid (gh, gw) at normalized u, v in [0, 1]."""
    gh, gw = grid.shape
    uf = np.clip(u, 0.0, 1.0) * (gh - 1)
    vf = np.clip(v, 0.0, 1.0) * (gw - 1)
    u0 = np.floor(uf).astype(np.int32)
    v0 = np.floor(vf).astype(np.int32)
    u1 = np.minimum(u0 + 1, gh - 1)
    v1 = np.minimum(v0 + 1, gw - 1)
    du = uf - u0
    dv = vf - v0
    return (
        grid[u0, v0] * (1.0 - du) * (1.0 - dv)
        + grid[u1, v0] * du * (1.0 - dv)
        + grid[u0, v1] * (1.0 - du) * dv
        + grid[u1, v1] * du * dv
    )


def make_stroke_grain(
    gh: int,
    gw: int,
    rng: np.random.Generator,
    sigma: Tuple[float, float] = (0.85, 1.25),
) -> np.ndarray:
    """Fast organic 2D paint-film breakup texture living inside a single stroke."""
    raw = rng.random((max(4, gh), max(4, gw)), dtype=np.float32)
    g = gaussian_filter(raw, sigma=sigma)
    lo, hi = float(g.min()), float(g.max())
    if hi - lo > 1e-5:
        g = (g - lo) / (hi - lo)
    return g.astype(np.float32)


def smooth_polyline(pts: np.ndarray, iterations: int = 2) -> np.ndarray:
    """Chaikin corner-cutting curve smoothing preserving start and end anchors."""
    out = pts.astype(np.float32)
    for _ in range(iterations):
        if len(out) < 3:
            break
        new_pts = [out[0]]
        for i in range(len(out) - 1):
            p0, p1 = out[i], out[i + 1]
            if i > 0:
                new_pts.append(0.75 * p0 + 0.25 * p1)
            if i < len(out) - 2:
                new_pts.append(0.25 * p0 + 0.75 * p1)
        new_pts.append(out[-1])
        out = np.asarray(new_pts, dtype=np.float32)
    return out


def wobble_path(
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    rng: np.random.Generator,
    segments: int = 5,
    arch: float = 0.0,
    jitter: float = 0.0,
) -> np.ndarray:
    """Generate an organic hand-drawn polyline between p0 and p1."""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy) + 1e-6
    nx, ny = -dy / length, dx / length

    ts = np.linspace(0.0, 1.0, segments + 1, dtype=np.float32)
    arc_curve = np.sin(np.pi * ts) * arch
    if jitter > 0.0 and segments >= 2:
        wander = smooth_noise_1d(segments + 1, max(3, segments // 2 + 1), rng) * jitter
        wander *= np.sin(np.pi * ts) * 0.85 + 0.15
    else:
        wander = np.zeros_like(ts)

    offset = arc_curve + wander
    xs = x0 + dx * ts + nx * offset
    ys = y0 + dy * ts + ny * offset
    return np.stack([xs, ys], axis=1).astype(np.float32)


# ---------------------------------------------------------------------------
# Organic Linen & Gesso Canvas with Coverage-Aware Impasto Buffer
# ---------------------------------------------------------------------------
class Canvas:
    """Physical oil-on-linen painting surface (no periodic dot lattice)."""

    def __init__(
        self,
        width: int,
        height: int,
        seed: int = 42,
        scale: float = 1.0,
        ground_recipe: Optional[Dict[str, float]] = None,
    ) -> None:
        self.base_w = width
        self.base_h = height
        self.scale = float(scale)
        self.w = max(64, int(round(width * self.scale)))
        self.h = max(64, int(round(height * self.scale)))
        self.rng = np.random.default_rng(seed)

        # Irregular organic linen fibers + hand-brushed gesso tooth (ZERO periodic dot grid!)
        self.tooth = self._build_organic_ground()

        # Paint color, physical paint relief (height), paint thickness coverage, wetness
        self.rgb = np.zeros((self.h, self.w, 3), dtype=np.float32)
        self.height = (self.tooth * 0.14).astype(np.float32)
        self.coverage = np.zeros((self.h, self.w), dtype=np.float32)
        self.wetness = np.zeros((self.h, self.w), dtype=np.float32)

        if ground_recipe is None:
            ground_recipe = {
                "raw_umber": 0.56,
                "burnt_umber": 0.24,
                "yellow_ochre": 0.10,
                "paynes_grey": 0.10,
            }
        self._apply_imprimatura(ground_recipe)

    def sp(self, p: Tuple[float, float]) -> Tuple[float, float]:
        return (p[0] * self.scale, p[1] * self.scale)

    def _build_organic_ground(self) -> np.ndarray:
        """
        Irregular organic primed-linen tooth: random non-periodic warp/weft slubs,
        hand-brushed gesso primer swells, and soft linen nap. Never a periodic lattice.
        """
        h, w = self.h, self.w

        # Non-periodic irregular directional linen slubs (broad varied spacing, never a dot grid)
        weft_slub = smooth_noise_2d(
            h, w, max(40, int(h / max(10.0, 16.0 * self.scale))), max(10, int(w / max(45.0, 85.0 * self.scale))), self.rng
        )
        warp_slub = smooth_noise_2d(
            h, w, max(10, int(h / max(45.0, 85.0 * self.scale))), max(40, int(w / max(10.0, 16.0 * self.scale))), self.rng
        )

        # Organic hand-primed gesso undulations (medium + coarse)
        gesso = fbm_2d(h, w, [(5, 5, 0.42), (14, 14, 0.34), (38, 38, 0.24)], self.rng)

        # Fine irregular canvas fiber nap (isotropic soft micro-tooth, not dots)
        nap = self.rng.normal(0.5, 0.16, size=(h, w)).astype(np.float32)
        nap = gaussian_filter(nap, sigma=max(0.85, 1.35 * self.scale))

        tooth = 0.22 * weft_slub + 0.22 * warp_slub + 0.34 * gesso + 0.22 * nap
        lo, hi = float(np.percentile(tooth, 2)), float(np.percentile(tooth, 98))
        tooth = np.clip((tooth - lo) / max(1e-5, hi - lo), 0.0, 1.0)
        return tooth.astype(np.float32)

    def _apply_imprimatura(self, ground_recipe: Dict[str, float]) -> None:
        base = mix_pigments(ground_recipe, self.rng, jitter=0.006)
        dark = mix_pigments({"burnt_umber": 0.52, "ivory_black": 0.26, "prussian_blue": 0.22}, self.rng, jitter=0.005)
        warm = mix_pigments({"raw_umber": 0.45, "yellow_ochre": 0.35, "burnt_sienna": 0.20}, self.rng, jitter=0.005)

        rub = fbm_2d(self.h, self.w, [(4, 4, 0.50), (12, 12, 0.30), (30, 30, 0.20)], self.rng)
        valley = 1.0 - self.tooth
        col = (
            base[None, None, :] * (0.82 + 0.26 * rub[:, :, None])
            + (warm - base)[None, None, :] * (0.20 * self.tooth[:, :, None])
            + (dark - base)[None, None, :] * (0.22 * valley[:, :, None])
        )
        self.rgb = np.clip(col, 0.0, 1.0).astype(np.float32)
        self.wetness.fill(0.16)

    def dry_layer(self, amount: float = 0.65) -> None:
        """Let the current paint layer tack up between painting passes."""
        self.wetness *= float(np.clip(1.0 - amount, 0.0, 1.0))

    # -----------------------------------------------------------------------
    # Continuous polyline coordinate evaluator
    # -----------------------------------------------------------------------
    def _eval_polyline_coords(
        self,
        pts: np.ndarray,
        half_width: float,
        pad_extra: float = 4.0,
    ) -> Optional[Tuple[int, int, int, int, np.ndarray, np.ndarray, np.ndarray, float]]:
        pad = half_width + pad_extra
        x_min = max(0, int(math.floor(float(pts[:, 0].min()) - pad)))
        x_max = min(self.w, int(math.ceil(float(pts[:, 0].max()) + pad)))
        y_min = max(0, int(math.floor(float(pts[:, 1].min()) - pad)))
        y_max = min(self.h, int(math.ceil(float(pts[:, 1].max()) + pad)))

        if x_max <= x_min or y_max <= y_min:
            return None

        bh = y_max - y_min
        bw = x_max - x_min
        yy, xx = np.mgrid[y_min:y_max, x_min:x_max].astype(np.float32)

        best_d2 = np.full((bh, bw), 1e18, dtype=np.float32)
        best_s = np.zeros((bh, bw), dtype=np.float32)
        best_n = np.zeros((bh, bw), dtype=np.float32)

        cum_len = 0.0
        n_segs = len(pts) - 1
        for i in range(n_segs):
            ax, ay = float(pts[i, 0]), float(pts[i, 1])
            bx, by = float(pts[i + 1, 0]), float(pts[i + 1, 1])
            vx, vy = bx - ax, by - ay
            slen = math.hypot(vx, vy)
            if slen < 1e-4:
                continue

            ux, uy = vx / slen, vy / slen
            px = xx - ax
            py = yy - ay
            proj = px * ux + py * uy
            perp = -px * uy + py * ux

            t_clamped = np.clip(proj, 0.0, slen)
            dx_c = px - t_clamped * ux
            dy_c = py - t_clamped * uy
            d2 = dx_c * dx_c + dy_c * dy_c

            mask = d2 < best_d2
            if np.any(mask):
                best_d2[mask] = d2[mask]
                best_s[mask] = cum_len + proj[mask]
                best_n[mask] = perp[mask]

            cum_len += slen

        if cum_len < 1e-4:
            return None

        s_norm = best_s / cum_len
        n_norm = best_n / max(1e-4, half_width)
        dist_px = np.sqrt(best_d2)
        return (y_min, y_max, x_min, x_max, s_norm, n_norm, dist_px, cum_len)

    # -----------------------------------------------------------------------
    # TOOL 1: Broad Flat Hog-Bristle Brush (ragged bristle ends + stroke grain)
    # -----------------------------------------------------------------------
    def flat_hog(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        width: float,
        color: np.ndarray,
        color2: Optional[np.ndarray] = None,
        opacity: float = 0.74,
        dryness: float = 0.24,
        pickup: float = 0.25,
        impasto: float = 0.16,
        arch: float = 0.0,
        jitter: float = 2.5,
        segments: int = 5,
        bristle_count: int = 40,
        ragged_ends: float = 0.16,
        taper: Tuple[float, float] = (1.0, 1.0),
    ) -> None:
        """
        Loaded or dry-scumbled flat hog-bristle stroke.
        Each bristle tuft starts/stops unevenly (ragged organic ends) and carries
        stroke-local paint grain that varies with pressure & depletion.
        """
        pts = wobble_path(
            self.sp(p0),
            self.sp(p1),
            self.rng,
            segments=segments,
            arch=arch * self.scale,
            jitter=jitter * self.scale,
        )
        w_px = max(2.0, width * self.scale)
        hw = 0.5 * w_px

        res = self._eval_polyline_coords(pts, hw * max(taper[0], taper[1], 1.0), pad_extra=max(4.0, 0.22 * w_px))
        if res is None:
            return
        y0, y1, x0, x1, s_norm, n_norm, dist_px, total_len = res

        # Gentle pressure width taper along stroke
        s_cl = np.clip(s_norm, 0.0, 1.0)
        w_curve = taper[0] + (taper[1] - taper[0]) * s_cl
        n_eff = n_norm / np.clip(w_curve, 0.25, 1.4)

        # Bristle filament LUT + ragged per-bristle start/end offsets!
        n_lut = 128
        bristle_raw = smooth_noise_1d(n_lut, min(n_lut - 2, max(12, bristle_count)), self.rng)
        fine_split = gaussian_filter(self.rng.normal(0.0, 0.42, size=n_lut).astype(np.float32), sigma=1.2)
        bristle_profile = np.clip(0.64 + 0.28 * bristle_raw + 0.22 * fine_split, 0.08, 1.0)
        edge_fray = np.linspace(-1.0, 1.0, n_lut, dtype=np.float32)
        bristle_profile *= np.clip(1.14 - 0.34 * (edge_fray ** 4), 0.18, 1.0)

        # Per-bristle ragged entry & tail lengths (so brush pulls never end in neat blocks!)
        start_rag = (0.5 + 0.5 * smooth_noise_1d(n_lut, 26, self.rng)) * ragged_ends * 0.65
        end_rag = (0.5 + 0.5 * smooth_noise_1d(n_lut, 28, self.rng)) * ragged_ends

        lut_idx = np.clip(((n_eff + 1.0) * 0.5 * (n_lut - 1)).astype(np.int32), 0, n_lut - 1)
        bristle_val = bristle_profile[lut_idx]
        s_start_off = start_rag[lut_idx]
        s_end_off = end_rag[lut_idx]

        end_fade_start = np.clip((s_norm - s_start_off + 0.05) / 0.10, 0.0, 1.0)
        end_fade_end = np.clip((1.04 - s_end_off - s_norm) / (0.14 + 0.12 * ragged_ends), 0.0, 1.0)
        side_mask = np.clip((1.03 - np.abs(n_eff)) / 0.14, 0.0, 1.0)

        # Stroke-local 2D paint-film grain (lives INSIDE the stroke, aligned to (n, s)!)
        grain_grid = make_stroke_grain(14, 22, self.rng, sigma=(0.85, 1.15))
        stroke_grain = sample_grid_bilinear(grain_grid, (n_eff + 1.0) * 0.5, s_cl)

        # Paint depletion along stroke length
        deplete = np.clip(1.0 - (0.24 + 0.50 * dryness) * (s_cl ** 1.15), 0.10, 1.0)

        # Canvas tooth ONLY interacts where paint is thin/dry AND underlying canvas isn't already thickly covered!
        tooth_patch = self.tooth[y0:y1, x0:x1]
        cov_patch = self.coverage[y0:y1, x0:x1]
        tooth_weight = dryness * (1.0 - 0.80 * cov_patch)

        # Combine stroke-internal grain (primary!) with gentle residual tooth where dry
        relief = (1.0 - 0.45 * tooth_weight) * (0.55 * stroke_grain + 0.45 * bristle_val) + 0.45 * tooth_weight * tooth_patch
        skip_thresh = dryness * 0.48 + (1.0 - deplete) * 0.30
        catch = np.clip((relief + 0.22 * bristle_val - skip_thresh) / 0.34, 0.0, 1.0)

        alpha = end_fade_start * end_fade_end * side_mask * (0.40 + 0.60 * bristle_val) * catch
        alpha *= deplete * opacity
        alpha = np.clip(alpha, 0.0, 0.98)

        active = alpha > 0.004
        if not np.any(active):
            return

        c1 = color.astype(np.float32)
        if color2 is not None:
            c2 = color2.astype(np.float32)
            # Streaky dual-pigment loading running down individual bristles
            c_mix = np.clip(0.5 + 0.42 * n_eff + 0.30 * (bristle_val - 0.5) + 0.18 * (stroke_grain - 0.5), 0.0, 1.0)
            stroke_rgb = c1[None, None, :] * (1.0 - c_mix[:, :, None]) + c2[None, None, :] * c_mix[:, :, None]
        else:
            var = 1.0 + 0.05 * (bristle_val - 0.55) + 0.04 * (stroke_grain - 0.5)
            stroke_rgb = np.clip(c1[None, None, :] * var[:, :, None], 0.0, 1.0)

        dst_rgb = self.rgb[y0:y1, x0:x1]
        dst_wet = self.wetness[y0:y1, x0:x1]
        if pickup > 0.0:
            head_mask = active & (s_norm < 0.55)
            if np.any(head_mask):
                w_pick = dst_wet[head_mask]
                w_sum = float(w_pick.sum()) + 1e-5
                picked_col = (dst_rgb[head_mask] * w_pick[:, None]).sum(axis=0) / w_sum
                avg_wet = float(w_pick.mean())
                pick_frac = pickup * avg_wet * np.clip(0.32 + 0.68 * s_cl, 0.0, 1.0)
                stroke_rgb = stroke_rgb * (1.0 - pick_frac[:, :, None]) + picked_col[None, None, :] * pick_frac[:, :, None]

        a3 = alpha[:, :, None]
        self.rgb[y0:y1, x0:x1] = dst_rgb * (1.0 - a3) + stroke_rgb * a3

        # Accumulate paint coverage (thick strokes bury canvas tooth) and bristle furrows
        self.coverage[y0:y1, x0:x1] = np.clip(cov_patch + alpha * (0.55 + 0.65 * (1.0 - dryness)), 0.0, 1.0)
        furrow = (bristle_val - 0.48) * impasto * 0.80 + impasto * 0.32
        self.height[y0:y1, x0:x1] = np.clip(self.height[y0:y1, x0:x1] + alpha * furrow, 0.0, 1.9)
        self.wetness[y0:y1, x0:x1] = np.clip(dst_wet * (1.0 - 0.25 * alpha) + 0.88 * alpha, 0.0, 1.0)

    # -----------------------------------------------------------------------
    # TOOL 2: Flexible Steel Palette Knife (organic broken slabs, zero dot grid)
    # -----------------------------------------------------------------------
    def palette_knife(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        width: float,
        color: np.ndarray,
        color2: Optional[np.ndarray] = None,
        opacity: float = 0.88,
        skip: float = 0.34,
        impasto: float = 0.32,
        pickup: float = 0.16,
        arch: float = 0.0,
        jitter: float = 1.6,
        segments: int = 3,
        chatter_freq: float = 9.0,
        taper: Tuple[float, float] = (1.0, 0.82),
    ) -> None:
        """
        Flexible steel painting knife swipe.
        Uses stroke-local 2D paint-breakup islands (stretched along the blade pull)
        and tapered blade lift-off so strokes break into expressive oil patches,
        never uniform dot lattices or identical rounded pills.
        """
        pts = wobble_path(
            self.sp(p0),
            self.sp(p1),
            self.rng,
            segments=segments,
            arch=arch * self.scale,
            jitter=jitter * self.scale,
        )
        w_px = max(2.0, width * self.scale)
        hw = 0.5 * w_px

        res = self._eval_polyline_coords(pts, hw * max(taper[0], taper[1], 1.0), pad_extra=max(3.5, 0.16 * w_px))
        if res is None:
            return
        y0, y1, x0, x1, s_norm, n_norm, dist_px, total_len = res

        s_cl = np.clip(s_norm, 0.0, 1.0)
        # Organic blade lift-off taper & slight knife skew
        w_curve = taper[0] + (taper[1] - taper[0]) * (s_cl ** 1.1)
        n_eff = n_norm / np.clip(w_curve, 0.22, 1.35)

        skew = float(self.rng.uniform(-0.22, 0.22))
        s_eff = s_norm + skew * n_eff * (w_px / max(w_px, total_len))

        # Crisp steel edge along one side, slightly softer feather on lift-off
        sharp_px = max(1.1, 1.55 * self.scale)
        side_dist_px = (1.0 - np.abs(n_eff)) * hw * w_curve
        side_mask = np.clip(side_dist_px / sharp_px, 0.0, 1.0)

        # Uneven broken exit along the blade width (ragged knife release)
        n_lut = 64
        release_1d = (0.5 + 0.5 * smooth_noise_1d(n_lut, 12, self.rng)) * 0.18
        n_idx = np.clip(((np.clip(n_eff, -1.0, 1.0) + 1.0) * 0.5 * (n_lut - 1)).astype(np.int32), 0, n_lut - 1)
        rel_off = release_1d[n_idx]

        end_start = np.clip((s_eff + 0.025) / 0.055, 0.0, 1.0)
        end_end = np.clip((1.03 - rel_off - s_eff) / 0.13, 0.0, 1.0)

        # Stroke-local 2D chatter & broken paint islands (stretched along pull direction!)
        g_s = max(6, int(chatter_freq * 1.4))
        chatter_grid = make_stroke_grain(10, g_s, self.rng, sigma=(0.8, 0.95))
        chatter_2d = sample_grid_bilinear(chatter_grid, (n_eff + 1.0) * 0.5, s_cl)

        # Broad blade load distribution across the knife edge
        blade_load_1d = 0.62 + 0.38 * smooth_noise_1d(n_lut, 7, self.rng)
        blade_load = blade_load_1d[n_idx]

        # Only minimal residual influence from underlying canvas tooth when skip is high & paint is thin
        tooth_patch = self.tooth[y0:y1, x0:x1]
        cov_patch = self.coverage[y0:y1, x0:x1]
        tooth_mix = skip * 0.25 * (1.0 - 0.85 * cov_patch)

        surface = (1.0 - tooth_mix) * (0.68 * chatter_2d + 0.32 * blade_load) + tooth_mix * tooth_patch
        load = np.clip(1.0 - (0.16 + 0.48 * skip) * (s_cl ** 1.1), 0.12, 1.0)

        thresh = skip * 0.64 + (1.0 - load) * 0.28
        catch = np.clip((surface + 0.16 * blade_load - thresh) / 0.24, 0.0, 1.0)

        # Subtle paint bead pushed up on ONE outer edge of the tilted knife blade
        bead_side = 1.0 if float(self.rng.random()) < 0.5 else -1.0
        edge_bead = np.exp(-(((n_eff * bead_side - 0.88) / 0.13) ** 2))
        catch = np.clip(catch + 0.22 * edge_bead * load * chatter_2d, 0.0, 1.0)

        alpha = side_mask * end_start * end_end * catch * opacity
        alpha = np.clip(alpha, 0.0, 0.99)
        active = alpha > 0.005
        if not np.any(active):
            return

        c1 = color.astype(np.float32)
        if color2 is not None:
            c2 = color2.astype(np.float32)
            marble = np.clip(0.5 + 0.40 * (blade_load - 0.62) + 0.36 * (chatter_2d - 0.5), 0.0, 1.0)
            stroke_rgb = c1[None, None, :] * (1.0 - marble[:, :, None]) + c2[None, None, :] * marble[:, :, None]
        else:
            var = 1.0 + 0.045 * (chatter_2d - 0.5)
            stroke_rgb = np.clip(c1[None, None, :] * var[:, :, None], 0.0, 1.0)

        dst_rgb = self.rgb[y0:y1, x0:x1]
        dst_wet = self.wetness[y0:y1, x0:x1]
        if pickup > 0.0:
            head_mask = active & (s_norm < 0.45)
            if np.any(head_mask):
                w_pick = dst_wet[head_mask]
                w_sum = float(w_pick.sum()) + 1e-5
                picked_col = (dst_rgb[head_mask] * w_pick[:, None]).sum(axis=0) / w_sum
                avg_wet = float(w_pick.mean())
                pf = pickup * avg_wet * np.clip(0.25 + 0.75 * s_cl, 0.0, 1.0)
                stroke_rgb = stroke_rgb * (1.0 - pf[:, :, None]) + picked_col[None, None, :] * pf[:, :, None]

        a3 = alpha[:, :, None]
        self.rgb[y0:y1, x0:x1] = dst_rgb * (1.0 - a3) + stroke_rgb * a3

        # Loaded knife strokes completely cover underlying canvas tooth
        self.coverage[y0:y1, x0:x1] = np.clip(cov_patch + alpha * 0.95, 0.0, 1.0)
        ridge_h = impasto * (0.42 + 0.92 * edge_bead) * load
        self.height[y0:y1, x0:x1] = np.clip(
            self.height[y0:y1, x0:x1] * (1.0 - 0.25 * alpha) + alpha * ridge_h,
            0.0,
            2.0,
        )
        self.wetness[y0:y1, x0:x1] = np.clip(dst_wet * (1.0 - 0.2 * alpha) + 0.95 * alpha, 0.0, 1.0)

    # -----------------------------------------------------------------------
    # TOOL 3: Wet-in-Wet Squeegee / Reflection Drag (with liquid water tremor)
    # -----------------------------------------------------------------------
    def wet_squeegee(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        width: float,
        drag_px: float = 32.0,
        strength: float = 0.56,
        streaks: int = 34,
        tremor_px: float = 0.0,
        tint: Optional[np.ndarray] = None,
        tint_amount: float = 0.0,
    ) -> None:
        """
        Drags existing wet paint along (p0 -> p1) with uneven bristle/blade
        streaking and optional lateral water-ripple tremor (for shaking wet
        street reflections).
        """
        sp0 = self.sp(p0)
        sp1 = self.sp(p1)
        dx = sp1[0] - sp0[0]
        dy = sp1[1] - sp0[1]
        length = math.hypot(dx, dy)
        if length < 1.0:
            return
        ux, uy = dx / length, dy / length
        nx_v, ny_v = -uy, ux

        pts = wobble_path(sp0, sp1, self.rng, segments=4, arch=0.0, jitter=1.8 * self.scale)
        w_px = max(3.0, width * self.scale)
        hw = 0.5 * w_px

        res = self._eval_polyline_coords(pts, hw, pad_extra=4.0)
        if res is None:
            return
        y0, y1, x0, x1, s_norm, n_norm, dist_px, total_len = res

        side_mask = np.clip((1.02 - np.abs(n_norm)) / 0.18, 0.0, 1.0)
        end_mask = np.clip((s_norm + 0.04) / 0.12, 0.0, 1.0) * np.clip((1.04 - s_norm) / 0.18, 0.0, 1.0)

        n_lut = 128
        prof = smooth_noise_1d(n_lut, max(10, streaks), self.rng)
        n_idx = np.clip(((np.clip(n_norm, -1.0, 1.0) + 1.0) * 0.5 * (n_lut - 1)).astype(np.int32), 0, n_lut - 1)
        fil = np.clip(0.58 + 0.42 * prof[n_idx], 0.08, 1.0)

        bh, bw = y1 - y0, x1 - x0
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)

        d_scale = drag_px * self.scale
        d_var = d_scale * (0.45 + 0.85 * fil)

        # Optional liquid horizontal water-ripple displacement along s_norm
        if tremor_px > 0.0:
            s_lut = 128
            wave = smooth_noise_1d(s_lut, 24, self.rng) * (tremor_px * self.scale)
            s_idx = np.clip((np.clip(s_norm, 0.0, 1.0) * (s_lut - 1)).astype(np.int32), 0, s_lut - 1)
            lat_shift = wave[s_idx] * (0.25 + 0.95 * np.clip(s_norm, 0.0, 1.0))
        else:
            lat_shift = 0.0

        smear = np.zeros((bh, bw, 3), dtype=np.float32)
        taps = (0.30, 0.65, 1.05, 1.50)
        w_taps = (0.32, 0.30, 0.23, 0.15)
        for tap, wt in zip(taps, w_taps):
            sx = np.clip(xx - ux * d_var * tap + nx_v * lat_shift, 0, self.w - 1).astype(np.int32)
            sy = np.clip(yy - uy * d_var * tap + ny_v * lat_shift, 0, self.h - 1).astype(np.int32)
            smear += wt * self.rgb[sy, sx]

        if tint is not None and tint_amount > 0.0:
            smear = smear * (1.0 - tint_amount) + tint.astype(np.float32)[None, None, :] * tint_amount

        dst_wet = self.wetness[y0:y1, x0:x1]
        alpha = side_mask * end_mask * fil * strength * (0.38 + 0.62 * dst_wet)
        alpha = np.clip(alpha, 0.0, 0.90)

        a3 = alpha[:, :, None]
        self.rgb[y0:y1, x0:x1] = self.rgb[y0:y1, x0:x1] * (1.0 - a3) + smear * a3
        self.height[y0:y1, x0:x1] = np.clip(
            self.height[y0:y1, x0:x1] * (1.0 - 0.16 * alpha) + 0.06 * alpha * (fil - 0.5),
            0.0,
            1.8,
        )

    # -----------------------------------------------------------------------
    # TOOL 4: Soft Tapered Filbert / Round Brush (straight & fluid curved paths)
    # -----------------------------------------------------------------------
    def _filbert_on_pts(
        self,
        pts: np.ndarray,
        width: float,
        color: np.ndarray,
        color2: Optional[np.ndarray],
        opacity: float,
        taper: Tuple[float, float],
        softness: float,
        dryness: float,
        pickup: float,
        impasto: float,
    ) -> None:
        w_px = max(2.0, width * self.scale)
        hw = 0.5 * w_px

        res = self._eval_polyline_coords(pts, hw * max(taper[0], taper[1], 1.05), pad_extra=max(3.5, 0.25 * w_px))
        if res is None:
            return
        y0, y1, x0, x1, s_norm, n_norm, dist_px, total_len = res

        s_cl = np.clip(s_norm, 0.0, 1.0)
        pressure = np.where(
            s_cl < 0.35,
            taper[0] + (1.0 - taper[0]) * (s_cl / 0.35),
            1.0 - (1.0 - taper[1]) * np.clip((s_cl - 0.35) / 0.65, 0.0, 1.0),
        )
        eff_n = np.abs(n_norm) / np.clip(pressure, 0.16, 1.15)

        soft = max(0.10, min(0.85, softness))
        side_mask = np.clip((1.0 - eff_n) / soft, 0.0, 1.0)
        side_mask = side_mask * side_mask * (3.0 - 2.0 * side_mask)

        cap_start = np.clip((s_norm + 0.07) / 0.14, 0.0, 1.0)
        cap_end = np.clip((1.07 - s_norm) / 0.16, 0.0, 1.0)

        n_lut = 64
        br_1d = smooth_noise_1d(n_lut, 20, self.rng)
        n_idx = np.clip(((np.clip(n_norm, -1.0, 1.0) + 1.0) * 0.5 * (n_lut - 1)).astype(np.int32), 0, n_lut - 1)
        bristle = np.clip(0.76 + 0.24 * br_1d[n_idx], 0.28, 1.0)

        grain_grid = make_stroke_grain(10, 16, self.rng, sigma=(0.9, 1.1))
        s_grain = sample_grid_bilinear(grain_grid, (n_norm + 1.0) * 0.5, s_cl)

        tooth_patch = self.tooth[y0:y1, x0:x1]
        cov_patch = self.coverage[y0:y1, x0:x1]
        tooth_w = dryness * 0.35 * (1.0 - 0.85 * cov_patch)
        relief = (1.0 - tooth_w) * (0.55 * s_grain + 0.45 * bristle) + tooth_w * tooth_patch
        catch = np.clip((relief + 0.48 - dryness * 0.58) / 0.42, 0.0, 1.0)

        alpha = side_mask * cap_start * cap_end * bristle * catch * opacity
        alpha = np.clip(alpha, 0.0, 0.96)
        active = alpha > 0.004
        if not np.any(active):
            return

        c1 = color.astype(np.float32)
        if color2 is not None:
            c2 = color2.astype(np.float32)
            cm = np.clip(0.5 + 0.42 * n_norm + 0.22 * (s_grain - 0.5), 0.0, 1.0)
            stroke_rgb = c1[None, None, :] * (1.0 - cm[:, :, None]) + c2[None, None, :] * cm[:, :, None]
        else:
            var = 1.0 + 0.04 * (s_grain - 0.5)
            stroke_rgb = np.clip(c1[None, None, :] * var[:, :, None], 0.0, 1.0)

        dst_rgb = self.rgb[y0:y1, x0:x1]
        dst_wet = self.wetness[y0:y1, x0:x1]
        if pickup > 0.0:
            head = active & (s_norm < 0.5)
            if np.any(head):
                w_p = dst_wet[head]
                picked = (dst_rgb[head] * w_p[:, None]).sum(axis=0) / (float(w_p.sum()) + 1e-5)
                pf = pickup * float(w_p.mean()) * (0.3 + 0.7 * s_cl)
                stroke_rgb = stroke_rgb * (1.0 - pf[:, :, None]) + picked[None, None, :] * pf[:, :, None]

        a3 = alpha[:, :, None]
        self.rgb[y0:y1, x0:x1] = dst_rgb * (1.0 - a3) + stroke_rgb * a3
        self.coverage[y0:y1, x0:x1] = np.clip(cov_patch + alpha * 0.85, 0.0, 1.0)
        self.height[y0:y1, x0:x1] = np.clip(
            self.height[y0:y1, x0:x1] + alpha * impasto * (0.62 + 0.38 * bristle),
            0.0,
            1.8,
        )
        self.wetness[y0:y1, x0:x1] = np.clip(dst_wet * (1.0 - 0.25 * alpha) + 0.86 * alpha, 0.0, 1.0)

    def filbert_round(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        width: float,
        color: np.ndarray,
        color2: Optional[np.ndarray] = None,
        opacity: float = 0.78,
        taper: Tuple[float, float] = (0.65, 0.45),
        softness: float = 0.35,
        dryness: float = 0.16,
        pickup: float = 0.22,
        impasto: float = 0.18,
        arch: float = 0.0,
        jitter: float = 1.8,
        segments: int = 5,
    ) -> None:
        """Soft tapered filbert/round brush stroke between p0 and p1."""
        pts = wobble_path(
            self.sp(p0),
            self.sp(p1),
            self.rng,
            segments=segments,
            arch=arch * self.scale,
            jitter=jitter * self.scale,
        )
        self._filbert_on_pts(pts, width, color, color2, opacity, taper, softness, dryness, pickup, impasto)

    def filbert_curve(
        self,
        control_pts: Sequence[Tuple[float, float]],
        width: float,
        color: np.ndarray,
        color2: Optional[np.ndarray] = None,
        opacity: float = 0.84,
        taper: Tuple[float, float] = (0.72, 0.55),
        softness: float = 0.32,
        dryness: float = 0.12,
        pickup: float = 0.18,
        impasto: float = 0.22,
        jitter: float = 1.2,
    ) -> None:
        """Fluid curved filbert stroke along 3+ control points (for human figures, coats, gait)."""
        raw = np.asarray([self.sp(p) for p in control_pts], dtype=np.float32)
        pts = smooth_polyline(raw, iterations=2)
        if jitter > 0.0 and len(pts) > 2:
            j = self.rng.normal(0.0, jitter * self.scale, size=pts.shape).astype(np.float32)
            j[0] *= 0.2
            j[-1] *= 0.2
            pts = pts + j
        self._filbert_on_pts(pts, width, color, color2, opacity, taper, softness, dryness, pickup, impasto)

    def filbert_dab(
        self,
        center: Tuple[float, float],
        rx: float,
        ry: float,
        angle_deg: float,
        color: np.ndarray,
        opacity: float = 0.75,
        softness: float = 0.55,
        dryness: float = 0.14,
        impasto: float = 0.18,
    ) -> None:
        """Single expressive dab of a filbert brush."""
        ang = math.radians(angle_deg)
        dx = math.cos(ang) * max(1.0, rx * 0.55)
        dy = math.sin(ang) * max(1.0, rx * 0.55)
        p0 = (center[0] - dx, center[1] - dy)
        p1 = (center[0] + dx, center[1] + dy)
        self.filbert_round(
            p0,
            p1,
            width=max(2.0, ry * 2.0),
            color=color,
            opacity=opacity,
            taper=(0.76, 0.76),
            softness=softness,
            dryness=dryness,
            pickup=0.12,
            impasto=impasto,
            jitter=0.4,
            segments=2,
        )

    def loaded_dab(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        w_start: float,
        w_mid: float,
        w_end: float,
        color: np.ndarray,
        color2: Optional[np.ndarray] = None,
        opacity: float = 0.92,
        softness: float = 0.36,
        pickup: float = 0.16,
        impasto: float = 0.28,
        arch: float = 0.0,
        jitter: float = 1.4,
        peak_s: float = 0.32,
        fade_bottom: float = 0.0,
        bottom_darken: float = 0.0,
        edge_roughen: float = 0.16,
    ) -> None:
        """
        Loaded velvety oil-brush dab for sculpted soft-edged silhouettes (figures,
        coats, heads, tapering legs). Smoothly swells from rounded w_start to w_mid
        at peak_s and narrows to w_end with organically roughened edges and zero
        parallel zebra-striping.
        """
        pts = wobble_path(
            self.sp(p0),
            self.sp(p1),
            self.rng,
            segments=6,
            arch=arch * self.scale,
            jitter=jitter * self.scale,
        )
        w_max = max(2.0, max(w_start, w_mid, w_end) * self.scale)
        hw_max = 0.5 * w_max

        res = self._eval_polyline_coords(pts, hw_max, pad_extra=max(6.0, 0.55 * w_max))
        if res is None:
            return
        y0, y1, x0, x1, s_norm, n_norm, dist_px, total_len = res

        best_n_px = n_norm * hw_max
        s_cl = np.clip(s_norm, 0.0, 1.0)
        pk = float(np.clip(peak_s, 0.12, 0.88))

        t_top = np.clip(s_cl / pk, 0.0, 1.0)
        t_top = 0.5 - 0.5 * np.cos(np.pi * t_top)
        t_bot = np.clip((s_cl - pk) / (1.0 - pk), 0.0, 1.0)
        t_bot = 0.5 - 0.5 * np.cos(np.pi * t_bot)

        local_w_px = np.where(
            s_cl <= pk,
            w_start + (w_mid - w_start) * t_top,
            w_mid + (w_end - w_mid) * t_bot,
        ) * self.scale
        local_hw = np.clip(0.5 * local_w_px, 0.8, 1e6)

        # True rounded dome caps at top and bottom (never flat boxy shelves)
        cap_r_top = max(2.0, 0.46 * w_start * self.scale)
        cap_r_bot = max(2.0, 0.44 * w_end * self.scale)
        rn = np.abs(best_n_px) / local_hw
        rs = np.where(
            s_norm < 0.0,
            (-s_norm * total_len) / cap_r_top,
            np.where(s_norm > 1.0, ((s_norm - 1.0) * total_len) / cap_r_bot, 0.0),
        )
        r_eff = np.sqrt(rn * rn + rs * rs)

        # Soft 2D organic paint-film irregularity along the silhouette (no bristle stripes)
        grain_grid = make_stroke_grain(10, 14, self.rng, sigma=(1.0, 1.1))
        u_coord = np.clip((best_n_px / max(1.0, hw_max) + 1.0) * 0.5, 0.0, 1.0)
        grain = sample_grid_bilinear(grain_grid, u_coord, s_cl)

        r_org = r_eff + (grain - 0.5) * edge_roughen
        soft = max(0.12, min(0.85, softness))
        m = np.clip((1.0 - r_org) / soft, 0.0, 1.0)
        mask = m * m * (3.0 - 2.0 * m)

        # Optional gradual bottom dissolve (for legs & reflections fading into wet pavement)
        if fade_bottom > 0.0:
            fb = float(np.clip(fade_bottom, 0.05, 0.95))
            bot_fade = np.clip((1.05 - s_cl) / fb, 0.0, 1.0)
            bot_fade = bot_fade * bot_fade * (3.0 - 2.0 * bot_fade)
            alpha = mask * bot_fade * opacity
        else:
            alpha = mask * opacity
        alpha = np.clip(alpha, 0.0, 0.98)

        active = alpha > 0.004
        if not np.any(active):
            return

        c1 = color.astype(np.float32)
        if color2 is not None:
            c2 = color2.astype(np.float32)
            cm = np.clip(0.35 + 0.30 * (best_n_px / max(1.0, hw_max)) + 0.35 * (grain - 0.5) + 0.25 * s_cl, 0.0, 1.0)
            stroke_rgb = c1[None, None, :] * (1.0 - cm[:, :, None]) + c2[None, None, :] * cm[:, :, None]
        else:
            var = 1.0 + 0.045 * (grain - 0.5)
            stroke_rgb = np.clip(c1[None, None, :] * var[:, :, None], 0.0, 1.0)

        if bottom_darken > 0.0:
            dark_f = 1.0 - float(np.clip(bottom_darken, 0.0, 0.75)) * (s_cl ** 1.25)
            stroke_rgb = np.clip(stroke_rgb * dark_f[:, :, None], 0.0, 1.0)

        dst_rgb = self.rgb[y0:y1, x0:x1]
        dst_wet = self.wetness[y0:y1, x0:x1]
        if pickup > 0.0:
            head = active & (s_norm < 0.6)
            if np.any(head):
                w_p = dst_wet[head]
                picked = (dst_rgb[head] * w_p[:, None]).sum(axis=0) / (float(w_p.sum()) + 1e-5)
                pf = pickup * float(w_p.mean()) * (0.25 + 0.75 * s_cl)
                stroke_rgb = stroke_rgb * (1.0 - pf[:, :, None]) + picked[None, None, :] * pf[:, :, None]

        a3 = alpha[:, :, None]
        self.rgb[y0:y1, x0:x1] = dst_rgb * (1.0 - a3) + stroke_rgb * a3
        self.coverage[y0:y1, x0:x1] = np.clip(self.coverage[y0:y1, x0:x1] + alpha * 0.92, 0.0, 1.0)
        self.height[y0:y1, x0:x1] = np.clip(
            self.height[y0:y1, x0:x1] + alpha * impasto * (0.72 + 0.28 * grain),
            0.0,
            1.9,
        )
        self.wetness[y0:y1, x0:x1] = np.clip(dst_wet * (1.0 - 0.25 * alpha) + 0.88 * alpha, 0.0, 1.0)

    # -----------------------------------------------------------------------
    # TOOL 5: Sgraffito Knife-Edge Scratch & Fine Rigger Brush
    # -----------------------------------------------------------------------
    def sgraffito_rigger(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        width: float = 2.4,
        color: Optional[np.ndarray] = None,
        mode: str = "rigger",
        opacity: float = 0.80,
        broken: float = 0.30,
        arch: float = 0.0,
        jitter: float = 2.0,
        segments: int = 7,
    ) -> None:
        """
        Organic broken linear accent tool:
          - mode='rigger': tapered fine liner brush (twigs, poles, loose wet glints)
          - mode='scratch': sgraffito incision through wet oil paint (broken curb/seam hints)
        """
        pts = wobble_path(
            self.sp(p0),
            self.sp(p1),
            self.rng,
            segments=segments,
            arch=arch * self.scale,
            jitter=jitter * self.scale,
        )
        w_px = max(1.1, width * self.scale)
        hw = 0.5 * w_px

        res = self._eval_polyline_coords(pts, hw * 1.4, pad_extra=max(3.5, 2.5 * w_px))
        if res is None:
            return
        y0, y1, x0, x1, s_norm, n_norm, dist_px, total_len = res

        # Hand pressure flutter along the line so marks breathe, thicken, and break naturally
        s_lut = 128
        knots = max(6, min(48, int(total_len / max(14.0, 32.0 * self.scale))))
        flut = 0.5 + 0.5 * smooth_noise_1d(s_lut, knots, self.rng)
        s_idx = np.clip((np.clip(s_norm, 0.0, 1.0) * (s_lut - 1)).astype(np.int32), 0, s_lut - 1)
        press = flut[s_idx]

        local_hw = hw * (0.45 + 0.80 * press)
        line_mask = np.clip((local_hw - dist_px) / max(0.8, 0.95 * self.scale), 0.0, 1.0)
        end_mask = np.clip((s_norm + 0.02) / 0.06, 0.0, 1.0) * np.clip((1.02 - s_norm) / 0.08, 0.0, 1.0)

        # Organic breaking driven by hand pressure (not a global dot grid!)
        skip_catch = np.clip((press - broken * 0.72) / 0.28, 0.0, 1.0)

        alpha = line_mask * end_mask * skip_catch * opacity
        alpha = np.clip(alpha, 0.0, 0.96)
        if not np.any(alpha > 0.004):
            return

        dst_rgb = self.rgb[y0:y1, x0:x1]
        if mode == "scratch":
            groove_col = (
                color.astype(np.float32)
                if color is not None
                else mix_pigments({"raw_umber": 0.40, "ivory_black": 0.35, "prussian_blue": 0.25}, self.rng, jitter=0.008)
            )
            a3 = alpha[:, :, None]
            self.rgb[y0:y1, x0:x1] = dst_rgb * (1.0 - a3) + groove_col[None, None, :] * a3
            burr = np.exp(-(((dist_px - local_hw * 1.35) / max(0.9, 1.0 * self.scale)) ** 2)) * end_mask * skip_catch
            self.height[y0:y1, x0:x1] = np.clip(
                self.height[y0:y1, x0:x1] - 0.34 * alpha + 0.20 * burr * opacity,
                0.0,
                2.0,
            )
        else:
            line_col = (
                color.astype(np.float32)
                if color is not None
                else mix_pigments({"ivory_black": 0.6, "prussian_blue": 0.4}, self.rng, jitter=0.008)
            )
            a3 = alpha[:, :, None]
            self.rgb[y0:y1, x0:x1] = dst_rgb * (1.0 - a3) + line_col[None, None, :] * a3
            self.coverage[y0:y1, x0:x1] = np.clip(self.coverage[y0:y1, x0:x1] + 0.6 * alpha, 0.0, 1.0)
            self.height[y0:y1, x0:x1] = np.clip(self.height[y0:y1, x0:x1] + 0.14 * alpha, 0.0, 2.0)
            self.wetness[y0:y1, x0:x1] = np.clip(self.wetness[y0:y1, x0:x1] + 0.7 * alpha, 0.0, 1.0)

    # -----------------------------------------------------------------------
    # Studio-lit oil relief finish (NO uniform weave overlay!)
    # -----------------------------------------------------------------------
    def render(self, relief_strength: float = 0.075, sheen: float = 0.030) -> np.ndarray:
        """
        Develop the oil painting under gentle raking studio light so bristle
        furrows, impasto lips, and sgraffito grooves read physically.
        Loaded paint hides the canvas tooth; no uniform pattern sits on top.
        """
        h_field = gaussian_filter(self.height, sigma=max(0.45, 0.65 * self.scale))
        gy, gx = np.gradient(h_field)
        norm_f = 1.0 / max(0.35, self.scale)
        slope = (-0.72 * gx - 0.70 * gy) * norm_f

        shade = 1.0 + np.clip(slope * relief_strength * 2.2, -0.11, 0.11)
        spec = np.clip(slope - 0.20, 0.0, 1.0) ** 1.8 * sheen

        out = self.rgb * shade[:, :, None] + spec[:, :, None]

        # Subtle natural film/pigment micro-grain (softly correlated, never harsh digital speckles)
        grain = self.rng.normal(0.0, 0.007, size=(self.h, self.w, 1)).astype(np.float32)
        out = out + grain

        out = np.clip(out, 0.0, 1.0)
        out = 0.014 + 0.986 * out
        out = np.clip(out, 0.0, 1.0)
        return (out * 255.0 + 0.5).astype(np.uint8)

    def save(self, png_path: str, jpg_path: Optional[str] = None, jpg_quality: int = 88) -> None:
        arr = self.render()
        img = Image.fromarray(arr, mode="RGB")
        img.save(png_path, format="PNG", optimize=True)
        if jpg_path is not None:
            img.save(jpg_path, format="JPEG", quality=jpg_quality, subsampling=1, optimize=True)
