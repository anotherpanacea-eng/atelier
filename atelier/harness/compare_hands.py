"""Render a four-pose comparison of the original and articulated hand builders."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from atelier.builders.articulated_hand import PALM_WIDTH, build_hand
from atelier.builders.heads import hand


PANELS = (("open", .0, 1.0), ("relaxed", .45, .78), ("point", .65, .62), ("grip", 1.3, .48))
WIDTH, HEIGHT = 320, 268
WRIST = (163, 178)
SCALE = 75
YAW = 15
FOREARM = .70
BACKGROUND = np.array((239, 234, 222), dtype=float)
SHADOW = np.array((85, 57, 50), dtype=float)
LIGHT = np.array((239, 190, 155), dtype=float)


def _paint(image, coverage, tone):
    color = SHADOW + np.asarray(tone)[..., None] * (LIGHT - SHADOW)
    alpha = coverage[..., None]
    return image * (1 - alpha) + color * alpha


def render_pair(pose, curl, spread):
    """Match wrist and nominal palm width, then shade both on the same card."""
    legacy_scale = SCALE * PALM_WIDTH / .86
    x, y = WRIST
    parts, _ = hand(WIDTH, HEIGHT, x, y - .95*legacy_scale, legacy_scale, 0,
                    curl=curl, spread=spread, arm=.95 + FOREARM*SCALE/legacy_scale)
    original = BACKGROUND
    for mask, tone in parts:
        original = _paint(original, mask, tone)
    articulated = build_hand(WIDTH, HEIGHT, x, y, SCALE, pose=pose, side="left", yaw=YAW, forearm=FOREARM)
    newer = _paint(BACKGROUND, articulated["coverage"], articulated["tone"])
    return tuple(Image.fromarray(np.round(panel).astype(np.uint8)) for panel in (original, newer))


def comparison():
    """Return a labeled figure with two equally sized cells per pose."""
    gap, title_h, label_h, footer = 14, 48, 26, 42
    sheet = Image.new("RGB", (2*WIDTH + 3*gap, title_h + len(PANELS)*(HEIGHT + label_h) + footer),
                      (252, 249, 242))
    draw = ImageDraw.Draw(sheet)
    ink = (57, 45, 40)
    right = 2*gap + WIDTH
    try:
        title_font = ImageFont.load_default(size=20)
        label_font = ImageFont.load_default(size=13)
    except TypeError:  # Pillow before sized default fonts
        title_font = label_font = ImageFont.load_default()
    draw.text((gap, 12), "Original hand builder", fill=ink, font=title_font)
    draw.text((right, 12), "Articulated hand builder", fill=ink, font=title_font)
    y = title_h
    for pose, curl, spread in PANELS:
        old, new = render_pair(pose, curl, spread)
        caption = f"{pose.capitalize()}   curl {curl:g}, spread {spread:g}"
        if pose == "point":
            caption += " (global-curl proxy)"
        draw.text((gap, y + 4), caption, fill=ink, font=label_font)
        draw.text((right, y + 4), f"{pose.capitalize()}   left hand, yaw {YAW}°", fill=ink, font=label_font)
        sheet.paste(old, (gap, y + label_h))
        sheet.paste(new, (right, y + label_h))
        y += HEIGHT + label_h
    draw.text((gap, y + 12), "Matched wrist, nominal palm width, forearm length and palette.", fill=ink, font=label_font)
    return sheet


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("out/hands"))
    args = parser.parse_args(argv)
    plate = comparison()
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "hand_comparison.png"
    plate.save(path)
    print(path)


if __name__ == "__main__":
    main()
