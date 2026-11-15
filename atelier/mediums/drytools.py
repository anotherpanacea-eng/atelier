"""
drytools.py -- a dry-media toolkit for scenes built with builders/scene_kit.py. numpy / scipy / Pillow only.

A plate is drawn with three to five dry tools, chosen by rule from what the scene contains.

  TOOLS      nine mark-making tools. Each has its own stroke shape, pressure curve along the stroke,
             answer to the card's tooth, and way of sitting on what is already there:
               soft_pastel    broad, soft; drags off toward the stroke's end; fills the tooth; covers.
               pastel_pencil  narrow, firmer, even pressure; partly fills; covers; stops where told.
               colour_pencil  a hair line, flicked at both ends; touches only the peaks of the tooth;
                              thin, so it builds by going over (a glaze); leaves a little wax.
               charcoal       broad, crumbles from a heavy start; a near-black with the place's stick
                              rubbed into it (tinted charcoal), blacker the darker the place; then
                              smudged into one dark, and it can be lifted.
               graphite       narrow, thin grey; flattens the tooth and leaves a sheen.
               conte          a hard square stick: square ends, crisp sides, grainy; earth colours only.
               oil_pastel     wax: fills everything, covers, and resists what is drawn over it.
               scraper        invented: cuts through later layers to the wax underneath (sgraffito),
                              or to the card where there is no wax. Not held up by the tooth.
               glim           invented stick: a pressed pale core and a dust of the same colour that
                              settles in the valleys of the tooth round it. For a lamp's head.
  ToolSheet  pastel.py's sheet and tooth, with three more layers: wax (resist), what lies under the
             wax, and sheen.
  classify   the layout's regions by kind: sky, lit, night mass, hard (man-made), wood, metal,
             foliage, water, waxy. A scene can say (S.hints, tag()); the rest is read from the layout by rule.
  choose     the rule-based chooser: from the kinds' areas, the single marks and the brief, three to
             five tools, with the reason for each.
  render     her hand, as scene_kit.render, with each stroke made by the tool chosen for its place.
  run        the command line, as scene_kit.run, and a record of the choice in the json.

scene_kit.py and pastel.py are imported, not edited.
"""
from collections.abc import Mapping, Sequence
import os
import sys
import json
import time
import numpy as np
from scipy import ndimage as ndi
from PIL import Image

from atelier.mediums.pastel import load_profile, rgb2lab, lab2rgb, Sheet, stick_box3, slow_field
from atelier.builders.scene_kit import reach_ids, layout_image, measures, details_sheet, lch
from atelier.builders.scene_regions import _selected_parts, _visible_parts

HERE = os.path.dirname(os.path.abspath(__file__))

# ----------------------------------------------------------------------------- the tools
# width / length: multiples of the place's stroke.  density: strokes per stroke-area, as a multiple.
# press: multiple of the layer's pressure.  soft: how gradually the tooth takes it (None = the card's).
# opacity: multiple.  resisted: how much wax under it keeps it off.  wax: how much wax it leaves.
# sheen: how much it polishes.  palette: box (her sticks) / conte / charcoal / graphite.
TOOLS = {
    "soft_pastel":   dict(width=1.0, length=1.0, density=1.0, blunt=None, curve="drag", press=1.0, soft=None, opacity=1.0,
                          resisted=0.75, wax=0.0, sheen=0.0, palette="box", streak=1.0),
    "pastel_pencil": dict(width=0.5, length=0.8, density=2.0, blunt=5, curve="even", press=0.92, soft=0.07, opacity=0.97,
                          resisted=0.8, wax=0.0, sheen=0.0, palette="box", streak=0.6),
    "colour_pencil": dict(width=0.3, length=1.25, density=3.0, blunt=2, curve="flick", press=0.72, soft=0.12, opacity=0.6,
                          resisted=0.45, wax=0.15, sheen=0.0, palette="box", streak=0.3),
    "charcoal":      dict(width=1.5, length=1.1, density=1.2, blunt=3, curve="crumble", press=1.12, soft=0.16, opacity=1.0,
                          resisted=0.9, wax=0.0, sheen=0.0, palette="charcoal", streak=1.6),
    "graphite":      dict(width=0.4, length=1.1, density=2.4, blunt=3, curve="belly", press=0.8, soft=0.08, opacity=0.5,
                          resisted=0.6, wax=0.0, sheen=1.0, palette="graphite", streak=0.4),
    "conte":         dict(width=0.8, length=0.9, density=1.2, blunt=16, curve="flat", press=1.0, soft=0.09, opacity=0.97,
                          resisted=0.8, wax=0.0, sheen=0.0, palette="conte", streak=1.2),
    "oil_pastel":    dict(width=1.1, length=1.0, density=1.0, blunt=6, curve="lean", press=1.25, soft=0.30, opacity=1.0,
                          resisted=0.0, wax=1.0, sheen=0.0, palette="any", streak=0.5),
    "scraper":       dict(width=0.7, length=1.0, density=1.0, blunt=3, curve="flat", press=1.0, soft=None, opacity=1.0,
                          resisted=0.0, wax=0.0, sheen=0.0, palette="none", streak=0.0),
    "glim":          dict(width=1.0, length=1.0, density=1.0, blunt=8, curve="flat", press=1.2, soft=0.3, opacity=1.0,
                          resisted=0.3, wax=0.0, sheen=0.0, palette="any", streak=0.0),
}
ORDER = list(TOOLS)
CHARCOAL = lab2rgb(lch(6.0, 3.0, 285))
CONTE_LAB = np.stack([lch(*c) for c in (                       # sanguine, bistre, sepia, ochre, cream, black-brown
    (30, 34, 40), (42, 44, 44), (55, 46, 50), (68, 40, 58),    # sanguine, dark to light
    (22, 16, 60), (34, 22, 66), (48, 26, 72),                  # bistre
    (14, 8, 50), (9, 5, 40),                                   # sepia, black-brown
    (58, 44, 78), (72, 44, 84), (84, 28, 90), (92, 12, 95))])  # ochres and cream
