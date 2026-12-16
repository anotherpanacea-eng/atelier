"""Rebuild a generated flat design as spot-colour separations, one vector layer per ink.

    python -m atelier.rebuild.separate design.png K OUT [--knock x0,y0,x1,y1 ...] [--knock-ink I]
        [--keep I,J] [--smooth N] [--trap N] [--ground N|none] [--matte HEX] [--scale S] [--seed S]

This is the tool for the design-rebuild route (docs/routes/design-rebuild.md): an image model
made the design; a coding model turns it into a print file. The output is not a plate.

What it does:

1. Finds K inks with k-means on a median-filtered copy (seeded, so a rerun gives the same inks);
   an ink the sample missed is reseeded from the full image. Inks are numbered by area, largest
   first.
2. Labels every original pixel with its nearest ink and, with ``--smooth N`` (default 3, 0 = off), runs an
   N px mode filter over the label map. That removes JPEG speckle, and it also removes any stroke
   or gap narrower than about N/2 px: each ink's area before and after is recorded, and the tool
   warns when smoothing takes away a large share of an ink.
3. Optionally knocks out boxes (``--knock``, repeatable), usually the generated lettering, so the
   type can be reset in code. Boxes are in input pixels, x0,y0,x1,y1 with x0 < x1 and y0 < y1,
   inside the image. Inside a box every ink not in ``--keep`` becomes ``--knock-ink`` (default:
   the ground).
4. Traces every ink with ``potrace`` at ``--scale`` times the size. ``--trap N`` (default 1)
   spreads each ink N input px under the inks stacked above it, so neighbouring inks overlap
   instead of leaving a hairline of ground between them.

Writes ``OUT/ink-N.svg`` for every ink (the ground too, unless ``--ground none``), ``OUT/art.svg``
(all inks stacked largest first; with a ground ink, a ground rectangle under them) and
``OUT/inks.json`` (inks, areas, residuals, boxes, scale, seed, trap, files). Every SVG has the
input's size in px and one shared viewBox, so the layers stack 1:1. Earlier numbered films
(``ink-0`` to ``ink-31``, ``.svg`` / ``.pbm``, the names this tool writes) in OUT are removed
first; other files are left alone. OUT may not lie inside an atelier checkout. An image with transparency
needs ``--matte`` (the colour that shows through). Needs the ``potrace`` command.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

MAX_INKS = 32


class SeparateError(ValueError):
    pass


def kmeans_inks(pixels: np.ndarray, k: int, seed: int = 0, iters: int = 30, sample: int = 60000) -> np.ndarray:
    """Return k ink colours (k x 3, float) for an (N, 3) array of RGB pixels."""
    rng = np.random.default_rng(seed)
    pts = pixels[rng.choice(len(pixels), min(sample, len(pixels)), replace=False)].astype(float)
    cent = [pts[rng.integers(len(pts))]]  # k-means++ seeding
    for _ in range(1, k):
        d = np.min(((pts[:, None, :] - np.array(cent)[None]) ** 2).sum(2), axis=1)
        cent.append(pts[rng.choice(len(pts), p=d / d.sum())] if d.sum() > 0 else pts[rng.integers(len(pts))])
    cent = np.array(cent)
    for _ in range(iters):
        lab = np.argmin(((pts[:, None, :] - cent[None]) ** 2).sum(2), axis=1)
        new = np.array([pts[lab == i].mean(0) if np.any(lab == i) else cent[i] for i in range(k)])
        if np.allclose(new, cent, atol=0.5):
            break
        cent = new
    return cent


def flatten(img: Image.Image, matte: str | None = None) -> Image.Image:
    """RGB copy of ``img``. Transparency is composited onto ``matte``; without one it is an error,
    since converting would bring back whatever colour sits under alpha 0."""
    if "transparency" in img.info and img.mode != "P":
        # A tRNS key colour is stored at the file's sample depth (2, 4 or 16 bit), but Pillow
        # rescales the pixels, so matching the key after loading is unreliable. Refuse it.
        raise SeparateError(f"key-colour transparency in a {img.mode} image is not supported; "
                            "save the design with an alpha channel (RGBA) or flatten it first")
    if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:  # alpha, or a palette tRNS
        rgba = img.convert("RGBA")
        if np.asarray(rgba)[..., 3].min() < 255:
            if matte is None:
                raise SeparateError("the image has transparency: pass --matte HEX for the colour behind it")
            ground = Image.new("RGBA", rgba.size, matte)
            return Image.alpha_composite(ground, rgba).convert("RGB")
    return img.convert("RGB")


def _assign(px: np.ndarray, cent: np.ndarray) -> np.ndarray:
    lab = np.empty(len(px), dtype=np.int64)
    for s in range(0, len(px), 200000):  # chunked nearest-ink assignment
        lab[s:s + 200000] = np.argmin(((px[s:s + 200000, None, :] - cent[None]) ** 2).sum(2), axis=1)
    return lab


def label_inks(img: Image.Image, k: int, seed: int = 0, smooth: int = 3, matte: str | None = None):
    """Label each pixel with an ink index (0 = largest area).

    Returns the label map, the hex inks, and a report: area before and after smoothing and each
    ink's mean colour residual (RGB distance from its pixels to the ink)."""
    if not 1 <= k <= MAX_INKS:
        raise SeparateError(f"K must be between 1 and {MAX_INKS}")
    if smooth < 0:
        raise SeparateError("--smooth must be 0 or more")
    rgb = flatten(img, matte)
    w, h = rgb.size
    raw = np.asarray(rgb).reshape(-1, 3).astype(float)
    arr = np.asarray(rgb.filter(ImageFilter.MedianFilter(3))).reshape(-1, 3).astype(float)
    if len(np.unique(raw, axis=0)) < k:
        raise SeparateError(f"the image has fewer than {k} colours; lower K")
    cent = kmeans_inks(arr, k, seed=seed)
    lab = _assign(raw, cent)  # labels from the original pixels, so --smooth 0 keeps 1 px strokes
    for _ in range(k):  # an ink the sample missed: reseed it on the worst-fitting pixel
        empty = np.flatnonzero(np.bincount(lab, minlength=k) == 0)
        if not len(empty):
            break
        err = ((raw - cent[lab]) ** 2).sum(1)
        cent[empty[0]] = raw[int(np.argmax(err))]
        lab = _assign(raw, cent)
    if len(np.unique(cent.round(), axis=0)) < k or np.any(np.bincount(lab, minlength=k) == 0):
        raise SeparateError(f"could not find {k} distinct inks; lower K")
    order = np.argsort(-np.bincount(lab, minlength=k), kind="stable")
    remap = np.empty(k, dtype=np.int64)
    remap[order] = np.arange(k)
    lab = remap[lab]
    cent = cent[order]
    resid = [round(float(np.sqrt(((raw[lab == i] - cent[i]) ** 2).sum(1)).mean()), 1) if np.any(lab == i) else None
             for i in range(k)]
    lab = lab.reshape(h, w)
    before = np.bincount(lab.ravel(), minlength=k)
    if smooth > 1:
        lab = np.asarray(Image.fromarray(lab.astype(np.uint8)).filter(ImageFilter.ModeFilter(smooth))).astype(np.int64)
    after = np.bincount(lab.ravel(), minlength=k)
    hexes = ["#%02x%02x%02x" % tuple(int(round(c)) for c in cc) for cc in cent]
    warnings = []
    for i in range(k):
        if before[i] and after[i] == 0:
            warnings.append(f"ink {i} {hexes[i]} vanished in smoothing; try --smooth 0")
        elif before[i] and after[i] < 0.6 * before[i]:
            warnings.append(f"ink {i} {hexes[i]} lost {100 - 100 * after[i] // before[i]}% in smoothing; "
                            "fine strokes may be gone, try a smaller --smooth")
    report = {"area_before_smooth": before.tolist(), "residual": resid, "warnings": warnings}
    return lab, hexes, report


