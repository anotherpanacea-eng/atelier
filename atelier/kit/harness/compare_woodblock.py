"""Demo sheet for the woodblock hand, the sail check and the water hand: writes docs/woodblock.jpg.

One small harbour carved once as blocks, pulled three ways with the same masks:
  day     pale water, sail reflections printed darker than the water;
  dimmed  the day pull multiplied by one night colour (what not to do);
  night   only the inks change (``INKS``); every block's mask and density is the same as by day,
          so the water darkens, the sail reflections turn lighter than it, and the shore lights show.
The boat is the three-sail junk from ``atelier.checks.sail``; calm-water reflections are single
large shapes with rippling contour lines, broken by two wide bands.

  python -m atelier.kit.harness.compare_woodblock [--out docs/woodblock.jpg]
"""
import argparse

import numpy as np
from PIL import Image, ImageDraw

from atelier.checks.sail import junk
from atelier.hands import water
from atelier.hands import woodblock as wb

H, W, SS = 1000, 720, 3
SHORE = 560
GAP, BG = 12, (24, 24, 30)


def raster(polys=(), lines=()):
    im = Image.new("L", (W * SS, H * SS), 0)
    d = ImageDraw.Draw(im)
    for p in polys:
        d.polygon([(x * SS, y * SS) for x, y in p], fill=255)
    for pts, w in lines:
        d.line([(x * SS, y * SS) for x, y in pts], fill=255, width=max(1, int(w * SS)), joint="curve")
    return np.asarray(im.resize((W, H), Image.LANCZOS), np.float32) / 255.0


def blocks():
    boat = junk(bow=(150, 640), length=440)
    yw = boat["waterline"]
    B = {"sails": wb.carve(raster([s["outline"] for s in boat["sails"]]), "sails", 0.15),
         "hull": wb.carve(raster([boat["hull"]]), "hull", 0.15)}
    lines = []
    for s in boat["sails"]:
        lines += [(s["mast"], 2.4), (s["yard"], 2.0)] + [(b, 1.3) for b in s["battens"]]
        lines += [(s["outline"], 1.0)]
    lines += [(boat["hull"] + [boat["hull"][0]], 1.4)]
    B["line"] = raster(lines=lines)
    yy = np.arange(H)[:, None] * np.ones((1, W))
    B["sky"] = (yy < SHORE).astype(np.float32)
    B["water"] = (yy >= SHORE).astype(np.float32)
    B["front"] = np.clip(B["sails"] + B["hull"], 0, 1)
    # calm water: one large reflection per thing, its edge rippling, broken by two wide bands
    B["r_sails"] = wb.mirror(B["sails"], yw, "sails", squash=0.95, sway=0.7, calm=True)
    B["r_hull"] = wb.mirror(B["hull"], yw, "hull", squash=0.95, sway=0.7, calm=True)
    bands = np.zeros((H, W), np.float32)
    for y0, hgt in ((yw + 95, 14), (yw + 190, 22)):
        wave = (wb.noise((1, W), f"band{y0}", 1, 30)[0] - 0.5) * 10
        bands = np.maximum(bands, ((yy > y0 + wave) & (yy < y0 + hgt + wave)).astype(np.float32))
    B["bands"] = bands
    # far shore lights: a row of tiny lights on the horizon, each with a short vertical streak
    r = wb.rng_for("lights")
    pts = [(x, SHORE - 2 - r.integers(0, 6)) for x in np.sort(r.uniform(20, W - 20, 26))]
    B["lights"] = raster([[(x - 1.5, y - 2), (x + 1.5, y - 2), (x + 1.5, y + 6 + r.integers(4, 18)), (x - 1.5, y + 6)] for x, y in pts])
    return B


INKS = {
    # block: (day ink, night ink). Every pull uses the same masks and densities; only these change.
    "sky": ((0.92, 0.78, 0.62), (0.18, 0.26, 0.44)),
    "water": ((0.55, 0.72, 0.78), (0.28, 0.40, 0.55)),
    "r_sails": ((0.32, 0.42, 0.55), (0.55, 0.80, 0.76)),
    "sails": ((0.86, 0.42, 0.26), (0.50, 0.82, 0.76)),
    "lights": ((0.84, 0.66, 0.48), (1.0, 0.76, 0.44)),   # by day inked to sit in the sky round it
}


def pull(B, night):
    """One pull. The coverage of every block is the same by day and by night: the sky and water
    blocks are always carved around the sails, their reflection and the shore lights, and those
    are always printed on the bare paper left for them. Only the inks differ."""
    ink = {k: v[1 if night else 0] for k, v in INKS.items()}
    keep = 1 - B["front"]
    refl = B["r_sails"] * (1 - B["bands"]) * keep
    lights = B["lights"] * keep
    img = wb.washi((H, W))
    img = wb.impress(img, wb.reserve(B["sky"], B["front"], lights), ink["sky"],
                     density=wb.bokashi((H, W), 0, SHORE, 0.8, 0.7),
                     name="sky", goma=0.08)
    img = wb.impress(img, wb.reserve(B["water"] * keep, refl, lights), ink["water"],
                     density=wb.bokashi((H, W), SHORE, H, 0.8, 1.0), name="water")
    img = wb.impress(img, refl, ink["r_sails"], density=0.85, name="r_sails")
    img = wb.impress(img, lights, ink["lights"], density=0.7, name="lights", register=0, goma=0.0)
    img = wb.impress(img, B["r_hull"] * (1 - B["bands"]) * keep, (0.25, 0.30, 0.40), density=0.8, name="r_hull")
    # sails: bokashi from the peak (full colour) to grey at the foot
    img = wb.impress(img, B["sails"], ink["sails"], density=wb.bokashi((H, W), 150, 560, 0.95, 0.45), name="sails")
    img = wb.impress(img, B["sails"], (0.55, 0.55, 0.60), density=wb.bokashi((H, W), 250, 560, 0.0, 0.6), name="sails-grey")
    img = wb.impress(img, B["hull"], (0.50, 0.46, 0.48), name="hull")
    img = wb.impress(img, B["line"], (0.18, 0.17, 0.22), density=0.95, name="line", register=0, pool=0.1)
    img = wb.impress(img, wb.contour(refl), (0.20, 0.24, 0.34), density=0.8, name="r_line", register=0, pool=0.0)
    return np.clip(img, 0, 1)


def to_im(a):
    return Image.fromarray((a * 255 + 0.5).astype(np.uint8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/woodblock.jpg")
    args = ap.parse_args()
    B = blocks()
    day, night = pull(B, False), pull(B, True)
    dimmed = day * np.array([0.30, 0.34, 0.50], np.float32)
    pulls = [to_im(p) for p in (day, dimmed, night)]
    # the water hand's polarity check agrees with what the pulls do
    assert water.reflection_reads(0.25, 0.7, 0.05, 0.3) < 0 < water.reflection_reads(0.3, 0.1, 0.05, 0.3)
    sheet = Image.new("RGB", (3 * W + 4 * GAP, H + 2 * GAP), BG)
    for i, p in enumerate(pulls):
        sheet.paste(p, (GAP + i * (W + GAP), GAP))
    sheet.save(args.out, quality=90)
    print(args.out)


if __name__ == "__main__":
    main()
