"""Ways to look at a finished picture: value, squint, hard and soft edges, mirror, grid, survey, compare.

    python -m atelier.method.look IMAGE --mode value --out value.png
    python -m atelier.method.look IMAGE --mode edges --out edges.png
    python -m atelier.method.look IMAGE --survey tiles/          # full-detail tiles
    python -m atelier.method.look IMAGE --compare before.png --out pair.png

A painter calls this on its own output after each campaign. It reads the picture; it never draws
into one, so a painter's script still imports nothing from atelier. A whole view scaled to a
screen hides beads, stray marks and seams: survey the picture at full detail too.

Edges: colour (OKLab L, a and b together) is averaged into small cells. A cell is an edge where the
colour changes by at least EDGE_DROP across four cells; the edge is hard where most of that change
happens in one cell step and soft where it spreads out. A change of hue at equal lightness counts.
The threshold follows the picture's own range of lightness (2nd to 98th percentile), as an eye
adapts: where that range is 0.4, half of RANGE_FULL, half the change counts. Hard edges draw orange, soft ones blue,
over a dim gray picture.

A passage with no edges drawn is a fact about the picture: it may be a quiet passage that lets the
edges elsewhere count. Look at it in the picture before deciding anything.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

EDGE_DROP = 0.08      # OKLab colour change across four cells that counts as an edge, full range
RANGE_FULL = 0.8      # a lightness range (2nd to 98th percentile) this wide uses EDGE_DROP as is
RANGE_FLOOR = 0.35    # the threshold never drops below this share of EDGE_DROP
HARD_SHARE = 0.6      # share of that change inside one cell step that makes the edge hard
CELL_FRACTION = 0.005   # cell side as a share of the picture's long side
SURVEY_TILE = 1200
HARD_COLOR = np.array([1.0, 0.55, 0.1])
SOFT_COLOR = np.array([0.25, 0.55, 1.0])


def load(image):
    """sRGB float array (H, W, 3) in 0..1 from a path, a PIL image or an array."""
    if isinstance(image, np.ndarray):
        a = image.astype(np.float64)
        return a / 255.0 if a.max() > 1.0 else a
    im = image if isinstance(image, Image.Image) else Image.open(image)
    return np.asarray(im.convert("RGB"), np.float64) / 255.0


def to_image(a):
    return Image.fromarray(np.clip(np.round(a * 255), 0, 255).astype(np.uint8))


def oklab(srgb):
    """OKLab (L, a, b) of an sRGB array in 0..1 (Ottosson 2020)."""
    c = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    m1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                   [0.2119034982, 0.6806995451, 0.1073969566],
                   [0.0883024619, 0.2817188376, 0.6299787005]])
    m2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                   [1.9779984951, -2.4285922050, 0.4505937099],
                   [0.0259040371, 0.7827717662, -0.8086757660]])
    lms = np.cbrt(c @ m1.T)
    return lms @ m2.T


def lightness(srgb):
    return oklab(srgb)[..., 0]


def value(srgb):
    """The picture in grays of its lightness."""
    L = np.clip(lightness(srgb), 0, 1)
    return np.repeat(L[..., None], 3, axis=2)


def squint(srgb, amount=0.01):
    """Blurred as through half-closed eyes; ``amount`` is the blur as a share of the long side."""
    sigma = max(1.0, amount * max(srgb.shape[:2]))
    return np.stack([ndimage.gaussian_filter(srgb[..., k], sigma) for k in range(3)], axis=2)


def mirror(srgb):
    return srgb[:, ::-1]


def edge_threshold(L):
    """EDGE_DROP scaled to the picture's own lightness range (2nd to 98th percentile)."""
    lo, hi = np.percentile(L, [2, 98])
    return EDGE_DROP * float(np.clip((hi - lo) / RANGE_FULL, RANGE_FLOOR, 1.0))


