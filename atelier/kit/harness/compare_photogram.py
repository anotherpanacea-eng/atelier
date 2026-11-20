"""Render the photogram demo sheet: a hand tented on its fingertip pads in one exposure, two
hands (one moved between exposures), lace, a key and a folded translucent sheet. The sheet carries no text.

    py -3.12 -m atelier.kit.harness.compare_photogram --out docs/photogram.png [--plates DIR]
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from atelier.checks.contact_shapes import Plate, folded_sheet, hand, key, lace_strip
from atelier.kit.mediums.photogram import Exposure, accent, print_photogram

BENCH = (58, 57, 55)


def hands_plate():
    """Two hands, palm down. The right one moved (turned and opened) between two exposures;
    the lamp stayed on for a moment while it moved. The still hand alone is tinted after printing."""
    P = Plate(400, 300, ppm=4.5)
    still = hand(P, (104, 262), angle=9, side="left", palm="down", spread=0.4, curl=0.05,
                 thumb=0.18, length=0.93, name="still")
    poses = [dict(angle=-12, spread=0.25, curl=0.08), dict(angle=-22, spread=0.6,
             curl={"index": 0.05, "middle": 0.18, "ring": 0.24, "little": 0.15})]
    def moved(t, name):
        p0, p1 = poses
        curl0 = {f: p0["curl"] for f in ("index", "middle", "ring", "little")}
        curl = {f: curl0[f] + (p1["curl"][f] - curl0[f]) * t for f in curl0}
        return hand(P, (306 + 3 * t, 266 - 2 * t), p0["angle"] + (p1["angle"] - p0["angle"]) * t,
                    side="right", palm="down", spread=p0["spread"] + (p1["spread"] - p0["spread"]) * t,
                    curl=curl, thumb=0.2, length=0.95, name=name)
    first, second = moved(0.0, "moved_a"), moved(1.0, "moved_b")
    between = [moved(t, f"moving_{i}") for i, t in enumerate((0.35, 0.7))]
    exposures = [Exposure([still, first], 0.56), Exposure([still, second], 0.40)]
    exposures += [Exposure([still, b], 0.02) for b in between]
    prt = print_photogram(P, exposures, seed=11)
    return accent(prt, "still", color=(198, 120, 96), strength=0.32, seed=3)


def touchdown_plate():
    """One exposure of a hand standing on its fingertip pads, thumb and wrist raised. Penumbra
    width follows each part's height, so the pads print razor sharp and the edges soften back
    along the fingers to the lifted thumb, wrist and forearm."""
    P = Plate(300, 300, ppm=6)
    h = hand(P, (150, 228), angle=4, side="right", palm="down", spread=0.45, curl=0.06,
             thumb=0.55, thumb_curl=0.1, tent=20.0, thumb_lift=14.0, arm_rise=12,
             tremor=(0.15, 0.04), name="touchdown")
    return print_photogram(P, [Exposure([h], 1.0)], seed=51, source=0.13).rgb


def lace_plate():
    P = Plate(230, 290, ppm=8)
    lace = lace_strip(P, (40, 300), (170, -10), 66, wave=4.5, seed=2)
    return print_photogram(P, [Exposure([lace], 1.0)], seed=21, developer={"direction": "v"}).rgb


def key_plate():
    P = Plate(150, 190, ppm=9)
    k = key(P, (76, 96), angle=-62, length=118)
    return print_photogram(P, [Exposure([k], 1.0)], mode="positive", seed=31).rgb


def sheet_plate():
    P = Plate(230, 290, ppm=6)
    s = folded_sheet(P, (114, 146), (150, 196), angle=7, seed=4)
    return print_photogram(P, [Exposure([s], 1.0)], seed=41).rgb


PLATES = {"touchdown": touchdown_plate, "hands": hands_plate, "lace": lace_plate, "key": key_plate, "sheet": sheet_plate}


def _fit(img, h):
    im = Image.fromarray(img)
    return im.resize((int(round(im.width * h / im.height)), h), Image.LANCZOS)


def demo_sheet(plates, row_h=900, gap=36):
    """Three rows on a plain bench: the tented hand, hands and lace, then key and folded sheet."""
    rows = [[_fit(plates["touchdown"], row_h)],
            [_fit(plates["hands"], row_h), _fit(plates["lace"], row_h)],
            [_fit(plates["key"], row_h), _fit(plates["sheet"], row_h)]]
    width = max(sum(im.width for im in r) + gap * (len(r) + 1) for r in rows)
    sheet = Image.new("RGB", (width, len(rows) * row_h + (len(rows) + 1) * gap), BENCH)
    y = gap
    for r in rows:
        x = (width - (sum(im.width for im in r) + gap * (len(r) - 1))) // 2
        for im in r:
            sheet.paste(im, (x, y))
            x += im.width + gap
        y += row_h + gap
    return sheet


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="docs/photogram.png")
    parser.add_argument("--plates", default=None, help="also write each full-size plate here")
    parser.add_argument("--only", default=None, help="render one plate (to --plates) and stop")
    args = parser.parse_args(argv)
    names = [args.only] if args.only else list(PLATES)
    plates = {n: np.asarray(PLATES[n]()) for n in names}
    if args.plates:
        Path(args.plates).mkdir(parents=True, exist_ok=True)
        for n, img in plates.items():
            Image.fromarray(img).save(Path(args.plates) / f"photogram_{n}.png")
    if args.only:
        return
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    demo_sheet(plates).save(args.out)
    print(args.out)


if __name__ == "__main__":
    main()
