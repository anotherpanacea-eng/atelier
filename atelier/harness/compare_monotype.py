"""The lamp-lit interior and the lamp still life as monotype and mezzotint, beside scene pastel.

    py -3.12 -m atelier.harness.compare_monotype --out out/monotype

Rows: the neutral lamp-lit interior (the cloth over the chair is its one red, laid a la poupee in
the prints), then the lamp still life (no accent). Columns: scene pastel (grey sticks on a grey
card), dark-field monotype, mezzotint. A last row enlarges details of the prints: rag drag streaks
and finger lifts, a stick scratch with its burr, the plate mark's corner, and a burnished passage
of the mezzotint beside its rocked half-tones. Renders run one at a time. Writes
monotype_comparison.png, monotype_comparison.json (seed, timings, mark counts) and the single
pictures into --out; docs/monotype_comparison.png keeps a copy of the sheet.
"""
import argparse
import copy
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image, ImageDraw

from atelier.builders import object_kit_room as R
from atelier.builders import scene_kit
from atelier.mediums import pastel
from atelier.mediums.scene_monotype import render_monotype

SIZE = (580, 435)
GAP = 12
INK = "#202020"
RED = (176, 34, 30)
GREY_CARD = (.5, .5, .5)
ZOOM = 3
# (title, row, column, box in the 580 x 435 picture)
CROPS = (("monotype: rag drag streaks on the wall", "still", "monotype", (60, 40, 160, 115)),
         ("monotype: finger lifts and a scratch on the bottle", "still", "monotype", (325, 110, 425, 185)),
         ("monotype: the plate mark's corner", "still", "monotype", (0, 0, 100, 75)),
         ("mezzotint: burnished shade, rocked half-tones", "interior", "mezzotint", (380, 90, 480, 165)))


def _pastel_profile():
    P = copy.deepcopy(pastel.load_profile("pastel_scene"))
    P["colour"]["neutral_sticks"] = True
    return P


def comparison(out, seed=1):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    W, H = SIZE
    scenes = {"interior": (R.lamp_interior_scene(W, H), ("drape", RED)),
              "still": (R.lamp_still_life_scene(W, H), None)}
    tiles, info = {}, {}
    for row, (scene, accent) in scenes.items():
        t = time.time()
        path = out / f"{row}_pastel.png"
        scene_kit.render(copy.deepcopy(scene), _pastel_profile(), str(path), seed=4, paper=GREY_CARD)
        with Image.open(path) as im:
            tiles[row, "pastel"] = im.convert("RGB").copy()
        info[f"{row}_pastel"] = {"total_s": round(time.time() - t, 2)}
        for preset in ("monotype", "mezzotint"):
            st = {}
            im = Image.fromarray(render_monotype(scene, preset, seed, accent=accent, stats=st))
            im.save(out / f"{row}_{preset}.png")
            tiles[row, preset] = im
            info[f"{row}_{preset}"] = st
            print(row, preset, st, flush=True)

    cols = ("pastel", "monotype", "mezzotint")
    heads = {"pastel": "reference: scene pastel (grey sticks, grey card)",
             "monotype": "dark-field monotype: ink wiped off a rolled plate",
             "mezzotint": "mezzotint: rocked burr scraped and burnished"}
    cw = (3 * W + 2 * GAP - 3 * GAP) // 4
    ch = cw * 3 // 4
    sheet_w = 3 * W + 4 * GAP
    top = 40
    sheet_h = top + 2 * (H + 22 + GAP) + ch + 22 + 2 * GAP
    sheet = Image.new("RGB", (sheet_w, sheet_h), "#f2f2f2")
    draw = ImageDraw.Draw(sheet)
    draw.text((GAP, 12), "Subtractive prints from the object kit's lamp scenes: light is only ever taken away "
              "(rag, finger, stick, turpentine; scraper and burnisher), then printed once on damp paper.", fill=INK)
    for r, row in enumerate(scenes):
        y = top + r * (H + 22 + GAP)
        for c, col in enumerate(cols):
            x = GAP + c * (W + GAP)
            draw.text((x, y), heads[col] if r == 0 else col, fill=INK)
            sheet.paste(tiles[row, col], (x, y + 20))
    y = top + 2 * (H + 22 + GAP)
    for i, (title, row, col, box) in enumerate(CROPS):
        x = GAP + i * (cw + GAP)
        crop = tiles[row, col].crop(box).resize((cw, ch), Image.LANCZOS)
        draw.text((x, y), title, fill=INK)
        sheet.paste(crop, (x, y + 20))
    path = out / "monotype_comparison.png"
    sheet.save(path, optimize=True)
    (out / "monotype_comparison.json").write_text(json.dumps(
        {"seed": seed, "size": SIZE, "accent": ["drape", list(RED)], "renders": info}, indent=2))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="out/monotype")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    print(comparison(args.out, args.seed))


if __name__ == "__main__":
    main()