def parse_box(text: str) -> tuple[int, int, int, int]:
    try:
        vals = [int(v) for v in text.split(",")]
    except ValueError:
        raise SeparateError(f"box {text!r}: need four whole numbers x0,y0,x1,y1") from None
    if len(vals) != 4:
        raise SeparateError(f"box {text!r}: need four whole numbers x0,y0,x1,y1")
    return tuple(vals)


def check_boxes(boxes, w: int, h: int) -> None:
    for x0, y0, x1, y1 in boxes:
        if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
            raise SeparateError(f"box {x0},{y0},{x1},{y1} is not x0,y0,x1,y1 inside the {w}x{h} image "
                                "(corners, not x,y,width,height)")


def knock_out(lab: np.ndarray, boxes, ink: int, keep: list[int]) -> np.ndarray:
    """Inside each box (x0, y0, x1, y1, input px), turn every ink not in ``keep`` into ``ink``."""
    h, w = lab.shape
    check_boxes(boxes, w, h)
    lab = lab.copy()
    for x0, y0, x1, y1 in boxes:
        sub = lab[y0:y1, x0:x1]
        sub[~np.isin(sub, list(keep) + [ink])] = ink
    return lab


def _grow(mask: np.ndarray, px: int) -> np.ndarray:
    if px <= 0:
        return mask
    im = Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * px + 1))
    return np.asarray(im) > 0


