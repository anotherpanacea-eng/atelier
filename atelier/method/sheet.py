"""Text-free contact sheet: one row per list of images, each row scaled to a common height.

    python -m atelier.method.sheet OUT.jpg --row a_cover.png b_cover.png --row a_wide.png b_wide.png

Rows share the sheet width. Within a row every image is scaled to the row's height, keeping its
aspect ratio. The sheet has no labels, so a viewer judges the pictures, not the names.

    python -m atelier.method.sheet OUT.jpg --row a.png b.png --crops 3

``--crops N`` adds N rows of close crops of the first row's pictures. The script chooses the
windows, never the painter: the same windows (as shares of each picture) for every picture in the
row, from ``--seed`` or, without it, a fresh seed printed so the sheet can be made again.
"""
from __future__ import annotations

import argparse
import random
import secrets
from pathlib import Path

from PIL import Image

GUTTER = 12
BACKGROUND = (24, 24, 30)


def contact_sheet(rows, width=2000, gutter=GUTTER, background=BACKGROUND):
    """Return an RGB sheet. ``rows`` is a list of lists of paths or PIL images."""
    if not rows or any(not row for row in rows):
        raise ValueError("every row needs at least one image")
    placed = []
    for row in rows:
        images = [im if isinstance(im, Image.Image) else Image.open(im) for im in row]
        images = [im.convert("RGB") for im in images]
        inner = width - gutter * (len(images) + 1)
        if inner <= 0:
            raise ValueError("sheet too narrow for this many images")
        # Common height h so that sum(w_i * h / h_i) == inner.
        h = inner / sum(im.width / im.height for im in images)
        sized = [im.resize((max(1, round(im.width * h / im.height)), max(1, round(h))),
                           Image.LANCZOS) for im in images]
        placed.append(sized)
    height = gutter + sum(row[0].height + gutter for row in placed)
    sheet = Image.new("RGB", (width, height), background)
    y = gutter
    for row in placed:
        x = gutter
        for im in row:
            sheet.paste(im, (x, y))
            x += im.width + gutter
        y += row[0].height + gutter
    return sheet


def crop_windows(n, seed, size=0.25):
    """``n`` square-ish windows as (left, top, right, bottom) shares of a picture, ``size`` of its
    shorter side wide, placed by ``seed`` alone."""
    rng = random.Random(seed)
    return [(x, y, x + size, y + size) for x, y in
            ((rng.uniform(0, 1 - size), rng.uniform(0, 1 - size)) for _ in range(n))]


def crop_rows(images, windows):
    """One row per window, holding that window cut from every image."""
    images = [im if isinstance(im, Image.Image) else Image.open(im) for im in images]
    rows = []
    for left, top, right, bottom in windows:
        row = []
        for im in images:
            side = min(im.width, im.height)
            w = h = (right - left) * side
            x, y = left * (im.width - w) / (1 - (right - left)), top * (im.height - h) / (1 - (bottom - top))
            row.append(im.crop((round(x), round(y), round(x + w), round(y + h))))
        rows.append(row)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--row", nargs="+", action="append", required=True, metavar="IMAGE")
    ap.add_argument("--width", type=int, default=2000)
    ap.add_argument("--crops", type=int, default=0, help="rows of script-chosen close crops")
    ap.add_argument("--seed", type=int, help="crop seed (default: a fresh one, printed)")
    args = ap.parse_args(argv)
    rows = list(args.row)
    if args.crops:
        seed = args.seed if args.seed is not None else secrets.randbelow(10**9)
        print("crop seed", seed)
        rows += crop_rows(args.row[0], crop_windows(args.crops, seed))
    sheet = contact_sheet(rows, width=args.width)
    out = Path(args.out)
    sheet.save(out, quality=90) if out.suffix.lower() in (".jpg", ".jpeg") else sheet.save(out)
    print(out)


if __name__ == "__main__":
    main()
