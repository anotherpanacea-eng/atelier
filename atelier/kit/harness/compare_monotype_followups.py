"""Before and after pictures for the monotype follow-ups, on the object kit's lamp scenes.

    py -3.12 -m atelier.kit.harness.compare_monotype_followups --out out/monotype_followups

Each row pairs the medium before a fix (or without an option) with after it. The sheet carries no
text; docs/monotype_followups.md describes it row by row:

1. A second colour a la poupee (in the plate) and the same colour brushed on after printing (tint),
   enlarged on the draped cloth.
2. Stick scratches over a row of small bright marks on the floor, with the mark filter off and on,
   enlarged.
3. Finger lifts with whorl ridges everywhere and with whorls only on the part tagged as skin (a
   hand on a dark table), enlarged.
4. The lamp still life: first pull and ghost pull.
5. The standing lamp, enlarged: wiped once, and wiped again at a second position (caught moving).
6. The mezzotint ground at 1600 px, shown 1:1: the previous rocker model and the velvet one, in the
   full ground and in the half-tones.
7. The lamp interior with a window brighter than paper white on the back wall: the tone scale set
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

from atelier.checks import object_kit_room as R
from atelier.checks.articulated_hand import build_hand
from atelier.kit.mediums.scene_monotype import render_monotype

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


def _lamp_interior(width, height, lamp_at):
    """The lamp-lit interior (as object_kit_room.lamp_interior_scene, without the accent's hue lock)
    with the standing lamp at lamp_at."""
    from atelier.checks.objects import palette as P
    from atelier.checks.objects.kit import render_items
    items, room_meshes, lamps, glow = R.lamp_interior(R.LAMP_CAMERA, 2.2, accent="drape", lamp_at=lamp_at)
    scene = render_items(R.LAMP_CAMERA, items, width, height, extra=room_meshes, lamps=lamps, ambient=.16, key=.08,
                         glow=glow, even=6.0)
    return P.grade_neutral(scene, keep=("drape",))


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

    def zoom(im, box, z=ZOOM):
        return im.crop(box).resize(((box[2] - box[0]) * z, (box[3] - box[1]) * z), Image.LANCZOS)

    # 1. tint after printing
    interior = R.lamp_interior_scene(W, H)
    box = _bbox(interior.ids == interior.parts["drape"], 14, W, H)
    a = render("tint_before_poupee", interior, accent=("drape", RED))
    b = render("tint_after", interior, accent=("drape", RED), accent_mode="tint")
    rows.append([zoom(a, box, 6), zoom(b, box, 6)])

    # 2. scratches and small marks
    marked, marks = _with_marks(R.lamp_interior_scene(W, H))
    box = _bbox(marks, 12, W, H)
    a = render("scratch_before", marked, scratch_min_len=0)
    b = render("scratch_after", marked)
    rows.append([zoom(a, box), zoom(b, box)])

    # 3. whorls only on skin
    hand = _hand_scene(W, H)
    box = (60, 140, 300, 320)
    a = render("whorl_before", hand, skin_parts=("hand", "table"), margin=0, fingers=160)
    b = render("whorl_after", hand, skin_parts="hand", margin=0, fingers=160)
    rows.append([zoom(a, box), zoom(b, box)])

    # 4. ghost pull
    still = R.lamp_still_life_scene(W, H)
    rows.append([render("still_first_pull", still), render("still_ghost_pull", still, ghost=True)])

    # 5. second wipe: the standing lamp caught moving (wiped again, lighter, at a second place)
    firm, moved = _lamp_interior(W, H, (.82, 1.5)), _lamp_interior(W, H, (.66, 1.5))
    box = (300, 30, 500, 180)
    a = render("lamp_one_wipe", firm)
    b = render("lamp_second_wipe", firm, second_wipe=(moved, "floor_lamp", .6))
    rows.append([a.crop(box).resize((600, 450), Image.LANCZOS), b.crop(box).resize((600, 450), Image.LANCZOS)])

    # 6. the mezzotint ground at 1600 px, 1:1
    big = R.lamp_interior_scene(1600, 1200)
    a = render("velvet_before_1600", big, "mezzotint", **LEGACY_ROCKER)
    b = render("velvet_after_1600", big, "mezzotint")
    ground, half = (130, 860, 530, 1160), (950, 330, 1350, 630)
    rows.append([a.crop(ground), b.crop(ground), a.crop(half), b.crop(half)])

    # 7. a window brighter than paper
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
