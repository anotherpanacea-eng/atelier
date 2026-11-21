"""Demo sheet for the garment props: a shirt over a chair, a glove half inside out, a slip on a floor.

    py -3.12 -m atelier.kit.harness.compare_garments --out out/garments

Three rows of three panels, flat layouts (the Scene's colours), no titles:

1. the shirt over the chair back; a close crop of its collar and buttons; a close crop of the
   inside-out sleeve with its seam ridge;
2. the glove with its wrist turned back; a close crop of the turned wrist; the same glove right
   side out;
3. the slip on the floor with one strap broken; a close crop of the two frayed ends; the shirt
   again in neutral greys with its collar as the one colour accent and its inside-out parts in
   their own grey.

Each panel is also saved on its own. Writes garments.png into --out (docs/ keeps a copy).
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from atelier.kit import scene_kit
from atelier.checks.object_kit_room import neutral_room
from atelier.checks.objects import palette as P
from atelier.checks.objects.camera import Camera
from atelier.checks.objects.chair import chair
from atelier.checks.objects.glove import glove
from atelier.checks.objects.kit import render_items
from atelier.checks.objects.lighting import Lamp
from atelier.checks.objects.shirt import shirt_on_chair
from atelier.checks.objects.slip import slip

SIZE = 420
GAP = 12
CHAIR = dict(at=(0.0, 0.0, .9), yaw=-20.0, back_h=1.0)


def _lamp(pos, power, ignore):
    return Lamp(pos, power=power, radius=.12, samples=4, ignore=tuple(ignore))


def _render(cam, items, lamp, size=SIZE, room=None):
    room = neutral_room() if room is None else room
    return render_items(cam, items, size, size, extra=room, lamps=[lamp], key=0.0, ambient=.34, even=3.0)


def shirt_panels(size=SIZE, step=.005):
    c = chair(CHAIR["at"], CHAIR["yaw"], back_h=CHAIR["back_h"])
    s = shirt_on_chair(c, step=step, inside_out_sleeve="left")
    lamp = _lamp((-1.3, 2.3, -.5), 5.0, ("shirt_lining",))
    full = _render(Camera((-.5, 1.18, -.62), (0, .7, .92), vfov=44), [c, s], lamp, size)
    collar = s.info["collar"].mean(0)
    crop = _render(Camera(collar + (-.17, .0, -.44), collar + (0, -.12, 0), vfov=34), [c, s], lamp, size)
    cuff = s.info["cuffs"][0]
    sleeve = _render(Camera(cuff + (-.2, .26, -.55), cuff + (.04, .16, 0), vfov=40), [c, s], lamp, size)
    return full, crop, sleeve


def shirt_accent(size=SIZE, step=.006):
    c = chair(CHAIR["at"], CHAIR["yaw"], back_h=CHAIR["back_h"])
    s = shirt_on_chair(c, step=step, inside_out_sleeve="left")
    pal = P.NEUTRAL.with_accent(P.RED)
    items = P.neutralize([c, s], pal, accent="shirt_collar")
    # the inside-out parts in a grey of their own, darker than the right side
    items = [_recolour(it, "shirt_lining", P.grey(58)) for it in items]
    room = P.neutralize(neutral_room(), pal, room={"floor": "floor", "wall": "wall"})
    lamp = _lamp((-1.3, 2.3, -.5), 5.0, ("shirt_lining",))
    scene = _render(Camera((-.5, 1.18, -.62), (0, .7, .92), vfov=44), items, lamp, size, room)
    P.grade_neutral(scene, keep=("shirt_collar",))
    P.lock_hue(scene, "shirt_collar", keep=.85)
    return scene


def _recolour(item, name, rgb):
    from atelier.checks.objects.camera import Mesh
    from atelier.checks.objects.kit import Item
    def tone(m):
        # one grey for the part, keeping each triangle's shade relative to the part's lightest
        # (raw edges and stitch lines stay darker than the cloth round them)
        c = np.asarray(m.color, dtype=float)
        if c.ndim == 1:
            return rgb
        lum = c @ (.2126, .7152, .0722)
        return np.asarray(rgb, dtype=float)[None, :] * (lum / max(float(lum.max()), 1e-9))[:, None]

    meshes = [Mesh(m.name, m.vertices, m.triangles, tone(m), m.tangents, m.size, m.firm) if m.name == name else m
              for m in item.meshes]
    return Item(meshes, item.panes, item.transmission, item.highlights, item.info, item.patches)


def glove_panels(size=SIZE, step=.0025):
    lamp = _lamp((-.9, 1.5, .25), 2.6, ("glove_lining",))
    g = glove((0.0, 0.0, .9), 20.0, turned=.62, step=step)
    cam = Camera((.0, .34, .6), (.035, 0, .93), vfov=36)
    full = _render(cam, [g], lamp, size)
    edge = g.info["edge"].mean(0)
    crop = _render(Camera(edge + (-.09, .14, -.15), edge + (-.015, 0, 0), vfov=38), [g], lamp, size)
    plain = _render(cam, [glove((0.0, 0.0, .9), 20.0, turned=0.0, step=step)], lamp, size)
    return full, crop, plain


def slip_panels(size=SIZE, step=.005):
    lamp = _lamp((-1.0, 1.4, .35), 2.6, ("slip_lining",))
    s = slip((-.3, 0.0, .7), -15.0, strap_break=.45, gap=.012, step=step)
    full = _render(Camera((.05, .95, .02), (.0, 0, .76), vfov=48), [s], lamp, size)
    a, b = s.info["break"]
    mid = .5 * (a + b)
    crop = _render(Camera(mid + (.03, .08, -.075), mid, vfov=26), [s], lamp, size)
    return full, crop


def comparison(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = [list(shirt_panels()), list(glove_panels()), list(slip_panels()) + [shirt_accent()]]
    names = [["shirt", "shirt_collar", "shirt_sleeve"], ["glove", "glove_wrist", "glove_plain"],
             ["slip", "slip_strap", "shirt_accent"]]
    width = 3 * SIZE + 4 * GAP
    sheet = Image.new("RGB", (width, width), (246, 246, 246))
    for r, row in enumerate(rows):
        for c, scene in enumerate(row):
            im = scene_kit.layout_image(scene)
            im.save(out / f"{names[r][c]}.png")
            sheet.paste(im, (GAP + c * (SIZE + GAP), GAP + r * (SIZE + GAP)))
    path = out / "garments.png"
    sheet.save(path, optimize=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="out/garments")
    print(comparison(parser.parse_args().out))


if __name__ == "__main__":
    main()
