import hashlib
import unittest

import numpy as np

from atelier.builders import object_kit_room as R
from atelier.objects import palette as P
from atelier.objects.camera import Camera
from atelier.objects.chair import chair
from atelier.objects.framing import fit_camera, frame_report, out_of_frame
from atelier.objects.glass import drinking_glass, glass_bottle
from atelier.objects.kit import render_items
from atelier.objects.lighting import Lamp, falloff, irradiance, occluded


def digest(scene):
    h = hashlib.md5(scene.ids.tobytes())
    h.update(np.round(scene.want, 5).tobytes())
    h.update(scene.form.tobytes())
    return h.hexdigest()


class Lamps(unittest.TestCase):
    def test_falloff_falls_with_distance(self):
        lamp = Lamp((0, 1, 0), power=2.0, radius=.05)
        d = np.linspace(.05, 4, 40)
        pts = np.stack([0 * d, 1 - d, 0 * d], -1)
        e = irradiance(lamp, pts, np.tile((0, 1.0, 0), (len(d), 1)))
        self.assertTrue(np.all(np.diff(e) < 0))
        self.assertTrue(np.all(np.diff(falloff(lamp, pts)) < 0))
        self.assertAlmostEqual(float(falloff(lamp, [(0, 0, 0)])[0]), 2.0 / (1 + .05 ** 2))

    def test_a_block_between_lamp_and_floor_casts_a_shadow(self):
        tri = np.array([[[-.2, .5, -.2], [.2, .5, -.2], [0, .5, .3]]])
        pts = np.array([(0, 0, 0), (2, 0, 0)], float)
        self.assertEqual(occluded(pts, np.array([0, 1.0, 0]), tri).tolist(), [True, False])

    def test_lamp_lights_the_floor_under_it_more_than_far_away(self):
        _, cam, room = R.single("small_table")
        lamp = Lamp((.6, .8, .6), power=.6, samples=1)
        s = render_items(cam, [], 96, 96, extra=room, lamps=[lamp], ambient=.1, key=0)
        floor = s.want[..., 0][s.ids == s.parts["floor"]]
        self.assertGreater(floor.max() - floor.min(), 5)

    def test_no_lamps_is_the_original_render(self):
        a = R.object_scene("glass", 96, 96)
        items, cam, room = R.single("glass")
        b = render_items(cam, items, 96, 96, extra=room, lamps=(), ambient=.32, key=.68, glow=None, even=0.0)
        self.assertEqual(digest(a), digest(b))

    def test_lamp_renders_are_deterministic(self):
        a = R.lamp_still_life_scene(120, 90)
        b = R.lamp_still_life_scene(120, 90)
        self.assertEqual(digest(a), digest(b))


class Glass(unittest.TestCase):
    def test_value_glass_has_dark_edges_light_middle_and_a_liquid_line(self):
        s = R.lamp_still_life_scene(240, 180)
        for part in ("glass", "glass_edge", "glass_rim", "glass_streak", "glass_drink",
                     "bottle", "bottle_edge", "bottle_streak"):
            self.assertIn(part, s.parts)
        L = s.want[..., 0]
        mean = lambda name: float(L[s.ids == s.parts[name]].mean())
        self.assertLess(mean("glass_edge"), mean("glass") - 15)
        self.assertGreater(mean("glass_streak"), mean("glass"))
        self.assertLess(mean("glass_drink"), mean("glass"))

    def test_value_style_leaves_the_pane_style_unchanged(self):
        a = drinking_glass((0, .3, 1))
        self.assertEqual([m.name for m in a.meshes], ["glass_base", "glass_drink"])
        self.assertTrue(drinking_glass((0, .3, 1), style="value").patches)
        with self.assertRaises(ValueError):
            drinking_glass(style="tin")
        self.assertIn("outline", glass_bottle().info)


class Palette(unittest.TestCase):
    def test_neutral_preset_has_no_warm_cast(self):
        for name, rgb in P.NEUTRAL.greys.items():
            lab = P.rgb2lab(np.asarray(rgb))
            self.assertLess(np.hypot(lab[1], lab[2]), 1.0, name)
        self.assertIsNone(P.NEUTRAL.accent)

    def test_neutralize_keeps_one_accent(self):
        items = P.neutralize([chair()], P.NEUTRAL.with_accent(P.RED), accent="chair")
        self.assertTrue(np.allclose(items[0].meshes[0].color, P.RED))
        grey = P.neutralize([chair()])[0].meshes[0].color
        lab = P.rgb2lab(grey)
        self.assertLess(np.abs(lab[:, 1:]).max(), 1.0)

    def test_hue_lock_holds_the_accent_through_a_warm_lamp_and_a_grade(self):
        items, cam, room = R.single("chair")
        items = P.neutralize(items, P.NEUTRAL.with_accent(P.RED), accent="drape")
        warm = Lamp((.3, 1.3, .5), color=(1.0, .6, .25), power=1.5, samples=1)
        s = render_items(cam, items, 120, 120, extra=room, lamps=[warm], ambient=.15, key=0)
        m = P.part_mask(s, "drape")
        self.assertTrue(m.any())
        ref = P.rgb2lab(np.asarray(P.RED))
        want, chroma = np.degrees(np.arctan2(ref[2], ref[1])), float(np.hypot(ref[1], ref[2]))

        def hue_error(lab):
            h = np.degrees(np.arctan2(lab[:, 2], lab[:, 1]))
            return np.abs((h - want + 180) % 360 - 180)

        P.grade_neutral(s, strength=.7)                  # a muting grade over everything: the red goes muddy
        self.assertLess(np.hypot(s.want[m, 1], s.want[m, 2]).max(), .5 * chroma)
        P.lock_hue(s, "drape", hue=want, chroma=chroma, keep=.9)
        lab = s.want[m]
        self.assertLess(hue_error(lab).max(), .5)
        floor = np.minimum(.9 * chroma, .99 * P.max_chroma(lab[:, 0], np.deg2rad(want)))
        self.assertTrue((np.hypot(lab[:, 1], lab[:, 2]) >= floor - 1e-6).all())
        self.assertGreater(np.median(np.hypot(lab[:, 1], lab[:, 2])), .8 * chroma)
        self.assertLess(np.hypot(s.want[~m, 1], s.want[~m, 2]).max(), 40)   # only the accent is touched


class Framing(unittest.TestCase):
    def test_flags_an_item_out_of_frame_and_fits_it(self):
        cam = Camera((0, 1.2, -1.5), (0, .6, 1.0), vfov=40)
        items = [chair((0, 0, 1.0)), chair((1.6, 0, 1.0), name="chair_cut")]
        report = frame_report(cam, items, 200, 150)
        self.assertTrue(report[0]["inside"])
        self.assertFalse(report[1]["inside"])
        self.assertIn("right", report[1]["cut"])
        self.assertEqual(out_of_frame(cam, items, 200, 150), ["chair_cut"])
        wider = fit_camera(cam, items, 200, 150)
        self.assertGreater(wider.vfov, cam.vfov)
        self.assertEqual(out_of_frame(wider, items, 200, 150), [])
        self.assertIs(fit_camera(cam, items[:1], 200, 150), cam)


if __name__ == "__main__":
    unittest.main()
