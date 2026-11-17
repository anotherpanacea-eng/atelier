"""Render three authored contacts and matched shadow-on and shadow-off details."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from atelier.builders.contact_figures import DESIGN, PRESETS, build_contact_scene
from atelier.builders.scene_kit import layout_image, render


HEADINGS = ("Hand on hand", "Hand on shoulder", "Seated rest")


def compare(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    width, height = DESIGN
    gap, col_w, panel_h = 18, 320, 426
    sheet = Image.new("RGB", (3*col_w + 4*gap, 808), "#f3ebdd")
    draw = ImageDraw.Draw(sheet)
    try:
        title = ImageFont.load_default(size=34)
        heading = ImageFont.load_default(size=19)
        label = ImageFont.load_default(size=14)
    except TypeError:
        title = heading = label = ImageFont.load_default()
    ink, muted = "#382c23", "#6c574b"
    draw.text((gap, 13), "Three ways of resting against another", fill=ink, font=title)

    for i, (mode, label_text) in enumerate(zip(PRESETS, HEADINGS)):
        left = gap + i*(col_w + gap)
        scene = build_contact_scene(width, height, mode)
        flat = layout_image(scene)
        flat.save(out / f"{mode}_layout.png")
        path = out / f"{mode}_pastel.png"
        render(scene, "pastel_scene", path, seed=9)
        draw.text((left, 75), label_text, fill=ink, font=heading)
        with Image.open(path) as pastel:
            sheet.paste(pastel.resize((col_w, panel_h), Image.Resampling.LANCZOS), (left, 104))
        control = layout_image(build_contact_scene(width, height, mode, shadows=False))
        draw.text((left, 550), "Matched layout detail", fill=muted, font=label)
        cx, cy = (int(round(value)) for value in scene.contact["xy"])
        box = (cx - 54, cy - 45, cx + 54, cy + 45)
        for j, (image, caption) in enumerate(((control, "Contact shadow off"), (flat, "Contact shadow on"))):
            x = left + j*(col_w + 8)//2
            detail = image.crop(box).resize((154, 128), Image.Resampling.LANCZOS)
            sheet.paste(detail, (x, 577))
            draw.text((x, 716), caption, fill=muted, font=label)

    draw.text((gap, 767), "Same view and key light within each pair. Only the contact shadow changes.",
              fill=muted, font=label)
    path = out / "two_figure_contact.png"
    sheet.save(path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("out/figure_contact"))
    print(compare(parser.parse_args().out))


if __name__ == "__main__":
    main()
