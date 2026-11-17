"""Before and after pictures for the monotype follow-ups, on the object kit's lamp scenes.

    py -3.12 -m atelier.harness.compare_monotype_followups --out out/monotype_followups

Each row pairs the medium before a fix (or without an option) with after it. The sheet carries no
text; docs/monotype_followups.md describes it row by row:

1. A second colour a la poupee (in the plate) and the same colour brushed on after printing (tint),
   enlarged on the draped cloth.
2. Stick scratches over a row of small bright marks on the floor, with the mark filter off and on,
   enlarged.
3. Finger lifts with whorl ridges everywhere and with whorls only on the part tagged as skin (a
   hand on a dark table), enlarged.
4. The lamp still life: first pull, ghost pull, and a second wipe of the bottle at a second position.
5. The mezzotint ground at 1600 px, shown 1:1: the previous rocker model and the velvet one, in the
   full ground and in the half-tones.
6. The lamp interior with a window brighter than paper white on the back wall: the tone scale set
   by the window, and set by the room with the window rolled off.

Renders run one at a time. Writes monotype_followups.png, monotype_followups.json (timings, marks)
and the single pictures into --out; docs/monotype_followups.png keeps a copy of the sheet.
"""
import argparse
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image

from atelier.builders import object_kit_room as R
from atelier.builders.articulated_hand import build_hand
from atelier.mediums.scene_monotype import render_monotype

SIZE = (580, 435)
GAP = 12
RED = (176, 34, 30)
ZOOM = 3
# The mezzotint's previous ground model, for the before picture.
LEGACY_ROCKER = dict(rocker=.32, rocker_scale=1.0, velvet=0.0)


def _bbox(mask, pad, W, H, aspect=4 / 3):
    ys, xs = np.nonzero(mask)
    cy, cx = (ys.min() + ys.max()) / 2, (xs.min() + xs.max()) / 2
    h = max(ys.max() - ys.min() + 2 * pad, (xs.max() - xs.min() + 2 * pad) / aspect)
    w = h * aspect
    x0 = int(np.clip(cx - w / 2, 0, W - w))
    y0 = int(np.clip(cy - h / 2, 0, H - h))
    return x0, y0, int(x0 + w), int(y0 + h)


def _with_marks(scene):
    """The lamp interior with a row of small bright marks on the floor (dabs, prints)."""
    L = scene.want[..., 0]
    H, W = L.shape
    yy, xx = np.mgrid[0:H, 0:W]
    marks = np.zeros((H, W), bool)
    for i in range(7):
        cx, cy = .30 * W + .045 * W * i, .80 * H - .012 * H * i
        a = .4 * i
        u, v = (xx - cx) * np.cos(a) + (yy - cy) * np.sin(a), -(xx - cx) * np.sin(a) + (yy - cy) * np.cos(a)
        marks |= (u / (.012 * W)) ** 2 + (v / (.006 * W)) ** 2 < 1
    L[marks] += 26
    return scene, marks


def _hand_scene(W, H):
    """A hand resting on a dark table, lit from the upper left, with a few small lights on the table."""
    hand = build_hand(W, H, .62 * W, .95 * H, .2 * W, pose="open", angle=-35, forearm=1.2)
    cov, tone = hand["coverage"], hand["tone"]
    yy, xx = np.mgrid[0:H, 0:W]
    table = 16 + 10 * np.exp(-(((xx - .3 * W) / (.35 * W)) ** 2 + ((yy - .4 * H) / (.4 * H)) ** 2))
    rng = np.random.default_rng(4)
    for _ in range(14):
        cx, cy = rng.uniform(.05, .45) * W, rng.uniform(.1, .9) * H
        table = table + 26 * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * (.008 * W) ** 2))
    L = np.where(cov > .5, 18 + 70 * tone, table)
    lab = np.zeros((H, W, 3))
    lab[..., 0] = L
    ids = np.where(cov > .5, 1, 2).astype(np.int64)
    return {"want": lab, "ids": ids, "form": np.full((H, W), np.pi / 4), "parts": {"hand": 1, "table": 2}}


def _still_life(width, height, bottle_x=.08):
    """The lamp still life (as object_kit_room.lamp_still_life_scene) with the bottle at bottle_x."""
    from atelier.objects import palette as P
    from atelier.objects.camera import Camera
    from atelier.objects.glass import drinking_glass, glass_bottle
    from atelier.objects.kit import render_items
    from atelier.objects.lighting import Lamp
    top = .32
    items = P.neutralize([R.plinth((0, .95), size=(.5, .32, .3)),
                          drinking_glass((-.06, top, .93), style="value", fill=.5),
                          glass_bottle((bottle_x, top, .98), r=.03, body=.13, shoulder=.04, neck=.065, fill=.35)])
    room_meshes = P.neutralize(R.neutral_room(1.6), room={"floor": "floor", "wall": "wall"})
    cam = Camera((.05, .55, .35), (.01, top + .1, .95), vfov=30)
    lamp = Lamp((-.5, .9, .7), power=.5, radius=.05, samples=8)
    scene = render_items(cam, items, width, height, extra=room_meshes, lamps=[lamp], ambient=.22, key=.08, even=4.0)
    return P.grade_neutral(scene)