CONTE_RGB = lab2rgb(CONTE_LAB)


def curve(name, t, lift):
    """Pressure along the stroke (t = 0 at its start, 1 at its end)."""
    t = np.clip(t, 0, 1)
    if name == "drag":
        return 1 - lift * t
    if name == "even":
        return 0.9 + 0.1 * np.sin(np.pi * t)
    if name == "flick":
        return np.sin(np.pi * t) ** 0.6 * 0.8 + 0.2
    if name == "crumble":
        return 1 - 0.25 * t * t
    if name == "belly":
        return 0.65 + 0.35 * np.sin(np.pi * t)
    if name == "lean":
        return 1 + 0.08 * t
    return np.ones_like(t)


class ToolSheet(Sheet):
    """The card: pastel.py's tooth and colour, and what the other tools need to know of it."""

    def __init__(self, H, W, P, u, rng):
        super().__init__(H, W, P, u, rng)
        self.paper = np.array(P["paper"]["color"], np.float64)
        self.wax = np.zeros((H, W))                 # how much wax lies here (resist)
        self.under = np.empty((H, W, 3))            # the colour of that wax
        self.under[:] = self.paper
        self.sheen = np.zeros((H, W))
        self.count = {k: 0 for k in TOOLS}

    def mark(self, tool, cx, cy, ang, ha, hb, w, col, press, curv, phase, opacity, lift=0.25, streak=0.18, blunt=4,
             ids=None, firm=None, r=0):
        """One mark with a tool: from -ha to +hb along `ang` through (cx, cy), w wide (already the tool's width)."""
        T = TOOLS[tool]
        c, s = np.cos(ang), np.sin(ang)
        rad = max(ha, hb) + w + 2
        x0, x1 = max(int(cx - rad), 0), min(int(cx + rad) + 1, self.W)
        y0, y1 = max(int(cy - rad), 0), min(int(cy + rad) + 1, self.H)
        if x1 <= x0 or y1 <= y0:
            return
        dx = np.arange(x0, x1)[None, :] - cx
        dy = np.arange(y0, y1)[:, None] - cy
        uu = dx * c + dy * s
        vv = -dx * s + dy * c - curv * uu * uu
        t = (uu + ha) / max(ha + hb, 1e-6)
        bl = T["blunt"] or blunt
        hw = 0.5 * w * np.sqrt(np.clip(1 - np.abs(2 * t - 1) ** bl, 0, 1))
        edge = np.where(hw > 0, np.clip(hw - np.abs(vv) + 0.5, 0, 1), 0.0)
        if firm is not None:
            fm = firm[y0:y1, x0:x1]
            if fm.any():   # no mark crosses a firm edge, from either side
                edge = edge * ((ids[y0:y1, x0:x1] == r) | ~(fm | bool(firm[int(np.clip(cy, 0, self.H - 1)), int(np.clip(cx, 0, self.W - 1))])))
        if not edge.any():
            return
        sl = (slice(y0, y1), slice(x0, x1))
        st = self.streak[((vv + phase) * 1.7).astype(np.int64) % 4096]
        self.count[tool] += 1
        self.n += 1
        if tool == "scraper":
            a = edge * (0.82 + 0.18 * st) * opacity          # a blade: the tooth does not hold it up
            wx = np.clip(self.wax[sl] * 1.6, 0, 1)
            tgt = wx[..., None] * self.under[sl] + (1 - wx[..., None]) * (0.55 * self.paper + 0.45 * self.rgb[sl])
            self.rgb[sl] += a[..., None] * (tgt - self.rgb[sl])
            return
        p = press * T["press"] * curve(T["curve"], t, lift) * (1 + T["streak"] * streak * st)
        cov = np.clip((self.g[sl] - (1 - p)) / (T["soft"] or self.soft) + 0.5, 0, 1)
        a = edge * cov * min(opacity * T["opacity"], 1.0)
        if T["resisted"]:
            a = a * (1 - T["resisted"] * self.wax[sl])
        a3 = a[..., None]
        self.rgb[sl] += a3 * (col - self.rgb[sl])
        self.bare[sl] *= 1 - a
        if T["wax"]:
            wa = a * T["wax"]
            if T["wax"] >= 1.0:
                self.under[sl] += a3 * (col - self.under[sl])
            self.wax[sl] = np.maximum(self.wax[sl], wa)
        if T["sheen"]:
            self.sheen[sl] = np.clip(self.sheen[sl] + 0.5 * a * T["sheen"], 0, 1)

    def glim(self, cx, cy, ang, hl, w, col, phase):
        """The invented stick: a pressed core, and its dust in the valleys round it."""
        halo = False
        before = self.count["glim"]
        r = 2.4 * max(hl, 0.5 * w) + 6
        x0, x1 = max(int(cx - 3 * r), 0), min(int(cx + 3 * r) + 1, self.W)
        y0, y1 = max(int(cy - 3 * r), 0), min(int(cy + 3 * r) + 1, self.H)
        if x1 > x0 and y1 > y0:
            sl = (slice(y0, y1), slice(x0, x1))
            d2 = (np.arange(x0, x1)[None, :] - cx) ** 2 + (np.arange(y0, y1)[:, None] - cy) ** 2
            a = 0.5 * np.exp(-d2 / (2 * r * r)) * np.clip(1.25 - 1.5 * self.g[sl], 0, 1) * (1 - 0.3 * self.wax[sl])
            self.rgb[sl] += a[..., None] * (col - self.rgb[sl])
            halo = bool(a.any())
        self.mark("glim", cx, cy, ang, hl, hl, w, col, 1.0, 0.0, phase, 1.0, lift=0.0, blunt=8)
        if halo and self.count["glim"] == before:
            self.count["glim"] += 1
            self.n += 1

    def smudge(self, mask, sigma, k=0.8):
        """Rub with a finger or a stump inside `mask`: the marks run together; nothing crosses its edge."""
        m = mask.astype(np.float64)
        ys, xs = np.where(mask)
        if len(ys) == 0:
            return
        pad = int(3 * sigma) + 2
        y0, y1, x0, x1 = max(ys.min() - pad, 0), min(ys.max() + pad + 1, self.H), max(xs.min() - pad, 0), min(xs.max() + pad + 1, self.W)
        sl = (slice(y0, y1), slice(x0, x1))
        mm = m[sl]
        den = ndi.gaussian_filter(mm, sigma) + 1e-6
        for ch in range(3):
            b = ndi.gaussian_filter(self.rgb[sl][..., ch] * mm, sigma) / den
            self.rgb[sl][..., ch] += k * mm * (b - self.rgb[sl][..., ch])

    def lift(self, amount):
        """Lift with a putty rubber: `amount` (0..1 per place) of what is there comes off the peaks, back to the card."""
        a = np.clip(amount, 0, 1) * np.clip(0.4 + 0.9 * self.g, 0, 1)
        self.rgb += a[..., None] * (self.paper - self.rgb)

    def finish(self, relief):
        flat = 1 - 0.8 * self.sheen                                   # graphite flattens the tooth
        img = self.rgb * (1 + relief * flat * (self.g - 0.5))[..., None]
        if self.sheen.any():                                          # and gives back a little cool light
            img = img + (0.16 * self.sheen)[..., None] * (np.array([0.80, 0.84, 0.90]) - img)
        return np.clip(img, 0, 1)