def ink_masks(lab: np.ndarray, k: int, trap: int = 1) -> list[np.ndarray]:
    """One mask per ink. With ``trap``, each ink also spreads ``trap`` px under the inks stacked
    above it (higher index), never under the ones below."""
    return [(lab == i) | (_grow(lab == i, trap) & (lab > i)) for i in range(k)]


def _inside_checkout(path: Path) -> bool:
    p = path.resolve()
    for anc in [p, *p.parents]:
        if (anc / ".git").exists() and (anc / "atelier" / "__init__.py").exists():
            return True
    return False


def _body(svg_text: str) -> str:
    return svg_text[svg_text.index("<g"):svg_text.rindex("</g>") + 4]


def trace(lab: np.ndarray, hexes: list[str], out: Path, scale: int = 2, ground: int | None = 0,
          trap: int = 1) -> list[str]:
    """Trace every ink to ``OUT/ink-N.svg`` and stack them in ``OUT/art.svg``; returns the files."""
    if shutil.which("potrace") is None:
        raise SeparateError("the potrace command is not installed")
    if scale < 1:
        raise SeparateError("--scale must be 1 or more")
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():  # only the numbered films this tool writes
        m = re.fullmatch(r"ink-(0|[1-9][0-9]?)\.(svg|pbm)", old.name)
        if m and int(m.group(1)) < MAX_INKS:
            old.unlink()
    h, w = lab.shape
    vw, vh = w * scale, h * scale
    head = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}px" height="{h}px" viewBox="0 0 {vw} {vh}">'
    layers, files = [], []

    def one(i, colour, mask):
        img = Image.fromarray(np.where(mask, 0, 255).astype(np.uint8))  # potrace traces black
        big = img.resize((vw, vh), Image.BILINEAR).point(lambda v: 255 if v > 127 else 0).convert("1")
        pbm, svg = out / f"ink-{i}.pbm", out / f"ink-{i}.svg"
        big.save(pbm)
        subprocess.run(["potrace", "-s", "-t", "6", "-a", "1.0", "-O", "0.4", "--flat", "-C", colour,
                        "-o", str(svg), str(pbm)], check=True)
        pbm.unlink()
        body = f'<g id="ink-{i}">' + _body(svg.read_text()) + "</g>"
        svg.write_text(head + body + "</svg>\n")  # same size and viewBox as art.svg
        files.append(svg.name)
        return body

    for i, (colour, mask) in enumerate(zip(hexes, ink_masks(lab, len(hexes), trap))):
        if mask.any():  # the ground gets its own (trapped) film too, but is a rectangle in art.svg
            body = one(i, colour, mask)
            if i != ground:
                layers.append(body)
    rect = "" if ground is None else f'<rect width="{vw}" height="{vh}" fill="{hexes[ground]}"/>'
    (out / "art.svg").write_text(head + rect + "".join(layers) + "</svg>\n")
    return files + ["art.svg"]


