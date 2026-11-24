"""Behaviour of the brief-packet helpers: packet lessons, contact sheets, provenance checks."""
import tempfile
import textwrap
import unittest
from pathlib import Path

from PIL import Image

from atelier.method import packet, provenance, sheet

TEMPLATE = Path(__file__).resolve().parents[1] / "docs" / "method" / "PACKET-TEMPLATE.md"


class PacketTest(unittest.TestCase):
    def test_lessons_number_in_order_and_keep_other_sections(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        text = packet.add_lesson(text, "Storm, not dawn", "A warm horizon band reads as hope.")
        text = packet.add_lesson(text, "Matte snow", "No glitter.\n  Chalky, with paper showing.")
        lessons = text.split("## Lessons", 1)[1].split("## Rules", 1)[0]
        self.assertIn("1. **Storm, not dawn.** A warm horizon band reads as hope.", lessons)
        self.assertIn("2. **Matte snow.** No glitter. Chalky, with paper showing.", lessons)
        self.assertLess(lessons.index("1. **Storm"), lessons.index("2. **Matte"))
        self.assertIn("## Rules", text)
        self.assertIn("## The feeling", text)

    def test_continues_existing_numbering_after_wrapped_item(self):
        text = "# P\n\n## Lessons\n\n1. **A.** one\n   still one\n2. **B.** two\n\n## Rules\n\nx\n"
        out = packet.add_lesson(text, "C", "three")
        self.assertIn("2. **B.** two\n3. **C.** three\n\n## Rules", out)

    def test_new_lesson_goes_after_an_indented_second_paragraph(self):
        text = "## Lessons\n\n1. **A.** one\n\n   more of one\n\n## Rules\n"
        out = packet.add_lesson(text, "B", "two")
        self.assertLess(out.index("more of one"), out.index("2. **B.**"))

    def test_refuses_packet_without_lessons(self):
        with self.assertRaises(ValueError):
            packet.add_lesson("# P\n\n## Rules\n", "A", "b")


class SheetTest(unittest.TestCase):
    def test_rows_share_width_and_each_row_shares_height(self):
        tall = Image.new("RGB", (160, 256), (200, 0, 0))
        wide = Image.new("RGB", (256, 144), (0, 200, 0))
        out = sheet.contact_sheet([[tall, tall, tall], [wide, wide, wide]], width=1000)
        self.assertEqual(out.width, 1000)
        # Top-left of the first picture is red, top-left of the second row is green.
        self.assertEqual(out.getpixel((sheet.GUTTER + 2, sheet.GUTTER + 2)), (200, 0, 0))
        row1_h = round((1000 - 4 * sheet.GUTTER) / (3 * 160 / 256))
        self.assertEqual(out.getpixel((sheet.GUTTER + 2, 2 * sheet.GUTTER + row1_h + 2)),
                         (0, 200, 0))

    def test_empty_row_is_an_error(self):
        with self.assertRaises(ValueError):
            sheet.contact_sheet([[]])


class ProvenanceTest(unittest.TestCase):
    def _write(self, folder, source, outputs=("cover.png",)):
        script = Path(folder) / "draw.py"
        script.write_text(textwrap.dedent(source), encoding="utf-8")
        import subprocess, sys
        subprocess.run([sys.executable, "-E", "-s", script.name], cwd=folder, check=True)
        return script, [str(Path(folder) / o) for o in outputs]

    def test_deterministic_script_is_clean_and_reproduced(self):
        with tempfile.TemporaryDirectory() as tmp:
            script, outs = self._write(tmp, """
                import numpy as np
                from PIL import Image
                rng = np.random.default_rng(7)
                Image.fromarray(rng.integers(0, 255, (32, 24, 3), dtype=np.uint8)).save("cover.png")
            """)
            report = provenance.check(script, outs)
        self.assertTrue(report["clean"])
        self.assertTrue(report["reproduced"])

    def test_unseeded_script_is_not_reproduced(self):
        with tempfile.TemporaryDirectory() as tmp:
            script, outs = self._write(tmp, """
                import numpy as np
                from PIL import Image
                rng = np.random.default_rng()
                Image.fromarray(rng.integers(0, 255, (32, 24, 3), dtype=np.uint8)).save("cover.png")
            """)
            report = provenance.check(script, outs)
        self.assertFalse(report["reproduced"])

    def _engine(self, folder, source):
        (Path(folder) / "engine.py").write_text(textwrap.dedent(source), encoding="utf-8")

    def test_painter_engine_module_is_copied_and_reproduced(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._engine(tmp, """
                import numpy as np
                def paint(seed):
                    return np.random.default_rng(seed).integers(0, 255, (32, 24, 3), dtype=np.uint8)
            """)
            script, outs = self._write(tmp, """
                from PIL import Image
                import engine
                Image.fromarray(engine.paint(5)).save("cover.png")
            """)
            report = provenance.check(script, outs)
        self.assertEqual(report["verdict"], "pass")
        self.assertIn("engine.py", report["files"])

    def test_image_read_hidden_in_an_engine_module_is_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (24, 32)).save(Path(tmp) / "photo.png")
            self._engine(tmp, """
                import numpy as np
                from PIL import Image
                def paint(seed):
                    return np.asarray(Image.open("photo.png"))
            """)
            script, outs = self._write(tmp, """
                from PIL import Image
                import engine
                Image.fromarray(engine.paint(5)).save("cover.png")
            """)
            report = provenance.check(script, outs)
        self.assertEqual(report["verdict"], "flagged")
        self.assertTrue(report["scan"]["image_reads"][0].startswith("engine.py:"))

    def test_a_crashed_rerun_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "palette.txt").write_text("200 100 50", encoding="utf-8")
            script, outs = self._write(tmp, """
                import numpy as np
                from PIL import Image
                rgb = [int(v) for v in open("palette.txt").read().split()]
                Image.fromarray(np.full((32, 24, 3), rgb, dtype=np.uint8)).save("cover.png")
            """)
            report = provenance.check(script, outs)
        self.assertEqual(report["verdict"], "rerun failed")
        self.assertIn("FileNotFoundError", report["rerun"]["stderr"].strip().splitlines()[-1])
        self.assertIn("palette.txt", report["rerun"]["stderr"].strip().splitlines()[-1])

    def test_cli_reports_a_flagged_script_and_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            script, outs = self._write(tmp, """
                import numpy as np
                from PIL import Image
                Image.fromarray(np.zeros((8, 8, 3), np.uint8)).save("cover.png")
            """)
            (Path(tmp) / "net.py").write_text("import urllib.request\n", encoding="utf-8")
            import subprocess, sys
            proc = subprocess.run([sys.executable, "-m", "atelier.method.provenance", str(script),
                                   "--output", "cover.png"], capture_output=True, text=True,
                                  cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stderr.strip(), "provenance: FLAGGED")

    def test_reexported_readers_dynamic_imports_and_path_changes_are_flagged(self):
        found = provenance.scan(textwrap.dedent("""
            import sys, importlib
            from PIL.Image import open as load_texture
            sys.path.insert(0, "..")
            importlib.import_module("PIL.Image")
            importlib.import_module("urllib.request")
        """))
        self.assertEqual(len(found["reader_imports"]), 2)
        self.assertEqual(len(found["import_path"]), 1)
        self.assertEqual(len(found["network"]), 1)

    def test_aliased_path_edits_and_reader_bindings_are_flagged_but_reads_are_not(self):
        found = provenance.scan(textwrap.dedent("""
            import sys
            from sys import path as search_path
            from importlib import import_module as load
            from PIL import Image
            from .imageio import settings
            search_path.insert(0, "..")
            snapshot = tuple(sys.path)
            load_texture = Image.open
            load(name="PIL.Image")
        """))
        self.assertEqual(found["import_path"], ["7: search_path.insert(...)"])
        self.assertEqual(len(found["reader_imports"]), 2)

    def test_the_rerun_runs_the_bytes_that_were_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._engine(tmp, """
                import numpy as np
                def paint(seed):
                    return np.full((8, 8, 3), 40, np.uint8)
            """)
            script, outs = self._write(tmp, """
                from PIL import Image
                import engine
                Image.fromarray(engine.paint(5)).save("cover.png")
            """)
            inv = provenance.inventory(script)
            self._engine(tmp, """
                def paint(seed):
                    raise SystemExit("changed after the scan")
            """)
            result = provenance.rerun(script, outs, inv["files"])
        self.assertEqual(result["returncode"], 0)
        self.assertTrue(all(e["match"] for e in result["outputs"].values()))

    def test_environments_are_skipped_and_unreadable_files_are_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            script, outs = self._write(tmp, """
                # -*- coding: latin-1 -*-
                import numpy as np
                from PIL import Image
                Image.fromarray(np.zeros((8, 8, 3), np.uint8)).save("cover.png")  # caf\xe9
            """)
            script.write_bytes(script.read_text(encoding="utf-8").encode("latin-1"))
            venv = Path(tmp) / ".venv" / "lib"
            venv.mkdir(parents=True)
            (Path(tmp) / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
            (venv / "dep.py").write_text("import urllib.request\n", encoding="utf-8")
            (Path(tmp) / "env").mkdir()
            (Path(tmp) / "env" / "__init__.py").write_text("FLAT = 1\n", encoding="utf-8")
            first = provenance.check(script, outs)
            self.assertEqual(first["verdict"], "pass")
            self.assertIn("env/__init__.py", first["files"])
            (Path(tmp) / "broken.py").write_text("def (:\n", encoding="utf-8")
            report = provenance.check(script, outs)
        self.assertEqual(report["verdict"], "unverified")
        self.assertTrue(report["unreadable"][0].startswith("broken.py:"))
        self.assertFalse(report["clean"])  # a scan that could not read a file is not clean

    def test_a_file_the_rerun_cannot_copy_leaves_the_scan_unclean(self):
        with tempfile.TemporaryDirectory() as tmp:
            script, outs = self._write(tmp, """
                import numpy as np
                from PIL import Image
                Image.fromarray(np.zeros((8, 8, 3), np.uint8)).save("cover.png")
            """)
            (Path(tmp) / "helper.pyc").write_bytes(b"\x00")
            report = provenance.check(script, outs)
        self.assertEqual(report["verdict"], "unverified")
        self.assertFalse(report["clean"])
        self.assertIsNone(report["rerun"])

    def test_a_rerun_that_runs_out_of_time_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            script, outs = self._write(tmp, """
                import os, time
                import numpy as np
                from PIL import Image
                if "atelier-provenance" in os.getcwd():
                    time.sleep(30)
                Image.fromarray(np.zeros((8, 8, 3), np.uint8)).save("cover.png")
            """)
            report = provenance.check(script, outs, timeout=1)
        self.assertEqual(report["verdict"], "rerun failed")
        self.assertEqual(report["rerun"]["returncode"], "timeout")

    def test_scan_flags_image_reads_network_and_kit(self):
        found = provenance.scan(textwrap.dedent("""
            import urllib.request
            from atelier.kit.scene_kit import Scene
            from PIL import Image
            ref = Image.open("photo.jpg")
        """))
        self.assertEqual(len(found["network"]), 1)
        self.assertEqual(len(found["kit"]), 1)
        self.assertEqual(len(found["image_reads"]), 1)

    def test_scan_flags_aliased_nested_and_direct_image_reads(self):
        found = provenance.scan(textwrap.dedent("""
            import imageio.v3 as reader
            import skimage.io
            from PIL.Image import open as read_image
            reader.imread("study.png")
            skimage.io.imread("study.png")
            read_image("study.png")
        """))
        self.assertEqual(len(found["image_reads"]), 3)

    def test_in_memory_picture_is_clean_and_reproduced(self):
        with tempfile.TemporaryDirectory() as tmp:
            script, outs = self._write(tmp, """
                import numpy as np
                from PIL import Image
                px = np.random.default_rng(3).integers(0, 255, (32, 24, 3), dtype=np.uint8)
                Image.frombuffer("RGB", (24, 32), px.tobytes(), "raw", "RGB", 0, 1).save("cover.png")
            """)
            report = provenance.check(script, outs)
        self.assertTrue(report["clean"])
        self.assertTrue(report["reproduced"])

    def test_local_rebinding_does_not_hide_a_module_level_read(self):
        found = provenance.scan(textwrap.dedent("""
            from PIL import Image
            def money():
                import decimal as Image
                return Image.Decimal("1")
            ref = Image.open("photo.jpg")
        """))
        self.assertEqual(len(found["image_reads"]), 1)

    def test_local_import_shadows_only_inside_its_function(self):
        found = provenance.scan(textwrap.dedent("""
            from PIL import Image
            def settings():
                import json as Image
                return Image.load(open("settings.json"))
        """))
        self.assertEqual(found["image_reads"], [])
        found = provenance.scan(textwrap.dedent("""
            import json as Image
            def reference():
                from PIL import Image
                return Image.open("photo.jpg")
        """))
        self.assertEqual(len(found["image_reads"]), 1)

    def test_defaults_decorators_and_globals_resolve_in_the_right_scope(self):
        found = provenance.scan(textwrap.dedent("""
            from PIL import Image
            def settings(ref=Image.open("photo.jpg")):
                import json as Image
                return ref
        """))
        self.assertEqual(len(found["image_reads"]), 1)
        found = provenance.scan(textwrap.dedent("""
            def setup():
                global read_ref
                from PIL.Image import open as read_ref
            setup()
            read_ref("photo.jpg")
        """))
        self.assertEqual(len(found["image_reads"]), 1)
        found = provenance.scan(textwrap.dedent("""
            from PIL import Image
            def paint(Image):
                return Image.open("not a file read")
        """))
        self.assertEqual(found["image_reads"], [])

    def test_class_nested_and_nonlocal_declarations_resolve(self):
        cases = {
            "class global": """
                class Setup:
                    global read_ref
                    from PIL.Image import open as read_ref
                read_ref("photo.jpg")
            """,
            "nested global": """
                def outer(read_ref):
                    def inner():
                        global read_ref
                        from PIL.Image import open as read_ref
                    inner()
                    def later():
                        global read_ref
                        return read_ref("photo.jpg")
                    return later()
            """,
            "nonlocal": """
                def outer():
                    read_ref = None
                    def setup():
                        nonlocal read_ref
                        from PIL.Image import open as read_ref
                    setup()
                    return read_ref("photo.jpg")
            """,
            "annotation": """
                from PIL import Image
                def paint(ref: type(Image.open("photo.jpg"))) -> type(Image.open("b.jpg")):
                    import json as Image
                    return ref
            """,
        }
        for label, source in cases.items():
            with self.subTest(label):
                found = provenance.scan(textwrap.dedent(source))
                self.assertEqual(len(found["image_reads"]), 2 if label == "annotation" else 1, label)

    def test_lambdas_in_headers_and_nonlocal_owners(self):
        found = provenance.scan(textwrap.dedent("""
            from PIL import Image
            def paint(tone=lambda x: Image.open(x), ref: (lambda: 1) = None): pass
            class Plate((lambda: object)()): pass
        """))
        self.assertEqual(len(found["image_reads"]), 1)
        found = provenance.scan(textwrap.dedent("""
            from PIL.Image import open as read_ref
            def outer():
                read_ref = str
                def inner():
                    nonlocal read_ref
                    return read_ref("not a file read")
                return inner()
        """))
        self.assertEqual(found["image_reads"], [])
        found = provenance.scan(textwrap.dedent("""
            def outer():
                try:
                    pass
                except Exception as read_ref:
                    pass
                def setup():
                    nonlocal read_ref
                    from PIL.Image import open as read_ref
                setup()
                return read_ref("photo.jpg")
        """))
        self.assertEqual(len(found["image_reads"]), 1)

    def test_match_captures_own_nonlocal_names(self):
        found = provenance.scan(textwrap.dedent("""
            def outer(value):
                match value:
                    case [*read_ref]:
                        pass
                def middle():
                    def setup():
                        nonlocal read_ref
                        from PIL.Image import open as read_ref
                    setup()
                middle()
                return read_ref("photo.jpg")
        """))
        self.assertEqual(len(found["image_reads"]), 1)

    def test_comprehension_target_is_not_an_enclosing_binding(self):
        found = provenance.scan(textwrap.dedent("""
            def outer():
                read_ref = None
                def middle():
                    names = [read_ref for read_ref in range(3)]
                    def setup():
                        nonlocal read_ref
                        from PIL.Image import open as read_ref
                    setup()
                    return names
                middle()
                return read_ref("photo.jpg")
        """))
        self.assertEqual(len(found["image_reads"]), 1)

    def test_comprehension_names_shadow_outer_imports(self):
        found = provenance.scan(textwrap.dedent("""
            from PIL import Image as im
            layers = [im.new("RGB", (4, 4)) for _ in range(2)]
            pixels = [im.load() for im in layers]
            refs = [im.open(p) for p in ["a.jpg"]]
        """))
        self.assertEqual(len(found["image_reads"]), 1)
        found = provenance.scan(textwrap.dedent("""
            from PIL import Image as im
            layers = {}
            [None for layers[im.open("ref.png").size] in [1]]
        """))
        self.assertEqual(len(found["image_reads"]), 1)

    def test_flagged_script_is_not_rerun(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "draw.py"
            script.write_text("import urllib.request\nopen('ran.txt', 'w').write('x')\n", encoding="utf-8")
            report = provenance.check(script, [str(Path(tmp) / "cover.png")])
        self.assertFalse(report["clean"])
        self.assertIsNone(report["rerun"])
        self.assertFalse(report["reproduced"])


if __name__ == "__main__":
    unittest.main()
