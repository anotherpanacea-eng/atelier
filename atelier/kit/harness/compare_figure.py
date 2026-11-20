"""Render the same identity as two Atelier figure studies with matched details."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from atelier.checks import posable_figure
from atelier.kit import scene_kit


def compare(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    identity = posable_figure.Identity(glasses=True)
    studies = (
        ("raised", "Raised right palm", posable_figure.raised_palm_pose(), "right",
         (33, 106, 111, 207)),
        ("pointing", "Pointing with the left hand", posable_figure.pointing_pose(), "left",
         (250, 155, 330, 256)),
    )
    face = (130, 64, 228, 162)
    gap, top, width, height = 16, 79, 360, 480
    detail_y = top + height + 39
    sheet = Image.new("RGB", (2 * width + 3 * gap, detail_y + 167), "#f3eee2")
    draw = ImageDraw.Draw(sheet)
    try:
        title_font = ImageFont.load_default(size=23)
        label = ImageFont.load_default(size=15)
    except TypeError:  # Older Pillow exposes only the unscaled default font.
        title_font = label = ImageFont.load_default()
    ink = "#292b2a"
    draw.text((gap, 13), "Same sitter, two gestures", fill=ink, font=title_font)
    for i, (stem, title, pose, side, gesture) in enumerate(studies):
        x = gap + i * (width + gap)
        scene = posable_figure.build_figure(width, height, identity, pose)
        layout = scene_kit.layout_image(scene)
        layout.save(out / f"{stem}_layout.png")
        image_path = out / f"{stem}_pastel.png"
        scene_kit.render(scene, "pastel_scene", image_path, seed=7)
        with Image.open(image_path) as img:
            sheet.paste(img.convert("RGB"), (x, top))
        draw.text((x, top - 23), title, fill=ink, font=label)
        for dx, box, caption in ((0, face, "Matched face"), (width // 2, gesture, f"{side.title()} hand")):
            draw.text((x + dx, detail_y - 23), caption, fill=ink, font=label)
            detail = layout.crop(box)
            ratio = 145 / max(detail.size)
            detail = detail.resize(tuple(round(n * ratio) for n in detail.size),
                                   Image.Resampling.LANCZOS)
            sheet.paste(detail, (x + dx, detail_y))
    sheet.save(out / "figure_comparison.png")
    return out / "figure_comparison.png"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("out/figure_comparison"))
    print(compare(parser.parse_args().out))


if __name__ == "__main__":
    main()