def edge_cells(srgb, cell=None):
    """Per-cell edge map: (hard, soft) boolean arrays on the cell grid, and the cell size in px."""
    lab = oklab(srgb)
    cell = cell or max(1, round(CELL_FRACTION * max(lab.shape[:2])))
    h, w = (lab.shape[0] // cell) * cell, (lab.shape[1] // cell) * cell
    C = lab[:h, :w].reshape(h // cell, cell, w // cell, cell, 3).mean(axis=(1, 3))
    threshold = edge_threshold(lab[..., 0])
    hard = np.zeros(C.shape[:2], bool)
    soft = np.zeros(C.shape[:2], bool)
    for axis in (0, 1):
        P = np.pad(C, [(2, 2) if a == axis else (0, 0) for a in (0, 1, 2)], mode="edge")
        take = lambda k: np.take(P, np.arange(2 + k, 2 + k + C.shape[axis]), axis=axis)
        dist = lambda u, v: np.sqrt(((u - v) ** 2).sum(axis=-1))
        drop = dist(take(2), take(-2))
        step = np.max(np.stack([dist(take(k + 1), take(k)) for k in (-2, -1, 0, 1)]), axis=0)
        # a large single step counts even when the steps around it cancel (alternating bands)
        strength = np.maximum(drop, step)
        edge = strength >= threshold
        is_hard = edge & (step >= HARD_SHARE * strength)
        hard |= is_hard
        soft |= edge & ~is_hard
    soft &= ~hard
    return hard, soft, cell


def edges(srgb):
    """Hard edges orange and soft ones blue over a dim gray of the picture."""
    hard, soft, cell = edge_cells(srgb)
    out = 0.35 * value(srgb)
    up = lambda m: np.kron(m, np.ones((cell, cell), bool))
    H, S = up(hard), up(soft)
    region = out[:H.shape[0], :H.shape[1]]
    region[S] = SOFT_COLOR
    region[H] = HARD_COLOR
    return out


def grid(srgb, step=None):
    """Squares ruled over the picture every ``step`` px (default: an eighth of the long side)."""
    im = to_image(srgb)
    step = step or max(8, max(im.size) // 8)
    d = ImageDraw.Draw(im)
    for x in range(0, im.width, step):
        d.line([(x, 0), (x, im.height)], fill=(255, 0, 255), width=1)
    for y in range(0, im.height, step):
        d.line([(0, y), (im.width, y)], fill=(255, 0, 255), width=1)
    return load(im)


def survey(srgb, tile=SURVEY_TILE):
    """Full-detail tiles of at most ``tile`` px a side, row by row: a list of (box, array)."""
    h, w = srgb.shape[:2]
    rows, cols = -(-h // tile), -(-w // tile)
    ys = np.linspace(0, h, rows + 1).round().astype(int)
    xs = np.linspace(0, w, cols + 1).round().astype(int)
    return [((xs[c], ys[r], xs[c + 1], ys[r + 1]), srgb[ys[r]:ys[r + 1], xs[c]:xs[c + 1]])
            for r in range(rows) for c in range(cols)]


def compare(before, after, height=800):
    """Before on the left, after on the right, both at ``height`` px."""
    ims = [to_image(a) for a in (before, after)]
    ims = [im.resize((max(1, round(im.width * height / im.height)), height), Image.LANCZOS)
           for im in ims]
    pair = Image.new("RGB", (ims[0].width + ims[1].width + 12, height), (24, 24, 30))
    pair.paste(ims[0], (0, 0))
    pair.paste(ims[1], (ims[0].width + 12, 0))
    return load(pair)


MODES = {"value": value, "squint": squint, "edges": edges, "mirror": mirror, "grid": grid}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image")
    ap.add_argument("--mode", choices=sorted(MODES))
    ap.add_argument("--out")
    ap.add_argument("--survey", metavar="DIR", help="write full-detail tiles into DIR")
    ap.add_argument("--compare", metavar="BEFORE", help="show BEFORE beside the image")
    args = ap.parse_args(argv)
    pic = load(args.image)
    if args.survey:
        out = Path(args.survey)
        out.mkdir(parents=True, exist_ok=True)
        for old in out.glob("tile-*.png"):
            old.unlink()
        for i, (box, tile) in enumerate(survey(pic), 1):
            path = out / f"tile-{i:02d}.png"
            to_image(tile).save(path)
            print(path, "box", box)
        return
    if not args.out:
        ap.error("--out is required with --mode or --compare")
    inputs = [args.image] + ([args.compare] if args.compare else [])
    if any(Path(args.out).resolve() == Path(i).resolve() for i in inputs):
        ap.error("--out must not be one of the input pictures")
    if args.compare:
        result = compare(load(args.compare), pic)
    elif args.mode:
        result = MODES[args.mode](pic)
    else:
        ap.error("choose --mode, --survey or --compare")
    to_image(result).save(args.out)
    print(args.out)


if __name__ == "__main__":
    main()
