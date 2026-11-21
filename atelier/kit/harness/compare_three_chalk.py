"""The three-chalk medium before and after, on a figure and on a lamp-lit still life.

    py -3.12 -m atelier.kit.harness.compare_three_chalk --out out/three_chalk

Renders, at 1200 x 1600:
  figure-before.png  the full-plate pointing figure in the earlier hatched recipe
  figure-after.png   the same Scene and seed in the rebuilt medium
  still-life.png     a glass and a draped cloth on a block under one lamp, the cloth
                     as the one pushed red accent
and a sheet of 1:1 crops (no faces, no text): the pointing hand, the wrist and the resting
hand, old above new, then two still-life crops. The sheet goes to --out and docs/ keeps a
copy as three-chalk.png.
"""
import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

PLATE = (1200, 1600)
FIGURE_SEED, MARK_SEED = 3, 11
GAP = 16
SHEET = (236, 230, 220)
# Crops in plate pixels: (left, top, right, bottom). None of them contains the face.
FIGURE_CROPS = ((860, 500, 1160, 800), (800, 640, 1100, 940), (400, 820, 700, 1120))
STILL_CROPS = ((560, 300, 1010, 750), (420, 860, 870, 1310))


def figure_scene():
    from atelier.checks.plate_anatomy import build_plate_figure
    from atelier.checks.posable_figure import Identity, pointing_pose
    return build_plate_figure(*PLATE, Identity(), pointing_pose(), seed=FIGURE_SEED)


def still_life_scene(width=PLATE[0], height=PLATE[1]):
    """A glass on a block with a cloth over its front edge, lit by one lamp up to the left."""
    from atelier.checks.object_kit_room import neutral_room, plinth
    from atelier.checks.objects import palette as P
    from atelier.checks.objects.camera import Camera
    from atelier.checks.objects.drape import drape
    from atelier.checks.objects.glass import drinking_glass
    from atelier.checks.objects.kit import render_items
    from atelier.checks.objects.lighting import Lamp

    top, front = .32, .80
    block = plinth((0, .95), size=(.5, top, .3))
    cloth = drape((-.21, top + .002, front), (.13, top + .002, front), (0, 0, 1), (0, -1, 0),
                  (.6, .2, .15), on_len=.13, hang=.24, folds=3.0, amp=.024, n=40, rows=14,
                  lip=.012, hem_jitter=.12, seed=7, name="cloth")
    glass = drinking_glass((.06, top, .97), r=.04, h=.115, style="value", fill=.45)
    pal = P.NEUTRAL.with_accent(P.RED)
    items = P.neutralize([block, cloth, glass], pal, accent="cloth")
    room = P.neutralize(neutral_room(1.6), pal, room={"floor": "floor", "wall": "wall"})
    cam = Camera((.16, .78, -.2), (.0, .22, .95), vfov=34)
    lamp = Lamp((-.55, 1.0, .62), power=.62, radius=.06, samples=6)
    scene = render_items(cam, items, width, height, extra=room, lamps=[lamp], ambient=.18,
                         key=.06, even=5.0)
    P.grade_neutral(scene, keep=("cloth",))
    P.lock_hue(scene, "cloth", hue=float(np.degrees(np.arctan2(46.0, 62.0))), chroma=56.0, keep=.85)
    return scene


def _before(scene_path, out_path, worktree):
    """Render with the earlier recipe at BEFORE_COMMIT, in a child process, for the same Scene."""
    code = (
        "import pickle, sys, types, importlib.util\n"
        "spec = importlib.util.spec_from_file_location('old_tc', sys.argv[1])\n"
        "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)\n"
        "scene = pickle.load(open(sys.argv[2], 'rb'))\n"
        "mod.render(scene, sys.argv[3], seed=int(sys.argv[4]))\n")
    source = subprocess.run(["git", "-C", str(worktree), "show", f"{BEFORE_COMMIT}:atelier/kit/mediums/trois_crayons.py"],
                            check=True, capture_output=True, text=True).stdout
    old = Path(out_path).with_name("_trois_crayons_before.py")
    old.write_text(source, encoding="utf-8")
    subprocess.run([sys.executable, "-c", code, str(old), str(scene_path), str(out_path), str(MARK_SEED)],
                   check=True, cwd=str(worktree))
    old.unlink()


# The hatched recipe as it stood before the lit-edge and form-turn rework.
BEFORE_COMMIT = "f2d85fa"


def _sheet(before, after, still):
    tiles = [[Image.open(before).crop(b) for b in FIGURE_CROPS],
             [Image.open(after).crop(b) for b in FIGURE_CROPS]]
    still_im = Image.open(still)
    still_tiles = [still_im.crop(b) for b in STILL_CROPS]
    tw = max(t.width for row in tiles for t in row)
    th = max(t.height for row in tiles for t in row)
    row_w = len(FIGURE_CROPS) * (tw + GAP) + GAP
    sw = max(t.width for t in still_tiles)
    sh = max(t.height for t in still_tiles)
    width = max(row_w, len(still_tiles) * (sw + GAP) + GAP)
    height = GAP + 2 * (th + GAP) + sh + GAP
    sheet = Image.new("RGB", (width, height), SHEET)
    for r, row in enumerate(tiles):
        for c, tile in enumerate(row):
            sheet.paste(tile, (GAP + c * (tw + GAP), GAP + r * (th + GAP)))
    y = GAP + 2 * (th + GAP)
    for c, tile in enumerate(still_tiles):
        sheet.paste(tile, (GAP + c * (sw + GAP), y))
    return sheet


def comparison(out, docs=None):
    import pickle

    from atelier.kit.mediums import trois_crayons

    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    worktree = Path(__file__).resolve().parents[2]
    figure = figure_scene()
    scene_path = out / "_figure_scene.pkl"
    with open(scene_path, "wb") as fh:
        pickle.dump(figure, fh)
    _before(scene_path, out / "figure-before.png", worktree)
    scene_path.unlink()
    trois_crayons.render(figure, out / "figure-after.png", seed=MARK_SEED)
    del figure
    still = still_life_scene()
    trois_crayons.render(still, out / "still-life.png", seed=MARK_SEED, accent="cloth")
    sheet = _sheet(out / "figure-before.png", out / "figure-after.png", out / "still-life.png")
    path = out / "three-chalk.png"
    sheet.save(path, optimize=True)
    if docs is not None:
        Path(docs).mkdir(parents=True, exist_ok=True)
        sheet.save(Path(docs) / "three-chalk.png", optimize=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="out/three_chalk")
    parser.add_argument("--docs", default=None, help="also write the sheet into this folder")
    args = parser.parse_args()
    print(comparison(args.out, args.docs))


if __name__ == "__main__":
    main()
