"""Use authored Scene regions, tone and hatch direction with the existing pen hand."""

from collections.abc import Mapping, Sequence
from math import isfinite
from numbers import Integral, Real
from os import fspath
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from atelier.mediums.linework import F4, REF_W, load_profile, render_pen


def _integer(value):
    return isinstance(value, Integral) and not isinstance(value, bool)


def _scene_array(scene, name, shape, *, id_map=False):
    array = np.asarray(getattr(scene, name, None))
    if array.shape != shape:
        raise ValueError(f"scene.{name} must have shape {shape}")
    if id_map:
        if array.dtype.kind not in "iu" or np.any(array < 0):
            raise ValueError(f"scene.{name} must contain nonnegative integer IDs")
    elif array.dtype.kind not in "iuf" or not np.isfinite(array).all():
        raise ValueError(f"scene.{name} must contain finite real values")
    return array


def _visible_parts(scene, parts, ids):
    source = None
    mapping = None
    if hasattr(scene, "src_ids"):
        source = _scene_array(scene, "src_ids", ids.shape, id_map=True)
        mapping = getattr(scene, "src_to_scene_ids", None)
        if not isinstance(mapping, Mapping):
            raise ValueError("scene.src_ids requires scene.src_to_scene_ids provenance")

    part_ids = getattr(scene, "parts", None)
    if not isinstance(part_ids, Mapping):
        raise ValueError("scene.parts must map names to IDs")
    masks = {}
    labels = np.zeros(ids.shape, np.int32)
    for label, name in enumerate(parts, 1):
        if name not in part_ids:
            raise ValueError(f"unknown scene part {name!r}")
        ids_for_part = part_ids[name]
        ids_for_part = ids_for_part if isinstance(ids_for_part, list) else [ids_for_part]
        if not ids_for_part or any(not _integer(i) or i < 0 for i in ids_for_part):
            raise ValueError(f"part {name!r} must name one or more nonnegative integer IDs")

        mask = np.zeros(ids.shape, bool)
        for i in ids_for_part:
            i = int(i)
            if source is None:
                mask |= ids == i
            else:
                native_id = mapping.get(i)
                if not _integer(native_id) or native_id < 0:
                    raise ValueError(f"part {name!r} has no valid native mapping for source ID {i}")
                mask |= (source == i) & (ids == int(native_id))
        if not mask.any():
            raise ValueError(f"part {name!r} has no visible pixels")
        if np.any(labels[mask]):
            raise ValueError(f"part {name!r} overlaps another selected part")
        masks[name] = mask
        labels[mask] = label
    return masks, labels


def _interface_chains(labels):
    """Trace each unlike-label neighbor interface once, splitting at junctions."""
    neighbors = {}

    def link(a, b):
        neighbors.setdefault(a, []).append(b)
        neighbors.setdefault(b, []).append(a)

    # Integer graph vertices are the pixel corners. Shift them to the pen's
    # pixel-center coordinates when emitting the chains.
    ys, xs = np.nonzero(labels[1:, :] != labels[:-1, :])
    for y, x in zip(ys.tolist(), xs.tolist()):
        link((y + 1, x), (y + 1, x + 1))
    ys, xs = np.nonzero(labels[:, 1:] != labels[:, :-1])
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

    def __init__(self, scene, parts):
        if any(not _integer(d) or d < 32 for d in (scene.W, scene.H)):
            raise ValueError("scene width and height must be integers of at least 32 pixels")
        if getattr(scene, "dabs", ()):
            raise ValueError("scene dabs are unsupported; use a region-only Scene for pen")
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
        self.chains = _interface_chains(self.labels)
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


def _selected_parts(parts):
    if not isinstance(parts, Sequence) or isinstance(parts, (str, bytes)):
        raise ValueError("parts must be a nonempty sequence of distinct names")
    names = list(parts)
    if not names or any(not isinstance(name, str) for name in names):
        raise ValueError("parts must be a nonempty sequence of distinct names")
    seen = set()
    for name in names:
        if name in seen:
            raise ValueError(f"part {name!r} was selected more than once")
        seen.add(name)
    return names


def draw_from_scene(scene, profile, out_path, *, parts, seed=1, override=None):
    """Write a native-size RGB PNG from named regions of a dab-free Scene."""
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
    pixels, marks, _ = render_pen(study, pen_profile, study.W, study.H,
                                  np.random.default_rng(seed), {}, contour_only=mask)
    if not np.isfinite(pixels).all():
        raise ValueError("pen profile produced nonfinite image pixels")
    suppressed = {kind: marks.pop(f"{kind} pixels suppressed", 0) for kind in ("wash", "hatch")}
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((pixels * 255 + 0.5).astype(np.uint8)).save(path, format="PNG")
    return {"size": [study.W, study.H], "seed": seed, "parts": names, "override": override,
            "marks": marks, "suppressed_pixels": suppressed}
