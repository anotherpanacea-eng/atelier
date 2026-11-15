"""Render two versions of the cheek-support bust and compare matched details."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from atelier.builders.cheek_support import DESIGN, build_cheek_pose
from atelier.builders.posable_figure import Identity
from atelier.builders.scene_kit import layout_image, render


def compare(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    width, height = DESIGN
    sitter = Identity(hair="loose")
    gap, top = 22, 104
    sheet = Image.new("RGB", (2*width + 3*gap, 850), "#f1e9db")
    draw = ImageDraw.Draw(sheet)
    try:
        title = ImageFont.load_default(size=35)
        label = ImageFont.load_default(size=21)
        small = ImageFont.load_default(size=15)
    except TypeError:  # Older Pillow only offers its default font at one size.
        title = label = small = ImageFont.load_default()
    ink, muted = "#2d2723", "#62544a"
    draw.text((gap, 16), "Weight in the hand", font=title, fill=ink)
    panels = (
        ("touch", "Light touch", "The wrist angles toward the point of contact."),
        ("rest", "Head resting in the hand", "The palm supports the jaw above a straighter forearm."),
    )
    # Identical crop bounds show the change in head, hand and wrist position.
    crop = (96, 205, 218, 342)
    for col, (mode, heading, caption) in enumerate(panels):
        x = gap + col*(width + gap)
        scene = build_cheek_pose(width, height, sitter, support=mode)
        layout = layout_image(scene)
        layout.save(out / f"{mode}_layout.png")
        render(scene, "pastel_scene", out / f"{mode}_pastel.png", seed=7)
        draw.text((x, top-31), heading, font=label, fill=ink)
        sheet.paste(layout, (x, top))
        draw.text((x, top+height+12), caption, font=small, fill=muted)
        detail = layout.crop(crop).resize((174, 195), Image.Resampling.LANCZOS)
        sheet.paste(detail, (x + (width-detail.width)//2, 640))
    path = out / "cheek_support_comparison.png"
    sheet.save(path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("out/cheek_support"))
    print(compare(parser.parse_args().out))


if __name__ == "__main__":
    main()
