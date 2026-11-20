"""Text-free contact sheet: one row per list of images, each row scaled to a common height.

    python -m atelier.method.sheet OUT.jpg --row a_cover.png b_cover.png --row a_wide.png b_wide.png

Rows share the sheet width. Within a row every image is scaled to the row's height, keeping its
aspect ratio. The sheet has no labels, so a viewer judges the pictures, not the names.
"""
from __future__ import annotations

import argparse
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--row", nargs="+", action="append", required=True, metavar="IMAGE")
    ap.add_argument("--width", type=int, default=2000)
    args = ap.parse_args(argv)
    sheet = contact_sheet(args.row, width=args.width)
    out = Path(args.out)
    sheet.save(out, quality=90) if out.suffix.lower() in (".jpg", ".jpeg") else sheet.save(out)
    print(out)


if __name__ == "__main__":
    main()
