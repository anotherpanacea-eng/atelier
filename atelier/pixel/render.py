"""Pixel sprites: one grid format, nearest-neighbour PNG and SVG at 1x-8x.

Standard library only, so a project can run it by path from its own folder:

    python <atelier>/atelier/pixel/render.py render cast.json --out out
    python <atelier>/atelier/pixel/render.py sheet cast.json --out out --scale 4
    python <atelier>/atelier/pixel/render.py check cast.json

The format and the rules are in docs/specs/pixel.md. A project's palette and cast
live in the project's own folder, never in this repo.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import struct
import sys
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

SCHEMA = "atelier-pixel/1"
PALETTE_SCHEMA = "atelier-pixel-palette/1"
LEGACY_SPRITE_SCHEMA = "pixel-sprite/1"
MIN_SCALE, MAX_SCALE = 1, 8
MAX_SIDE = 256
MAX_SHEET_PIXELS = 16_777_216

COLOR_NAME = re.compile(r"[a-z][a-z0-9_]*\Z")
SPRITE_NAME = re.compile(r"[a-z0-9][a-z0-9_]*\Z")
FRAME_LIKE = re.compile(r"f[0-9]+\Z")
HEX = re.compile(r"#[0-9a-fA-F]{6}\Z")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SHEET_STEM = "_sheet"


class PixelError(ValueError):
    """A cast, palette or argument breaks the format."""


# ---------------------------------------------------------------- data


@dataclass(frozen=True)
class Image:
    """One renderable picture: a grid of colours ('#rrggbb' or None)."""

    stem: str
    width: int
    height: int
    pixels: tuple  # tuple of rows, each a tuple of '#rrggbb' or None


@dataclass
class Sprite:
    name: str
    width: int
    height: int
    keys: dict  # char -> '#rrggbb' or None (resolved)
    frames: list  # list of row lists
    variants: dict  # name -> {char: '#rrggbb' or None}
    frame_ms: int | None = None
    note: str | None = None
    uses_frames: bool = False


@dataclass
class Cast:
    sprites: list
    colors: dict  # palette name -> '#rrggbb'
    inputs: list = field(default_factory=list)  # files read (cast, palette)
    note: str | None = None


# ---------------------------------------------------------------- loading


def _fail(where, msg):
    raise PixelError(f"{where}: {msg}")


def _no_dupes(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise PixelError(f"repeated JSON member {k!r}")
        out[k] = v
    return out


def _read_json(path):
    path = Path(path)
    try:
        return json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=_no_dupes)
    except UnicodeDecodeError:
        _fail(path.name, "not UTF-8")
    except json.JSONDecodeError as exc:
        _fail(path.name, f"not valid JSON ({exc})")
    except PixelError as exc:
        _fail(path.name, str(exc))


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _check_fields(obj, allowed, where):
    if not isinstance(obj, dict):
        _fail(where, "must be an object")
    extra = sorted(set(obj) - set(allowed))
    if extra:
        _fail(where, f"unknown field(s) {extra}")


def _check_note(obj, where):
    if "note" in obj and not isinstance(obj["note"], str):
        _fail(where, "note must be a string")


def load_palette(path):
    return parse_palette(_read_json(path), Path(path).name)


def parse_palette(data, where="palette"):
    _check_fields(data, {"schema", "colors", "note"}, where)
    if data.get("schema") != PALETTE_SCHEMA:
        _fail(where, f"schema must be {PALETTE_SCHEMA!r}")
    _check_note(data, where)
    colors = data.get("colors")
    if not isinstance(colors, dict) or not colors:
        _fail(where, "colors must be a non-empty object")
    out = {}
    for name, value in colors.items():
        if not COLOR_NAME.match(name):
            _fail(where, f"bad colour name {name!r}")
        if not isinstance(value, str) or not HEX.match(value):
            _fail(where, f"colour {name!r} must be #RRGGBB, got {value!r}")
        out[name] = value.lower()
    return out


def _resolve(value, colors, where):
    """A colour reference: palette name, '#RRGGBB' literal or None."""
    if value is None:
        return None
    if not isinstance(value, str):
        _fail(where, f"colour must be a name, #RRGGBB or null, got {value!r}")
    if HEX.match(value):
        return value.lower()
    if COLOR_NAME.match(value):
        if colors is None:
            _fail(where, f"colour name {value!r} used but no palette given")
        if value not in colors:
            _fail(where, f"colour {value!r} is not in the palette")
        return colors[value]
    _fail(where, f"bad colour {value!r}")


def _key_char_ok(ch):
    return isinstance(ch, str) and len(ch) == 1 and 0x21 <= ord(ch) <= 0x7E and ch != "."


def _check_rows(rows, width, height, keys, where):
    if not isinstance(rows, list) or len(rows) != height:
        _fail(where, f"needs a list of {height} rows")
    for y, row in enumerate(rows):
        if not isinstance(row, str) or len(row) != width:
            _fail(where, f"row {y} must be a string of {width} characters")
        for ch in row:
            if ch != "." and ch not in keys:
                _fail(where, f"row {y} uses undefined key {ch!r}")


SPRITE_FIELDS = {"name", "width", "height", "keys", "variants", "rows", "frames", "frame_ms", "note"}


def _parse_sprite(raw, colors, where):
    _check_fields(raw, SPRITE_FIELDS, where)
    name = raw.get("name")
    if not isinstance(name, str) or not SPRITE_NAME.match(name):
        _fail(where, f"bad sprite name {name!r} (use [a-z0-9][a-z0-9_]*)")
    where = f"{where} ({name})"
    _check_note(raw, where)
    width, height = raw.get("width"), raw.get("height")
    for label, side in (("width", width), ("height", height)):
        if not _is_int(side) or not 1 <= side <= MAX_SIDE:
            _fail(where, f"{label} must be an integer 1..{MAX_SIDE}")
    keys_raw = raw.get("keys", {})
    if not isinstance(keys_raw, dict):
        _fail(where, "keys must be an object")
    keys = {}
    for ch, value in keys_raw.items():
        if not _key_char_ok(ch):
            _fail(where, f"key {ch!r} must be one printable ASCII character other than space and '.'")
        keys[ch] = _resolve(value, colors, f"{where} key {ch!r}")
    has_rows, has_frames = "rows" in raw, "frames" in raw
    if has_rows == has_frames:
        _fail(where, "needs exactly one of rows or frames")
    if has_rows:
        if "frame_ms" in raw:
            _fail(where, "frame_ms needs frames")
        frames = [raw["rows"]]
    else:
        frames = raw["frames"]
        if not isinstance(frames, list) or not frames:
            _fail(where, "frames must be a non-empty list")
        if "frame_ms" in raw and (not _is_int(raw["frame_ms"]) or raw["frame_ms"] < 1):
            _fail(where, "frame_ms must be a positive integer")
    for i, rows in enumerate(frames):
        _check_rows(rows, width, height, keys, f"{where} frame {i}" if has_frames else where)
    variants_raw = raw.get("variants", {})
    if not isinstance(variants_raw, dict):
        _fail(where, "variants must be an object")
    variants = {}
    for vname, swaps in variants_raw.items():
        if not SPRITE_NAME.match(vname) or FRAME_LIKE.match(vname):
            _fail(where, f"bad variant name {vname!r}")
        if not isinstance(swaps, dict):
            _fail(where, f"variant {vname!r} must be an object")
        table = {}
        for ch, value in swaps.items():
            if ch not in keys:
                _fail(where, f"variant {vname!r} swaps key {ch!r}, which is not in keys")
            table[ch] = _resolve(value, colors, f"{where} variant {vname!r} key {ch!r}")
        variants[vname] = table
    return Sprite(name, width, height, keys, [list(r) for r in frames], variants,
                  raw.get("frame_ms"), raw.get("note"), uses_frames=has_frames)


def legacy_name(text):
    """Name rule for legacy grids and loops: lower-case, other characters to '_'."""
    name = re.sub(r"[^a-z0-9_]", "_", str(text).lower())
    if not SPRITE_NAME.match(name):
        raise PixelError(f"legacy name {text!r} becomes {name!r}, which is not a valid sprite name")
    return name


def _legacy_keys(inline, where):
    """Icon-grid / loop palette: char -> '#RRGGBB' or null; '.' must be null."""
    if not isinstance(inline, dict):
        _fail(where, "palette must be an object")
    keys = {}
    for ch, value in inline.items():
        if ch == ".":
            if value is not None:
                _fail(where, "'.' must be null (transparent)")
            continue
        if not _key_char_ok(ch):
            _fail(where, f"palette key {ch!r} must be one printable ASCII character")
        if value is not None and not (isinstance(value, str) and HEX.match(value)):
            _fail(where, f"palette entry {ch!r} must be #RRGGBB or null")
        keys[ch] = value
    return keys


def parse_cast(data, *, where="cast", base_dir=None, palette=None, stem="sprite"):
    """Normalise any accepted shape into a Cast.

    palette: an explicit palette path, which overrides the file's own reference.
    """
    if not isinstance(data, dict):
        _fail(where, "must be a JSON object")
    colors, inputs = None, []
    if palette is not None:
        colors = load_palette(palette)
        inputs.append(Path(palette))

    schema = data.get("schema")
    note = data.get("note")
    if "note" in data and not isinstance(note, str):
        _fail(where, "note must be a string")
    if schema == SCHEMA:
        _check_fields(data, {"schema", "palette", "sprites", "note"}, where)
        if "palette" in data:
            ref = data["palette"]
            if (not isinstance(ref, str) or not ref or "\x00" in ref or Path(ref).is_absolute()
                    or Path(ref).drive or Path(ref).root
                    or PureWindowsPath(ref).drive or PureWindowsPath(ref).root):
                _fail(where, "palette must be a relative path string")
            if palette is None:
                p = Path(base_dir or ".") / ref
                colors = load_palette(p)
                inputs.append(p)
        sprites_raw = data.get("sprites")
        if not isinstance(sprites_raw, list) or not sprites_raw:
            _fail(where, "sprites must be a non-empty list")
        sprites = [_parse_sprite(s, colors, f"{where} sprite {i}") for i, s in enumerate(sprites_raw)]
    elif schema == LEGACY_SPRITE_SCHEMA:
        _check_fields(data, SPRITE_FIELDS | {"schema"}, where)
        sprites = [_parse_sprite({k: v for k, v in data.items() if k != "schema"}, colors, where)]
        note = None
    elif schema is not None:
        _fail(where, f"unknown schema {schema!r}; see docs/specs/pixel.md")
    else:
        is_grids = isinstance(data.get("palette"), dict) and "grids" in data
        is_loop = isinstance(data.get("palette"), dict) and "frames" in data
        if is_grids == is_loop:
            _fail(where, "not an atelier-pixel/1 cast and not exactly one legacy shape")
        keys = _legacy_keys(data["palette"], where)
        if is_grids:
            _check_fields(data, {"palette", "grids", "note"}, where)
            if not isinstance(data["grids"], dict) or not data["grids"]:
                _fail(where, "grids must be a non-empty object")
            sprites = []
            for gname, rows in data["grids"].items():
                gw = f"{where} grid {gname!r}"
                if not isinstance(rows, list) or not rows or not isinstance(rows[0], str):
                    _fail(gw, "must be a non-empty list of row strings")
                sprites.append(_parse_sprite({"name": legacy_name(gname), "width": len(rows[0]),
                                              "height": len(rows), "keys": keys, "rows": rows}, None, gw))
        else:
            _check_fields(data, {"palette", "frames", "width", "height", "frameMs", "note"}, where)
            raw = {"name": legacy_name(stem), "width": data.get("width"), "height": data.get("height"),
                   "keys": keys, "frames": data["frames"]}
            if "frameMs" in data:
                raw["frame_ms"] = data["frameMs"]
            sprites = [_parse_sprite(raw, None, where)]
    if note is not None and not isinstance(note, str):
        _fail(where, "note must be a string")
    names = [s.name for s in sprites]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        _fail(where, f"duplicate sprite name(s) {dupes}")
    return Cast(sprites, colors or {}, inputs, note)


def load_cast(path, palette=None):
    path = Path(path)
    cast = parse_cast(_read_json(path), where=path.name, base_dir=path.parent, palette=palette, stem=path.stem)
    cast.inputs.insert(0, path)
    return cast


# ---------------------------------------------------------------- images


def images(cast, only=None):
    """Every (variant, frame) picture, in the spec's order."""
    if only:
        missing = sorted(set(only) - {s.name for s in cast.sprites})
        if missing:
            raise PixelError(f"no sprite named {missing}")
    out = []
    for sprite in cast.sprites:
        if only and sprite.name not in only:
            continue
        for vname in [None] + sorted(sprite.variants):
            table = dict(sprite.keys)
            if vname is not None:
                table.update(sprite.variants[vname])
            for i, rows in enumerate(sprite.frames):
                stem = sprite.name
                if vname is not None:
                    stem += f"-{vname}"
                if sprite.uses_frames:
                    stem += f"-f{i}"
                pixels = tuple(tuple(None if ch == "." else table[ch] for ch in row) for row in rows)
                out.append(Image(stem, sprite.width, sprite.height, pixels))
    stems = [i.stem for i in out]
    if len(set(stems)) != len(stems):
        raise PixelError("two images would get the same file name")
    return out