def _index_list(text: str, k: int, what: str) -> list[int]:
    if not text:
        return []
    try:
        vals = [int(v) for v in text.split(",")]
    except ValueError:
        raise SeparateError(f"{what}: need ink numbers like 0,4") from None
    for v in vals:
        if not 0 <= v < k:
            raise SeparateError(f"{what}: ink {v} is not between 0 and {k - 1}")
    return vals


def _one_index(text: str, k: int, what: str) -> int:
    try:
        v = int(text)
    except ValueError:
        raise SeparateError(f"{what}: need one ink number") from None
    if not 0 <= v < k:
        raise SeparateError(f"{what}: ink {v} is not between 0 and {k - 1}")
    return v


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("k", type=int, help=f"number of inks, ground included (1 to {MAX_INKS})")
    ap.add_argument("out")
    ap.add_argument("--knock", action="extend", nargs="+", default=[],
                    help="boxes x0,y0,x1,y1 in input pixels to clear for a type reset (repeatable)")
    ap.add_argument("--knock-ink", default="", help="ink that fills a knocked-out box (default: the ground)")
    ap.add_argument("--keep", default="", help="inks left untouched inside knock boxes, e.g. 0,4")
    ap.add_argument("--smooth", type=int, default=3, help="mode filter size in px; 0 turns it off")
    ap.add_argument("--trap", type=int, default=1, help="px each ink spreads under the inks above it")
    ap.add_argument("--ground", default="0", help="ink number of the ground, or none (default 0)")
    ap.add_argument("--matte", default=None, help="colour behind transparent pixels, e.g. #0f1525")
    ap.add_argument("--scale", type=int, default=2, help="trace at this multiple of the input size")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    try:
        out = Path(a.out)
        if _inside_checkout(out.parent.resolve() / out.name):
            raise SeparateError("OUT is inside an atelier checkout; write generated designs elsewhere")
        if a.trap < 0:
            raise SeparateError("--trap must be 0 or more")
        img = Image.open(a.image)
        lab, hexes, report = label_inks(img, a.k, seed=a.seed, smooth=a.smooth, matte=a.matte)
        ground = None if a.ground == "none" else _one_index(a.ground, a.k, "--ground")
        knock_ink = (_one_index(a.knock_ink, a.k, "--knock-ink") if a.knock_ink
                     else (0 if ground is None else ground))
        keep = _index_list(a.keep, a.k, "--keep")
        boxes = [parse_box(b) for b in a.knock]
        lab = knock_out(lab, boxes, knock_ink, keep)
        files = trace(lab, hexes, out, scale=a.scale, ground=ground, trap=a.trap)
    except SeparateError as e:
        print(f"separate: {e}", file=sys.stderr)
        return 2
    info = {"size": list(img.size), "inks": hexes, "ground": ground,
            "area": [int((lab == i).sum()) for i in range(a.k)], **report,
            "boxes": [list(b) for b in boxes], "box_units": "input px", "knock_ink": knock_ink, "keep": keep,
            "scale": a.scale, "seed": a.seed, "smooth": a.smooth, "trap": a.trap, "files": files}
    (out / "inks.json").write_text(json.dumps(info, indent=1) + "\n")
    for line in report["warnings"]:
        print(f"separate: warning: {line}", file=sys.stderr)
    print(json.dumps({k: info[k] for k in ("inks", "area", "files")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
