"""Compare image-derived and Scene oil studies with authored feature priority."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

from atelier.kit.scene_kit import layout_image
from atelier.kit.harness.scenes import head_study
from atelier.kit.mediums.photopaint import paint_from_image
from atelier.kit.mediums.scene_oil import paint_from_scene


def comparison(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    size = (240, 320)
    scene = head_study(*size)
    layout = out / "layout.png"
    layout_image(scene).save(layout)
    names = ("image", "scene", "focused")
    labels = ("Image oil", "Scene oil", "Scene oil with feature priority")
    paint_from_image(layout, "oil_photo", out / "image.png", size=size, seed=1,
                     study_path=str(out / "image_study.png"))
    parts = ("torso", "collar", "neck", "hair", "face", "features")
    for name, focus in (("scene", ()), ("focused", ("features",))):
        paint_from_scene(scene, "oil_photo", out / f"{name}.png",
                         parts=parts, focus=focus, seed=1,
                         study_path=out / f"{name}_study.png")

    gap, width = 12, 240
    sheet = Image.new("RGB", (3*width + 4*gap, 870), "#f7f4ec")
    draw = ImageDraw.Draw(sheet)
    for i, (name, label) in enumerate(zip(names, labels)):
        x = gap + i*(width + gap)
        draw.text((x, 12), label, fill="#302821")
        with Image.open(out / f"{name}.png") as painting:
            sheet.paste(painting, (x, 32))
            draw.text((x, 357), "Same facial crop", fill="#302821")
            region = painting.crop((75, 95, 165, 171))
            sheet.paste(region.resize((240, 203), Image.Resampling.LANCZOS), (x, 375))
        for suffix, y in (("finish", 602), ("importance", 728)):
            draw.text((x, y-16), suffix.capitalize(), fill="#302821")
            with Image.open(out / f"{name}_study_{suffix}.png") as field:
                region = field.crop((75, 95, 165, 171))
                sheet.paste(region.resize((123, 104), Image.Resampling.NEAREST), (x, y))
    draw.text((gap, 847), "Same profile and seed. Image oil reads an 8-bit layout. Only the last column boosts named features.",
              fill="#302821")
    path = out / "oil_comparison.png"
    sheet.save(path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="out/scene_oil")
    args = parser.parse_args()
    print(comparison(args.out))


if __name__ == "__main__":
    main()
