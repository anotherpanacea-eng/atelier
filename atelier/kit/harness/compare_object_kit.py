"""Contact sheet of the object kit in neutral test rooms: each object alone, then one interior.

    py -3.12 -m atelier.kit.harness.compare_object_kit --out out/object_kit

Rows: every object alone as its flat layout, the same in scene pastel, the interior with all of
them (flat, scene pastel, scene oil), and close crops of the glass and the pill bottle. Renders
run one at a time. Writes object_kit_comparison.png into --out (docs/ keeps a copy).
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from atelier.checks import object_kit_room as R
from atelier.kit import scene_kit
from atelier.kit.mediums.scene_oil import paint_from_scene

TILE = 240
ROOM = (580, 435)
CLOSE_H = 250
GAP = 12
INK = "#302821"
LABELS = {"coat_stand": "coat on a stand", "chair": "chair, cloth over its rail", "small_table": "small table",
          "radiator": "radiator", "shoes": "shoes, upright and tipped", "glass": "glass with a drink",
          "bottle": "pill bottle, label, pills"}


def _pastel(scene, path, seed=4):
    scene_kit.render(scene, "pastel_scene", str(path), seed=seed)
    with Image.open(path) as im:
        return im.convert("RGB").copy()


def _crop(scene, image, name, aspect, pad=.16):
    """A crop of the given aspect around a part's visible pixels, kept inside the picture."""
    mask = np.zeros(scene.ids.shape, bool)
    for part, nid in scene.parts.items():
        if part.startswith(name):
            mask |= scene.ids == nid
    ys, xs = np.nonzero(mask)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    w, h = (x1 - x0) * (1 + 2 * pad), (y1 - y0) * (1 + 2 * pad)
    w, h = max(w, h * aspect), max(h, w / aspect)
    W, H = image.size
    if w > W:
        w, h = W, W / aspect
    if h > H:
        w, h = H * aspect, H
    left = int(np.clip((x0 + x1) / 2 - w / 2, 0, W - w))
    top = int(np.clip((y0 + y1) / 2 - h / 2, 0, H - h))
    return image.crop((left, top, left + int(w), top + int(h)))


def comparison(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    flats, pastels = [], []
    for name in R.NAMES:
        scene = R.object_scene(name, TILE, TILE)
        flats.append(scene_kit.layout_image(scene))
        pastels.append(_pastel(scene, out / f"{name}_pastel.png"))
        flats[-1].save(out / f"{name}_layout.png")

    room = R.interior_scene(*ROOM)
    room_flat = scene_kit.layout_image(room)
    room_flat.save(out / "interior_layout.png")
    room_pastel = _pastel(room, out / "interior_pastel.png")
    parts = [n for n in room.parts if n not in ("floor", "wall") and (room.ids == room.parts[n]).any()]
    paint_from_scene(room, "oil_photo", out / "interior_oil.png", parts=parts,
                     focus=[n for n in ("glass_drink", "bottle_label") if n in parts], seed=1)
    with Image.open(out / "interior_oil.png") as im:
        room_oil = im.convert("RGB").copy()

    close = []
    for name in ("glass", "bottle"):
        scene = R.object_scene(name, 480, 480)
        flat = scene_kit.layout_image(scene)
        pastel = _pastel(scene, out / f"{name}_close_pastel.png")
        part = "glass" if name == "glass" else "bottle"
        aspect = ((3 * ROOM[0] + 2 * GAP) - 3 * GAP) / 4 / CLOSE_H
        for title, im in (("flat", flat), ("scene pastel", pastel)):
            close.append((f"{LABELS[name]}, {title}", _crop(scene, im, part, aspect)))

    width = 3 * ROOM[0] + 4 * GAP
    heights = [34, TILE + 22, TILE + 22, ROOM[1] + 22, CLOSE_H + 22, 100]
    sheet = Image.new("RGB", (width, sum(heights) + GAP * len(heights)), "#f7f4ec")
    draw = ImageDraw.Draw(sheet)
    draw.text((GAP, 12), "Object kit in neutral test rooms. One camera, depth buffer and light per view "
              "(atelier.checks.objects.camera); highlights are light-driven paths, labels are wrapped faces; no dabs.", fill=INK)
    y = heights[0] + GAP
    step = (width - GAP) // len(R.NAMES)
    for row, (title, ims) in enumerate((("flat layout", flats), ("scene pastel", pastels))):
        for i, (name, im) in enumerate(zip(R.NAMES, ims)):
            x = GAP + i * step
            draw.text((x, y), f"{LABELS[name]} ({title})" if i == 0 else LABELS[name], fill=INK)
            sheet.paste(im, (x, y + 20))
        y += heights[1 + row] + GAP
    for i, (title, im) in enumerate((("Interior, flat layout", room_flat), ("Interior, scene pastel", room_pastel),
                                     ("Interior, scene oil (region-only Scene)", room_oil))):
        x = GAP + i * (ROOM[0] + GAP)
        draw.text((x, y), title, fill=INK)
        sheet.paste(im, (x, y + 20))
    y += heights[3] + GAP
    x = GAP
    for title, im in close:
        im = im.resize((int(CLOSE_H * im.width / im.height), CLOSE_H), Image.Resampling.LANCZOS)
        draw.text((x, y), title, fill=INK)
        sheet.paste(im, (x, y + 20))
        x += im.width + GAP
    y += heights[4] + GAP
    notes = [
        "Glass: the walls are a transparent pane; the rim is one lit edge, a highlight path strongest where the lip faces the "
        "half-way vector between light and eye and gone on the shadow side.",
        "Pill bottle: flat base, body, shoulder, neck and a fluted cap; the label is a face wrapped on the cylinder with square "
        "ends, shaded by the same light; the gloss breaks into tapered streaks and skips the matte label.",
        "Shoes: the tipped shoe lies sole-out so its heel and sole read; with its mouth toward the eye it still reads as a lump.",
        "Coat, chair, cloth, table, radiator and shoes are ports of the picked builders onto this camera; their own camera, "
        "drawer and tone rules are not used.",
    ]
    for k, line in enumerate(notes):
        draw.text((GAP, y + 22 * k), line, fill=INK)
    path = out / "object_kit_comparison.png"
    sheet.save(path, optimize=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="out/object_kit")
    print(comparison(parser.parse_args().out))


if __name__ == "__main__":
    main()
