"""The object-kit interior drawn as splatted surfels, in the three presets, beside scene pastel.

    py -3.12 -m atelier.harness.compare_splat --out out/splat

Every picture is in greys except the coat, the one red accent. A last row draws the room under two
of the kit's lighting states in pointillist (the kit's light at its default, and the same light from
behind the back wall, which leaves the room in shadow), to show that the splat keeps the scene's own
light. The pastel reference is painted
from a greyed copy of the Scene, and the tints its stick box brings are removed outside the coat.
Renders run one at a time. Writes splat_comparison.png, splat_comparison.json (seed, timings) and
the single pictures into --out; docs/splat_comparison.png keeps a copy of the sheet.
"""
import argparse
import copy
import json
from pathlib import Path
import time

import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw

from atelier.builders import object_kit_room as R
from atelier.builders import scene_kit
from atelier.mediums.pastel import lab2rgb, rgb2lab
from atelier.mediums.scene_splat import PRESETS, render_splat

ROOM = (580, 435)
GAP = 12
INK = "#202020"
ACCENT = ("coat",)
TITLES = {"pointillist": "splat, pointillist (small discs, no grid)",
          "mosaic": "splat, mosaic (coarse pixel grid)",
          "cctv": "splat, cctv (night lamp, pixelated, degraded)"}
# The kit's light is a direction (render_scene normalises it), so its lighting states are directions:
# the default key light, and one from behind the back wall that puts the whole room in shadow.
LIGHTS = (("key light on (kit default)", R.LIGHT), ("key light behind the wall: room in shadow", (.3, .2, 1.0)))


def mean_luminance(rgb):
    return float((np.asarray(rgb, float) / 255 @ (.2126, .7152, .0722)).mean())


def _grey_scene(scene, accent=ACCENT):
    """A copy of the Scene whose colours are grey except the accent parts."""
    out = copy.copy(scene)
    out.want = scene.want.copy()
    keep = np.zeros(scene.ids.shape, bool)
    for name in accent:
        keep |= scene.ids == scene.parts.get(name, -1)
    out.want[~keep, 1:] = 0
    return out


def comparison(out, seed=1, pastel=True):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    scene = R.interior_scene(*ROOM)
    tiles, timings = [], {}
    for name in PRESETS:
        st = {}
        im = Image.fromarray(render_splat(scene, name, seed, accent=ACCENT, stats=st))
        im.save(out / f"interior_splat_{name}.png")
        tiles.append((TITLES[name], im))
        timings[name] = st
        print(name, st, flush=True)
    if pastel:
        t = time.time()
        grey = _grey_scene(scene)
        scene_kit.render(grey, "pastel_scene", str(out / "interior_pastel.png"), seed=4)
        timings["pastel"] = {"total_s": round(time.time() - t, 2)}
        with Image.open(out / "interior_pastel.png") as im:
            ref = np.asarray(im.convert("RGB"), float) / 255
        # The pastel box brings its own tints; keep greys outside the (slightly grown) accent.
        keep = ndimage.binary_dilation(np.isin(scene.ids, [scene.parts[n] for n in ACCENT if n in scene.parts]), iterations=2)
        lab = rgb2lab(ref)
        lab[~keep, 1:] = 0
        ref = Image.fromarray((lab2rgb(lab) * 255 + .5).astype(np.uint8))
        ref.save(out / "interior_pastel_grey.png")
        tiles.append(("reference: scene pastel of the same room (tints removed outside the coat)", ref))
    lights = {}
    for label, light in LIGHTS:
        lit = scene if light == R.LIGHT else R.interior_scene(*ROOM, light=light)
        src = (np.clip(lab2rgb(lit.want), 0, 1) * 255 + .5).astype(np.uint8)
        arr = render_splat(lit, "pointillist", seed, accent=ACCENT)
        lights[label] = {"light": list(light), "scene_luminance": round(mean_luminance(src), 4),
                         "splat_luminance": round(mean_luminance(arr), 4)}
        print(label, lights[label], flush=True)
        tiles.append((f"pointillist, {label}: mean luminance {lights[label]['splat_luminance']:.2f}"
                      f" (scene {lights[label]['scene_luminance']:.2f})", Image.fromarray(arr)))
    if len(tiles) % 2:
        tiles.insert(len(tiles) - len(LIGHTS), None)

    cols = 2
    rows = -(-len(tiles) // cols)
    W = cols * ROOM[0] + (cols + 1) * GAP
    head = 34
    sheet = Image.new("RGB", (W, head + rows * (ROOM[1] + 22 + GAP) + GAP), "#f2f2f2")
    draw = ImageDraw.Draw(sheet)
    draw.text((GAP, 12), "Object-kit interior as surfels: sampled from the depth buffer, projected as anisotropic "
              "Gaussian splats (long along the form), blended far to near. Greys, one red accent.", fill=INK)
    for k, tile in enumerate(tiles):
        if tile is None:
            continue
        title, im = tile
        x = GAP + (k % cols) * (ROOM[0] + GAP)
        y = head + (k // cols) * (ROOM[1] + 22 + GAP)
        draw.text((x, y), title, fill=INK)
        sheet.paste(im, (x, y + 20))
    path = out / "splat_comparison.png"
    sheet.save(path, optimize=True)
    (out / "splat_comparison.json").write_text(json.dumps({"seed": seed, "size": ROOM, "accent": ACCENT,
                                                           "timings": timings, "lights": lights}, indent=2))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="out/splat")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--no-pastel", action="store_true")
    args = parser.parse_args()
    print(comparison(args.out, args.seed, not args.no_pastel))


if __name__ == "__main__":
    main()
