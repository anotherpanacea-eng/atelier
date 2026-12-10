"""Legibility probe: does a revision change what readers can SEE in a space, or where they can GO?

Three questions, asked of one picture at a time by a reader who never sees the other versions:

- **first look**: the one place the eye goes first;
- **far wall**: point to the farthest wall you can see;
- **route**: start at a given place (say, the lowest staircase) and trace where you would walk.

The painter's script writes ground truth beside each pull, in a labels folder:

- ``far.png``: 255 where the farthest wall is visible;
- ``walk.png``: 255 where a walkable surface is visible AND reachable from the start, 120 where a
  surface is walkable but cut off (across a drop, behind a rail);
- ``depth.png`` (optional): 0 near to 255 far.

Then:

    python -m atelier.method.probe pack READERS_DIR a.png b.png c.png --per-plate 3
        one folder per blind reader (plate.png, a gridded copy for coordinates), KEY.json and
        PROMPT.md, the questions to paste for each reader (a person or a model)
    python -m atelier.method.probe page SELFTEST.html a.png b.png c.png
        one self-contained page for a person: plates in a shuffled order, the three questions by
        clicking, answers exported as JSON in the same shape
    python -m atelier.method.probe score ANSWERS.json KEY.json --labels LABELS_ROOT [--base BASE.png]
        scores every answer against labels; LABELS_ROOT/<plate stem>/ holds each plate's labels
        (or LABELS_ROOT/labels_<suffix>/ for a plate named arm_<suffix>.png); --base marks the
        pixels each plate changed against the first state, so the score can say whether the eye
        and the route went to the revision

An answer is ``{"first_look": [x, y], "far_wall": [x, y], "route": [[x, y], ...]}`` with x and y as
shares of width and height from the top-left corner. Prior art: an isovist (Benedikt, 1979) is
what can be seen from a place, an axial line (Hillier and Hanson, 1984) is where one can move; the
two questions ask a reader for each, on a picture instead of a plan. The numbers describe readers;
they are never targets for the painter.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import random
import secrets
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

PROMPT = """You are a blind reader in a picture-legibility test. Look at ONE picture of a space.
Read only plate.png (judge from it) and plate_grid.png (the same picture with a 10% grid, only for
reading coordinates). Coordinates are x and y as shares 0..1 of width and height, from the TOP-LEFT.

Q0 "First look": the one place your eye goes first.
Q1 "Point to the far wall": one point on the farthest wall you can see in this space.
Q2 "Trace where you'd walk": start at {start}, then go as far into the space as you could actually
walk (stairs, floors, landings, bridges, galleries), never through the air or across a drop.
Give 4 to 14 points in order.

