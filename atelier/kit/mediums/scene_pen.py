"""Use authored Scene regions, tone and hatch direction with the existing pen hand."""

from math import isfinite
from numbers import Real
from os import fspath
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from atelier.kit.scene_regions import _integer, _scene_array, _selected_parts, _visible_parts
from atelier.kit.mediums.linework import F4, REF_W, load_profile, render_pen
from atelier.kit.mediums.pen_svg import PenPaths, svg_destination


def _interface_chains(labels, *, internal_only=False):
    """Trace each unlike-label neighbor interface once, splitting at junctions."""
    neighbors = {}

    def link(a, b):
        neighbors.setdefault(a, []).append(b)
        neighbors.setdefault(b, []).append(a)

    # Integer graph vertices are the pixel corners. Shift them to the pen's
    # pixel-center coordinates when emitting the chains.
    def interfaces(a, b):
        edges = a != b
        if internal_only:
            edges &= (a != 0) & (b != 0)
        return np.nonzero(edges)

    ys, xs = interfaces(labels[1:, :], labels[:-1, :])
    for y, x in zip(ys.tolist(), xs.tolist()):
        link((y + 1, x), (y + 1, x + 1))
    ys, xs = interfaces(labels[:, 1:], labels[:, :-1])
    for y, x in zip(ys.tolist(), xs.tolist()):
        link((y, x + 1), (y + 1, x + 1))

    stops = {vertex for vertex, links in neighbors.items() if len(links) != 2}

    def walk(start):
        path = [start]
        here = start
        while neighbors[here]:
            nxt = neighbors[here].pop()
            neighbors[nxt].remove(here)
            path.append(nxt)
            if nxt in stops:
                break
            here = nxt
        return np.asarray(path, float) - 0.5

    chains = []
    for start in neighbors:
        if start in stops:
            while neighbors[start]:
                chains.append(walk(start))
    for start in neighbors:
        if neighbors[start]:
            chains.append(walk(start))  # closed loop
    return chains


class SceneStudy:
    """The pen's study fields, taken directly from visible authored regions."""

    def __init__(self, scene, parts, *, internal_only=False):
        if any(not _integer(d) or d < 32 for d in (scene.W, scene.H)):
            raise ValueError("scene width and height must be integers of at least 32 pixels")
        if getattr(scene, "dabs", ()):
            raise ValueError("scene dabs are unsupported; use a region-only Scene")
        self.W, self.H = int(scene.W), int(scene.H)
        shape = (self.H, self.W)
        want = _scene_array(scene, "want", (*shape, 3))
        ids = _scene_array(scene, "ids", shape, id_map=True)
        form = _scene_array(scene, "form", shape) if hasattr(scene, "form") else None
        angles = _scene_array(scene, "hatch", shape) if hasattr(scene, "hatch") else form
        if angles is None:
            raise ValueError("scene requires hatch or form angles")
        self.part_masks, self.labels = _visible_parts(scene, parts, ids)

        self.g = np.clip(want[..., 0] / 100.0, 0, 1).astype(F4)
        self.D = 1 - self.g
        self.F = self.labels != 0
        self.conf = self.F.astype(F4)
        self.Fs = ndi.gaussian_filter(self.conf, 1.5)
        columns = np.arange(self.W)[None, :]
        rows_with_parts = self.F.any(1)
        lo = self.F.argmax(1)[:, None]
        hi = (self.W - 1 - self.F[:, ::-1].argmax(1))[:, None]
        self.span = (rows_with_parts[:, None] & (columns >= lo) & (columns <= hi)).astype(F4)
        self.flow = np.remainder(angles, np.pi, dtype=np.result_type(angles, np.float64)).astype(F4)
        self.chains = _interface_chains(self.labels, internal_only=internal_only)
        self.mag = np.ones(shape, F4)  # contour samples have authored confidence


def _number(value, field):
    try:
        if isinstance(value, Real) and not isinstance(value, bool) and isfinite(value):
            return value
    except OverflowError:
        pass
    raise ValueError(f"profile {field} must be a finite number")


def _numbers(block, name, required=(), optional=()):
    for key in required:
        _number(block.get(key), f"{name}.{key}")
    for key in optional:
        if key in block:
            _number(block[key], f"{name}.{key}")


def _color(block, name, key="color", maximum=1):
    array = np.asarray(block.get(key))
    if (array.shape != (3,) or array.dtype.kind not in "iuf"
            or not np.isfinite(array).all() or np.any(array < 0) or np.any(array > maximum)):
        raise ValueError(f"profile {name}.{key} must have three finite values in [0, {maximum}]")


def _scale(block, name, scale, positive, other=()):
    for key in (*positive, *other):
        if key in block:
            value = float(_number(block[key], f"{name}.{key}")) * scale
            if not isfinite(value) or (key in positive and value <= 0):
                raise ValueError(f"profile {name}.{key} must be a valid geometry value")
            block[key] = value