# ----------------------------------------------------------------------------- reading the layout
KINDS = ["sky", "lit", "night", "hard", "wood", "metal", "foliage", "water", "waxy"]
KI = {k: i for i, k in enumerate(KINDS)}


def classify(S, hints=None):
    """Which kind each place is. `hints`: {kind: mask} from the scene; the rest by rule:
    a firm-edged thing is man-made (wood if it is warm and coloured); a small-stroked green thing is
    foliage; what is left is a night mass if it is dark and lit if it is not."""
    L = S.want[..., 0]
    C = np.hypot(S.want[..., 1], S.want[..., 2])
    h = np.degrees(np.arctan2(S.want[..., 2], S.want[..., 1])) % 360
    k = np.where(L < 22, KI["night"], KI["lit"]).astype(np.uint8)
    k[(S.size == 3) & (h > 95) & (h < 215) & (C > 9) & ~S.firm] = KI["foliage"]
    k[S.firm] = KI["hard"]
    k[S.firm & (h > 25) & (h < 95) & (C > 18) & (L > 26)] = KI["wood"]
    for name, m in (hints or {}).items():
        k[m] = KI[name]
    kind_of = getattr(S, "kind_of", None)      # a scene can name the kind of a thing by its id
    if kind_of:
        lut = np.full(int(S.ids.max()) + 1, 255, np.uint8)
        for i, name in kind_of.items():
            if i <= S.ids.max():
                lut[i] = KI[name]
        kk = lut[S.ids]
        k[kk != 255] = kk[kk != 255]
    return k


