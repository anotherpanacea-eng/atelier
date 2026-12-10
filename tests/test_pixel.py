"""Pixel sprites (docs/specs/pixel.md): format, PNG/SVG at 1x-8x, sheet, checks, legacy shapes.

All fixtures are invented here or in docs/pixel/example/.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image as PILImage

from atelier.pixel import render as px

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "docs" / "pixel" / "example" / "cast.json"
SCRIPT = ROOT / "atelier" / "pixel" / "render.py"


def rgba(colour):
    if colour is None:
        return (0, 0, 0, 0)
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5)) + (255,)


def pil_pixels(png):
    """Decode with Pillow (independent of the module's decoder), transparent normalised."""
    im = PILImage.open(io.BytesIO(png)).convert("RGBA")
    w, h = im.size
    raw = im.tobytes()
    data = [tuple(raw[i:i + 4]) if raw[i + 3] else (0, 0, 0, 0) for i in range(0, len(raw), 4)]
    return w, h, [tuple(data[y * w:(y + 1) * w]) for y in range(h)]


def cast_from(doc, tmp, palette=None, name="cast.json"):
    path = Path(tmp) / name
    path.write_text(json.dumps(doc), encoding="utf-8")
    return px.load_cast(path, palette=palette)


def sprite(**kw):
    base = {"name": "s", "width": 2, "height": 1, "keys": {"K": "#000000"}, "rows": ["K."]}
    base.update(kw)
    return {"schema": px.SCHEMA, "sprites": [base]}


class ExampleRenders(unittest.TestCase):
    def test_example_passes_check(self):
        cast = px.load_cast(EXAMPLE)
        count, problems = px.check(cast)
        self.assertEqual(problems, [])
        self.assertEqual(count, 5 * 8)
        self.assertEqual([i.stem for i in px.images(cast)],
                         ["cup", "cup-dark", "key", "blink-f0", "blink-f1"])

    def test_png_matches_nearest_neighbour_in_pillow(self):
        for img in px.images(px.load_cast(EXAMPLE)):
            for s in range(1, 9):
                w, h, rows = pil_pixels(px.render_png(img, s))
                self.assertEqual((w, h), (img.width * s, img.height * s))
                expect = [tuple(rgba(c) for c in row) for row in px.nearest(img, s)]
                self.assertEqual(rows, expect, f"{img.stem}@{s}x")

    def test_svg_is_wellformed_and_sized(self):
        img = px.images(px.load_cast(EXAMPLE))[0]
        for s in (1, 3, 8):
            svg = px.render_svg(img, s)
            root = ET.fromstring(svg)
            self.assertEqual((root.get("width"), root.get("height")), (str(8 * s), str(8 * s)))
            self.assertEqual(root.get("viewBox"), "0 0 8 8")
            self.assertTrue(svg.endswith(b"</svg>\n"))
            self.assertNotIn(b"\r", svg)

    def test_svg_runs_are_hand_checked(self):
        img = px.Image("t", 4, 2, (("#000000", "#000000", None, "#ff0000"),
                                   (None, "#ff0000", "#ff0000", "#000000")))
        self.assertEqual(px.render_svg(img, 2).decode().split("\n")[1:3], [
            '<path fill="#000000" d="M0 0h2v1h-2z M3 1h1v1h-1z"/>',
            '<path fill="#ff0000" d="M3 0h1v1h-1z M1 1h2v1h-2z"/>'])

    def test_png_palette_layout(self):
        img = px.Image("t", 2, 1, (("#112233", None),))
        _, _, rows, entries = px.decode_png(px.render_png(img, 1))
        self.assertEqual(entries, [None, "#112233"])
        self.assertEqual(rows, (("#112233", None),))
        png = px.render_png(img, 1)
        self.assertIn(b"tRNS\x00", png)
        opaque = px.render_png(px.Image("t", 1, 1, (("#112233",),)), 1)
        self.assertNotIn(b"tRNS", opaque)

    def test_all_transparent_image(self):
        png = px.render_png(px.Image("t", 2, 2, ((None, None), (None, None))), 3)
        w, h, rows, _ = px.decode_png(png)
        self.assertEqual((w, h), (6, 6))
        self.assertTrue(all(c is None for r in rows for c in r))
        self.assertEqual(px.decode_svg(px.render_svg(px.Image("t", 1, 1, ((None,),)), 1))[4], ((None,),))

    def test_palette_capacity_counts_transparency(self):
        cols = [f"#{i:06x}" for i in range(256)]
        px.render_png(px.Image("t", 256, 1, (tuple(cols),)), 1)
        with self.assertRaises(px.PixelError):
            px.render_png(px.Image("t", 257, 1, (tuple(cols) + (None,),)), 1)

    def test_scales_refused(self):
        img = px.Image("t", 1, 1, (("#000000",),))
        for bad in (0, 9, 1.5, True):
            with self.assertRaises(px.PixelError):
                px.render_png(img, bad)
        self.assertEqual(px.parse_scales("1-8"), list(range(1, 9)))
        self.assertEqual(px.parse_scales("4,1,4"), [1, 4])
        for bad in ("8-1", "0-3", "x", "9", "1-1000000000", ""):
            with self.assertRaises(px.PixelError):
                px.parse_scales(bad)


class ByteIdentity(unittest.TestCase):
    def test_two_processes_different_hash_seeds(self):
        outs = []
        with tempfile.TemporaryDirectory() as tmp:
            for seed in ("1", "2"):
                out = Path(tmp) / seed
                env = dict(os.environ, PYTHONHASHSEED=seed)
                for args in (["render", str(EXAMPLE), "--out", str(out)],
                             ["sheet", str(EXAMPLE), "--out", str(out), "--scale", "3", "--background", "paper"]):
                    subprocess.run([sys.executable, str(SCRIPT), *args], check=True, env=env,
                                   capture_output=True, cwd=tmp)
                outs.append({p.name: p.read_bytes() for p in sorted(out.iterdir())})
        self.assertEqual(len(outs[0]), 5 * 8 * 2 + 2)
        self.assertEqual(outs[0], outs[1])


class Validation(unittest.TestCase):
    def bad(self, doc, palette=None):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(px.PixelError):
                cast_from(doc, tmp, palette)

    def test_rejections(self):
        self.bad(sprite(width=True))
        self.bad(sprite(width=2.0))
        self.bad(sprite(name="a-b"))
        self.bad(sprite(keys={" ": "#000000"}, rows=[" ."]))
        self.bad(sprite(keys={".": "#000000"}))
        self.bad(sprite(keys={"é": "#000000"}, rows=["é."]))
        self.bad(sprite(rows=["KX"]))
        self.bad(sprite(rows=["K"]))
        self.bad(sprite(extra=1))
        self.bad(sprite(variants={"f0": {"K": None}}))
        self.bad(sprite(variants={"v": {"Q": None}}))
        self.bad(sprite(keys={"K": "ink"}))  # name without palette
        self.bad(sprite(frame_ms=10))
        framed = sprite(frames=[])
        del framed["sprites"][0]["rows"]
        self.bad(framed)
        self.bad({**sprite(), "schema": "pixel-sprite/9"})
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(px.PixelError, "exactly one legacy shape"):
                cast_from({"palette": {".": None, "A": "#000000"}, "grids": {"a": ["A"]},
                           "frames": [["A"]], "width": 1, "height": 1}, tmp)
            pal = Path(tmp) / "p.json"
            pal.write_text(json.dumps({"schema": px.PALETTE_SCHEMA, "colors": {"ink": "#000000"}}))
            for ref in (None, "", "C:/abs/palette.json", "/abs/palette.json", "bad\x00.json"):
                with self.assertRaisesRegex(px.PixelError, "relative path"):
                    cast_from({**sprite(), "palette": ref}, tmp, pal)  # valid override given
        self.bad({**sprite(), "note": None})
        self.bad({"palette": {".": None, "A": "#000000"}, "grids": {"_A": ["A"]}})
        doc = {"schema": px.SCHEMA, "sprites": [sprite()["sprites"][0], sprite()["sprites"][0]]}
        self.bad(doc)

    def test_the_valid_bases_are_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            cast_from(sprite(), tmp)
            cast_from({"palette": {".": None, "A": "#000000"}, "grids": {"a": ["A"]}}, tmp)
            cast_from({"palette": {".": None, "A": "#000000"}, "frames": [["A"]], "width": 1, "height": 1}, tmp)

    def test_unused_key_still_resolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            pal = Path(tmp) / "p.json"
            pal.write_text(json.dumps({"schema": px.PALETTE_SCHEMA, "colors": {"ink": "#000000"}}))
            with self.assertRaises(px.PixelError):
                cast_from(sprite(keys={"K": "ink", "Z": "nope"}), tmp, pal)

    def test_repeated_member(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            good = json.dumps(sprite())
            path.write_text(good.replace('{"schema"', '{"note": "a", "note": "b", "schema"', 1))
            with self.assertRaises(px.PixelError):
                px.load_cast(path)

    def test_single_frame_list_gets_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            cast = cast_from({"schema": px.SCHEMA, "sprites": [{"name": "s", "width": 1, "height": 1,
                                                                "keys": {}, "frames": [["."]]}]}, tmp)
        self.assertEqual([i.stem for i in px.images(cast)], ["s-f0"])


class CheckCatchesWrongRenders(unittest.TestCase):
    def setUp(self):
        self.cast = px.load_cast(EXAMPLE)

    def run_with(self, name, fn):
        orig = getattr(px, name)
        try:
            setattr(px, name, fn(orig))
            return px.check(self.cast, [1, 2])[1]
        finally:
            setattr(px, name, orig)

    def test_png_tampering(self):
        def extra_iend(orig):
            return lambda img, s: orig(img, s)[:-12] + px._chunk(b"IEND", b"x")
        self.assertTrue(self.run_with("render_png", extra_iend))

        def trailing(orig):
            def f(img, s):
                data = orig(img, s)
                i = data.index(b"IDAT") - 4
                (n,) = px.struct.unpack(">I", data[i:i + 4])
                body = data[i + 8:i + 8 + n] + b"\x00"
                return data[:i] + px._chunk(b"IDAT", body) + data[i + 12 + n:]
            return f
        self.assertTrue(self.run_with("render_png", trailing))

        def magenta_transparent(orig):
            def f(img, s):
                data = orig(img, s)
                i = data.index(b"PLTE") - 4
                (n,) = px.struct.unpack(">I", data[i:i + 4])
                body = b"\xff\x00\xff" + data[i + 11:i + 8 + n]
                return data[:i] + px._chunk(b"PLTE", body) + data[i + 12 + n:]
            return f
        problems = self.run_with("render_png", magenta_transparent)
        self.assertTrue(any("tRNS" in p for p in problems), problems)

    def test_svg_number_forms(self):
        for old, new in (("M1 1h", "M１ 1h"), ("M1 1h", "M01 1h")):
            def bend(orig, old=old, new=new):
                return lambda img, s: orig(img, s).decode().replace(old, new, 1).encode()
            self.assertTrue(self.run_with("render_svg", bend), new)

    def test_svg_split_run(self):
        def split(orig):
            def f(img, s):
                text = orig(img, s).decode()
                return text.replace('d="M1 1h5v1h-5z', 'd="M1 1h2v1h-2z M3 1h3v1h-3z', 1).encode()
            return f
        problems = self.run_with("render_svg", split)
        self.assertTrue(any("runs" in p for p in problems), problems)

    def test_scales_must_be_real(self):
        with self.assertRaises(px.PixelError):
            px.check(self.cast, [])
        with self.assertRaises(px.PixelError):
            px.check(self.cast, [9])
        self.assertEqual(px.check(self.cast, iter([1, 2]))[0], 10)


class Legacy(unittest.TestCase):
    PAL = {".": None, "A": "#102030", "B": "#a0b0c0"}

    def test_icon_grids(self):
        with tempfile.TemporaryDirectory() as tmp:
            cast = cast_from({"palette": self.PAL, "note": "n", "grids": {"4": ["AAAA", "ABBA", "ABBA", "AAAA"],
                                                                          "2": ["A.", ".B"]}}, tmp)
        self.assertEqual([s.name for s in cast.sprites], ["4", "2"])
        self.assertEqual(px.check(cast)[1], [])

    def test_loop_named_from_stem(self):
        with tempfile.TemporaryDirectory() as tmp:
            cast = cast_from({"palette": self.PAL, "width": 2, "height": 1, "frameMs": 300,
                              "frames": [["AB"], ["BA"]]}, tmp, name="My Loop.json")
        self.assertEqual([i.stem for i in px.images(cast)], ["my_loop-f0", "my_loop-f1"])
        self.assertEqual(cast.sprites[0].frame_ms, 300)

    def test_teaching_shape_and_convert_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "kit").mkdir()
            pal = tmp / "kit" / "palette.json"
            pal.write_text(json.dumps({"schema": px.PALETTE_SCHEMA, "colors": {"ink": "#000000", "sky": "#3366cc"}}))
            src = tmp / "kit" / "dot.json"
            src.write_text(json.dumps({"schema": "pixel-sprite/1", "name": "dot", "width": 2, "height": 1,
                                       "keys": {"K": "ink"}, "variants": {"b": {"K": "sky"}}, "rows": ["K."]}))
            with self.assertRaises(px.PixelError):
                px.load_cast(src)  # needs the palette
            before = px.images(px.load_cast(src, palette=pal))
            dst = tmp / "new" / "cast.json"
            rc = px.main(["convert", str(src), "--palette", str(pal), "--out", str(dst)])
            self.assertEqual(rc, 0)
            doc = json.loads(dst.read_text())
            self.assertEqual(doc["palette"], "../kit/palette.json")
            self.assertEqual(px.images(px.load_cast(dst)), before)
            # loop round trip keeps frame timing
            loop = tmp / "loop.json"
            loop.write_text(json.dumps({"palette": self.PAL, "width": 1, "height": 1, "frameMs": 250,
                                        "frames": [["A"], ["B"]]}))
            out = tmp / "loop2.json"
            self.assertEqual(px.main(["convert", str(loop), "--out", str(out)]), 0)
            again = px.load_cast(out)
            self.assertEqual(again.sprites[0].frame_ms, 250)
            self.assertEqual(px.images(again), px.images(px.load_cast(loop)))
            self.assertEqual(px.main(["convert", str(loop), "--out", str(loop)]), 2)


class Sheet(unittest.TestCase):
    def test_geometry(self):
        a = px.Image("a", 3, 1, (("#000000",) * 3,))
        b = px.Image("b", 1, 3, (("#ff0000",),) * 3)
        w, h, places = px.sheet_layout([a, b], columns=8, gutter=1)
        self.assertEqual((w, h), (10, 5))
        self.assertEqual([(p[1], p[2]) for p in places], [(1, 2), (7, 1)])

    def test_sheet_png_equals_svg_and_background(self):
        cast = px.load_cast(EXAMPLE)
        png, svg, stems = px.contact_sheet(cast, scale=2, columns=2, gutter=1, background="paper")
        w, h, rows, _ = px.decode_png(png)
        self.assertEqual(len(stems), 5)
        self.assertEqual(rows[0][0], "#d6d6d0")  # background fills the gutter
        root = ET.fromstring(svg)
        ns = "{http://www.w3.org/2000/svg}"
        self.assertEqual([g.find(ns + "title").text for g in root.findall(ns + "g")], stems)
        # rasterise the sheet SVG's rect and runs and compare with the PNG at 1x
        vw, vh = map(int, root.get("viewBox").split()[2:])
        grid = [[None] * vw for _ in range(vh)]
        for r in root.findall(ns + "rect"):
            for y in range(vh):
                grid[y] = [r.get("fill")] * vw
        for p in root.iter(ns + "path"):
            for run in px.SVG_RUN.findall(p.get("d")):
                x, y, n, _ = map(int, run)
                for i in range(x, x + n):
                    grid[y][i] = p.get("fill")
        self.assertEqual((w, h), (vw * 2, vh * 2))
        self.assertEqual(tuple(rows[y * 2][x * 2] for y in range(vh) for x in range(vw)),
                         tuple(grid[y][x] for y in range(vh) for x in range(vw)))

    def test_bad_sheet_args(self):
        cast = px.load_cast(EXAMPLE)
        for kw in ({"columns": 0}, {"gutter": -1}, {"background": "nope"}):
            with self.assertRaises(px.PixelError):
                px.contact_sheet(cast, **kw)
        with self.assertRaises(px.PixelError):
            px.contact_sheet(cast, scale=8, columns=1, gutter=400)


class Writing(unittest.TestCase):
    def test_out_inside_repo_refused(self):
        self.assertEqual(px.main(["render", str(EXAMPLE), "--out", str(ROOT / "out-pixel-test")]), 2)
        self.assertFalse((ROOT / "out-pixel-test").exists())

    def test_output_aliasing_input_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            pal = tmp / "palette.json"
            pal.write_text((EXAMPLE.parent / "palette.json").read_text())
            cast = tmp / "cast.json"
            cast.write_text(EXAMPLE.read_text())
            out = tmp / "out"
            out.mkdir()
            os.link(pal, out / "cup@1x.png")
            before = pal.read_bytes()
            self.assertEqual(px.main(["render", str(cast), "--out", str(out)]), 2)
            self.assertEqual(pal.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["cup@1x.png"])

    def test_checkout_detection(self):
        self.assertTrue(px._inside_repo(ROOT / "docs" / "nowhere"))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(px._inside_repo(Path(tmp) / "out"))

    def test_only_unknown_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(px.main(["render", str(EXAMPLE), "--out", tmp, "--only", "nope"]), 2)
            self.assertEqual(os.listdir(tmp), [])
            self.assertEqual(px.main(["render", str(EXAMPLE), "--out", tmp, "--only", "key", "--scales", "2"]), 0)
            self.assertEqual(sorted(os.listdir(tmp)), ["key@2x.png", "key@2x.svg"])


if __name__ == "__main__":
    unittest.main()
