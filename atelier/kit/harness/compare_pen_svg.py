"""Compare a rendered pen PNG with the paths in its exported SVG."""

import argparse
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

from atelier.kit.scene_kit import layout_image
from atelier.kit.harness.compare_pen import PARTS, fixture
from atelier.kit.mediums.linework import draw_from_image
from atelier.kit.mediums.pen_svg import SVG_NS
from atelier.kit.mediums.scene_pen import draw_from_scene


def preview(svg_path):
    """Preview the emitted M/L geometry, using the SVG's one-pixel pen width."""
    ns = {"s": SVG_NS}
    root = ET.parse(svg_path).getroot()
    width, height = int(root.get("width")), int(root.get("height"))
    image = Image.new("RGB", (width * 3, height * 3), "white")
    draw = ImageDraw.Draw(image)
    for path in root.findall("s:g/s:path", ns):
        tokens = path.get("d").split()
        points = [(3*float(x), 3*float(y)) for x, y in zip(tokens[1::3], tokens[2::3])]
        draw.line(points, fill="black", width=3)
    return image.resize((width, height), Image.Resampling.LANCZOS)


def compare(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    scene = fixture()
    source = out / "layout.png"
    layout_image(scene).save(source)
    width, height = scene.W, scene.H
    draw_from_image(source, "pen", out / "image.png", size=(width, height),
                    svg_path=out / "image.svg")
    draw_from_scene(scene, "pen", out / "scene.png", parts=PARTS, svg_path=out / "scene.svg")

    gap, header, footer = 16, 68, 40
    sheet = Image.new("RGB", (2*width + 3*gap, header + 2*height + 3*gap + footer), "#f3efe3")
    draw = ImageDraw.Draw(sheet)
    ink = "#2d291f"
    try:
        title = ImageFont.load_default(size=24)
        label = ImageFont.load_default(size=15)
    except TypeError:  # Older Pillow exposes only the unscaled default font.
        title = label = ImageFont.load_default()
    draw.text((gap, 12), "Pen raster and plotted centerlines", fill=ink, font=title)
    for i, (stem, caption) in enumerate((("image", "Image input"), ("scene", "Authored Scene"))):
        y = header + i * (height + 2*gap)
        draw.text((gap, y - 22), f"{caption}  /  PNG", fill=ink, font=label)
        draw.text((width + 2*gap, y - 22), f"{caption}  /  SVG", fill=ink, font=label)
        with Image.open(out / f"{stem}.png") as png:
            sheet.paste(png, (gap, y))
        sheet.paste(preview(out / f"{stem}.svg"), (width + 2*gap, y))
    draw.text((gap, sheet.height - 35), "SVG preview uses a fixed nib. Wash and paper are in the PNG.",
              fill=ink, font=label)
    sheet.save(out / "pen_svg_comparison.png")
    return out / "pen_svg_comparison.png"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("out/pen_svg"))
    print(compare(parser.parse_args().out))


if __name__ == "__main__":
    main()