def tag(S, kind, *ids):
    """Say what kind of thing an id is (the scene knows better than the rules)."""
    if not hasattr(S, "kind_of"):
        S.kind_of = {}
    for i in ids:
        if i is not None:
            S.kind_of[int(i)] = kind


def dab_kinds(S):
    """The single marks by kind: light (a small light or a glint), lamp (a lamp's head), line (a thin
    drawn line), trunk (a broad dark), leaf (the rest)."""
    out = []
    for d in S.dabs:
        hl, w, L = d[4], d[5], d[6]
        if L >= 90 and w >= 20 and d[0] >= 8:
            out.append("lamp")
        elif L >= 70 and w <= 24 and 2 * hl <= 120:
            out.append("light")
        elif w <= 3.8 and 2 * hl >= 2.5 * w:
            out.append("line")
        elif w >= 5 and L <= 14 and 2 * hl >= 2.5 * w:
            out.append("trunk")
        else:
            out.append("leaf")
    return out


# ----------------------------------------------------------------------------- the chooser
def choose(S, kinds, brief=None, most=5):
    """Three to five tools for a plate, by rule, each with its reason.
    brief: words from the brief that the layout cannot show ("night", "wet", "glints", "metal", "haze")."""
    brief = set(brief or ())
    area = {k: float((kinds == i).mean()) for k, i in KI.items()}
    dk = dab_kinds(S)
    n = {k: dk.count(k) for k in ("light", "lamp", "line", "trunk", "leaf")}
    cand = []   # (score, [tools], reason)
    open_ = area["sky"] + area["lit"] + area["water"]
    cand.append((9.0, ["soft_pastel"], "soft pastel for the sky and whatever is lit (%.0f%% of the sheet is sky, lit ground or water): "
                 "it covers, fills the tooth and carries the strong colour" % (100 * open_)))
    if area["night"] >= 0.12 or n["trunk"] >= 40:
        cand.append((2.0 * area["night"] + min(n["trunk"] / 400.0, 0.5) + (0.3 if "night" in brief else 0),
                     ["charcoal"], "charcoal for the night masses (%.0f%% of the sheet is unlit dark, %d broad dark marks): laid by value, "
                     "smudged to one quiet dark, with thin colour over it" % (100 * area["night"], n["trunk"])))
    hard = area["hard"] + area["wood"] + area["metal"]
    if hard >= 0.03 or n["line"] >= 40:
        cand.append((3.0 * hard + min(n["line"] / 400.0, 0.6), ["colour_pencil"],
                     "coloured pencil for man-made things and thin lines (%.0f%% firm-edged, %d thin lines): a hair line "
                     "on the peaks of the tooth, built up by going over" % (100 * hard, n["line"])))
    if area["foliage"] >= 0.03 or n["leaf"] >= 100:
        cand.append((3.0 * area["foliage"] + min(n["leaf"] / 800.0, 0.6), ["pastel_pencil"],
                     "pastel pencil for foliage and small soft things (%.0f%% foliage, %d leaf-sized marks): pastel's "
                     "colour in a mark half as wide that stops where it is told" % (100 * area["foliage"], n["leaf"])))
    if n["light"] >= 8 or "glints" in brief or "waxy" in brief or area["waxy"] >= 0.003:
        cand.append((0.5 + min(n["light"] / 60.0, 1.0) + (0.4 if "glints" in brief or "wet" in brief else 0) + (0.6 if ("waxy" in brief or area["waxy"] >= 0.003) else 0),
                     ["oil_pastel", "scraper"],
                     "oil pastel and the scraper for waxy things (%.1f%% of the sheet), small lights and glints (%d): the wax goes down "
                     "first in the light's colour and resists what is drawn over it; the scraper cuts back to it" % (100 * area["waxy"], n["light"])))
    if n["lamp"] >= 1:
        cand.append((0.35 + 0.05 * n["lamp"], ["glim"], "the glim stick for the lamp heads (%d): a pressed core with its dust round it" % n["lamp"]))
    if area["wood"] >= 0.04:
        cand.append((2.5 * area["wood"], ["conte"], "conte for warm boards and earth-coloured man-made things (%.0f%%): a hard square "
                     "stick, crisp at the sides, in its own earths" % (100 * area["wood"])))
    if area["metal"] >= 0.01 or "metal" in brief:
        cand.append((0.45 + 3.0 * area["metal"], ["graphite"], "graphite for metal and glass (%.0f%%): thin and grey, with a sheen "
                     "that flattens the tooth" % (100 * area["metal"])))
    cand.sort(key=lambda c: -c[0])
    tools, why = [], []
    for sc, tl, reason in cand:
        if len(tools) + len(tl) <= most:
            tools += tl
            why.append({"tools": tl, "score": round(sc, 2), "why": reason})
    for extra, reason in (("pastel_pencil", "pastel pencil added to make three: for the small marks"),
                          ("colour_pencil", "coloured pencil added to make three: for thin lines")):
        if len(tools) < 3 and extra not in tools:
            tools.append(extra)
            why.append({"tools": [extra], "score": 0.0, "why": reason})
    left = [{"tools": tl, "score": round(sc, 2), "why": reason} for sc, tl, reason in cand if not set(tl) <= set(tools)]
    return {"tools": tools, "why": why, "left_out": left,
            "areas_pct": {k: round(100 * v, 1) for k, v in area.items()}, "single_marks": n, "brief": sorted(brief)}


