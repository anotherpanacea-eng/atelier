"""
run.py -- the regression harness: every neutral test scene (scenes.py) through every medium,
checked against the md5s in expected.json. See run.json for runtime and case results.

  py -3.12 -m atelier.kit.harness.run                    render all, compare, exit 1 on any change
  py -3.12 -m atelier.kit.harness.run --update           render all and rewrite the baseline file
  py -3.12 -m atelier.kit.harness.run --only lamp_room   only the cases whose name contains this text
  py -3.12 -m atelier.kit.harness.run --out DIR          where the PNGs go (default: harness_out/)
  py -3.12 -m atelier.kit.harness.run --sheet PATH       also write a contact sheet of the results

The md5 is of the rendered pixels (8-bit RGB, row-major), not of the PNG file, so a change in
PNG encoding does not count as a change in the picture. Renders run one at a time.

expected.json is the Windows reference. Another platform (platform.system(), lower case) reads
expected.<platform>.json instead when that file exists, and --update writes there.
"""
import argparse
import os
import platform
import sys
import json
import time
import hashlib
import numpy as np
import scipy
from PIL import Image, __version__ as pillow_version

from atelier.kit.harness.scenes import SCENES
from atelier.kit import scene_kit
from atelier.kit.mediums import drytools, photopaint, linework
from atelier.hands import pastel

HERE = os.path.dirname(os.path.abspath(__file__))
EXPECTED = os.path.join(HERE, "expected.json")
W, H = 480, 640


def expected_paths(system=None):
    """The (read, write) baseline files for this platform."""
    system = (system or platform.system()).lower()
    if system == "windows":
        return EXPECTED, EXPECTED
    own = os.path.splitext(EXPECTED)[0] + f".{system}.json"
    return (own if os.path.exists(own) else EXPECTED), own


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
    parser = argparse.ArgumentParser(description="Render and verify Atelier's legacy plates.")
    parser.add_argument("--only", default="", help="case-name substring")
    parser.add_argument("--out", default="harness_out", help="output directory")
    parser.add_argument("--sheet", help="optional contact sheet")
    parser.add_argument("--update", action="store_true", help="accept the selected renders")
    args = parser.parse_args(argv)

    selected = {sn: [(mn, fn) for mn, fn in MEDIUMS.items() if args.only in f"{sn}__{mn}"]
                for sn in SCENES}
    cases = [f"{sn}__{mn}" for sn, media in selected.items() for mn, _ in media]
    if not cases:
        print(f"No harness cases match {args.only!r}.", file=sys.stderr)
        return 2

    read_path, write_path = expected_paths()
    try:
        with open(read_path, encoding="utf-8") as f:
            expected = json.load(f)
    except FileNotFoundError:
        expected = {}
    except (OSError, ValueError) as exc:
        print(f"Cannot read expected hashes: {exc}", file=sys.stderr)
        return 2
    if not isinstance(expected, dict):
        print("Expected hashes must be a map of case names.", file=sys.stderr)
        return 2
    for case in cases:
        if case not in expected:
            if args.update:
                continue
            print(f"No baseline for {case}.", file=sys.stderr)
            return 2
        entry = expected[case]
        digest = entry.get("md5") if isinstance(entry, dict) else None
        if not isinstance(digest, str) or len(digest) != 32 or any(ch not in "0123456789abcdef" for ch in digest):
            print(f"Invalid baseline hash for {case}.", file=sys.stderr)
            return 2

    runtime = {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
               "Pillow": pillow_version, "platform": platform.platform()}
    os.makedirs(args.out, exist_ok=True)
    got, bad, timings, paths, results = {}, [], {}, [], {}
    for sn, media in selected.items():
        if not media:
            continue
        S = SCENES[sn](W, H)
        S.settle()
        src = os.path.join(args.out, sn + "__layout.png")
        scene_kit.layout_image(S).save(src)
        paths.append(src)
        for mn, fn in media:
            case = sn + "__" + mn
            out = os.path.join(args.out, case + ".png")
            t0 = time.time()
            fn(S, src, out)
            dt = round(time.time() - t0, 1)
            md5, shape = _pixels_md5(out)
            got[case] = {"md5": md5, "shape": shape}
            timings[case] = dt
            paths.append(out)
            baseline = expected.get(case, {})
            want = baseline.get("md5")
            status = "new" if want is None else ("ok" if want == md5 else "CHANGED")
            if status == "CHANGED":
                bad.append(case)
            results[case] = {**got[case], "reference_md5": want,
                             "reference_runtime": baseline.get("runtime"), "status": status}
            print("%-28s %-8s %6.1fs  %s" % (case, status, dt, md5), flush=True)
    if args.sheet:
        contact(paths, args.sheet)
    with open(os.path.join(args.out, "timings.json"), "w") as f:
        json.dump(timings, f, indent=1)
    with open(os.path.join(args.out, "run.json"), "w", encoding="utf-8") as f:
        json.dump({"runtime": runtime, "update": args.update, "cases": results}, f, indent=2)
        f.write("\n")
    if args.update:
        expected.update({case: {**entry, "runtime": runtime} for case, entry in got.items()})
        with open(write_path, "w") as f:
            json.dump(expected, f, indent=1, sort_keys=True)
            f.write("\n")
        print("%s updated (%d cases)" % (os.path.basename(write_path), len(expected)))
        return 0
    if bad:
        print("CHANGED: " + ", ".join(bad))
        return 1
    print("all %d cases reproduce" % len(got))
    return 0


if __name__ == "__main__":
    sys.exit(main())
