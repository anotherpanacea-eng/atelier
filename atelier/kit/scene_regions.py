"""Validate named visible regions shared by Scene renderers."""

from collections.abc import Mapping, Sequence
from numbers import Integral

import numpy as np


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
