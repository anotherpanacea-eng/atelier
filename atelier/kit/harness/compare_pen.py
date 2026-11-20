"""Compare inferred pen, authored Scene pen, and one local technique override.

Run: python -m atelier.kit.harness.compare_pen --out out/scene_pen
"""
import argparse
import json
import platform
from pathlib import Path

import numpy as np
import scipy
import PIL
from PIL import Image, ImageDraw, ImageFont

from atelier.kit.scene_kit import Scene, layout_image, lch
from atelier.kit.mediums.linework import draw_from_image
from atelier.kit.mediums.scene_pen import draw_from_scene


PARTS = ("left", "right")
OVERRIDE = {"part": "right", "method": "contour_only"}
LABELS = (
    "Layout: same-value regions",
    "Image pen: inferred shapes / tone",
    "Scene pen: authored shapes / tone",
    "Scene pen: right contour only",
)
FILENAMES = ("layout.png", "image_pen.png", "scene_pen.png", "scene_pen_override.png")


def fixture(W=480, H=360):
    """Adjacent dark parts, a hole, and different authored hatch directions."""
    S = Scene(W, H)
    S.parts = {}
    S.parts["ground"] = S.mask(np.ones((H, W), bool), lch(82, 0, 0))
    rect = (S.xx >= .12 * W) & (S.xx < .88 * W) & (S.yy >= .16 * H) & (S.yy < .84 * H)
    S.parts["left"] = S.mask(rect & (S.xx < .5 * W), lch(25, 0, 0), hatch=0)
    S.parts["right"] = S.mask(rect & (S.xx >= .5 * W), lch(25, 0, 0), hatch=90)
    hole = ((S.xx - .32 * W) / (.065 * W)) ** 2 + ((S.yy - .5 * H) / (.09 * H)) ** 2 < 1
    S.parts["opening"] = S.mask(hole, lch(82, 0, 0))
    return S


def contact_sheet(images, crop):
    """Return the labeled sheet and its exact panel rectangles for verification."""
    W, H = images[0].size
    gap, heading, crop_heading, footer = 12, 40, 28, 58
    crop_h = round((crop[3] - crop[1]) * W / (crop[2] - crop[0]))
    full_y = gap + heading
    crop_y = full_y + H + crop_heading
    sheet = Image.new("RGB", (4 * W + 5 * gap, crop_y + crop_h + footer), (245, 243, 237))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    panels = []
    for i, (im, label) in enumerate(zip(images, LABELS)):
        x = gap + i * (W + gap)
        draw.text((x, gap + 8), label, fill=(30, 30, 30), font=font)
        sheet.paste(im, (x, full_y))
        draw.text((x, full_y + H + 8), "Same crop", fill=(30, 30, 30), font=font)
        detail = im.crop(crop).resize((W, crop_h), Image.Resampling.LANCZOS)
        sheet.paste(detail, (x, crop_y))
        panels.append({"file": FILENAMES[i], "label": label,
                       "full_box": [x, full_y, x + W, full_y + H],
                       "crop_box": [x, crop_y, x + W, crop_y + crop_h]})
    draw.text((gap, crop_y + crop_h + 12),
              "Same pen profile and seed. Image pen infers relative tone; Scene pen uses absolute Lab tone.",
              fill=(30, 30, 30), font=font)
    draw.text((gap, crop_y + crop_h + 30),
              "The center seam is authored, not visible in the layout. The right override removes wash and hatch, keeping contour ink.",
              fill=(30, 30, 30), font=font)
    return sheet, panels


def compare(out_dir, seed=1):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    S = fixture()
    layout_image(S).save(out / FILENAMES[0])
    reports = [draw_from_image(str(out / FILENAMES[0]), "pen", str(out / FILENAMES[1]),
                               size=(S.W, S.H), seed=seed)]
    reports.append(draw_from_scene(S, "pen", out / FILENAMES[2], parts=PARTS, seed=seed))
    reports.append(draw_from_scene(S, "pen", out / FILENAMES[3], parts=PARTS, seed=seed, override=OVERRIDE))
    images = []
    for name in FILENAMES:
        with Image.open(out / name) as im:
            images.append(im.convert("RGB"))
    crop = (96, 95, 384, 265)
    sheet, panels = contact_sheet(images, crop)
    sheet.save(out / "comparison.png")
    metadata = {"fixture": "equal-tone parts with an opening", "size": [S.W, S.H],
                "profile": "pen", "seed": int(seed), "parts": list(PARTS), "override": OVERRIDE,
                "crop": list(crop), "panels": panels, "reports": reports,
                "versions": {"python": platform.python_version(), "numpy": np.__version__,
                             "scipy": scipy.__version__, "Pillow": PIL.__version__},
                "tone_note": "Image pen uses inferred relative tone; Scene pen uses absolute Lab lightness."}
    (out / "comparison.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return metadata


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="out/scene_pen")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    if args.seed < 0:
        parser.error("--seed must be nonnegative")
    metadata = compare(args.out, args.seed)
    print(f"Wrote {Path(args.out) / 'comparison.png'} ({len(metadata['panels'])} labeled columns)")


if __name__ == "__main__":
    main()
