"""Show a shared metre-layout, its depth-tested wire, and pane transmission."""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from atelier.checks import object_room
from atelier.kit import scene_kit
from atelier.checks.objects.camera import render_scene
from atelier.hands.pastel import load_profile


def comparison(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    width, height = 440, 360
    camera = object_room.CAMERA
    scene = object_room.build_room(width, height)
    another = object_room.build_room(width, height, camera=object_room.SECOND_CAMERA)
    pane = object_room.build_room(width, height, glass=True)
    layout = scene_kit.layout_image(scene)
    other = scene_kit.layout_image(another)
    filtered = scene_kit.layout_image(pane)
    pastel_path = out / "scene_pastel.png"
    profile_path = Path(__file__).resolve().parents[1] / "profiles" / "pastel_scene.json"
    scene_kit.render(scene, load_profile(profile_path), pastel_path, seed=4)

    wire = object_room.room_meshes()[-1]
    only_wire = render_scene(camera, [wire], width, height)
    visible = scene.ids == scene.parts["wire"]
    all_wire = only_wire.ids == only_wire.parts["wire"]
    hidden = all_wire & ~visible
    projected = np.asarray(layout).copy()
    projected[hidden] = (239, 112, 33)
    overlay = Image.fromarray(projected)
    wire_crop, pane_crop = (64, 120, 310, 187), (81, 87, 215, 209)

    layout.save(out / "camera_a.png")
    other.save(out / "camera_b.png")
    overlay.save(out / "wire_overlay.png")
    filtered.save(out / "through_pane.png")
    Image.fromarray(pane.projection.pane.astype(np.uint8) * 255).save(out / "pane_mask.png")

    gap = 12
    sheet = Image.new("RGB", (3*width + 4*gap, 721), "#f7f4ec")
    draw = ImageDraw.Draw(sheet)
    with Image.open(pastel_path) as pastel:
        for i, (title, image) in enumerate(zip(
                ("View A", "View B, same furniture", "View A in scene pastel"),
                (layout, other, pastel))):
            col = gap + i*(width + gap)
            draw.text((col, 10), title, fill="#302821")
            sheet.paste(image, (col, 31))

    for i, (title, scene_image) in enumerate((("Wire visible by shared depth",layout),
                                               ("Orange shows hidden wire footprint",overlay))):
        col = gap + i*(width + gap)
        draw.text((col, 412), title, fill="#302821")
        sheet.paste(scene_image.crop(wire_crop).resize((440,120), Image.Resampling.LANCZOS), (col, 435))

    col = gap + 2*(width + gap)
    draw.text((col, 412), "Same crop, clear and through suspended pane", fill="#302821")
    for i, scene_image in enumerate((layout, filtered)):
        sheet.paste(scene_image.crop(pane_crop).resize((208,189), Image.Resampling.LANCZOS), (col+i*220,435))
    draw.text((gap, 589), "Bowl and lamp sit on the same tabletop plane in both viewpoints.", fill="#302821")
    draw.text((gap, 616), f"{int(hidden.sum())} projected wire pixels are covered by opaque geometry in View A.", fill="#302821")
    draw.text((gap, 643), "The pane changes color only where nearer than opaque geometry. It retains the underlying part IDs and depth.", fill="#302821")
    path = out / "room_comparison.png"
    sheet.save(path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="out/object_room")
    print(comparison(parser.parse_args().out))


if __name__ == "__main__":
    main()
