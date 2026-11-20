import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from atelier.kit.harness import compare, run


class HarnessVerificationTests(unittest.TestCase):
    def test_verification_rejects_unmatched_selection_and_missing_hash_before_building(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            baseline = root / "expected.json"
            out = root / "renders"
            with patch.object(run, "EXPECTED", str(baseline)), contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(run.main(["--only", "not-a-case", "--out", str(out)]), 2)
                self.assertIn("No harness cases", stderr.getvalue())
                self.assertEqual(run.main(["--only", "head_study__pastel", "--out", str(out)]), 2)
                self.assertIn("No baseline", stderr.getvalue())
                baseline.write_text(json.dumps({"head_study__pastel": {"md5": "broken"}}))
                self.assertEqual(run.main(["--only", "head_study__pastel", "--out", str(out)]), 2)
                self.assertIn("Invalid baseline hash", stderr.getvalue())
            self.assertFalse(out.exists())

    def test_explicit_update_records_environment_and_verifies_new_reference(self):
        class SceneStub:
            def settle(self):
                pass

        def make_render(scene, src, out):
            Image.new("RGB", (12, 8), "black").save(out)

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            expected = root / "expected.json"
            out = root / "renders"
            other_case = {"md5": "a"*32, "shape": [8, 12, 3]}
            expected.write_text(json.dumps({"other__pen": other_case}))
            with patch.multiple(run, EXPECTED=str(expected), SCENES={"stub": lambda *_: SceneStub()},
                                MEDIUMS={"pen": make_render}), patch.object(
                                    run.scene_kit, "layout_image", return_value=Image.new("RGB", (12, 8))
                                ), patch.object(run.platform, "system", return_value="Windows"), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(run.main(["--update", "--out", str(out)]), 0)
                refs = json.loads(expected.read_text())
                report = json.loads((out / "run.json").read_text())
                self.assertEqual(refs["stub__pen"]["runtime"], report["runtime"])
                self.assertIsNone(report["cases"]["stub__pen"]["reference_runtime"])
                self.assertEqual(refs["other__pen"], other_case)
                self.assertEqual(run.main(["--out", str(out)]), 0)
                report = json.loads((out / "run.json").read_text())
                self.assertEqual(report["cases"]["stub__pen"]["reference_runtime"], report["runtime"])

    def test_baseline_file_is_per_platform_only_off_windows(self):
        with tempfile.TemporaryDirectory() as folder:
            expected = Path(folder) / "expected.json"
            darwin = Path(folder) / "expected.darwin.json"
            with patch.object(run, "EXPECTED", str(expected)):
                self.assertEqual(run.expected_paths("Windows"), (str(expected), str(expected)))
                self.assertEqual(run.expected_paths("Darwin"), (str(expected), str(darwin)))
                darwin.write_text("{}")
                self.assertEqual(run.expected_paths("Darwin"), (str(darwin), str(darwin)))
                self.assertEqual(run.expected_paths("Windows"), (str(expected), str(expected)))

    def test_comparison_counts_changed_pixels_and_rejects_mismatched_coordinates(self):
        with tempfile.TemporaryDirectory() as folder:
            base, candidate = [Path(folder) / f"{name}.png" for name in ("base", "candidate")]
            im = Image.new("RGB", (12, 8))
            im.save(base)
            im.putpixel((4, 5), (0, 10, 20))
            im.save(candidate)
            sheet, count = compare.compare(base, candidate, (3, 4, 3, 3))
            self.assertEqual(count, 1)
            self.assertGreater(sheet.height, sheet.width // 2)
            narrow, _ = compare.compare(base, candidate, (4, 0, 1, 8))
            self.assertLess(narrow.height, 1_000)
            with self.assertRaisesRegex(ValueError, "within"):
                compare.compare(base, candidate, (11, 0, 2, 2))
            im.crop((0, 0, 10, 8)).save(candidate)
            with self.assertRaisesRegex(ValueError, "same dimensions"):
                compare.compare(base, candidate)


if __name__ == "__main__":
    unittest.main()
