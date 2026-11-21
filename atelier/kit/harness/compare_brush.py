"""Demo sheet for the loaded brush (atelier.hands.brush): writes docs/brush.png.

Row 1: loaded strokes (flat, filbert, round; pressure swell; loaded start to broken end),
       wet-into-wet (strokes dragged through wet bands, a double-loaded stroke), glazes over
       an opaque underlayer.
Row 2: palette knife, impasto under a low raking light, drawing helpers (hair locks along a
       flow field; form strokes along and across a sphere).
Row 3: a small still life auto-painted from a procedural target, and a close crop of it.

  py -3.12 -m atelier.kit.harness.compare_brush [--out docs/brush.png] [--plates DIR]
"""
import argparse
import os
import time

import numpy as np
from PIL import Image

from atelier.hands.brush import Brush, OilCanvas, form_strokes, hair_locks, sample
from atelier.kit.harness.brush_scenes import sphere, still_life

GAP = 14
BG = (34, 33, 31)


def _lit(lam, stroke):
    """Relief for a stroke from the light on the form under it: thin in shadow, thick in light."""
    p = np.asarray(stroke.path)
    xi = np.clip(np.rint(p[:, 0]).astype(int), 0, lam.shape[1] - 1)
    yi = np.clip(np.rint(p[:, 1]).astype(int), 0, lam.shape[0] - 1)
    v = float(lam[yi, xi].mean())
    return 0.1 + 1.3 * float(np.clip((v - 0.35) / 0.55, 0, 1)) ** 1.5


def _wave(x0, x1, y, amp, n=50, ph=0.0):
    x = np.linspace(x0, x1, n)
    return np.stack([x, y + amp * np.sin(np.linspace(0, 2.6, n) + ph)], 1)


def loaded_strokes(seed=1):
    cv = OilCanvas(600, 300, ground=(0.60, 0.53, 0.43), weave=3.0, seed=seed)
    cols = [(0.93, 0.90, 0.82), (0.80, 0.55, 0.30), (0.30, 0.38, 0.52)]
    for k, (shape, w) in enumerate((("flat", 46), ("filbert", 40), ("round", 30))):
        b = Brush(w, shape=shape, seed=seed + k)
        b.load(cols[k], 1.0, clean=1.0)
        cv.drag(b, _wave(30, 570, 50 + 70 * k, 8, ph=k), pressure=[1.0, 0.95, 0.7, 0.5], reach=4.0 + k,
                dry=0.05 * k)
    b = Brush(34, shape="round", seed=seed + 7).load((0.62, 0.20, 0.16), 1.0, clean=1.0)
    cv.drag(b, _wave(40, 560, 262, 6, ph=2), pressure=[0.2, 1.1, 0.3, 1.0, 0.15], reach=9)
    return cv.render_raking()


def wet_into_wet(seed=2):
    cv = OilCanvas(600, 300, ground=(0.58, 0.52, 0.43), weave=3.0, seed=seed)
    b = Brush(64, shape="flat", seed=seed)
    for k, col in enumerate([(0.72, 0.20, 0.14), (0.86, 0.70, 0.22), (0.20, 0.30, 0.52)]):
        b.load(col, 1.0, clean=1.0)
        cv.drag(b, [[20, 60 + 85 * k], [580, 64 + 85 * k]], pressure=0.95, reach=12)
    w = Brush(44, shape="filbert", seed=seed + 1)
    for k, x in enumerate((90, 200, 310)):
        w.load((0.94, 0.92, 0.86), 1.0, clean=1.0 if k == 0 else 0.3)
        cv.drag(w, [[x, 20], [x + 40, 150], [x + 20, 285]], pressure=1.0, pickup=0.8, reach=7)
    d = Brush(40, shape="filbert", seed=seed + 2)
    d.load((0.92, 0.86, 0.70), 1.0, clean=1.0, color2=(0.30, 0.45, 0.40), mix2=0.45)
    cv.drag(d, [[400, 30], [470, 160], [440, 285]], pressure=[0.8, 1.0, 0.6], pickup=0.6, reach=8)
    d.load((0.92, 0.86, 0.70), 1.0, clean=0.5, color2=(0.62, 0.22, 0.18), mix2=0.5)
    cv.drag(d, [[500, 30], [560, 170], [530, 285]], pressure=[0.8, 1.0, 0.6], pickup=0.6, reach=8)
    return cv.render_raking()


def glazes(seed=3):
    cv = OilCanvas(600, 300, ground=(0.75, 0.70, 0.60), weave=3.0, seed=seed)
    b = Brush(56, shape="flat", seed=seed)
    # an opaque value underlayer: dark to light bands, strokes down
    for k, v in enumerate(np.linspace(0.25, 0.92, 9)):
        b.load((v, v * 0.97, v * 0.92), 1.0, clean=1.0)
        x = 35 + 66 * k
        cv.drag(b, [[x, 10], [x + 4, 150], [x, 290]], pressure=0.9, reach=10)
    cv.dry(1.0)
    yy, xx = np.mgrid[0:300, 0:600]
    for k, (col, dens) in enumerate([((0.72, 0.42, 0.16), 0.8), ((0.25, 0.32, 0.62), 0.7), ((0.62, 0.16, 0.24), 0.7)]):
        m = (np.abs(yy - (70 + 80 * k)) < 34 + 6 * np.sin(xx / 37.0 + k)).astype(float)
        cv.glaze_layer(col, dens, mask=m, soften=3.0)
    m = ((xx > 330) & (xx < 560)).astype(float)
    cv.glaze_layer((0.72, 0.42, 0.16), 0.6, mask=m, soften=6.0)
    return cv.render_raking()


