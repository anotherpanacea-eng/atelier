"""Pass runner for one picture: seeds, --set, --through, ledger. The painter's own module."""
import argparse, hashlib, json, zlib
from pathlib import Path
import numpy as np
from PIL import Image

W, H = 2400, 1350


def _val(s):
    for f in (int, float):
        try:
            return f(s)
        except ValueError:
            pass
    return s


def digest(surf):
    return hashlib.sha256(np.ascontiguousarray(to_u8(surf)).tobytes()).hexdigest()[:16]


def to_u8(surf):
    return (np.clip(surf, 0, 1) * 255 + 0.5).astype(np.uint8)


def run(passes, plan=None):
    """passes: list of (name, fn, defaults). fn(surf, rng, params, ctx) -> surf."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", action="append", default=[])
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--through")
    ap.add_argument("--out", default="picture.png")
    a = ap.parse_args()
    pic_seed, pass_seeds, sets = 1, {}, {}
    for s in a.seed:
        if "=" in s:
            k, v = s.split("=", 1); pass_seeds[k] = int(v)
        else:
            pic_seed = int(s)
    for s in a.set:
        k, v = s.split("=", 1); n, key = k.split(".", 1)
        sets.setdefault(n, {})[key] = _val(v)

    def seed_for(name):
        if name in pass_seeds:
            return pass_seeds[name]
        ss = np.random.SeedSequence([pic_seed, zlib.crc32(name.encode())])
        return int(ss.generate_state(1)[0])

    ledger = {"picture_seed": pic_seed, "passes": []}
    ctx = {}
    s = seed_for("plan")
    if plan:
        plan(np.random.default_rng(s), ctx)
    ledger["passes"].append({"name": "plan", "seed": s})
    surf = np.ones((H, W, 3), np.float64)
    for name, fn, defaults in passes:
        params = dict(defaults); params.update(sets.get(name, {}))
        s = seed_for(name)
        surf = fn(surf, np.random.default_rng(s), params, ctx)
        ledger["passes"].append({"name": name, "seed": s, "params": params, "digest": digest(surf)})
        if a.through == name:
            break
    out = Path(a.out)
    Image.fromarray(to_u8(surf)).save(out)
    out.with_suffix(".passes.json").write_text(json.dumps(ledger, indent=1))