def first(tools, *names):
    for nm in names:
        if nm in tools:
            return nm
    return "soft_pastel"


def assignment(tools):
    """Which tool draws each kind of place in each layer (lay-in, strokes, broken), and how.
    (tool, keep, press): keep = the share of the layer's strokes put down; press = a multiple."""
    t = tools
    ch = "charcoal" in t
    A = {
        "sky":     [("soft_pastel", 1, 1)] * 3,
        "lit":     [("soft_pastel", 1, 1)] * 3,
        "water":   [("soft_pastel", 1, 1)] * 3,
        "night":   [("charcoal", 1, 1), ("soft_pastel", 0.8, 0.85), ("soft_pastel", 0.8, 0.9)] if ch else [("soft_pastel", 1, 1)] * 3,
        "hard":    [("soft_pastel", 1, 1), (first(t, "colour_pencil", "pastel_pencil"), 1, 1), (first(t, "colour_pencil", "pastel_pencil"), 1, 1)],
        "wood":    [(first(t, "conte"), 1, 1), (first(t, "conte", "colour_pencil", "pastel_pencil"), 1, 1), (first(t, "colour_pencil", "pastel_pencil", "conte"), 1, 1)],
        "metal":   [("soft_pastel", 1, 1), (first(t, "graphite", "colour_pencil"), 1, 1), (first(t, "colour_pencil", "graphite"), 1, 1)],
        "foliage": [("soft_pastel", 1, 1), (first(t, "pastel_pencil"), 1, 1), (first(t, "pastel_pencil"), 1, 1)],
        "waxy":    [(first(t, "oil_pastel"), 1, 1)] * 3,
    }
    D = {"lamp": first(t, "glim"), "light": first(t, "scraper"),
         "line": first(t, "colour_pencil", "pastel_pencil"), "trunk": first(t, "charcoal"),
         "leaf": first(t, "pastel_pencil")}
    return A, D


# ----------------------------------------------------------------------------- her hand, with the tools
def _force_tools(force):
    if force is None:
        return None
    if not isinstance(force, Sequence) or isinstance(force, (str, bytes)) or not len(force):
        raise ValueError("force requires a nonempty sequence of tool names")
    tools = list(force)
    if any(not isinstance(t, str) or t not in TOOLS for t in tools) or len(set(tools)) != len(tools):
        raise ValueError("force requires distinct known tools")
    if all(TOOLS[t]["palette"] == "none" for t in tools):
        raise ValueError("force requires a depositing tool")
    return tools


def _named_override(S, profile, override, allowed):
    if override is None:
        return None, None
    if not isinstance(override, Mapping) or set(override) != {"part", "pass", "tool"}:
        raise ValueError("override requires part, pass, and tool")
    part, layer, tool = (override[k] for k in ("part", "pass", "tool"))
    names = _selected_parts([part])
    if not isinstance(layer, str) or sum(p["name"] == layer for p in profile["layers"]) != 1:
        raise ValueError("override pass must name exactly one profile layer")
    if not isinstance(tool, str) or tool not in TOOLS or (allowed is not None and tool not in allowed):
        raise ValueError("override tool must be known and allowed by force")
    masks, _ = _visible_parts(S, names, S.ids)
    return dict(override), masks[part]


