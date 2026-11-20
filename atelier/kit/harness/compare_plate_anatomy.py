"""Compare two figure builders in chalk and ink at 1200 × 1600."""

import argparse
from pathlib import Path
from secrets import choice
import sys

from PIL import Image, ImageDraw, ImageFont

from atelier.checks import posable_figure
from atelier.checks.plate_anatomy import build_plate_figure, ink_scene
from atelier.kit.mediums import scene_pen, trois_crayons
from atelier.kit.mediums.photopaint import load_profile


PLATE = (1200, 1600)
LABELS = ("A", "B")
FIGURE_SEED, MARK_SEED = 3, 11
BACKGROUND, TEXT = "#f4ebdd", "#352c24"
GAP = 18
# All coordinates are in original plate pixels, shared across A/B and media.
CROPS = (
    ("pointing", "Face and gaze", (445, 240, 751, 550)),
    ("pointing", "Pointing hand · knuckles and thumb web", (860, 510, 1150, 770)),
    ("pointing", "Pointing wrist and forearm", (825, 645, 1015, 830)),
    ("pointing", "Resting hand at the waist", (420, 820, 695, 1110)),
    ("raised", "Raised palm · thumb and wrist", (106, 340, 378, 714)),
)
SEAM = (445, 465, 751, 682)


def _path(out, pose, medium, label):
    return out / f"{pose}-{medium}-{label}.png"


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Older Pillow provides only the unscaled default.
        return ImageFont.load_default()


def _pair(out, panel_size, filename):
    w, h = panel_size
    top = 83
    sheet = Image.new("RGB", (2*w + 3*GAP, h + top + GAP), BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    draw.text((GAP, 10), "Pointing figure in three chalks", fill=TEXT, font=_font(26))
    for index, label in enumerate(LABELS):
        x = GAP + index*(w + GAP)
        draw.text((x, 52), label, fill=TEXT, font=_font(19))
        with Image.open(_path(out, "pointing", "chalk", label)) as original:
            panel = (original if original.size == panel_size
                     else original.resize(panel_size, Image.Resampling.LANCZOS))
            sheet.paste(panel, (x, top))
    sheet.save(out / filename)


def _details(out, medium):
    width = max(right - left for _, _, (left, _, right, _) in CROPS)
    row_heights = [bottom - top + 38 for _, _, (_, top, _, bottom) in CROPS]
    y = 85
    sheet = Image.new("RGB", (2*width + 3*GAP, y + sum(row_heights) + GAP), BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    medium_name = "Three-chalk" if medium == "chalk" else "Ink"
    draw.text((GAP, 10), f"{medium_name} details at plate size", fill=TEXT, font=_font(23))
    for index, label in enumerate(LABELS):
        draw.text((GAP + index*(width + GAP), 45), label, fill=TEXT, font=_font(18))
    for (pose, description, box), row_height in zip(CROPS, row_heights):
        draw.text((GAP, y), description, fill=TEXT, font=_font(15))
        for index, label in enumerate(LABELS):
            with Image.open(_path(out, pose, medium, label)) as original:
                sheet.paste(original.crop(box), (GAP + index*(width + GAP), y + 23))
        y += row_height
    sheet.save(out / f"{medium}-details.png")


def _ink_partitions(out):
    w, h = SEAM[2] - SEAM[0], SEAM[3] - SEAM[1]
    top = 83
    sheet = Image.new("RGB", (2*w + 3*GAP, top + 2*(h + 27) + GAP), BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    draw.text((GAP, 10), "Ink at the neckline", fill=TEXT, font=_font(23))
    for index, label in enumerate(LABELS):
        draw.text((GAP + index*(w + GAP), 45), label, fill=TEXT, font=_font(18))
    for row, (file_medium, title) in enumerate((
        ("ink", "One figure region"),
        ("ink-split", "Hair, face and hands, torso, and arms"),
    )):
        y = top + row*(h + 27)
        draw.text((GAP, y), title, fill=TEXT, font=_font(15))
        for index, label in enumerate(LABELS):
            with Image.open(_path(out, "pointing", file_medium, label)) as original:
                sheet.paste(original.crop(SEAM), (GAP + index*(w + GAP), y + 21))
    sheet.save(out / "ink-partitions.png")


def _pen_profile():
    profile = load_profile("pen")
    # A light pass follows the exposed skin and the middle cloth tones.
    # The kit's existing layers still carry the darker folds.
    half_tone = {"where": "figure", "darker_than": .30, "lighter_than": .55,
                 "habit": -48, "follow": .76, "spacing": 6.1, "length": 15,
                 "min_len": 3, "width": .76, "ink_lo": .32}
    profile["hatch"]["layers"].insert(0, half_tone)
    return profile


def _ink(scene, path, profile, *, split=False):
    view, parts = ink_scene(scene, split=split)
    scene_pen.draw_from_scene(view, profile, path, parts=parts, seed=MARK_SEED)


def compare(out, *, control_label=None):
    """Write neutral A/B plates and return the private label of the control."""
    if control_label is None:
        control_label = choice(LABELS)
    if control_label not in LABELS:
        raise ValueError("control_label must be A or B")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    identity = posable_figure.Identity()
    pen_profile = _pen_profile()
    poses = (("pointing", posable_figure.pointing_pose()),
             ("raised", posable_figure.raised_palm_pose()))
    for pose_name, pose in poses:
        for label in LABELS:
            build = posable_figure.build_figure if label == control_label else build_plate_figure
            scene = build(*PLATE, identity, pose, seed=FIGURE_SEED)
            trois_crayons.render(scene, _path(out, pose_name, "chalk", label), seed=MARK_SEED)
            _ink(scene, _path(out, pose_name, "ink", label), pen_profile)
            if pose_name == "pointing":
                _ink(scene, _path(out, pose_name, "ink-split", label), pen_profile, split=True)
            del scene
    _pair(out, PLATE, "chalk-pair.png")
    _pair(out, (420, 560), "chalk-preview.png")
    for medium in ("chalk", "ink"):
        _details(out, medium)
    _ink_partitions(out)
    return control_label


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("out/plate_anatomy"))
    parser.add_argument("--control-label", choices=LABELS,
                        help="reuse the confidential A/B assignment for an exact rebuild")
    args = parser.parse_args()
    control_label = compare(args.out, control_label=args.control_label)
    print(args.out / "chalk-pair.png")
    print(f"Private A/B key — {control_label} is the control.", file=sys.stderr)


if __name__ == "__main__":
    main()
