from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from atelier.kit.harness.compare_pen import fixture
from atelier.kit.mediums import linework
from atelier.kit.mediums.scene_burin import BUNDLED_PROFILE, draw_from_scene


class SceneBurinTests(unittest.TestCase):
    def test_hole_seam_and_interior_directions_reach_the_engraver(self):
        scene = fixture()
        subjects = ("left", "right")
        render = linework.render_burin
        sample_lines = linework.streamlines
        layers = []

        def record(theta, region, *args, **kwargs):
            paths = sample_lines(theta, region, *args, **kwargs)
            layers.append((theta, region, paths))
            return paths

        with tempfile.TemporaryDirectory() as folder, patch.object(
                linework, "streamlines", side_effect=record), patch.object(
                linework, "render_burin", wraps=render) as rendered, patch.object(
                linework, "Trace", side_effect=AssertionError("image inference")), patch.object(
                linework, "load_profile", wraps=linework.load_profile) as loaded:
            path = Path(folder) / "plate"
            report = draw_from_scene(scene, path, parts=subjects, seed=np.int64(1))
            with Image.open(path) as image:
                self.assertEqual((image.format, image.size), ("PNG", (480, 360)))
            loaded.assert_called_once_with(str(BUNDLED_PROFILE))
        study = rendered.call_args.args[0]
        self.assertEqual(len(study.outline), 2)
        for ch in study.outline:
            np.testing.assert_array_equal(ch[0], ch[-1])
        self.assertEqual(len(study.chains), 1)
        np.testing.assert_array_equal(study.chains[0][:, 1], 239.5)
        self.assertFalse(study.F[180, 154])
        delta = lambda a, b: abs(np.rad2deg((a-b + np.pi/2) % np.pi - np.pi/2))
        for theta, region, paths in layers[:2]:
            self.assertFalse(region[180, 154])
            self.assertGreater(delta(theta[108, 173], theta[108, 312]), 70)
            for left, right in ((120, 200), (280, 370)):
                self.assertTrue(any(np.count_nonzero(
                    (p[:, 0] >= left) & (p[:, 0] < right) & (p[:, 1] > 80) & (p[:, 1] < 130)
                ) >= 3 for p in paths))
        self.assertAlmostEqual(delta(layers[0][0][108, 173], layers[1][0][108, 173]), 28, places=4)
        self.assertGreater(report["marks"]["modelling lines+dots"], 0)
        self.assertEqual(report["marks"]["leaders"] + report["marks"]["red marks"], 0)

    def test_small_inset_retains_inner_contour_and_wide_frame_excludes_subject(self):
        subjects = ("left", "right")
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "plate.png"
            small = draw_from_scene(fixture(192, 144), p, parts=subjects)
            self.assertEqual(small["marks"]["contour lines"], 3)
            wide = draw_from_scene(fixture(800, 32), p, parts=subjects)
            with Image.open(p) as image:
                self.assertEqual(image.size, (800, 32))
            self.assertEqual(wide["marks"]["contour lines"], 0)
            self.assertEqual(wide["marks"]["modelling lines+dots"], 0)

    def test_invalid_seed_and_missing_part_do_not_write(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "sub" / "plate.png"
            scene = fixture(128, 96)
            for parts, seed in ((("left",), -1), (("missing",), 1)):
                with self.assertRaises(ValueError):
                    draw_from_scene(scene, p, parts=parts, seed=seed)
            self.assertFalse(p.parent.exists())


if __name__ == "__main__":
    unittest.main()
