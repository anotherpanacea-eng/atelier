"""Behaviour of the A/B difference check: counts, bounding box, the box verdict and the CLI exit code."""
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

import numpy as np
from PIL import Image

from atelier.method import abdiff


def plate(seed=0, w=120, h=80):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, (h, w, 3), dtype=np.uint8)


class AbdiffTest(unittest.TestCase):
    def test_identical_plates(self):
        a = Image.fromarray(plate())
        report = abdiff.compare(a, a.copy())
        self.assertEqual(report["verdict"], "identical")
        self.assertEqual(report["differing"], 0)
        self.assertIsNone(report["bbox"])

    def test_change_inside_box_is_contained(self):
        a = plate()
        b = a.copy()
        b[20:30, 40:60] = 255 - b[20:30, 40:60]
        report = abdiff.compare(Image.fromarray(a), Image.fromarray(b), box=(35, 15, 70, 40))
        self.assertEqual(report["bbox"], [40, 20, 60, 30])
        self.assertEqual(report["differing_outside_box"], 0)
        self.assertEqual(report["verdict"], "contained")

    def test_one_stray_pixel_outside_box_leaks(self):
        # The failure an A/B study must catch: a random stream that diverged and moved one mark.
        a = plate()
        b = a.copy()
        b[20:30, 40:60] = 0
        b[70, 5] = (a[70, 5].astype(int) + 1) % 256
        report = abdiff.compare(Image.fromarray(a), Image.fromarray(b), box=(35, 15, 70, 40))
        self.assertEqual(report["differing_outside_box"], 1)
        self.assertEqual(report["verdict"], "leaked")

    def test_png_round_trip_compares_equal(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = Image.fromarray(plate())
            a.save(Path(tmp) / "a.png")
            a.convert("RGBA").save(Path(tmp) / "b.png")
            self.assertEqual(abdiff.compare(Path(tmp) / "a.png", Path(tmp) / "b.png")["verdict"],
                             "identical")

    def test_size_mismatch_is_an_error(self):
        with self.assertRaises(ValueError):
            abdiff.compare(Image.fromarray(plate()), Image.fromarray(plate(w=100)))

    def test_bad_box_is_rejected(self):
        for text in ("1,2,3", "10,10,5,20", "a,b,c,d"):
            with self.assertRaises(ValueError):
                abdiff.parse_box(text)

    def test_cli_exit_code_and_map(self):
        a = plate()
        b = a.copy()
        b[0, 0] = 255 - b[0, 0]
        with tempfile.TemporaryDirectory() as tmp:
            Image.fromarray(a).save(Path(tmp) / "a.png")
            Image.fromarray(b).save(Path(tmp) / "b.png")
            root = Path(__file__).resolve().parents[1]
            args = [sys.executable, "-m", "atelier.method.abdiff",
                    str(Path(tmp) / "a.png"), str(Path(tmp) / "b.png")]
            inside = subprocess.run(args + ["--box", "0,0,10,10", "--map", str(Path(tmp) / "m.png")],
                                    cwd=root, capture_output=True, text=True)
            outside = subprocess.run(args + ["--box", "50,50,60,60"], cwd=root,
                                     capture_output=True, text=True)
            self.assertEqual(outside.returncode, 1, outside.stderr)
            self.assertIn("LEAKED", outside.stderr)
            self.assertEqual(inside.returncode, 0, inside.stderr)
            m = np.asarray(Image.open(Path(tmp) / "m.png"))
            self.assertEqual(m[0, 0], 0)
            self.assertEqual(int(m[1:, 1:].min()), 255)


if __name__ == "__main__":
    unittest.main()