def knife(seed=4):
    cv = OilCanvas(600, 300, ground=(0.40, 0.42, 0.40), weave=3.0, seed=seed)
    b = Brush(60, shape="flat", seed=seed).load((0.28, 0.33, 0.30), 1.0, clean=1.0)
    for k in range(4):
        b.load((0.28, 0.33, 0.30), 0.8, clean=1.0)
        cv.drag(b, [[10, 40 + 70 * k], [590, 50 + 70 * k]], pressure=0.8, reach=12, dry=0.1)
    rng = np.random.default_rng(seed)
    cols = [(0.52, 0.60, 0.54), (0.62, 0.68, 0.60), (0.44, 0.52, 0.47), (0.80, 0.82, 0.76)]
    for k in range(9):
        x = rng.uniform(20, 420)
        y = rng.uniform(30, 270)
        L = rng.uniform(120, 220)
        a = rng.uniform(-0.35, 0.25)
        path = [[x, y], [x + L * np.cos(a) * 0.5, y + L * np.sin(a) * 0.5 + rng.uniform(-10, 10)],
                [x + L * np.cos(a), y + L * np.sin(a)]]
        cv.knife(path, cols[k % len(cols)], width=rng.uniform(40, 80), amount=rng.uniform(0.25, 0.6),
                 pressure=rng.uniform(0.4, 0.8), angle=a + np.pi / 2 + rng.uniform(-0.4, 0.4))
    return cv.render_raking()


def impasto(seed=5):
    cv = OilCanvas(600, 300, ground=(0.50, 0.42, 0.34), weave=3.0, seed=seed)
    b = Brush(80, shape="flat", seed=seed)
    for k in range(4):
        b.load((0.30, 0.26, 0.24), 0.45, clean=1.0)
        cv.drag(b, [[0, 30 + 80 * k], [600, 40 + 80 * k]], pressure=0.7, reach=8, thin=0.5, dry=0.1)
    rng = np.random.default_rng(seed)
    w = Brush(30, shape="filbert", seed=seed + 1, capacity=2.5)
    # a few loaded sweeps of light and some short accents, on a thin passage
    for k in range(5):
        x, y = rng.uniform(40, 300), rng.uniform(50, 250)
        a = rng.uniform(-0.5, 0.5)
        L = rng.uniform(160, 260)
        mid = [x + 0.5 * L * np.cos(a) - 25 * np.sin(a), y + 0.5 * L * np.sin(a) + rng.uniform(-30, 30)]
        w.load((0.96, 0.92, 0.80), 1.0, clean=0.7)
        cv.drag(w, [[x, y], mid, [x + L * np.cos(a), y + L * np.sin(a)]], pressure=[1.2, 1.0, 0.7, 0.4],
                reach=4.0, ridge=1.0, pickup=0.4)
    a_ = Brush(18, shape="round", seed=seed + 2, capacity=2.5)
    for k in range(10):
        x, y = rng.uniform(380, 560), rng.uniform(40, 260)
        a = rng.uniform(0, np.pi)
        L = rng.uniform(20, 50)
        a_.load((0.98, 0.95, 0.86), 1.0, clean=0.7)
        cv.drag(a_, [[x, y], [x + L * np.cos(a), y + L * np.sin(a)]], pressure=[1.3, 1.0, 0.5], reach=2.0,
                ridge=1.0)
    return cv.render_raking(elevation=14.0, relief=1.3)


