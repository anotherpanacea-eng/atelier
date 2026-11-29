"""Demo sheet for the woodblock hand, the sail check and the water hand: writes docs/woodblock.jpg.

One small harbour carved once as blocks, pulled three ways with the same masks:
  day     pale water, sail reflections printed darker than the water;
  dimmed  the day pull multiplied by one night colour (what not to do);
  night   only the inks change: dark water carved around the sail reflections, the ripple cuts
          now dark, and the sails left lighter than the sky.
Row 2 crops the water of all three. The sails are the two rigs from ``atelier.checks.sail``.

  python -m atelier.kit.harness.compare_woodblock [--out docs/woodblock.jpg]
"""
import argparse

import numpy as np
from PIL import Image, ImageDraw

from atelier.checks.sail import sail
from atelier.hands import water
from atelier.hands import woodblock as wb

H, W, SS = 520, 760, 3
SHORE = 270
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
    boats = [dict(rig=sail((300, 340), 230, 120, "panelled", belly=0.07, lean=0.04), yw=370,
                  hull=[(220, 352), (240, 370), (380, 370), (410, 346), (240, 350)]),
             dict(rig=sail((560, 300), 140, 70, "battened", belly=0.03, lean=0.05), yw=318,
                  hull=[(515, 306), (528, 318), (600, 318), (616, 302), (530, 304)])]
    B = {"sails": raster([b["rig"]["outline"] for b in boats]),
         "hulls": raster([b["hull"] for b in boats])}
    B["sails"], B["hulls"] = wb.carve(B["sails"], "sails", 0.2), wb.carve(B["hulls"], "hulls", 0.2)
    rigging = []
    for b in boats:
        x0, y0, x1, _ = b["rig"]["bounds"]
        mast_x = (x0 + x1) / 2
        rigging += [([(mast_x, b["yw"] - 16), (mast_x, y0 - 14)], 2.2)]
        rigging += [([(mast_x, y0 - 14), (b["hull"][0][0] + 6, b["hull"][0][1])], 1.0)]
        rigging += [(s, 1.4) for s in b["rig"]["seams"]]
    B["line"] = raster(lines=rigging)
    yy = np.arange(H)[:, None] * np.ones((1, W))
    ridge = SHORE - 40 - 30 * np.sin(np.linspace(0, 3.2, W)) - 12 * np.sin(np.linspace(0, 11, W))
    B["hills"] = wb.carve(((yy >= ridge[None, :]) & (yy < SHORE)).astype(np.float32), "hills")
    B["sky"] = (yy < SHORE).astype(np.float32)
    B["water"] = (yy >= SHORE).astype(np.float32)
    front = np.clip(B["sails"] + B["hulls"], 0, 1)
    rs = np.zeros((H, W), np.float32)
    for i, b in enumerate(boats):
        own = np.zeros((H, W), np.float32)
        x0, _, x1, _ = b["rig"]["bounds"]
        own[:, int(x0) - 20:int(x1) + 30] = 1
        rs = np.maximum(rs, wb.mirror(B["sails"] * own, b["yw"], f"s{i}"))
    B["r_sails"] = rs
    n = wb.noise((H, W), "ripples", 2, 18) * 0.6 + wb.noise((H, W), "ripples2", 5, 40) * 0.4
    depth = np.clip((yy - SHORE) / (H - SHORE), 0, 1)
    B["ripples"] = np.clip((n - (0.62 - 0.12 * depth)) * 8, 0, 1) * B["water"]
    B["front"] = front
    return B


def pull(B, night):
    keep = 1 - B["front"]
    img = wb.washi((H, W))
    sky_ink, water_ink = ((0.24, 0.28, 0.46), (0.30, 0.36, 0.50)) if night else ((0.62, 0.76, 0.88), (0.66, 0.80, 0.88))
    img = wb.impress(img, wb.reserve(B["sky"], B["front"]), sky_ink,
                     density=wb.bokashi((H, W), 0, SHORE, 1.0, 0.25 if night else 0.0), name="sky", grain=0.05)
    img = wb.impress(img, wb.reserve(B["hills"], B["front"]), (0.30, 0.34, 0.46) if night else (0.62, 0.70, 0.72),
                     density=0.85, name="hills")
    broken = B["r_sails"] * (1 - B["ripples"]) * keep
    if night:
        img = wb.impress(img, broken, (0.72, 0.72, 0.74), density=0.9, name="r_sails")
        img = wb.impress(img, B["water"] * keep * (1 - broken), water_ink,
                         density=wb.bokashi((H, W), SHORE, H, 0.9, 1.0), name="water")
    else:
        img = wb.impress(img, B["water"] * keep, water_ink,
                         density=wb.bokashi((H, W), SHORE, H, 0.5, 1.0), name="water")
        img = wb.impress(img, broken, (0.38, 0.47, 0.57), density=0.9, name="r_sails")
    img = wb.impress(img, B["sails"], (0.80, 0.80, 0.80) if night else (0.95, 0.90, 0.79), density=0.7, name="sails")
    img = wb.impress(img, B["hulls"], (0.28, 0.23, 0.22), name="hulls")
    img = wb.impress(img, B["line"], (0.18, 0.17, 0.22), density=0.95, name="line", register=0, pool=0.1)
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
    sky_day, sail_day = water.to_linear([0.62, 0.76, 0.88]), water.to_linear([0.95, 0.90, 0.79]) * 0.6
    assert water.reflection_reads(sail_day, sky_day, 0.05, 0.3) < 0
    crops = [p.crop((0, SHORE, W, H)) for p in pulls]
    sheet = Image.new("RGB", (3 * W + 4 * GAP, H + (H - SHORE) + 3 * GAP), BG)
    for i, (p, c) in enumerate(zip(pulls, crops)):
        sheet.paste(p, (GAP + i * (W + GAP), GAP))
        sheet.paste(c, (GAP + i * (W + GAP), H + 2 * GAP))
    sheet.save(args.out, quality=90)
    print(args.out)


if __name__ == "__main__":
    main()
