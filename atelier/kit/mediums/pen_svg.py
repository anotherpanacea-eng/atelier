"""Capture and serialize plotter-ready pen centerlines."""

from math import isfinite
from os import fspath
from pathlib import Path
from unicodedata import normalize
from xml.etree import ElementTree as ET

from atelier.kit.mediums.photopaint import PROFILES


SVG_NS = "http://www.w3.org/2000/svg"


def svg_destination(path, profile, *protected):
    """Reject aliases of other outputs and existing inputs before rendering."""
    path = Path(path)
    if not isinstance(profile, dict):
        try:
            profile = Path(fspath(profile))
        except TypeError as exc:
            raise ValueError("profile must be a dictionary, path, or bundled name") from exc
        if not profile.exists():
            profile = Path(PROFILES) / (str(profile) + ".json")
        protected = (*protected, profile)
    resolved = path.resolve()
    for other in protected:
        if other is None:
            continue
        other = Path(other)
        other_resolved = other.resolve()
        # Reserve case-only and normalization-only aliases before either output exists.
        equivalent = normalize("NFC", str(resolved)).casefold() == normalize("NFC", str(other_resolved)).casefold()
        if equivalent or (path.exists() and other.exists() and path.samefile(other)):
            raise ValueError(f"svg_path must differ from {other}")
    return path


def _inside(point, width, height):
    x, y = point
    return 0 <= x <= width and 0 <= y <= height


def _clip(a, b, width, height):
    """Clip a segment to the page by intersecting its parameter intervals."""
    lo, hi = 0.0, 1.0
    for start, end, limit in zip(a, b, (width, height)):
        delta = end - start
        if delta == 0:
            if not 0 <= start <= limit:
                return None
            continue
        entry, exit = sorted((-start / delta, (limit - start) / delta))
        lo, hi = max(lo, entry), min(hi, exit)
        if hi <= lo:
            return None

    def point(t):
        if t == 0:
            return a
        if t == 1:
            return b
        return tuple(min(limit, max(0.0, start + t * (end - start)))
                     for start, end, limit in zip(a, b, (width, height)))

    return point(lo), point(hi)


def stroke_runs(x, y, widths, width, height):
    """Yield disjoint, rounded paths for a stroke's positive-width segments."""
    samples = zip(x, y, widths)
    previous = next(samples, None)
    if previous is None:
        return
    run = []
    for current in samples:
        a, b = previous[:2], current[:2]
        valid = (previous[2] > 0 and current[2] > 0
                 and all(isfinite(v) for v in (*a, *b)))
        interior = valid and _inside(a, width, height)
        segment = None
        if valid:
            segment = (a, b) if interior and _inside(b, width, height) else _clip(a, b, width, height)
        if not interior or segment is None:
            if len(run) > 1:
                yield run
            run = []
        if segment is not None:
            for point in segment:
                rounded = tuple(round(float(v), 6) + 0.0 for v in point)
                if not run or rounded != run[-1]:
                    run.append(rounded)
        previous = current
    if len(run) > 1:
        yield run


class PenPaths:
    """The hatch and contour centerlines from one pen render."""

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.groups = {"hatch": [], "contour": []}

    def record(self, group, x, y, w, value):
        if int(value) > 0:
            self.groups[group].extend(stroke_runs(x, y, w, self.width, self.height))

    def save(self, path):
        root = ET.Element("svg", xmlns=SVG_NS, width=str(self.width), height=str(self.height),
                          viewBox=f"0 0 {self.width} {self.height}", fill="none",
                          stroke="black", **{"stroke-width": "1"})
        ET.SubElement(root, "title").text = "Atelier pen centerlines"
        for name, runs in self.groups.items():
            group = ET.SubElement(root, "g", id=name)
            ET.SubElement(group, "title").text = name.capitalize()
            for run in runs:
                # Fixed decimals preserve the declared precision at large page sizes.
                coords = [f"{x:.6f}".rstrip("0").rstrip(".") + " " + f"{y:.6f}".rstrip("0").rstrip(".")
                          for x, y in run]
                ET.SubElement(group, "path", d="M " + " L ".join(coords))
        ET.indent(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
