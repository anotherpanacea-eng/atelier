"""Make a labeled comparison sheet from two renders of the same size."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def _fit(width, height, max_width, max_height):
    scale = min(max_width / width, max_height / height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def compare(baseline, candidate, crop=None):
    """Return the full renders, matched detail crops, and an exact pixel count."""
    images = []
    for path in (baseline, candidate):
        with Image.open(path) as image:
            images.append(image.convert("RGB"))
    before, after = images
    if before.size != after.size:
        raise ValueError("baseline and candidate must have the same dimensions")
    width, height = before.size
    if crop is None:
        crop = (width // 4, height // 4, max(1, width // 2), max(1, height // 2))
    x, y, w, h = crop
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x+w > width or y+h > height:
        raise ValueError("crop must be a positive rectangle within the image")
    changed = int(np.count_nonzero(np.any(np.asarray(before) != np.asarray(after), axis=-1)))

    gap, column = 16, max(240, min(width, 550))
    full_w, full_h = _fit(width, height, column, 720)
    detail_w, detail_h = _fit(w, h, column, 480)
    sheet = Image.new("RGB", (2*column + 3*gap, full_h + detail_h + 105), "#f6f3ea")
    draw = ImageDraw.Draw(sheet)
    draw.text((gap, 10), f"{changed:,} changed pixels / {width*height:,}", fill="#383028")
    for i, (label, image) in enumerate(zip(("Baseline", "Candidate"), images)):
        left = gap + i*(column + gap)
        draw.text((left, 32), label, fill="#383028")
        sheet.paste(image.resize((full_w, full_h), Image.Resampling.LANCZOS),
                    (left + (column - full_w) // 2, 50))
        draw.text((left, full_h + 61), f"Crop x={x}, y={y}, width={w}, height={h}", fill="#383028")
        detail = image.crop((x, y, x+w, y+h)).resize((detail_w, detail_h), Image.Resampling.LANCZOS)
        sheet.paste(detail, (left + (column - detail_w) // 2, full_h + 80))
    return sheet, changed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--crop", type=int, metavar=("X", "Y", "WIDTH", "HEIGHT"), nargs=4)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        sheet, changed = compare(args.baseline, args.candidate, args.crop)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(args.out, format="PNG")
    print(f"{args.out}: {changed:,} changed pixels")


if __name__ == "__main__":
    main()