def render(S, plan, profile="pastel_scene", out_path=None, seed=1, paper=None, kinds=None, tune=None, *,
           force=None, override=None):
    """As scene_kit.render; each stroke is made by the tool the plan gives its place.
    tune: {"smudge": px, "smudge_k": 0..1, "night_keep": (strokes, broken)} to adjust a plate."""
    t0 = time.time()
    tune = tune or {}
    P = json.loads(json.dumps(load_profile(profile)))
    if paper is not None:
        P["paper"]["color"] = [float(v) for v in paper]
    C, Hd = P["colour"], P["hand"]
    W, H = S.W, S.H
    rng = np.random.default_rng(seed)
    u = (W * H) ** 0.5 / 1500.0
    box_lab, _ = stick_box3(C)
    box_rgb = lab2rgb(box_lab)
    mw = np.array(C["match_weight"])
    used = np.zeros(len(box_lab), np.int64)
    allowed = _force_tools(force)
    tools = list(plan["tools"]) if allowed is None else allowed
    override, override_mask = _named_override(S, P, override, allowed)
    A, D = assignment(tools)
    if "night_keep" in tune and "charcoal" in tools:
        A["night"] = [A["night"][0], ("soft_pastel", tune["night_keep"][0], 0.9), ("soft_pastel", tune["night_keep"][1], 0.95)]
    if allowed is not None:
        fallback = next(t for t in allowed if TOOLS[t]["palette"] != "none")
        A = {kind: [(t if t in allowed else fallback, keep, press) for t, keep, press in passes]
             for kind, passes in A.items()}
        D = {kind: t if t in allowed else fallback for kind, t in D.items()}
    if kinds is None:
        kinds = classify(S, getattr(S, "hints", None))

    def nearest(tgt, lab=box_lab):
        out = np.empty(len(tgt), np.int64)
        for i in range(0, len(tgt), 20000):
            out[i:i + 20000] = (((tgt[i:i + 20000, None, :] - lab[None, :, :]) ** 2 * mw).sum(-1)).argmin(1)
        return out

    sheet = ToolSheet(H, W, P, u, rng)
    hue_pass = slow_field(rng, H, W, C["passage"] * u)
    hand = [2 * slow_field(rng, H, W, Hd["passage"] * u * k) - 1 for k in (1.0, 0.8, 1.3, 0.6)]
    firm = S.firm if S.firm.any() else None
    counts = {}
    dk = dab_kinds(S)
    dabs = sorted(zip(S.dabs, dk), key=lambda t: t[0][0])

    # the wax goes down first, in the colour of each small light, a hair larger than the light
    if "oil_pastel" in tools:
        for d, kd in dabs:
            if kd == "light":
                sheet.mark("oil_pastel", d[1], d[2], d[3], d[4] + 0.5, d[4] + 0.5, d[5] + 1.0, lab2rgb(np.array(d[6:9])), 1.0, 0.0,
                           rng.uniform(0, 4096), 1.0, lift=0.0)

    for li, layer in enumerate(P["layers"]):
        hatching = layer["angle"] != "form"
        angf = S.hatch if hatching else S.form
        # which tool, share and pressure at each place in this layer
        tool_of = np.zeros(len(KINDS), np.int64)
        keep_of, press_of = np.ones(len(KINDS)), np.ones(len(KINDS))
        for kname, ki in KI.items():
            tl, kp, pr = A[kname][min(li, 2)]
            tool_of[ki], keep_of[ki], press_of[ki] = ORDER.index(tl), kp, pr
        X, Y, AN, HA, HB, WD, COL, PR, CV, PH, RR, TL, OP, LV = ([] for _ in range(14))
        candidates = tool_of
        use_override = override is not None and layer["name"] == override["pass"]
        if use_override:
            override_tool = ORDER.index(override["tool"])
            candidates = np.append(tool_of, override_tool)
        for ti in np.unique(candidates):
            tname = ORDER[ti]
            T = TOOLS[tname]
            for ci, cl in enumerate(P["classes"]):
                ln, wd = cl["length"] * u * layer["len"] * T["length"], cl["width"] * u * layer["wid"] * T["width"]
                wd = max(wd, 1.6)
                cell = (ln * wd / (layer["cell"] * T["density"])) ** 0.5
                gy, gx = np.mgrid[0:int(H / cell) + 1, 0:int(W / cell) + 1]
                x = (gx + 0.5 + layer["jitter"] * rng.uniform(-1, 1, gx.shape)).ravel() * cell
                y = (gy + 0.5 + layer["jitter"] * rng.uniform(-1, 1, gy.shape)).ravel() * cell
                xi, yi = np.round(x).astype(np.int64), np.round(y).astype(np.int64)
                ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
                yi_ok, xi_ok = yi[ok], xi[ok]
                selected_tool = tool_of[kinds[yi_ok, xi_ok]]
                if use_override:
                    selected_tool = np.where(override_mask[yi_ok, xi_ok], override_tool, selected_tool)
                ok[ok] = (S.size[yi_ok, xi_ok] == ci) & (selected_tool == ti)
                ok[ok] = rng.random(int(ok.sum())) < keep_of[kinds[yi[ok], xi[ok]]]
                if hatching and layer["name"] == "broken":
                    ok[ok] = rng.random(int(ok.sum())) < np.clip(1 - Hd["bunch"] * (0.5 + 0.5 * hand[3][yi[ok], xi[ok]]) * (ci < 3), 0, 1)
                x, y, xi, yi = x[ok], y[ok], xi[ok], yi[ok]
                m = len(x)
                if m == 0:
                    continue
                big = 1.0 if ci < 3 else 0.35
                a_ = angf[yi, xi].astype(np.float64) + np.deg2rad(layer["angle_jitter"]) * rng.standard_normal(m)
                if hatching:
                    a_ += np.deg2rad(Hd["wander"]) * big * hand[0][yi, xi]
                half = 0.5 * ln * rng.uniform(layer["length_lo"], layer["length_hi"], m)
                if hatching:
                    half *= 1 + Hd["length"] * big * hand[2][yi, xi]
                rid = S.ids[yi, xi]
                ha, hb = reach_ids(S.ids, rid, x, y, a_, half)
                tgt = S.want[yi, xi] + np.array([layer.get("value_shift", 0.0), 0.0, 0.0])
                z = (hue_pass[yi, xi] + layer["mingle"] * (rng.random(m) - 0.5)) % 1.0
                turn = np.deg2rad(layer["turn"]) * (np.searchsorted(np.cumsum(layer["turns"]) / np.sum(layer["turns"]), z).clip(0, 2) - 1)
                stepv = layer["value_step"] * (rng.choice(3, size=m, p=np.array(layer["steps"]) / np.sum(layer["steps"])) - 1)
                hh_ = np.arctan2(tgt[:, 2], tgt[:, 1]) + turn
                cc_ = np.hypot(tgt[:, 1], tgt[:, 2]) * layer["chroma"]
                tgt = np.stack([tgt[:, 0] + stepv, cc_ * np.cos(hh_), cc_ * np.sin(hh_)], -1)
                op = np.full(m, layer["opacity"])
                if T["palette"] == "charcoal":      # one near-black; how dark the place is sets how hard she leans
                    st = nearest(tgt)                # tinted charcoal: the near-black with the place's stick rubbed into it,
                    k = np.clip(0.62 - (tgt[:, 0] - 6.0) / 40.0, 0.15, 0.62)[:, None]   # blacker the darker the place
                    col = k * CHARCOAL + (1 - k) * box_rgb[st]
                    lv = box_lab[st, 0] - 4.0
                elif T["palette"] == "graphite":    # greys only
                    g = np.clip(tgt[:, 0], 22, 78)
                    col = lab2rgb(np.stack([g, np.zeros(m), -2.0 * np.ones(m)], -1))
                    lv = g
                elif T["palette"] == "conte":
                    st = nearest(tgt, CONTE_LAB)
                    col, lv = CONTE_RGB[st], CONTE_LAB[st, 0]
                else:
                    st = nearest(tgt)
                    np.add.at(used, st, 1)
                    col, lv = box_rgb[st], box_lab[st, 0]
                over = layer["overrun"] * u * (1.0 if tname in ("soft_pastel", "charcoal", "oil_pastel") else 0.0)
                X.append(x); Y.append(y); AN.append(a_); HA.append(ha + over); HB.append(hb + over)
                WD.append(wd * rng.uniform(0.8, 1.15, m)); COL.append(col); RR.append(rid); LV.append(lv); OP.append(op)
                pr = rng.uniform(layer["press_lo"], layer["press_hi"], m) * S.press[yi, xi] * press_of[kinds[yi, xi]]
                if hatching:
                    pr = pr * (1 + Hd["press"] * big * hand[1][yi, xi])
                PR.append(pr)
                CV.append(rng.standard_normal(m) * layer["curve"] / max(ln, 1.0)); PH.append(rng.uniform(0, 4096, m))
                TL.append(np.full(m, ti))
        X, Y, AN, HA, HB, WD, PR, CV, PH, RR, TL, OP, LV = (np.concatenate(v) for v in (X, Y, AN, HA, HB, WD, PR, CV, PH, RR, TL, OP, LV))
        COL = np.concatenate(COL)
        order = np.argsort(LV + 6 * rng.standard_normal(len(LV)), kind="stable")   # darks first
        for i in order.tolist():
            sheet.mark(ORDER[TL[i]], X[i], Y[i], AN[i], HA[i], HB[i], WD[i], COL[i], PR[i], CV[i], PH[i], OP[i],
                       lift=layer["lift"], streak=layer["streak"], blunt=layer["blunt"], ids=S.ids, firm=firm, r=RR[i])
        counts[layer["name"]] = int(len(X))
        if li == 0 and "charcoal" in tools:       # the charcoal is rubbed into one dark before colour goes over it
            sheet.smudge(kinds == KI["night"], tune.get("smudge", 5.0) * u, tune.get("smudge_k", 0.85))
        if li == 0 and getattr(S, "lift", None) is not None and "charcoal" in tools:
            sheet.lift(S.lift * (kinds == KI["night"]))

    Dt = P["dabs"]
    if dabs:
        d = np.array([t[0] for t in dabs], np.float64)[:, :10]
        st = nearest(d[:, 6:9])
        for i in range(len(d)):
            kd = dabs[i][1]
            tl = D[kd]
            ang = d[i, 3] + np.deg2rad(Dt["angle_jitter"]) * rng.standard_normal()
            ph = rng.uniform(0, 4096)
            pr = Dt["light_press"] if (d[i, 0] >= 7 or d[i, 5] >= 12) else Dt["press"]
            exact = lab2rgb(d[i, 6:9])
            if tl == "glim":
                sheet.glim(d[i, 1], d[i, 2], ang, d[i, 4], d[i, 5], exact, ph)
            elif tl == "scraper":
                sheet.mark("scraper", d[i, 1], d[i, 2], ang, d[i, 4], d[i, 4], d[i, 5], exact, 1.0, 0.0, ph, d[i, 9], lift=0.0, blunt=Dt["blunt"])
            elif tl == "charcoal":
                sheet.mark("charcoal", d[i, 1], d[i, 2], ang, d[i, 4], d[i, 4], d[i, 5] / TOOLS["charcoal"]["width"] * 1.0, CHARCOAL * 0.5 + 0.5 * box_rgb[st[i]],
                           1.15, 0.0, ph, d[i, 9], lift=0.05, streak=0.05, blunt=Dt["blunt"])
            elif tl == "colour_pencil":            # a drawn line: two passes of the point, pressed
                for _ in range(2):
                    sheet.mark("colour_pencil", d[i, 1], d[i, 2], ang, d[i, 4], d[i, 4], max(d[i, 5] * 0.8, 1.8), box_rgb[st[i]], 1.5, 0.0,
                               rng.uniform(0, 4096), min(d[i, 9] * 1.5, 1.0), lift=0.0, blunt=6)
            else:
                color = box_rgb[st[i]]
                if tl == "graphite" and allowed is not None:
                    color = lab2rgb(np.array([np.clip(d[i, 6], 22, 78), 0, -2.0]))
                sheet.mark(tl, d[i, 1], d[i, 2], ang, d[i, 4], d[i, 4], d[i, 5], color, pr / TOOLS[tl]["press"], 0.0, ph, d[i, 9],
                           lift=0.1, blunt=Dt["blunt"])
        np.add.at(used, st, 1)
    counts["dabs"] = len(dabs)
    img = sheet.finish(P["paper"]["relief"])
    if out_path:
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save(out_path)
    marks_by_tool = {k: v for k, v in sheet.count.items() if v}
    return {"artist": P["name"], "size": [W, H], "seed": seed, "marks": counts,
            "marks_by_tool": marks_by_tool, "tools_used": list(marks_by_tool),
            "tools_requested": tools, "override": override,
            "sticks_in_box": len(box_lab), "sticks_used": int((used > 0).sum()),
            "bare_paper_pct": round(float(sheet.bare.mean()) * 100, 1), "seconds": round(time.time() - t0, 1)}, img