def _check_scale(scale):
    if not _is_int(scale) or not MIN_SCALE <= scale <= MAX_SCALE:
        raise PixelError(f"scale must be a whole number {MIN_SCALE}..{MAX_SCALE}, got {scale!r}")


def _order(image):
    """Transparent present?, then opaque colours by first appearance (row-major)."""
    seen, opaque, transparent = set(), [], False
    for row in image.pixels:
        for c in row:
            if c is None:
                transparent = True
            elif c not in seen:
                seen.add(c)
                opaque.append(c)
    return transparent, opaque


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def render_png(image, scale):
    _check_scale(scale)
    transparent, opaque = _order(image)
    if not opaque:
        transparent = True
    entries = ([None] if transparent else []) + opaque
    if len(entries) > 256:
        raise PixelError(f"{image.stem}: needs {len(entries)} palette entries; an indexed PNG holds 256")
    index = {c: i for i, c in enumerate(entries)}
    plte = b"".join(b"\x00\x00\x00" if c is None else bytes.fromhex(c[1:]) for c in entries)
    w, h = image.width * scale, image.height * scale
    raw = bytearray()
    for row in image.pixels:
        line = b"\x00" + b"".join(bytes([index[c]]) * scale for c in row)
        raw += line * scale
    out = PNG_SIGNATURE + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0))
    out += _chunk(b"PLTE", plte)
    if transparent:
        out += _chunk(b"tRNS", b"\x00")
    out += _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    out += _chunk(b"IEND", b"")
    return out