def _with_window(scene):
    """A window on the back wall, its sky brighter than paper white (an opening out of range)."""
    H, W = scene.want.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    win = (xx > .07 * W) & (xx < .2 * W) & (yy > .1 * H) & (yy < .42 * H)
    bar = (np.abs(xx - .135 * W) < .006 * W) | (np.abs(yy - .26 * H) < .006 * W)
    sky = 104 + 26 * (1 - (yy - .1 * H) / (.32 * H))
    scene.want[..., 0] = np.where(win & ~bar, sky, np.where(win, 30.0, scene.want[..., 0]))
    scene.want[..., 1:][win] = 0
    nid = max(scene.parts.values()) + 1
    scene.ids[win] = nid
    scene.parts["window"] = nid
    return scene


def comparison(out, seed=1):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    W, H = SIZE
    info, rows = {}, []

    def render(name, scene, preset="monotype", **kw):
        st = {}
        t = time.time()
        im = Image.fromarray(render_monotype(scene, preset, seed, stats=st, **kw))
        im.save(out / f"{name}.png")
        st["wall_s"] = round(time.time() - t, 2)
        info[name] = st
        print(name, st, flush=True)
        return im

    def zoom(im, box):
        return im.crop(box).resize(((box[2] - box[0]) * ZOOM, (box[3] - box[1]) * ZOOM), Image.LANCZOS)

    # 1. tint after printing
    interior = R.lamp_interior_scene(W, H)
    box = _bbox(interior.ids == interior.parts["drape"], 14, W, H)
    a = render("tint_before_poupee", interior, accent=("drape", RED))
    b = render("tint_after", interior, accent=("drape", RED), accent_mode="tint")
    rows.append([zoom(a, box), zoom(b, box)])

    # 2. scratches and small marks
    marked, marks = _with_marks(R.lamp_interior_scene(W, H))
    box = _bbox(marks, 12, W, H)
    a = render("scratch_before", marked, scratch_min_len=0)
    b = render("scratch_after", marked)
    rows.append([zoom(a, box), zoom(b, box)])

    # 3. whorls only on skin
    hand = _hand_scene(W, H)
    box = (int(.25 * W), int(.35 * H), int(.25 * W) + 190, int(.35 * H) + 142)
    a = render("whorl_before", hand, skin_parts=("hand", "table"), margin=0, fingers=160)
    b = render("whorl_after", hand, skin_parts="hand", margin=0, fingers=160)
    rows.append([zoom(a, box), zoom(b, box)])

    # 4. ghost pull and second wipe
    still = _still_life(W, H)
    moved = _still_life(W, H, bottle_x=.15)
    rows.append([render("still_first_pull", still), render("still_ghost_pull", still, ghost=True),
                 render("still_second_wipe", still, second_wipe=(moved, "bottle", .55))])

    # 5. the mezzotint ground at 1600 px, 1:1
    big = R.lamp_interior_scene(1600, 1200)
    a = render("velvet_before_1600", big, "mezzotint", **LEGACY_ROCKER)
    b = render("velvet_after_1600", big, "mezzotint")
    ground, half = (130, 860, 530, 1160), (950, 330, 1350, 630)
    rows.append([a.crop(ground), b.crop(ground), a.crop(half), b.crop(half)])

    # 6. a window brighter than paper
    window = _with_window(R.lamp_interior_scene(W, H))
    rows.append([render("opening_before", window, white=0), render("opening_after", window)])

    width = max(sum(t.width for t in r) + GAP * (len(r) + 1) for r in rows)
    height = sum(max(t.height for t in r) for r in rows) + GAP * (len(rows) + 1)
    sheet = Image.new("RGB", (width, height), "#f2f2f2")
    y = GAP
    for r in rows:
        x = GAP
        for t in r:
            sheet.paste(t, (x, y))
            x += t.width + GAP
        y += max(t.height for t in r) + GAP
    path = out / "monotype_followups.png"
    sheet.save(path, optimize=True)
    (out / "monotype_followups.json").write_text(json.dumps({"seed": seed, "size": SIZE, "renders": info}, indent=2))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="out/monotype_followups")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    print(comparison(args.out, args.seed))


if __name__ == "__main__":
    main()
