"""
run.py -- the regression harness: every neutral test scene (scenes.py) through every medium,
checked against the md5s in expected.json.

  py -3.12 -m atelier.harness.run                    render all, compare, exit 1 on any change
  py -3.12 -m atelier.harness.run --update           render all and rewrite expected.json
  py -3.12 -m atelier.harness.run --only lamp_room   only the cases whose name contains this text
  py -3.12 -m atelier.harness.run --out DIR          where the PNGs go (default: harness_out/)
  py -3.12 -m atelier.harness.run --sheet PATH       also write a contact sheet of the results

The md5 is of the rendered pixels (8-bit RGB, row-major), not of the PNG file, so a change in
PNG encoding does not count as a change in the picture. Renders run one at a time.
"""
import os
import sys
import json
import time
import hashlib
import numpy as np
from PIL import Image

from atelier.harness.scenes import SCENES
from atelier.builders import scene_kit
from atelier.mediums import drytools, photopaint, pastel, linework

HERE = os.path.dirname(os.path.abspath(__file__))
EXPECTED = os.path.join(HERE, "expected.json")
W, H = 480, 640


def _pixels_md5(path):
    a = np.asarray(Image.open(path).convert("RGB"), np.uint8)
    return hashlib.md5(a.tobytes()).hexdigest(), list(a.shape)


def m_pastel(S, src, out):
    scene_kit.render(S, "pastel_scene", out, seed=1)


def m_dry(S, src, out):
    k = drytools.classify(S, getattr(S, "hints", None))
    plan = drytools.choose(S, k, ())
    drytools.render(S, plan, "pastel_scene", out, seed=1, kinds=k)


def m_oil(S, src, out):
    photopaint.paint_from_image(src, "oil_photo", out, size=(W, H), seed=1)


def m_pastel_photo(S, src, out):
    pastel.paint(src, "pastel_photo", out, seed=1, area=W * H)


def m_pen(S, src, out):
    linework.draw_from_image(src, "pen", out, size=(W, H), seed=1)


def m_burin(S, src, out):
    linework.draw_from_image(src, "burin", out, size=(W, H), seed=1)


MEDIUMS = {"pastel": m_pastel, "drytools": m_dry, "oil": m_oil, "pastel_photo": m_pastel_photo, "pen": m_pen, "burin": m_burin}


def contact(paths, path, cw=240):
    ims = [Image.open(p).convert("RGB") for p in paths]
    ch = int(cw * H / W)
    cols = len(MEDIUMS) + 1
    rows = int(np.ceil(len(ims) / cols))
    out = Image.new("RGB", (cols * cw, rows * ch), (240, 240, 240))
    for i, im in enumerate(ims):
        out.paste(im.resize((cw, ch), Image.LANCZOS), ((i % cols) * cw, (i // cols) * ch))
    out.save(path, quality=88)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)

    def opt(flag, default=None):
        if flag in a:
            i = a.index(flag)
            v = a[i + 1]
            del a[i:i + 2]
            return v
        return default
    only, out_dir, sheet = opt("--only", ""), opt("--out", "harness_out"), opt("--sheet")
    update = "--update" in a
    os.makedirs(out_dir, exist_ok=True)
    expected = json.load(open(EXPECTED)) if os.path.exists(EXPECTED) else {}
    got, bad, timings, paths = {}, [], {}, []
    for sn, build in SCENES.items():
        S = build(W, H)
        S.settle()
        src = os.path.join(out_dir, sn + "__layout.png")
        scene_kit.layout_image(S).save(src)
        if not only or only in sn:
            paths.append(src)
        for mn, fn in MEDIUMS.items():
            case = sn + "__" + mn
            if only and only not in case:
                continue
            out = os.path.join(out_dir, case + ".png")
            t0 = time.time()
            fn(S, src, out)
            dt = round(time.time() - t0, 1)
            md5, shape = _pixels_md5(out)
            got[case] = {"md5": md5, "shape": shape}
            timings[case] = dt
            paths.append(out)
            want = expected.get(case, {}).get("md5")
            status = "new" if want is None else ("ok" if want == md5 else "CHANGED")
            if status == "CHANGED":
                bad.append(case)
            print("%-28s %-8s %6.1fs  %s" % (case, status, dt, md5), flush=True)
    if sheet:
        contact(paths, sheet)
    with open(os.path.join(out_dir, "timings.json"), "w") as f:
        json.dump(timings, f, indent=1)
    if update:
        expected.update(got)
        with open(EXPECTED, "w") as f:
            json.dump(expected, f, indent=1, sort_keys=True)
            f.write("\n")
        print("expected.json updated (%d cases)" % len(expected))
        return 0
    if bad:
        print("CHANGED: " + ", ".join(bad))
        return 1
    print("all %d cases reproduce" % len(got))
    return 0


if __name__ == "__main__":
    sys.exit(main())
