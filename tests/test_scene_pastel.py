import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from atelier.kit.scene_kit import Scene, lch
from atelier.kit.harness.compare_pen import fixture
from atelier.kit.harness.scenes import _from_masks
from atelier.hands import pastel
from atelier.kit.mediums.scene_pastel import paint_from_scene


class ScenePastelTests(unittest.TestCase):
    def test_authored_passages_and_local_axes_reach_real_stroke_writer(self):
        scene = fixture(161, 121)
        original_left = scene.parts["left"]
        left = scene.ids == original_left
        lower_left = left & (scene.yy >= 60)
        split = scene.mask(lower_left, lch(25, 0, 0), ang=35)
        scene.parts["left"] = [original_left, split]
        scene.form[scene.ids == original_left] = 0
        scene.form[scene.ids == scene.parts["right"]] = np.pi / 2
        profile = copy.deepcopy(pastel.load_profile("pastel_photo"))
        for layer in profile["layers"]:
            layer["angle_jitter"] = 0
        before = copy.deepcopy(profile)
        forms = scene.form.copy()
        written = []
        original = pastel.Sheet.stroke

        def record(sheet, x, y, angle, *args, **kwargs):
            written.append((round(x), round(y), angle))
            return original(sheet, x, y, angle, *args, **kwargs)

        with tempfile.TemporaryDirectory() as folder, patch.object(pastel.Sheet, "stroke", new=record), patch.object(
                pastel, "segment", side_effect=AssertionError("inferred labels")
        ), patch.object(pastel, "directions", side_effect=AssertionError("inferred layer axes")):
            out = Path(folder) / "penless"
            stats = paint_from_scene(scene, profile, out, parts=("left", "right"),
                                     seed=np.int64(2), keep=True)
            with Image.open(out) as im:
                self.assertEqual((im.format, im.size), ("PNG", (161, 121)))
        result = stats["_"]
        labels = result["labels"]
        self.assertTrue((labels[left] == 0).all())
        self.assertTrue((labels[scene.ids == scene.parts["right"]] == 1).all())
        self.assertNotEqual(labels[60, 52], 0)  # opening has its own passage
        self.assertEqual(stats["direction_by"]["authored"], len(np.unique(labels)))
        self.assertEqual(set(result["adj"][0]), {1, labels[60, 52], labels[0, 0]})
        layer_count = sum(n for name, n in stats["marks"].items() if name != "dabs")
        actual = written[:layer_count]
        xs, ys, angles = np.asarray(actual).T
        xs, ys = xs.astype(int), ys.astype(int)
        self.assertTrue(lower_left[ys, xs].any())
        self.assertTrue((left & ~lower_left)[ys, xs].any())
        self.assertTrue((labels[ys, xs] == 1).any())
        np.testing.assert_allclose(pastel._axis(angles-forms[ys, xs]), 0, atol=2e-7)
        self.assertEqual(profile, before)
        np.testing.assert_array_equal(scene.form, forms)

    def test_degenerate_axis_and_pi_alias(self):
        labels = np.zeros((2, 2), np.int64)
        src = np.full((2, 2, 3), .35)
        form = np.array([[0, np.pi / 2], [0, np.pi / 2]], np.float32)
        angles = pastel._axis(np.remainder(form, np.pi, dtype=np.float64))
        _, _, lattice, _ = pastel._authored_passages(src, labels, angles)
        self.assertEqual(lattice[0], 0)
        scene = fixture(96, 80)
        scene.form[:] = 0
        scene.form[:, 48:] = np.pi
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'P.png'
            stats = paint_from_scene(scene, "pastel_photo", path, parts=("left", "right"), keep=True)
        np.testing.assert_allclose(stats["_"]["ang"], 0, atol=1e-7)

    def test_source_visibility_and_failures_before_output(self):
        scene = Scene(48, 40)
        ids = np.full((40, 48), 10, np.int32)
        _from_masks(scene, np.full((40, 48, 3), .4), ids, np.zeros((40, 48)), {})
        scene.parts = {"all": 10, "alias": 10}
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "folder" / "scene.png"
            with self.assertRaisesRegex(ValueError, "overlaps"):
                paint_from_scene(scene, "pastel_photo", out, parts=("all", "alias"))
            with self.assertRaisesRegex(ValueError, "picture-to-pastel"):
                paint_from_scene(scene, "pastel_scene", out, parts=("all",))
            with self.assertRaises(ValueError):
                paint_from_scene(scene, "pastel_photo", out, parts=("all",), seed=True)
            scene.form[0,0] = np.nan
            with self.assertRaisesRegex(ValueError, "scene.form"):
                paint_from_scene(scene, "pastel_photo", out, parts=("all",))
            scene.form[0,0] = 0
            scene.mask(np.ones((40, 48), bool), lch(60, 0, 0))
            with self.assertRaisesRegex(ValueError, "no visible"):
                paint_from_scene(scene, "pastel_photo", out, parts=("all",))
            self.assertFalse(out.parent.exists())


if __name__ == "__main__":
    unittest.main()