Reply with ONLY this JSON:
{{"first_look": [x, y], "far_wall": [x, y], "route": [[x, y], ...], "route_end": "where you stop
and why, one sentence", "note": "one sentence: what helped or hindered"}}
"""


# ---------------------------------------------------------------- labels and scoring
def load_labels(folder):
    folder = Path(folder)
    far = np.asarray(Image.open(folder / "far.png").convert("L")) > 127
    walk = np.asarray(Image.open(folder / "walk.png").convert("L"))
    depth_path = folder / "depth.png"
    depth = np.asarray(Image.open(depth_path).convert("L")) / 255.0 if depth_path.exists() else None
    if far.shape != walk.shape:
        raise ValueError(f"{folder}: far.png and walk.png differ in size")
    return {"far": far, "walk": walk, "depth": depth}


def changed_region(base, plate):
    """Pixels where ``plate`` differs from the first state ``base`` (paths or arrays)."""
    a = np.asarray(Image.open(base).convert("RGB") if not isinstance(base, np.ndarray) else base).astype(int)
    b = np.asarray(Image.open(plate).convert("RGB") if not isinstance(plate, np.ndarray) else plate).astype(int)
    if a.shape != b.shape:
        raise ValueError("base and plate differ in size: the camera must stay fixed")
    diff = np.abs(a - b)
    return (diff.sum(axis=-1) if diff.ndim == 3 else diff) > 0


def _near(mask, tol):
    """Mask grown by ``tol`` pixels, so a point that lands just off a thin surface still counts."""
    if tol <= 0 or not mask.any():
        return mask
    return ndimage.distance_transform_edt(~mask) <= tol


def _px(point, shape):
    h, w = shape
    x, y = float(point[0]), float(point[1])
    return min(w - 1, max(0, int(round(x * w)))), min(h - 1, max(0, int(round(y * h))))


def _samples(route, shape, step=4.0):
    """Pixel samples every ``step`` pixels along the polyline."""
    pts = [np.array(_px(p, shape), float) for p in route]
    out = [pts[0]] if pts else []
    for p, q in zip(pts[:-1], pts[1:]):
        n = max(1, int(np.hypot(*(q - p)) / step))
        out += [p + (q - p) * t for t in np.linspace(0, 1, n + 1)[1:]]
    return [(int(round(x)), int(round(y))) for x, y in out]


def score(answer, labels, changed=None, tol_share=0.012):
    """Score one reader's answer against one plate's labels.

    far_hit: the far-wall point lands on visible far wall (within the tolerance).
    first_on: where the first look lands: "changed" (on the revision), "far", "walk" or "other".
    walk_share / reach_share: shares of the route on any walkable surface / on reachable ones.
    longest_gap: longest stretch of the route, in pixels, off every walkable surface (a reader who
        walks across a drop shows up here).
    end_reachable: the route ends on a surface that can really be reached from the start.
    end_depth: depth at the end of the route, when depth is labelled.
    used_change: share of the route on walkable surface the revision added (needs ``changed``).
    """
    far, walk, depth = labels["far"], labels["walk"], labels["depth"]
    shape = far.shape
    tol = max(1.0, tol_share * float(np.hypot(*shape)))
    near_far, near_walk, near_reach = _near(far, tol), _near(walk > 0, tol), _near(walk == 255, tol)
    near_changed = _near(changed, tol) if changed is not None else None
    out = {}
    if answer.get("far_wall") is not None:
        x, y = _px(answer["far_wall"], shape)
        out["far_hit"] = bool(near_far[y, x])
    if answer.get("first_look") is not None:
        x, y = _px(answer["first_look"], shape)
        if near_changed is not None and near_changed[y, x]:
            out["first_on"] = "changed"
        else:
            out["first_on"] = "far" if near_far[y, x] else "walk" if near_walk[y, x] else "other"
    route = answer.get("route") or []
    if len(route) >= 2:
        s = _samples(route, shape)
        on_walk = np.array([near_walk[y, x] for x, y in s])
        on_reach = np.array([near_reach[y, x] for x, y in s])
        out["walk_share"] = round(float(on_walk.mean()), 3)
        out["reach_share"] = round(float(on_reach.mean()), 3)
        run = best = 0
        for v in on_walk:
            run = 0 if v else run + 1
            best = max(best, run)
        out["longest_gap"] = int(best * 4)
        ex, ey = s[-1]
        out["end_reachable"] = bool(near_reach[ey, ex])
        if depth is not None:
            out["end_depth"] = round(float(depth[ey, ex]), 3)
        if near_changed is not None:
            new_walk = near_changed & near_walk
            out["used_change"] = round(float(np.mean([new_walk[y, x] for x, y in s])), 3)
    return out


def labels_for(root, plate):
    """LABELS_ROOT/<stem>/ or, for arm_<x>.png, LABELS_ROOT/labels_<x>/."""
    root, stem = Path(root), Path(plate).stem
    for name in (stem, "labels_" + stem.split("arm_", 1)[-1]):
        if (root / name / "far.png").exists():
            return root / name
    raise FileNotFoundError(f"no labels for {plate} under {root}")


def summarize(rows):
    """Per-plate means of the scored answers: rows are (plate, score dict)."""
    by = {}
    for plate, s in rows:
        by.setdefault(plate, []).append(s)
    table = {}
    for plate, scores in sorted(by.items()):
        t = {"readers": len(scores)}
        for key in ("far_hit", "end_reachable", "walk_share", "reach_share", "longest_gap", "end_depth", "used_change"):
            vals = [float(s[key]) for s in scores if key in s]
            if vals:
                t[key] = round(float(np.mean(vals)), 3)
        firsts = [s["first_on"] for s in scores if "first_on" in s]
        if firsts:
            t["first_on"] = {k: firsts.count(k) for k in sorted(set(firsts))}
        table[plate] = t
    return table


# ---------------------------------------------------------------- reader packs and the self-test page
def _grid(im):
    g = im.copy()
    dr = ImageDraw.Draw(g)
    for t in range(1, 10):
        x, y = int(im.width * t / 10), int(im.height * t / 10)
        dr.line([(x, 0), (x, im.height)], fill=(220, 0, 0), width=1)
        dr.line([(0, y), (im.width, y)], fill=(220, 0, 0), width=1)
        dr.text((x + 3, 3), f"{t / 10:.1f}", fill=(220, 0, 0))
        dr.text((3, y + 3), f"{t / 10:.1f}", fill=(220, 0, 0))
    return g


def pack(out_dir, plates, per_plate=3, seed=None, start="the lowest staircase", max_width=1200):
    """Write one folder per blind reader, shuffled, plus KEY.json and PROMPT.md. Returns the key."""
    seed = secrets.randbelow(10**9) if seed is None else seed
    jobs = [(str(p), i) for p in plates for i in range(per_plate)]
    random.Random(seed).shuffle(jobs)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    key = {"seed": seed, "readers": {}}
    for n, (plate, copy) in enumerate(jobs):
        folder = out / f"r{n:02d}"
        folder.mkdir(exist_ok=True)
        im = Image.open(plate).convert("RGB")
        if im.width > max_width:
            im = im.resize((max_width, round(im.height * max_width / im.width)), Image.LANCZOS)
        im.save(folder / "plate.png")
        _grid(im).save(folder / "plate_grid.png")
        key["readers"][folder.name] = {"plate": plate, "copy": copy}
    (out / "KEY.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    (out / "PROMPT.md").write_text(PROMPT.format(start=start), encoding="utf-8")
    return key


PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Legibility probe</title>
<style>
/* VOICE calm print room. IDEA a proof on the bench. PICTURE the plate itself, as large as fits.
   COLOUR ink-black ground, paper white, one red for your own marks. TYPE system sans. LAYOUT one line
   of instruction above the plate. */
:root{color-scheme:dark}*{box-sizing:border-box;min-width:0}
body{margin:0;background:#141416;color:#eee;font:16px/1.5 system-ui,sans-serif;height:100vh;display:flex;flex-direction:column}
#bar{padding:10px 14px;display:flex;gap:12px;align-items:center;flex-wrap:wrap;min-height:58px}
#q{font-weight:600}button{font:inherit;min-height:44px;padding:6px 14px;border-radius:6px;border:1px solid #666;
background:#2a2a30;color:#eee;cursor:pointer}button:focus-visible{outline:2px solid #e44;outline-offset:2px}
#wrap{flex:1;min-height:0;display:flex;justify-content:center;align-items:flex-start;padding-bottom:8px}
canvas{max-width:100%;max-height:100%;cursor:crosshair}
#intro{max-width:640px;margin:8vh auto;padding:0 18px}#intro h1{font-size:34px;line-height:1.1;margin:0 0 12px}
textarea{width:min(95%,900px);height:40vh;background:#0c0c0e;color:#ddd;font:13px/1.4 ui-monospace,monospace}
</style></head><body>
<div id="intro"><h1>Point, then walk</h1>
<p>You will see __N__ versions of one picture, one at a time, in a shuffled order. For each, answer three
questions by clicking: where your eye goes first, the farthest wall you can see, and the route you would walk
from __START_TEXT__. Answer fast; the page times each answer.</p><p>At the end, copy the answers back to Claude.</p>
<button id="go">Start</button></div>
<div id="bar" hidden><span id="n"></span><span id="q"></span><button id="undo">Undo point</button>
<button id="done">Done with route</button></div><div id="wrap"><canvas id="c" hidden></canvas></div>
<script>{
const PLATES=__PLATES__, START=__START__;
const Q=["First look: click the one place your eye goes first.","Far wall: click the farthest wall you can see.",
 "Route: from "+START+", click where you'd walk, point by point. Press Done where you'd stop."];
const order=PLATES.map((_,i)=>i).sort(()=>Math.random()-0.5);let k=0,step=0,ans=[],cur,t0;const img=new Image();
const c=document.getElementById('c'),x=c.getContext('2d'),$=id=>document.getElementById(id);
function save(){try{localStorage.setItem('probe-answers',JSON.stringify(ans));}catch(e){}}
function show(){if(k>=order.length)return finish();const p=PLATES[order[k]];cur={plate:p.code,route:[],ms:{}};
 step=0;img.onload=()=>{c.width=img.width;c.height=img.height;draw();t0=performance.now();};img.src=p.src;label();}
function label(){$('n').textContent=`Plate ${k+1} of ${order.length}`;$('q').textContent=Q[step];
 $('done').hidden=step!=2;$('undo').hidden=step!=2;}
function draw(){x.drawImage(img,0,0);x.strokeStyle='#e33';x.lineWidth=Math.max(2,img.width/300);x.beginPath();
 cur.route.forEach((p,i)=>{const X=p[0]*img.width,Y=p[1]*img.height;i?x.lineTo(X,Y):x.moveTo(X,Y);});x.stroke();}
c.onclick=e=>{const r=c.getBoundingClientRect(),p=[+((e.clientX-r.left)/r.width).toFixed(4),+((e.clientY-r.top)/r.height).toFixed(4)];
 const ms=Math.round(performance.now()-t0);
 if(step==0){cur.first_look=p;cur.ms.first_look=ms;step=1;t0=performance.now();}
 else if(step==1){cur.far_wall=p;cur.ms.far_wall=ms;step=2;t0=performance.now();}
 else{cur.route.push(p);draw();}label();};
$('undo').onclick=()=>{cur.route.pop();draw();};
$('done').onclick=()=>{if(cur.route.length<2)return;cur.ms.route=Math.round(performance.now()-t0);
 ans.push(cur);save();k++;show();};
$('go').onclick=()=>{$('intro').hidden=true;$('bar').hidden=false;c.hidden=false;show();};
function finish(){const out=JSON.stringify({answers:ans,order:order.map(i=>PLATES[i].code)},null,1);
 $('bar').innerHTML='<b>Done. Copy these answers and paste them to Claude.</b> <button id="cp">Copy</button> <span id="ok"></span>';
 const t=document.createElement('textarea');t.readOnly=true;t.value=out;$('wrap').replaceChildren(t);
 $('cp').onclick=async()=>{try{await navigator.clipboard.writeText(out);$('ok').textContent='Copied.';}
 catch(e){t.select();$('ok').textContent='Select all and copy.';}};}
}</script></body></html>"""


def page(out_html, plates, start="the lowest staircase", max_width=1400, quality=88, seed=None):
    """Write a self-contained self-test page. Plates get neutral codes (P1, P2, ...) in a shuffled
    order; the key goes to KEY.json beside the page, never into it."""
    seed = secrets.randbelow(10**9) if seed is None else seed
    plates = [str(p) for p in plates]
    codes = list(range(1, len(plates) + 1))
    random.Random(seed).shuffle(codes)
    entries, key = [], {"seed": seed, "plates": {}}
    for plate, n in zip(plates, codes):
        im = Image.open(plate).convert("RGB")
        if im.width > max_width:
            im = im.resize((max_width, round(im.height * max_width / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality)
        entries.append({"code": f"P{n}", "src": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()})
        key["plates"][f"P{n}"] = plate
    entries.sort(key=lambda e: e["code"])
    html = (PAGE.replace("__PLATES__", json.dumps(entries)).replace("__START__", json.dumps(start))
            .replace("__START_TEXT__", start.replace("<", "&lt;")).replace("__N__", str(len(entries))))
    out = Path(out_html)
    out.write_text(html, encoding="utf-8")
    (out.parent / "KEY.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    return key


def _answers(path):
    """Answers as {id: answer}: a reader pack's {"r00": {...}} or the page's {"answers": [...]}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("answers"), list):
        return {a["plate"]: a for a in data["answers"]}
    return data


def _plate_of(key, reader):
    if "readers" in key and reader in key["readers"]:
        return key["readers"][reader]["plate"]
    if "plates" in key and reader in key["plates"]:
        return key["plates"][reader]
    raise KeyError(f"{reader} is not in the key")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack")
    p.add_argument("out_dir")
    p.add_argument("plates", nargs="+")
    p.add_argument("--per-plate", type=int, default=3)
    p.add_argument("--seed", type=int)
    p.add_argument("--start", default="the lowest staircase")
    g = sub.add_parser("page")
    g.add_argument("out_html")
    g.add_argument("plates", nargs="+")
    g.add_argument("--start", default="the lowest staircase")
    g.add_argument("--seed", type=int)
    s = sub.add_parser("score")
    s.add_argument("answers")
    s.add_argument("key")
    s.add_argument("--labels", required=True)
    s.add_argument("--base", help="the first state, to mark what each plate changed")
    a = ap.parse_args(argv)
    if a.cmd == "pack":
        key = pack(a.out_dir, a.plates, a.per_plate, a.seed, a.start)
        print(f"{len(key['readers'])} readers, seed {key['seed']}")
    elif a.cmd == "page":
        key = page(a.out_html, a.plates, a.start, seed=a.seed)
        print(f"{len(key['plates'])} plates, seed {key['seed']}; key beside the page")
    else:
        key = json.loads(Path(a.key).read_text(encoding="utf-8"))
        rows = []
        for reader, answer in sorted(_answers(a.answers).items()):
            try:
                plate = _plate_of(key, reader)
            except KeyError:
                print(reader, "not in the key, skipped")
                continue
            changed = changed_region(a.base, plate) if a.base else None
            result = score(answer, load_labels(labels_for(a.labels, plate)), changed)
            rows.append((Path(plate).stem, result))
            print(reader, Path(plate).stem, json.dumps(result))
        print(json.dumps(summarize(rows), indent=1))


if __name__ == "__main__":
    main()
