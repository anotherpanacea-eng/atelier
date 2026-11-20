import unittest

import numpy as np

from atelier.checks import object_kit_room as R
from atelier.checks.objects.camera import Camera
from atelier.checks.objects.kit import render_items
from atelier.kit.mediums import scene_splat as SP
from atelier.hands.pastel import lab2rgb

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


def buffers(depth, ids=None, form=None, grey=.5):
    h, w = depth.shape
    out = {"depth": depth, "color": np.full((h, w, 3), grey), "camera": Camera((0, 0, 0), (0, 0, 1), vfov=40)}
    if ids is not None:
        out["ids"] = ids
    if form is not None:
        out["form"] = form
    return out


def luminance(rgb):
    return float((np.asarray(rgb, float) @ (.2126, .7152, .0722)).mean())


class Degenerate(unittest.TestCase):
    def test_isolated_pixel(self):
        depth = np.full((40, 50), np.inf)
        depth[20, 25] = 2.0
        b = buffers(depth)
        _, n, dx, dy, _, _ = SP._geometry(b["camera"], depth, np.where(np.isfinite(depth), 1, 0))
        self.assertTrue(np.isfinite(n).all() and np.isfinite(dx).all() and np.isfinite(dy).all())
        self.assertAlmostEqual(float(np.linalg.norm(n[20, 25])), 1.0, places=6)
        for name in SP.PRESETS:
            img = SP.render_splat(b, name, seed=1, spacing=.1)   # a sample on every pixel
            self.assertEqual(img.shape, (40, 50, 3))

    def test_thin_pole_keeps_its_own_normal(self):
        # A slanted wall (depth grows to the right) and a one-pixel-wide pole in front of it,
        # with a horizontal authored form across the pole.
        h, w = 40, 50
        depth = np.tile(3 + .04 * np.arange(w), (h, 1))
        ids = np.ones((h, w), np.int64)
        depth[:, 25], ids[:, 25] = 1.5, 2
        b = buffers(depth, ids, form=np.zeros((h, w)))
        _, n, _, _, _, _ = SP._geometry(b["camera"], depth, ids)
        self.assertTrue(np.isfinite(n).all())
        pole, wall = n[20, 25], n[20, 24]
        self.assertGreater(-pole @ b["camera"].forward, .99)        # faces the view, not the wall's slant
        self.assertLess(pole @ wall, .99)
        S = SP.surfels(b, "pointillist", seed=1, spacing=.1)
        self.assertTrue(np.isfinite(S["tangent"]).all())
        np.testing.assert_allclose(np.linalg.norm(S["tangent"], axis=1), 1, atol=1e-9)
        np.testing.assert_allclose(np.einsum("ij,ij->i", S["tangent"], S["normal"]), 0, atol=1e-9)
        img = SP.render_splat(b, "pointillist", seed=1, spacing=.1)
        self.assertEqual(img.shape, (h, w, 3))

    def test_fallback_normal_is_unit(self):
        depth = np.full((40, 50), np.inf)
        depth[5, 5] = 1e-6
        cam = Camera((0, 0, 0), (0, 0, 1), vfov=40, near=1e-7)
        _, n, dx, dy, _, _ = SP._geometry(cam, depth, np.where(np.isfinite(depth), 1, 0))
        self.assertAlmostEqual(float(np.linalg.norm(n[5, 5])), 1.0, places=9)
        t = SP._form_dir(None, n, dx, dy)
        self.assertAlmostEqual(float(t[5, 5] @ n[5, 5]), 0.0, places=9)

    def test_recovery_finds_a_farther_donor_at_the_right_depth(self):
        # One row of one part: the target at depth 2, twenty nearer donors at depth 5, and one
        # far donor at depth 2. Only the far one is within the depth tolerance.
        w = 40
        depth = np.full((1, w), 5.0)
        depth[0, 0] = depth[0, w - 1] = 2.0
        ids = np.ones((1, w), np.int64)
        good = np.zeros((1, w), bool)
        good[0, 1:21] = good[0, w - 1] = True
        need = np.zeros((1, w), bool)
        need[0, 0] = True
        n = np.zeros((1, w, 3))
        n[0, 1:21] = (0, 0, -1)
        n[0, w - 1] = (.6, 0, -.8)
        n2, _, _, filled = SP._recover(n, n.copy(), n.copy(), good, need, ids, depth)
        self.assertTrue(filled[0, 0])
        np.testing.assert_allclose(n2[0, 0], (.6, 0, -.8))
        # A target with no donor at its depth is left for the view-facing fallback.
        depth[0, w - 1] = 9.0
        _, _, _, filled = SP._recover(n, n.copy(), n.copy(), good, need, ids, depth)
        self.assertFalse(filled[0, 0])

    def test_empty_view_is_the_ground(self):
        depth = np.full((30, 40), np.inf)
        for name in ("pointillist", "mosaic"):
            st = {}
            img = SP.render_splat(buffers(depth, grey=.6), name, seed=1, stats=st)
            self.assertEqual(st["surfels"], 0)
            want = int(.6 * SP.PRESETS[name].ground * 255 + .5)
            self.assertLessEqual(np.abs(img.astype(int) - want).max(), 1)
        self.assertEqual(SP.render_splat(buffers(depth), "cctv", seed=1).shape, (30, 40, 3))

    def test_red_lag_does_not_wrap(self):
        a = np.arange(12, dtype=float).reshape(3, 4)
        out = SP._shift_right(a)
        self.assertTrue(np.array_equal(out[:, 1:], a[:, :-1]))
        self.assertTrue(np.array_equal(out[:, 0], a[:, 0]))
        self.assertTrue(np.array_equal(SP._shift_right(a, 9), np.repeat(a[:, :1], 4, 1)))