def _scaled_profile(profile, width):
    if not isinstance(profile, dict):
        try:
            profile = fspath(profile)
        except TypeError as exc:
            raise ValueError("profile must be a dictionary, path, or bundled name") from exc
    loaded = load_profile(profile)
    medium = loaded.get("medium") if isinstance(loaded, dict) else None
    if not isinstance(medium, str) or medium != "pen":
        raise ValueError("scene pen requires a profile with medium 'pen'")
    result = dict(loaded)
    for key in ("paper", "ink", "line", "hatch", "wash", "chalk"):
        if not isinstance(result.get(key), dict):
            raise ValueError(f"profile {key} must be a mapping")
        result[key] = dict(result[key])

    paper, ink, line = result["paper"], result["ink"], result["line"]
    hatch, wash, chalk = result["hatch"], result["wash"], result["chalk"]
    for name, block in (("paper", paper), ("ink", ink), ("chalk", chalk)):
        _color(block, name)
    _color(wash, "wash", "absorb", np.finfo(F4).max)
    _numbers(paper, "paper", ("tooth", "fibres", "relief"), ("laid",))
    _numbers(ink, "ink", ("skip",))
    _numbers(line, "line", ("width", "smooth", "wobble", "sure", "lift", "restate",
                           "restate_ink", "edge_fade"))
    _numbers(chalk, "chalk", optional=("width", "grain", "bite", "opacity", "smudge",
                                      "restate_jitter"))
    _numbers(wash, "wash", ("reach", "rim_width", "reserve", "rim", "streak", "granulate",
                           "shadow_at", "shadow_strength"))
    if line["sure"] <= 0:
        raise ValueError("profile line.sure must be positive")
    if not _integer(wash.get("blooms")) or wash["blooms"] < 0:
        raise ValueError("profile wash.blooms must be a nonnegative integer")
    if not isinstance(wash.get("passes"), (list, tuple)):
        raise ValueError("profile wash.passes must be a sequence")
    for wash_pass in wash["passes"]:
        if not isinstance(wash_pass, dict):
            raise ValueError("profile wash.passes entries must be mappings")
        _numbers(wash_pass, "wash pass", ("level", "soft", "ragged", "strength", "follow"))
        if wash_pass["soft"] <= 0:
            raise ValueError("profile wash pass soft must be positive")

    scale = width / REF_W
    _scale(line, "line", scale, ("width", "smooth"), ("wobble",))
    _scale(wash, "wash", scale, ("reach", "rim_width"))
    geometry = ("width", "length", "spacing")
    _numbers(hatch, "hatch", ("ink",), ("skip", "angle_jitter", "ink_lo"))
    _scale(hatch, "hatch", scale, geometry, ("gap", "wobble"))
    if not isinstance(hatch.get("layers"), (list, tuple)):
        raise ValueError("profile hatch.layers must be a sequence")
    layers = []
    for source_layer in hatch["layers"]:
        if not isinstance(source_layer, dict):
            raise ValueError("profile hatch.layers entries must be mappings")
        layer = dict(source_layer)
        _numbers(layer, "hatch layer", ("habit", "follow", "darker_than", "spacing"),
                 ("env", "lighter_than"))
        layer.setdefault("min_len", 6)
        if layer.get("where") == "ground":
            layer.setdefault("reach", 30)
        _scale(layer, "hatch layer", scale, (*geometry, "min_len", "reach"), ("gap", "wobble"))
        hand = {**hatch, **layer}
        _numbers(hand, "hatch stroke", ("length", "width", "gap", "wobble",
                                        "skip", "angle_jitter", "ink_lo"))
        if hand["gap"] < 0 or hand["angle_jitter"] < 0 or hand["ink_lo"] > 1:
            raise ValueError("profile hatch gap and angle_jitter must be nonnegative and ink_lo <= 1")
        layers.append(layer)
    hatch["layers"] = layers
    return result


def draw_from_scene(scene, profile, out_path, *, parts, seed=1, override=None, svg_path=None):
    """Write a native-size PNG and optional pen SVG from a dab-free Scene."""
    path = Path(out_path)
    if svg_path is not None:
        if override is not None:
            raise ValueError("SVG export is incompatible with the contour_only override")
        svg_path = svg_destination(svg_path, profile, path)
    names = _selected_parts(parts)
    if not _integer(seed) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    seed = int(seed)
    if override is not None:
        if (not isinstance(override, dict) or override.keys() != {"part", "method"}
                or not isinstance(override["method"], str) or override["method"] != "contour_only"
                or not isinstance(override["part"], str) or override["part"] not in names):
            raise ValueError("override must name a selected part and method 'contour_only'")
        override = dict(override)

    study = SceneStudy(scene, names)
    pen_profile = _scaled_profile(profile, study.W)
    mask = study.part_masks[override["part"]] if override is not None else None
    paths = PenPaths(study.W, study.H) if svg_path is not None else None
    pixels, marks, _ = render_pen(study, pen_profile, study.W, study.H,
                                  np.random.default_rng(seed), {}, contour_only=mask, paths=paths)
    if not np.isfinite(pixels).all():
        raise ValueError("pen profile produced nonfinite image pixels")
    suppressed = {kind: marks.pop(f"{kind} pixels suppressed", 0) for kind in ("wash", "hatch")}
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((pixels * 255 + 0.5).astype(np.uint8)).save(path, format="PNG")
    if paths is not None:
        paths.save(svg_path)
    return {"size": [study.W, study.H], "seed": seed, "parts": names, "override": override,
            "marks": marks, "suppressed_pixels": suppressed}
