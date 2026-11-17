"""Demo sheet for the anatomical hand: gestures, ages and plate crops.

    py -3.12 -m atelier.harness.compare_hand_rework --out docs/hand_rework.png

Row 1: the six gestures (open, relaxed, point, grip, cup, pinch) seen
from a three-quarter back view. Row 2: the same relaxed hand at three
ages, then the open hand from the palm and from the side. Row 3: the
legacy hands and the anatomical hands at plate size, cropped to the
hands of the two figure poses (no faces). The sheet carries no text.
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from atelier.builders import anatomical_hand as ah
from atelier.builders import plate_anatomy, posable_figure
from atelier.mediums.pastel import lab2rgb


TILE = 280
GROUND = np.array((.79, .76, .68))
SKIN = np.array((.95, .73, .60))
NAIL = np.array((.97, .80, .71))
LIGHT = np.array((-.49, -.40, .77))
PLATE = (1200, 1600)
# Hand crops in plate pixels: (pose, box).
CROPS = (("pointing", (860, 470, 1180, 790)), ("pointing", (380, 780, 720, 1120)),
         ("raised", (90, 300, 420, 720)), ("raised", (760, 860, 1080, 1180)))


def _rotation(axis, degrees):
    a = np.deg2rad(degrees)
    c, s = np.cos(a), np.sin(a)
    if axis == "x":
        return np.array(((1, 0, 0), (0, c, -s), (0, s, c)))
    return np.array(((c, 0, s), (0, 1, 0), (-s, 0, c)))


VIEWS = {
    "palm": np.diag((-1., 1, 1)),
    "back": _rotation("x", 8) @ _rotation("y", 158) @ np.diag((-1., 1, 1)),
    "side": _rotation("y", 70) @ np.diag((-1., 1, 1)),
}


def hand_tile(gesture, view, *, age="adult", seed=0, size=TILE):
    """One standalone hand with its forearm on a plain ground, as RGB uint8."""
    skeleton = ah.pose_hand(ah.proportions(age=age, seed=seed), ah.gesture(gesture))
    shape = ah.HandShape(skeleton, forearm=np.array((0, 1.7, -.1)))
    placement = ah.Placement((size/2, size*.70, 0), VIEWS[view], size/2.9)
    yy, xx = np.mgrid[0:size, 0:size] + .5
    render = ah.render_hand(xx, yy, shape, placement, LIGHT)
    image = np.broadcast_to(GROUND, (size, size, 3)).copy()
    on = np.isfinite(render.depth)
    color = np.where((render.labels == 3)[..., None], NAIL, SKIN)
    image[on] = ((.42 + .58*render.tone)[..., None]*color)[on]
    return (np.clip(image, 0, 1)*255).astype(np.uint8)


def plate_crops():
    """Legacy and anatomical hands, cropped from the two figure plates."""
    identity = posable_figure.Identity()
    poses = {"pointing": posable_figure.pointing_pose(), "raised": posable_figure.raised_palm_pose()}
    rows = []
    for hands in (None, ah.HandStyle()):
        images = {}
        for name, pose in poses.items():
            scene = plate_anatomy.build_plate_figure(*PLATE, identity, pose, hands=hands)
            images[name] = Image.fromarray(
                (np.clip(lab2rgb(scene.want), 0, 1)*255).astype(np.uint8))
        rows.append([np.asarray(images[pose].crop(box).resize((TILE, TILE), Image.LANCZOS))
                     for pose, box in CROPS])
    return rows


def compare(out):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    gestures = [hand_tile(name, "back") for name in ah.GESTURES]
    ages = [hand_tile("relaxed", "back", age=age, seed=1) for age in ah.AGES]
    ages += [hand_tile("open", "palm"), hand_tile("cup", "side"), hand_tile("pinch", "side")]
    legacy, anatomical = plate_crops()
    gap = 8
    # The last two rows pair each legacy crop with its anatomical crop.
    rows = [gestures, ages,
            [legacy[0], anatomical[0], legacy[1], anatomical[1]],
            [legacy[2], anatomical[2], legacy[3], anatomical[3]]]
    width = max(len(row) for row in rows)*(TILE + gap) + gap
    sheet = Image.new("RGB", (width, len(rows)*(TILE + gap) + gap), "#f1e9db")
    for r, row in enumerate(rows):
        for c, tile in enumerate(row):
            sheet.paste(Image.fromarray(tile), (gap + c*(TILE + gap), gap + r*(TILE + gap)))
    sheet.save(out)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("docs/hand_rework.png"))
    print(compare(parser.parse_args().out))


if __name__ == "__main__":
    main()