def kinds_image(kinds):
    pal = np.array([[70, 90, 160], [240, 200, 120], [30, 30, 45], [200, 60, 60], [170, 110, 60], [170, 180, 190], [60, 150, 70], [60, 170, 190], [250, 240, 200]], np.uint8)
    return Image.fromarray(pal[kinds])


def run(build, name, seed, crops, paper=None, profile="pastel_scene", brief=(), tune=None, argv=None, force=None, *,
        override=None):
    """py -3.12 scene_NN.py [out_dir] [--seed N] [--layout-only] [--tag vN_what] [--pastel]
    --pastel: soft pastel only (the plan is still recorded). force: a list of tools instead of the chooser's."""
    a = list(sys.argv[1:] if argv is None else argv)
    tag = None
    for flag in ("--seed", "--tag"):
        if flag in a:
            i = a.index(flag)
            if flag == "--seed":
                seed = int(a[i + 1])
            else:
                tag = a[i + 1]
            del a[i:i + 2]
    lay_only, pastel_only = "--layout-only" in a, "--pastel" in a
    if pastel_only and force is not None:
        raise ValueError("--pastel and force cannot be combined")
    force = _force_tools(["soft_pastel"] if pastel_only else force)
    a = [v for v in a if not v.startswith("--")]
    out = a[0] if a else os.path.join("out", name)
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    S = build(seed)
    S.settle()
    lay = layout_image(S)
    lay.save(os.path.join(out, "layout.png"))
    kinds = classify(S, getattr(S, "hints", None))
    plan = choose(S, kinds, brief)
    tb = time.time() - t0
    print(f"layout {tb:.1f}s  dabs {len(S.dabs)}  things {S.nid}  tools {plan['tools']}", flush=True)
    if lay_only:
        kinds_image(kinds).save(os.path.join(out, "kinds.png"))
        return
    st, img = render(S, plan, profile, os.path.join(out, "final.png"), seed=1,
                     paper=paper, kinds=kinds, tune=tune, force=force, override=override)
    img8 = (img * 255 + 0.5).astype(np.uint8)
    details_sheet(img8, crops, os.path.join(out, "details.png"))
    if tag:
        os.makedirs(os.path.join(out, "versions"), exist_ok=True)
        Image.fromarray(img8).save(os.path.join(out, "versions", tag + ".jpg"), quality=90)
    st["scene_seed"] = seed
    st["build_seconds"] = round(tb, 1)
    st["chooser"] = plan
    st["layout"] = measures(np.asarray(lay, np.float64) / 255)
    st["sheet"] = measures(img)
    with open(os.path.join(out, name + ".json"), "w") as f:
        json.dump(st, f, indent=1)
    print(json.dumps({k: st[k] for k in ("marks", "marks_by_tool", "tools_used", "seconds", "sheet")}))
    return st