def _svg_paths(image, dx=0, dy=0):
    """One <path> per opaque colour; maximal horizontal runs, row-major."""
    _, opaque = _order(image)
    runs = {c: [] for c in opaque}
    for y, row in enumerate(image.pixels):
        x = 0
        while x < len(row):
            c, n = row[x], 1
            while x + n < len(row) and row[x + n] == c:
                n += 1
            if c is not None:
                runs[c].append(f"M{x + dx} {y + dy}h{n}v1h-{n}z")
            x += n
    return [f'<path fill="{c}" d="{" ".join(runs[c])}"/>' for c in opaque]


def _svg_head(width, height, scale):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width * scale}" height="{height * scale}" '
            f'viewBox="0 0 {width} {height}" shape-rendering="crispEdges">')


def render_svg(image, scale):
    _check_scale(scale)
    lines = [_svg_head(image.width, image.height, scale)] + _svg_paths(image) + ["</svg>"]
    return ("\n".join(lines) + "\n").encode("utf-8")


# ---------------------------------------------------------------- contact sheet


def sheet_layout(imgs, columns=8, gutter=2):
    """Return (width, height, [(image, x, y)]) at 1x."""
    if not imgs:
        raise PixelError("nothing to put on the sheet")
    if not _is_int(columns) or columns < 1:
        raise PixelError("columns must be a whole number >= 1")
    if not _is_int(gutter) or gutter < 0:
        raise PixelError("gutter must be a whole number >= 0")
    max_w, max_h = max(i.width for i in imgs), max(i.height for i in imgs)
    cell_w, cell_h = max_w + 2 * gutter, max_h + 2 * gutter
    cols = min(columns, len(imgs))
    rows = -(-len(imgs) // cols)
    places = []
    for k, img in enumerate(imgs):
        x = (k % cols) * cell_w + gutter + (max_w - img.width) // 2
        y = (k // cols) * cell_h + gutter + (max_h - img.height) // 2
        places.append((img, x, y))
    return cols * cell_w, rows * cell_h, places


def contact_sheet(cast, scale=4, columns=8, gutter=2, background=None, only=None):
    """Return (png_bytes, svg_bytes, stems) for every image of the cast on one canvas."""
    _check_scale(scale)
    bg = _resolve(background, cast.colors or None, "background") if background is not None else None
    if not _is_int(columns) or columns < 1:
        raise PixelError("columns must be a whole number >= 1")
    if not _is_int(gutter) or gutter < 0:
        raise PixelError("gutter must be a whole number >= 0")
    chosen = [s for s in cast.sprites if not only or s.name in only]
    count = sum((1 + len(s.variants)) * len(s.frames) for s in chosen)
    if chosen:  # size check from sprite dimensions, before any pixels are expanded
        cols = min(columns, count)
        cw = max(s.width for s in chosen) + 2 * gutter
        ch = max(s.height for s in chosen) + 2 * gutter
        if cols * cw * (-(-count // cols)) * ch * scale * scale > MAX_SHEET_PIXELS:
            raise PixelError(f"sheet would exceed {MAX_SHEET_PIXELS} pixels")
    imgs = images(cast, only)
    width, height, places = sheet_layout(imgs, columns, gutter)
    grid = [[bg] * width for _ in range(height)]
    for img, x0, y0 in places:
        for y, row in enumerate(img.pixels):
            for x, c in enumerate(row):
                if c is not None:
                    grid[y0 + y][x0 + x] = c
    whole = Image(SHEET_STEM, width, height, tuple(tuple(r) for r in grid))
    png = render_png(whole, scale)
    lines = [_svg_head(width, height, scale)]
    if bg is not None:
        lines.append(f'<rect fill="{bg}" width="{width}" height="{height}"/>')
    for img, x0, y0 in places:
        lines.append(f"<g><title>{img.stem}</title>")
        lines.extend(_svg_paths(img, x0, y0))
        lines.append("</g>")
    lines.append("</svg>")
    return png, ("\n".join(lines) + "\n").encode("utf-8"), [i.stem for i in imgs]


# ---------------------------------------------------------------- reading back (checks)


def decode_png(data):
    """Decode the PNG subset render_png writes.

    Returns (width, height, rows of colours, palette entries). Anything outside the
    subset (extra chunks, wrong lengths, trailing bytes, partial alpha) is an error.
    """
    if data[:8] != PNG_SIGNATURE:
        raise PixelError("not a PNG")
    pos, chunks = 8, []
    while pos < len(data):
        if pos + 12 > len(data):
            raise PixelError("truncated chunk")
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        if pos + 12 + length > len(data):
            raise PixelError("truncated chunk")
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])
        if zlib.crc32(kind + body) & 0xFFFFFFFF != crc:
            raise PixelError(f"bad CRC in {kind!r}")
        chunks.append((kind, body))
        pos += 12 + length
    kinds = [k for k, _ in chunks]
    if kinds not in ([b"IHDR", b"PLTE", b"IDAT", b"IEND"], [b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"]):
        raise PixelError(f"unexpected chunk order {kinds}")
    body = dict(chunks)
    if len(body[b"IHDR"]) != 13 or body[b"IEND"] != b"":
        raise PixelError("bad IHDR or IEND length")
    w, h, depth, ctype, comp, filt, lace = struct.unpack(">IIBBBBB", body[b"IHDR"])
    if (depth, ctype, comp, filt, lace) != (8, 3, 0, 0, 0) or not w or not h:
        raise PixelError("not an 8-bit indexed, non-interlaced PNG")
    plte, trns = body[b"PLTE"], body.get(b"tRNS")
    if not plte or len(plte) % 3 or len(plte) > 768:
        raise PixelError("bad PLTE")
    if trns is not None and (trns != b"\x00" or plte[:3] != b"\x00\x00\x00"):
        raise PixelError("tRNS must be one zero byte over a black first PLTE entry")
    entries = ["#" + plte[3 * i:3 * i + 3].hex() for i in range(len(plte) // 3)]
    if trns is not None:
        entries[0] = None
    d = zlib.decompressobj()
    try:
        raw = d.decompress(body[b"IDAT"])
    except zlib.error as exc:
        raise PixelError(f"bad IDAT ({exc})") from None
    if not d.eof or d.unused_data or len(raw) != h * (w + 1):
        raise PixelError("IDAT is not one complete stream of the right size")
    rows = []
    for y in range(h):
        line = raw[y * (w + 1):(y + 1) * (w + 1)]
        if line[0] != 0:
            raise PixelError("unexpected filter")
        if max(line[1:]) >= len(entries):
            raise PixelError("palette index out of range")
        rows.append(tuple(entries[b] for b in line[1:]))
    return w, h, tuple(rows), entries


# Canonical ASCII integers only: no Unicode digits, no leading zeros.
_POS = r"([1-9][0-9]*)"
_NAT = r"(0|[1-9][0-9]*)"
SVG_HEAD = re.compile(rf'<svg xmlns="http://www\.w3\.org/2000/svg" width="{_POS}" height="{_POS}" '
                      rf'viewBox="0 0 {_POS} {_POS}" shape-rendering="crispEdges">\Z')
SVG_PATH = re.compile(r'<path fill="(#[0-9a-f]{6})" d="([^"]*)"/>\Z')
SVG_RUN = re.compile(rf"M{_NAT} {_NAT}h{_POS}v1h-{_POS}z")


def decode_svg(data):
    """Parse a sprite SVG render_svg wrote back to (width, height, vb_w, vb_h, rows)."""
    lines = data.decode("utf-8").split("\n")
    if len(lines) < 3 or lines[-1] != "" or lines[-2] != "</svg>":
        raise PixelError("SVG must end with </svg> and a newline")
    m = SVG_HEAD.match(lines[0])
    if not m:
        raise PixelError("SVG header")
    w, h, vw, vh = map(int, m.groups())
    grid = [[None] * vw for _ in range(vh)]
    paths = []
    for line in lines[1:-2]:
        pm = SVG_PATH.match(line)
        if not pm:
            raise PixelError(f"unexpected SVG line {line[:60]!r}")
        colour, d = pm.groups()
        runs = SVG_RUN.findall(d)
        if not runs or " ".join(f"M{a} {b}h{c}v1h-{e}z" for a, b, c, e in runs) != d:
            raise PixelError(f"bad path data {d[:60]!r}")
        paths.append((colour, [tuple(map(int, r[:3])) for r in runs]))
        for run in runs:
            x, y, n, n2 = map(int, run)
            if n != n2 or n < 1 or x + n > vw or y >= vh:
                raise PixelError("run out of bounds")
            for i in range(x, x + n):
                if grid[y][i] is not None:
                    raise PixelError("overlapping runs")
                grid[y][i] = colour
    return w, h, vw, vh, tuple(tuple(r) for r in grid), paths


def nearest(image, scale):
    """Independent nearest-neighbour expansion of the 1x grid (the oracle)."""
    return tuple(tuple(image.pixels[y // scale][x // scale] for x in range(image.width * scale))
                 for y in range(image.height * scale))


def expected_palette(image):
    """Oracle for the PNG palette: transparent first if any, then opaque by first appearance."""
    flat = [c for row in image.pixels for c in row]
    opaque = list(dict.fromkeys(c for c in flat if c is not None))
    return ([None] if None in flat or not opaque else []) + opaque


def expected_paths(image):
    """Oracle for the SVG: (colour, [(x, y, n)]) per opaque colour, maximal runs, row-major."""
    from itertools import groupby
    order = [c for c in expected_palette(image) if c is not None]
    runs = {c: [] for c in order}
    for y, row in enumerate(image.pixels):
        x = 0
        for c, group in groupby(row):
            n = len(list(group))
            if c is not None:
                runs[c].append((x, y, n))
            x += n
    return [(c, runs[c]) for c in order]


def check(cast, scales=range(MIN_SCALE, MAX_SCALE + 1)):
    """Run the spec's checks. Returns (renders checked, list of problems)."""
    scales = list(scales)
    if not scales:
        raise PixelError("no scales to check")
    for s in scales:
        _check_scale(s)
    problems, count = [], 0
    for img in images(cast):
        for s in scales:
            count += 1
            tag = f"{img.stem}@{s}x"
            png, svg = render_png(img, s), render_svg(img, s)
            if png != render_png(img, s):
                problems.append(f"{tag}: PNG bytes differ between renders")
            if svg != render_svg(img, s):
                problems.append(f"{tag}: SVG bytes differ between renders")
            try:
                w, h, rows, entries = decode_png(png)
                if (w, h) != (img.width * s, img.height * s) or rows != nearest(img, s):
                    problems.append(f"{tag}: PNG pixels are not the nearest-neighbour grid")
                if entries != expected_palette(img):
                    problems.append(f"{tag}: PNG palette order is not the specified order")
                sw, sh, vw, vh, grid, paths = decode_svg(svg)
                if (sw, sh) != (w, h) or (vw, vh) != (img.width, img.height) or grid != img.pixels:
                    problems.append(f"{tag}: SVG does not match the grid")
                if paths != expected_paths(img):
                    problems.append(f"{tag}: SVG paths are not the specified runs")
            except (PixelError, struct.error, ValueError) as exc:
                problems.append(f"{tag}: {exc}")
    return count, problems


# ---------------------------------------------------------------- legacy convert


def convert(path, palette=None):
    """Return an atelier-pixel/1 document (dict) for a legacy file.

    For pixel-sprite/1 the sprite is copied as written (colour names kept); pass the
    palette to validate it. The caller records the palette path.
    """
    path = Path(path)
    data = _read_json(path)
    if isinstance(data, dict) and data.get("schema") == SCHEMA:
        raise PixelError(f"{path.name} is already {SCHEMA}")
    cast = parse_cast(data, where=path.name, base_dir=path.parent, palette=palette, stem=path.stem)
    if data.get("schema") == LEGACY_SPRITE_SCHEMA:
        return {"schema": SCHEMA, "sprites": [{k: v for k, v in data.items() if k != "schema"}]}
    sprites = []
    for s in cast.sprites:
        out = {"name": s.name, "width": s.width, "height": s.height, "keys": dict(s.keys)}
        if s.uses_frames:
            out["frames"] = [list(r) for r in s.frames]
            if s.frame_ms is not None:
                out["frame_ms"] = s.frame_ms
        else:
            out["rows"] = list(s.frames[0])
        sprites.append(out)
    doc = {"schema": SCHEMA, "sprites": sprites}
    if cast.note:
        doc["note"] = cast.note
    return doc


# ---------------------------------------------------------------- writing


def _inside_repo(path):
    """True if path (resolved) lies in an atelier checkout: a folder with .git and this module."""
    p = Path(path).resolve()
    for anc in [p, *p.parents]:
        if (anc / ".git").exists() and (anc / "atelier" / "pixel" / "render.py").exists():
            return True
    return False


def _dest(path):
    """The real folder plus the final name, without following a link at the final name."""
    path = Path(path)
    return path.parent.resolve() / path.name


def _guard_targets(targets, inputs):
    names = [t.name for t in targets]
    if len(set(names)) != len(names):
        raise PixelError("two outputs would get the same file name")
    for t in targets:
        if t.exists():
            for src in inputs:
                if Path(src).exists() and os.path.samefile(t, src):
                    raise PixelError(f"output {t.name} is the same file as input {Path(src).name}")


def write_atomic(path, data):
    """Write bytes via a temporary file and a rename, so a link at path is replaced, not followed."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=".pixel-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# ---------------------------------------------------------------- CLI


def parse_scales(text):
    text = str(text).strip()
    try:
        if "-" in text:
            a, b = text.split("-", 1)
            a, b = int(a), int(b)
            _check_scale(a)
            _check_scale(b)
            if a > b:
                raise ValueError
            scales = list(range(a, b + 1))
        else:
            scales = [int(p) for p in text.split(",")]
    except ValueError:
        raise PixelError(f"bad --scales {text!r}; use 1-8, 1,2,4 or 3") from None
    for s in scales:
        _check_scale(s)
    return sorted(set(scales))


def _out_dir(arg):
    out = Path(arg).resolve()
    if _inside_repo(out):
        raise PixelError("--out is inside the atelier checkout; project renders stay in the project's folder")
    out.mkdir(parents=True, exist_ok=True)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="atelier.pixel", description="Pixel sprites: render, sheet, check, convert.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render", help="write PNG and SVG per image per scale")
    r.add_argument("cast")
    r.add_argument("--palette")
    r.add_argument("--out", required=True)
    r.add_argument("--scales", default="1-8")
    r.add_argument("--only", nargs="+")
    sh = sub.add_parser("sheet", help="write a contact sheet")
    sh.add_argument("cast")
    sh.add_argument("--palette")
    sh.add_argument("--out", required=True)
    sh.add_argument("--scale", type=int, default=4)
    sh.add_argument("--columns", type=int, default=8)
    sh.add_argument("--gutter", type=int, default=2)
    sh.add_argument("--background")
    sh.add_argument("--only", nargs="+")
    c = sub.add_parser("check", help="validate, then the determinism and pixel checks at 1x-8x")
    c.add_argument("cast")
    c.add_argument("--palette")
    v = sub.add_parser("convert", help="write a legacy file as atelier-pixel/1")
    v.add_argument("legacy")
    v.add_argument("--palette", help="palette for a pixel-sprite/1 file whose keys name colours")
    v.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "convert":
            src, dst = Path(args.legacy), _dest(args.out)
            if _inside_repo(dst.parent):
                raise PixelError("--out is inside the atelier checkout")
            inputs = [src] + ([Path(args.palette)] if args.palette else [])
            if dst in [i.resolve() for i in inputs]:
                raise PixelError("convert won't write over its input or palette")
            _guard_targets([dst], inputs)
            doc = convert(src, args.palette)
            if args.palette:
                try:
                    rel = os.path.relpath(Path(args.palette).resolve(), dst.parent)
                except ValueError:
                    raise PixelError("no relative path from the output to the palette (different drives?)") from None
                doc = {"schema": SCHEMA, "palette": Path(rel).as_posix(),
                       **{k: v for k, v in doc.items() if k != "schema"}}
            dst.parent.mkdir(parents=True, exist_ok=True)
            write_atomic(dst, (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
            print(f"wrote {dst.name}: {len(doc['sprites'])} sprite(s)")
            return 0
        cast = load_cast(args.cast, palette=args.palette)
        if args.cmd == "check":
            count, problems = check(cast)
            for p in problems:
                print(p)
            print(f"check: {len(images(cast))} image(s) x {MAX_SCALE} scales = {count} renders, "
                  f"{len(problems)} problem(s)")
            return 1 if problems else 0
        if args.cmd == "render":
            scales = parse_scales(args.scales)
            imgs = images(cast, args.only)
            for img in imgs:
                if img.width * MAX_SCALE > 2048 or img.height * MAX_SCALE > 2048:
                    raise PixelError(f"{img.stem} too large")
            out = _out_dir(args.out)
            jobs = [(out / f"{img.stem}@{s}x.{ext}", img, s, ext) for img in imgs for s in scales for ext in ("png", "svg")]
            _guard_targets([j[0] for j in jobs], cast.inputs)
            for path, img, s, ext in jobs:
                write_atomic(path, render_png(img, s) if ext == "png" else render_svg(img, s))
            print(f"render: {len(imgs)} image(s) x {len(scales)} scale(s) -> {out}")
            return 0
        if args.cmd == "sheet":
            png, svg, stems = contact_sheet(cast, args.scale, args.columns, args.gutter, args.background, args.only)
            out = _out_dir(args.out)
            targets = [out / f"{SHEET_STEM}@{args.scale}x.png", out / f"{SHEET_STEM}@{args.scale}x.svg"]
            _guard_targets(targets, cast.inputs)
            write_atomic(targets[0], png)
            write_atomic(targets[1], svg)
            print(f"sheet: {len(stems)} cell(s) -> {out}")
            return 0
    except (PixelError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
