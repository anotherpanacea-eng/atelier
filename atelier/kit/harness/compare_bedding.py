"""Demo sheet for the bedding builder: three lamp-lit beds as Scenes, painted in the Scene mediums.

    py -3.12 -m atelier.kit.harness.compare_bedding --out out/bedding

Columns: an impression pressed into tight, tucked covers beside a covered sleeper; one half made
and the other used (cover thrown back, hollow and rumples in the bottom sheet, a dented pillow);
a close view of a dented pillow and the creases running out of it. Rows: the Scene's own colours
(soft-shaded); scene pastel (the kit's pastel box with its grey sticks, on a grey card); the
scene_pastel medium (picture-to-pastel); scene oil; then close crops of the scene pastel and oil
at their own size. The sheet carries no text. Renders run one at a time; expect about twenty
minutes. Writes bedding.jpg into --out and every render beside it (docs/ keeps a copy).
"""
import argparse
import copy
from pathlib import Path

from PIL import Image

from atelier.checks import object_bedroom as B
from atelier.kit import scene_kit
from atelier.hands import pastel
from atelier.kit.mediums import scene_oil, scene_pastel

SIZE = (800, 600)
GAP = 12
PAPER = (246, 245, 242)
CARD = (.42, .39, .36)
ROWS = ("flat", "kit", "pastel", "oil")
CROPS = {"impression": (.36, .58), "half_made": (.62, .4), "pillow": (.5, .48)}   # crop centres
CROP = (400, 300)


def _kit_profile():
    P = copy.deepcopy(pastel.load_profile("pastel_scene"))
    P["colour"]["neutral_sticks"] = True
    return P


def _load(path):
    with Image.open(path) as im:
        return im.convert("RGB").resize(SIZE, Image.Resampling.LANCZOS)


def renders(out, names=tuple(B.SCENES)):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = {key: [] for key in ROWS}
    for name in names:
        scene = B.SCENES[name](*SIZE)
        flat = scene_kit.layout_image(scene)
        flat.save(out / f"{name}_flat.png")
        parts = [n for n in scene.parts if n.startswith("bed_") and (scene.ids == scene.parts[n]).any()]
        scene_kit.render(scene, _kit_profile(), str(out / f"{name}_kit.png"), seed=2, paper=CARD)
        scene_pastel.paint_from_scene(scene, "pastel_photo", out / f"{name}_pastel.png", parts=parts, seed=2)
        scene_oil.paint_from_scene(scene, "oil_photo", out / f"{name}_oil.png", parts=parts, seed=2)
        rows["flat"].append(flat)
        for key in ROWS[1:]:
            rows[key].append(_load(out / f"{name}_{key}.png"))
    return rows


def sheet(rows, names=tuple(B.SCENES)):
    cols = len(names)
    width = cols * SIZE[0] + (cols + 1) * GAP
    crop_w = (width - (2 * cols + 1) * GAP) // (2 * cols)
    crop_h = crop_w * CROP[1] // CROP[0]
    height = len(ROWS) * (SIZE[1] + GAP) + crop_h + 2 * GAP
    out = Image.new("RGB", (width, height), PAPER)
    y = GAP
    for key in ROWS:
        for i, im in enumerate(rows[key]):
            out.paste(im, (GAP + i * (SIZE[0] + GAP), y))
        y += SIZE[1] + GAP
    x = GAP
    for i, name in enumerate(names):
        fx, fy = CROPS[name]
        cx = int(min(max(fx * SIZE[0] - CROP[0] / 2, 0), SIZE[0] - CROP[0]))
        cy = int(min(max(fy * SIZE[1] - CROP[1] / 2, 0), SIZE[1] - CROP[1]))
        for key in ("kit", "oil"):
            crop = rows[key][i].crop((cx, cy, cx + CROP[0], cy + CROP[1]))
            out.paste(crop.resize((crop_w, crop_h), Image.Resampling.LANCZOS), (x, y))
            x += crop_w + GAP
    return out


def comparison(out):
    out = Path(out)
    rows = renders(out)
    path = out / "bedding.jpg"
    sheet(rows).save(path, quality=90)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="out/bedding")
    print(comparison(parser.parse_args().out))


if __name__ == "__main__":
    main()