def helpers(seed=6):
    cv = OilCanvas(600, 300, ground=(0.30, 0.27, 0.24), weave=3.0, seed=seed)
    H, W = 300, 600
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    # left: hair locks falling from a parting, swinging outward, on a plain mass
    mass = ((xx - 150) / 120) ** 2 + ((yy - 150) / 140) ** 2 < 1
    b = Brush(70, shape="filbert", seed=seed).load((0.22, 0.14, 0.09), 1.0, clean=1.0)
    for k in range(5):
        b.load((0.22, 0.14, 0.09), 1.0, clean=0.5)
        cv.drag(b, [[60 + 45 * k, 30], [50 + 45 * k, 270]], pressure=0.8, reach=10)
    ang = np.pi / 2 + 0.9 * np.tanh((xx - 150) / 70) * np.clip((yy - 20) / 200, 0, 1) * -1
    roots = mass & (yy < 120)
    locks = hair_locks(ang, mass, n=46, length=190, width=22, strands=6, clump=0.8, curl=0.15,
                       wave=80.0, roots=roots, seed=seed)
    rng = np.random.default_rng(seed)
    hb = Brush(5, shape="round", seed=seed + 2)
    tones = {}
    for s in locks:
        if s.group not in tones:
            tones[s.group] = rng.uniform(0.0, 1.0)
        t = tones[s.group] ** 2 * 0.8 + rng.uniform(0, 0.2)
        col = (0.16 + 0.55 * t, 0.10 + 0.38 * t, 0.06 + 0.22 * t)
        hb.load(col, 0.9, clean=0.5)
        cv.drag(hb, s.path, width=s.width, pressure=s.pressure, reach=12, pickup=0.5, drag=0.4,
                relief=0.25 + 0.75 * t)
    # right: a sphere modelled with strokes across and along its form
    m, N = sphere(H, W, 450, 150, 115)
    light = np.array([-0.55, -0.6, 0.58])
    light /= np.linalg.norm(light)
    lam = np.clip((N * light).sum(-1), 0, 1)
    cool = np.array([0.32, 0.38, 0.46])
    warm = np.array([0.85, 0.62, 0.45])
    tgt = (warm[None, None] * (0.25 + 0.85 * lam)[..., None])
    rim = np.clip(1 - N[..., 2], 0, 1) ** 3
    tgt = tgt * (1 - 0.6 * rim[..., None]) + cool * (0.6 * rim)[..., None]
    tgt = np.clip(tgt, 0, 1)
    fb = Brush(22, shape="filbert", seed=seed + 3)
    for s in form_strokes(N, m, mode="across", spacing=16, length=46, size=22, seed=seed):
        fb.load(sample(tgt, s, "mean"), 0.55, clean=0.6)
        cv.drag(fb, s.path, width=s.width, pressure=s.pressure, reach=8, pickup=0.6, thin=0.3,
                relief=_lit(lam, s))
    sb = Brush(12, shape="round", seed=seed + 4)
    for s in form_strokes(N, m, mode="along", spacing=13, length=34, size=12, seed=seed + 1):
        sb.load(sample(tgt, s, "mean"), 0.5, clean=0.6)
        cv.drag(sb, s.path, width=s.width, pressure=s.pressure, reach=8, pickup=0.7, thin=0.2,
                relief=_lit(lam, s))
    # glaze the turn warm and the shadow side cool
    cv.glaze_layer((0.80, 0.50, 0.30), 0.35, mask=m & (lam > 0.2) & (lam < 0.7), soften=8)
    cv.glaze_layer((0.40, 0.48, 0.66), 0.45, mask=m & (lam < 0.25), soften=8)
    return cv.render_raking()


def still_life_panel(seed=7, log=None):
    tgt, masks, N = still_life(W=900, H=650)
    H, W = tgt.shape[:2]
    cv = OilCanvas(W, H, ground=(0.55, 0.45, 0.35), weave=3.0, seed=seed)
    cv.autopaint(tgt, radii=(20, 10, 5, 3), seed=seed, log=log)
    return cv.render_raking()


def build(out, plates=None, log=print):
    t0 = time.time()
    panels = {}
    for name, fn in (("loaded", loaded_strokes), ("wet", wet_into_wet), ("glaze", glazes),
                     ("knife", knife), ("impasto", impasto), ("helpers", helpers)):
        panels[name] = fn()
        log(f"{name}: {time.time() - t0:.1f}s")
    panels["still"] = still_life_panel(log=log)
    log(f"still life: {time.time() - t0:.1f}s")
    still = panels["still"]
    Wsheet = 3 * 600 + 4 * GAP
    cw = Wsheet - 3 * GAP - still.shape[1]
    ch = still.shape[0]
    cy, cx = int(0.50 * ch), int(0.40 * still.shape[1])
    crop = still[cy:cy + ch // 2, cx:cx + cw // 2]            # a close crop, shown at 2x
    crop = np.asarray(Image.fromarray(crop).resize((crop.shape[1] * 2, crop.shape[0] * 2), Image.LANCZOS))
    Hsheet = 2 * 300 + still.shape[0] + 4 * GAP
    sheet = np.zeros((Hsheet, Wsheet, 3), np.uint8)
    sheet[:] = BG
    for r, row in enumerate((("loaded", "wet", "glaze"), ("knife", "impasto", "helpers"))):
        for c, name in enumerate(row):
            y = GAP + r * (300 + GAP)
            x = GAP + c * (600 + GAP)
            sheet[y:y + 300, x:x + 600] = panels[name]
    y = GAP + 2 * (300 + GAP)
    sheet[y:y + still.shape[0], GAP:GAP + still.shape[1]] = still
    x2 = 2 * GAP + still.shape[1]
    sheet[y:y + crop.shape[0], x2:x2 + crop.shape[1]] = crop
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    Image.fromarray(sheet).save(out)
    if plates:
        os.makedirs(plates, exist_ok=True)
        for name, im in panels.items():
            Image.fromarray(im).save(os.path.join(plates, f"{name}.png"))
    log(f"wrote {out} in {time.time() - t0:.1f}s")
    return sheet


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join("docs", "brush.png"))
    ap.add_argument("--plates", default=None, help="also write each panel at full size here")
    a = ap.parse_args(argv)
    build(a.out, a.plates)


if __name__ == "__main__":
    main()
