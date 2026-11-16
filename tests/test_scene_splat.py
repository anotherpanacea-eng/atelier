import unittest

import numpy as np

from atelier.builders import object_kit_room as R
from atelier.objects.camera import Camera
from atelier.objects.kit import render_items
from atelier.mediums import scene_splat as SP

W, H = 120, 90


def small_scene():
    cam = Camera((.35, .7, -.6), (0, .2, .95), vfov=40)
    return render_items(cam, [R.plinth((0, .95), name="plinth")], W, H, extra=R.neutral_room())


class Splat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = small_scene()

    def test_presets_shape_and_determinism(self):
        for name in SP.PRESETS:
            a = SP.render_splat(self.scene, name, seed=3)
            b = SP.render_splat(self.scene, name, seed=3)
            self.assertEqual(a.shape, (H, W, 3))
            self.assertEqual(a.dtype, np.uint8)
            self.assertTrue(np.array_equal(a, b), name)
        c = SP.render_splat(self.scene, "pointillist", seed=4)
        self.assertFalse(np.array_equal(c, SP.render_splat(self.scene, "pointillist", seed=3)))

    def test_discs_are_long_along_the_form(self):
        S = SP.surfels(self.scene, "pointillist", seed=1)
        self.assertGreater(len(S["xy"]), 300)
        _, _, _, cxx, cxy, cyy = SP._project_cov(S)
        half = np.sqrt(.25 * (cxx - cyy) ** 2 + cxy ** 2)
        ratio = np.sqrt((.5 * (cxx + cyy) + half) / (.5 * (cxx + cyy) - half))
        self.assertGreater(np.median(ratio), 1.5)

    def test_accent_keeps_only_named_parts_coloured(self):
        img = SP.render_splat(self.scene, "pointillist", seed=1, accent=()).astype(int)
        self.assertLessEqual(np.abs(img - img.mean(axis=2, keepdims=True)).max(), 2)

    def test_buffers_dict_matches_scene(self):
        s = self.scene
        buffers = {"lab": s.want, "depth": s.projection.depth, "camera": s.projection.camera,
                   "ids": s.ids, "form": s.form, "parts": s.parts}
        self.assertTrue(np.array_equal(SP.render_splat(s, "mosaic", seed=2), SP.render_splat(buffers, "mosaic", seed=2)))

    def test_unknown_preset(self):
        with self.assertRaises(ValueError):
            SP.render_splat(self.scene, "watercolour")


if __name__ == "__main__":
    unittest.main()
