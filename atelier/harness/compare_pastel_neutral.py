"""The neutral object-kit room in scene pastel, without and with grey sticks.

    py -3.12 -m atelier.harness.compare_pastel_neutral --out out/pastel_neutral

The room is made neutral (a = b = 0 everywhere) except the coat, which is set to one red. Panels:
the default box (its weakest sticks have chroma 6, so the greys come out tinted), the same box
with "neutral_sticks": true, and that again on a grey card instead of the coral one. Same seed.
Writes pastel_neutral_sticks.png into --out (docs/ keeps a copy).
"""
import argparse
import copy
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from atelier.builders import object_kit_room as R
from atelier.builders import scene_kit
from atelier.mediums import pastel

ROOM = (580, 435)
GAP = 12
INK = "#302821"
ACCENT = "coat"
RED = (48.0, 30.0)  # chroma, hue in degrees
GREY_CARD = (0.5, 0.5, 0.5)


def neutral_room(width, height, accent=ACCENT):
    """The interior with every colour set to its grey, and the accent part set to one red."""
    scene = R.interior_scene(width, height)
    acc = scene.ids == scene.parts[accent]
    scene.want[~acc, 1:] = 0.0
    c, h = RED
    scene.want[acc, 1] = c * np.cos(np.deg2rad(h))
    scene.want[acc, 2] = c * np.sin(np.deg2rad(h))
    return scene, acc


def profile(neutral):
    P = copy.deepcopy(pastel.load_profile("pastel_scene"))
    P["colour"]["neutral_sticks"] = bool(neutral)
    return P


def comparison(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    scene, _ = neutral_room(*ROOM)
    panels = []
    for title, neutral, paper, name in (
            ("default box (coral card)", False, None, "default"),
            ('"neutral_sticks": true (coral card)', True, None, "neutral"),
            ('"neutral_sticks": true, grey card', True, GREY_CARD, "neutral_grey_card")):
        path = out / f"room_{name}.png"
        scene_kit.render(scene, profile(neutral), str(path), seed=4, paper=paper)
        with Image.open(path) as im:
            panels.append((title, im.convert("RGB").copy()))
    width = 3 * ROOM[0] + 4 * GAP
    sheet = Image.new("RGB", (width, ROOM[1] + 90), "#f7f4ec")
    draw = ImageDraw.Draw(sheet)
    for i, (title, im) in enumerate(panels):
        x = GAP + i * (ROOM[0] + GAP)
        draw.text((x, 10), title, fill=INK)
        sheet.paste(im, (x, 30))
    draw.text((GAP, ROOM[1] + 42), "The object-kit room with a = b = 0 everywhere but the coat (one red). Same seed. Without grey "
              "sticks the greys take the weakest coloured stick near their value;", fill=INK)
    draw.text((GAP, ROOM[1] + 62), "with them they take a grey one. The coral card still shows in the tooth; "
              "a grey card (render(..., paper=...)) removes it.", fill=INK)
    path = out / "pastel_neutral_sticks.png"
    sheet.save(path, optimize=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="out/pastel_neutral")
    print(comparison(parser.parse_args().out))


if __name__ == "__main__":
    main()
