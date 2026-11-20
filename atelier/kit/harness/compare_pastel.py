"""Compare inferred and authored passages with the same photo-pastel hand."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from atelier.kit.scene_kit import layout_image
from atelier.kit.harness.compare_pen import fixture
from atelier.hands import pastel
from atelier.kit.mediums.scene_pastel import paint_from_scene


def comparison(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    scene = fixture(480, 360)
    scene.form[scene.ids == scene.parts["left"]] = 0
    scene.form[scene.ids == scene.parts["right"]] = np.pi / 2
    layout = out / "layout.png"
    layout_image(scene).save(layout)
    photo = out / "image_pastel.png"
    direct = out / "scene_pastel.png"
    pastel.paint(str(layout), "pastel_photo", str(photo), seed=1, area=scene.W*scene.H)
    paint_from_scene(scene, "pastel_photo", direct, parts=("left", "right"), seed=1)

    crop, width, gap = (96, 95, 384, 265), 360, 12
    sheet = Image.new("RGB", (3*width + 4*gap, 565), "#f7f4ec")
    draw = ImageDraw.Draw(sheet)
    labels = ("Layout", "Image pastel: inferred passages", "Scene pastel: authored passages")
    for i, (label, source) in enumerate(zip(labels, (layout, photo, direct))):
        x = gap + i*(width + gap)
        draw.text((x, 10), label, fill="#302821")
        with Image.open(source) as image:
            sheet.paste(image.resize((width, 270), Image.Resampling.LANCZOS), (x, 29))
            draw.text((x, 307), "Same crop", fill="#302821")
            detail = image.crop(crop).resize((width, 212), Image.Resampling.LANCZOS)
            sheet.paste(detail, (x, 325))
    draw.text((gap, 547), "Same seed and palette. Left and right passages have identical source color and different form angles.", fill="#302821")
    path = out / "pastel_comparison.png"
    sheet.save(path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="out/scene_pastel")
    args = parser.parse_args()
    print(comparison(args.out))


if __name__ == "__main__":
    main()
