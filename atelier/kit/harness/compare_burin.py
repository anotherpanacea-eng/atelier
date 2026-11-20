"""Compare a traced burin plate and an engraving from visible Scene geometry."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw

from atelier.kit.scene_kit import layout_image
from atelier.kit.harness.compare_pen import fixture
from atelier.kit.mediums.linework import draw_from_image
from atelier.kit.mediums.scene_burin import BUNDLED_PROFILE, draw_from_scene


def comparison(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    scene = fixture()
    layout = out / "layout.png"
    photo = out / "image_burin.png"
    direct = out / "scene_burin.png"
    layout_image(scene).save(layout)
    draw_from_image(str(layout), str(BUNDLED_PROFILE), str(photo), size=(scene.W, scene.H), seed=1)
    draw_from_scene(scene, direct, parts=("left", "right"))

    gap, width = 12, 360
    sheet = Image.new("RGB", (3*width + 4*gap, 565), "#f7f4ec")
    draw = ImageDraw.Draw(sheet)
    for i, (label, source) in enumerate(zip(("Flat layout", "Traced image burin", "Direct Scene burin"),
                                            (layout, photo, direct))):
        x = gap + i*(width + gap)
        draw.text((x, 10), label, fill="#302821")
        with Image.open(source) as ink:
            sheet.paste(ink.resize((width, 270), Image.Resampling.LANCZOS), (x, 29))
            draw.text((x, 307), "Same crop", fill="#302821")
            crop = ink.crop((96, 95, 384, 265)).resize((width, 212), Image.Resampling.LANCZOS)
            sheet.paste(crop, (x, 325))
    draw.text((gap, 547), "Same burin profile and seed. The Scene supplies the rim, inner seam and hatch directions.",
              fill="#302821")
    output = out / "burin_comparison.png"
    sheet.save(output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="out/scene_burin")
    print(comparison(parser.parse_args().out))


if __name__ == "__main__":
    main()