class Lighting(unittest.TestCase):
    """The splat keeps the Scene's own light: scenes lit differently stay different."""

    @classmethod
    def setUpClass(cls):
        cam = Camera((.35, .7, -.6), (0, .2, .95), vfov=40)
        items = [R.plinth((0, .95), name="plinth")]
        # The kit's light is a direction; from behind the back wall it leaves the room in shadow.
        cls.lit = render_items(cam, items, W, H, extra=R.neutral_room())
        cls.dark = render_items(cam, items, W, H, extra=R.neutral_room(), light=(.3, .2, 1.0))

    def test_defaults_add_no_light(self):
        for name in ("pointillist", "mosaic"):
            p = SP.PRESETS[name]
            self.assertEqual((p.night, p.lamp), (0.0, None))
        self.assertEqual(SP.PRESETS["pointillist"].pixel, 0)
        self.assertEqual(SP.Preset().pixel, 0)

    def test_surfels_carry_the_scene_colour(self):
        # Without tone jitter each disc has exactly the Scene's lit colour under it, chroma included.
        S = SP.surfels(self.lit, "pointillist", seed=1, tone_jitter=0)
        rgb = np.clip(lab2rgb(self.lit.want), 0, 1)
        self.assertTrue(np.array_equal(S["rgb"], rgb))
        xi = np.clip(S["xy"][:, 0].astype(int), 0, W - 1)
        yi = np.clip(S["xy"][:, 1].astype(int), 0, H - 1)
        self.assertTrue(np.array_equal(S["color"], rgb[yi, xi]))
        chroma = lambda a: float(np.abs(a - a.mean(axis=-1, keepdims=True)).mean())
        out = SP.render_splat(self.lit, "pointillist", seed=1) / 255
        self.assertAlmostEqual(chroma(out) / chroma(rgb), 1, delta=.15)

    def test_pixel_zero_or_none_is_no_grid(self):
        a = SP.render_splat(self.lit, "mosaic", seed=1, pixel=0)
        self.assertTrue(np.array_equal(a, SP.render_splat(self.lit, "mosaic", seed=1, pixel=None)))
        self.assertFalse(np.array_equal(a, SP.render_splat(self.lit, "mosaic", seed=1)))
        self.assertTrue(np.array_equal(SP.render_splat(self.lit, "pointillist", seed=1),
                                       SP.render_splat(self.lit, "pointillist", seed=1, pixel=0)))

    def test_lamp_has_a_fixed_intensity(self):
        cam = Camera((0, 0, 0), (0, 0, 1))
        lamp = SP.lamp_position(cam)
        np.testing.assert_allclose(lamp, cam.eye + .35 * cam.up - .25 * cam.right)
        p = SP.Preset(night=1.0, lamp=(0.0, 0.0, 0.0))

        def lit(dists):
            pos = np.array([(0, 0, d) for d in dists], float)
            S = {"color": np.full((len(dists), 3), .5), "pos": pos, "camera": cam,
                 "normal": np.tile((0.0, 0.0, -1.0), (len(dists), 1))}
            return SP._relight(S, p)[:, 0]

        got = lit([3.0, 6.0])
        np.testing.assert_allclose(got, .5 * (.05 + .8 * np.clip(11.0 / np.array([9.0, 36.0]), 0, 2.5)))
        # No renormalising to the other surfels: a far extra disc changes nothing.
        np.testing.assert_allclose(lit([3.0, 6.0, 40.0])[:2], got)
        self.assertEqual(SP.PRESETS["cctv"].lamp_power, 11.0)

    def test_light_level_ratio_survives(self):
        src = luminance(lab2rgb(self.lit.want)) / luminance(lab2rgb(self.dark.want))
        self.assertGreater(src, 1.15)
        for name in ("pointillist", "mosaic"):
            out = luminance(SP.render_splat(self.lit, name, seed=1) / 255) / luminance(SP.render_splat(self.dark, name, seed=1) / 255)
            self.assertAlmostEqual(out / src, 1, delta=.05, msg=name)

    def test_exposure_ratio_survives(self):
        # The same buffers at a quarter of the light (in linear light).
        s = self.lit
        rgb = np.clip(lab2rgb(s.want), 0, 1)
        lin = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4) * .25
        dim = np.where(lin <= .0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - .055)
        base = {"depth": s.projection.depth, "camera": s.projection.camera, "ids": s.ids, "form": s.form}
        bright, low = dict(base, color=rgb), dict(base, color=dim)
        src = luminance(rgb) / luminance(dim)
        for name in ("pointillist", "mosaic"):
            out = luminance(SP.render_splat(bright, name, seed=1) / 255) / luminance(SP.render_splat(low, name, seed=1) / 255)
            self.assertAlmostEqual(out / src, 1, delta=.05, msg=name)
        # cctv adds its lamp on top of the scene's light; the dim scene still comes out darker.
        self.assertGreater(luminance(SP.render_splat(bright, "cctv", seed=1)) / luminance(SP.render_splat(low, "cctv", seed=1)), 1.5)


if __name__ == "__main__":
    unittest.main()
