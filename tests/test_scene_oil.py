import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from atelier.kit.scene_kit import Scene, lch
from atelier.kit.harness.scenes import _from_masks
from atelier.kit.mediums import photopaint
from atelier.kit.mediums.scene_oil import _native_pixels, paint_from_scene


class SceneOilTests(unittest.TestCase):
    def test_downsampled_focus_survives_without_a_flat_color_seam(self):
        profile = copy.deepcopy(photopaint.load_profile("oil_photo"))
        profile["brush_floor"] = 160
        palette = photopaint.Palette(profile)
        source = np.full((98, 146, 3), (.55, .50, .45), np.float32)
        mask = np.zeros((65, 97), bool)
        mask[1, 1] = True
        mask = mask[_native_pixels((97, 65), (146, 98))]
        baseline = photopaint.interpret(source, profile, palette)
        with patch.object(photopaint, "_pool_focus", wraps=photopaint._pool_focus) as pool:
            focused = photopaint.interpret(source, profile, palette, focus_mask=mask)
        args = pool.call_args.args
        self.assertLess(args[1], 146)
        early = photopaint._pool_focus(*args)
        self.assertEqual(early.sum(), 1)
        self.assertTrue(early[0, 0])
        for field in ("importance", "finish"):
            self.assertTrue((baseline[field][mask] < 1).any())
            self.assertTrue((focused[field][mask] == 1).all())
        np.testing.assert_allclose(focused["study"], baseline["study"], atol=1e-6)

    def test_direct_renderer_feeds_authored_angles_and_focus_to_real_planner(self):
        S = Scene(97, 65)
        source_ids = np.where(S.xx < 53, 17, 9)
        rgb = np.broadcast_to(np.where(S.xx[..., None] < 53, .42, .68), (65, 97, 3)).copy()
        angles = np.where(S.xx < 53, np.pi / 2, 1.1)
        _from_masks(S, rgb, source_ids, angles, {})
        S.parts = {"focal": 17, "ground": 9}
        cover = (S.xx >= 30) & (S.xx <= 35) & (S.yy >= 30) & (S.yy <= 35)
        S.mask(cover, lch(60, 0, 0), ang=24)
        expected_focus = (source_ids == 17) & ~cover
        profile = copy.deepcopy(photopaint.load_profile("oil_photo"))
        profile_before, form_before = copy.deepcopy(profile), S.form.copy()
        original = photopaint.Painter.plan_stroke
        checked = []

        def record(painter, x, y, w, theta, *args, **kwargs):
            selected, form = painter.st["authored_flow"]
            self.assertTrue((painter.finish[selected] == 1).all())
            self.assertTrue((painter.imp[selected] == 1).all())
            xi, yi = int(round(x)), int(round(y))
            if selected[yi, xi]:
                checked.append((theta[yi, xi], form[yi, xi]))
            return original(painter, x, y, w, theta, *args, **kwargs)

        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "nested"
            with patch.object(photopaint.Painter, "plan_stroke", new=record), patch.object(
                    photopaint, "load_source", side_effect=AssertionError("image loader used")
            ):
                report = paint_from_scene(S, profile, out / "final", parts=("focal",),
                                          focus=("focal",), study_path=out / "study.png")
            with Image.open(out / "final") as image:
                self.assertEqual((image.format, image.mode, image.size), ("PNG", "RGB", (97, 65)))
            self.assertTrue((out / "study_importance.png").is_file())
        self.assertGreater(len(checked), 0)
        theta, form = np.asarray(checked).T
        np.testing.assert_array_equal(theta, form)
        np.testing.assert_allclose(form, np.pi / 2, atol=1e-6)
        self.assertEqual(report["focus_parts"], ["focal"])
        self.assertEqual(report["focus_pixels"], int(expected_focus.sum()))
        self.assertEqual(report["source"], "scene")
        self.assertEqual(len(report["focus"]), 2)
        json.dumps(report)
        self.assertEqual(profile, profile_before)
        np.testing.assert_array_equal(S.form, form_before)

    def test_focus_and_bad_form_fail_before_writing(self):
        S = Scene(40, 40)
        S.parts = {"front": S.mask(S.xx < 20, lch(45, 0, 0))}
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "nested"
            for focus in ("front", ("unknown",), ("front", "front")):
                with self.assertRaises(ValueError):
                    paint_from_scene(S, "oil_photo", out / "oil.png", parts=("front",), focus=focus)
            S.form[0, 0] = np.nan
            with self.assertRaisesRegex(ValueError, "scene.form"):
                paint_from_scene(S, "oil_photo", out / "oil.png", parts=("front",))
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
