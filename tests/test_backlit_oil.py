"""Behaviour of the backlit-oil hand: glazes tint, scumbles catch, wet paint mixes, depth recedes."""
import unittest

import numpy as np

from atelier.hands import backlit_oil as bo


def two_tone(seed=1):
    """A dried canvas, dark on the left half and light on the right."""
    cv = bo.Canvas(200, 120, np.random.default_rng(seed))
    cv.rgb[:, :100] = (60, 50, 70)
    cv.rgb[:, 100:] = (220, 210, 200)
    return cv


ACROSS = [(0, 60), (200, 60)]


class GlazeTest(unittest.TestCase):
    def test_a_glaze_darkens_both_tones_and_keeps_the_dark_darker(self):
        cv = two_tone()
        before = cv.rgb[50:70].mean(axis=(0, 2)).copy()
        bo.pull(cv, ACROSS, 60, (150, 120, 190), np.random.default_rng(2), opacity=0.6,
                glaze=True)
        after = cv.rgb[50:70].mean(axis=(0, 2))
        self.assertTrue((after[5:195] <= before[5:195] + 1e-9).all())
        self.assertLess(after[20:80].mean(), after[120:180].mean() - 80)

    def test_a_glaze_into_wet_paint_does_less_than_over_a_dried_film(self):
        dried, wet = two_tone(3), two_tone(3)
        wet.wet[:] = 1
        for cv in (dried, wet):
            bo.pull(cv, ACROSS, 60, (100, 80, 160), np.random.default_rng(4), opacity=0.6,
                    glaze=True)
        light = (slice(50, 70), slice(120, 180))
        self.assertLess(dried.rgb[light].mean(), wet.rgb[light].mean() - 10)


    def test_a_glaze_lies_thicker_in_the_hollows_of_the_canvas(self):
        cv = bo.Canvas(200, 120, np.random.default_rng(13), tone=(220, 210, 200))
        bo.pull(cv, ACROSS, 80, (120, 100, 170), np.random.default_rng(14), opacity=0.8,
                glaze=True)
        band = (slice(40, 80), slice(20, 180))
        tooth, value = cv.tooth[band].ravel(), cv.rgb[band].mean(axis=2).ravel()
        self.assertGreater(np.corrcoef(tooth, value)[0, 1], 0.3)  # high threads stay lighter


class WeaveTest(unittest.TestCase):
    def test_the_weave_has_threads_but_no_fixed_period(self):
        w = bo.weave(400, 400, np.random.default_rng(15))
        row = w[200] - w[200].mean()
        spec = np.abs(np.fft.rfft(row))[5:]
        self.assertGreater(w.std(), 0.15)  # visible threads
        self.assertLess(spec.max() / spec.mean(), 12)  # no single spike: not a screen


class ScumbleTest(unittest.TestCase):
    def test_a_dry_scumble_lays_more_on_ridges_than_in_hollows(self):
        cv = bo.Canvas(200, 120, np.random.default_rng(5), tone=(60, 50, 70))
        cv.height[:, :100] = 0.95  # a ridged film on the left, smooth on the right
        laid = bo.pull(cv, ACROSS, 60, (250, 235, 215), np.random.default_rng(6), load=0.6,
                       drag=True, opacity=0.8)
        ridges, hollows = laid[45:75, 20:80].mean(), laid[45:75, 120:180].mean()
        self.assertGreater(ridges, hollows * 1.8)
        self.assertGreater(hollows, 0.05)  # a veil, not nothing: the light still passes

    def test_pale_paint_scumbled_over_dark_turns_cooler_than_over_light(self):
        cv = two_tone(7)
        cv.height[:] = 0.95
        bo.pull(cv, ACROSS, 60, (240, 225, 205), np.random.default_rng(8), load=1.0,
                drag=True, opacity=0.9)
        dark = cv.rgb[50:70, 20:80].mean(axis=(0, 1))
        light = cv.rgb[50:70, 120:180].mean(axis=(0, 1))
        self.assertGreater(dark[2] - dark[0], light[2] - light[0])  # bluer for its red


class WetTest(unittest.TestCase):
    def test_a_stroke_into_wet_paint_picks_some_of_it_up(self):
        dried, wet = two_tone(9), two_tone(9)
        wet.wet[:] = 1
        for cv in (dried, wet):
            bo.pull(cv, ACROSS, 60, (240, 200, 60), np.random.default_rng(10), streak=0)
        band = (slice(55, 65), slice(30, 70))
        self.assertGreater(np.abs(dried.rgb[band] - wet.rgb[band]).mean(), 8)
        bo.dry(wet)
        self.assertEqual(wet.wet.max(), 0)


class RoundLimbTest(unittest.TestCase):
    def test_a_limb_against_the_light_is_lighter_on_its_sun_side_with_a_warm_rim(self):
        cv = bo.Canvas(300, 200, np.random.default_rng(16), tone=(230, 220, 225))
        bo.round_limb(cv, [(150, 190), (150, 10)], 80, 70, sun_side=-1,
                      rng=np.random.default_rng(17))
        across = cv.rgb[60:140, 100:200].mean(axis=0)  # x from 100 to 200; the sun is at left
        value = across.mean(axis=1)
        self.assertGreater(value[15:50].mean(), value[50:85].mean() + 10)  # sun half lighter
        warmth = across[:, 0] - across[:, 2]
        self.assertGreater(warmth[8:18].max(), warmth[40:60].mean() + 15)  # a warm sun-side rim


class DepthTest(unittest.TestCase):
    def test_far_things_are_smaller_and_nearer_the_haze_but_still_marks(self):
        haze = np.array((205, 190, 210), float)
        near_size, near_col = bo.by_depth(0.0, 120, haze)
        far_size, far_col = bo.by_depth(0.9, 120, haze)
        self.assertGreater(near_size, far_size * 8)
        self.assertLess(np.abs(far_col - haze).sum(), np.abs(near_col - haze).sum())
        self.assertGreater(np.abs(far_col - haze).sum(), 60)

    def test_a_near_crow_paints_a_dark_silhouette_and_a_far_one_a_small_flick(self):
        haze = (205, 190, 210)
        near = bo.Canvas(300, 300, np.random.default_rng(11), tone=haze)
        bo.crow(near, (150, 150), 0.0, haze, 0.3, np.random.default_rng(12))
        far = bo.Canvas(300, 300, np.random.default_rng(11), tone=haze)
        bo.crow(far, (150, 150), 0.85, haze, 0.3, np.random.default_rng(12))
        dark_near = (near.rgb.mean(axis=2) < 120).sum()
        marked_far = (np.abs(far.rgb - haze).sum(axis=2) > 30).sum()
        self.assertGreater(dark_near, 1500)
        self.assertGreater(marked_far, 5)
        self.assertLess(marked_far, dark_near / 10)


class FanTest(unittest.TestCase):
    def test_a_wider_soft_edge_spreads_the_light_into_the_shadow(self):
        light = bo.fan((100, 0), [(np.radians(80), np.radians(88))])
        just_out = (100 + 200 * np.cos(np.radians(89.2)), 200 * np.sin(np.radians(89.2)))
        self.assertLess(float(light(*just_out)), 0.01)
        self.assertGreater(float(light(*just_out, soft=0.06)), 0.15)

    def test_light_falls_inside_a_wedge_and_not_between(self):
        light = bo.fan((100, 0), [(np.radians(80), np.radians(88)),
                                  (np.radians(100), np.radians(110))])
        down = lambda deg, r=200: (100 + r * np.cos(np.radians(deg)), r * np.sin(np.radians(deg)))
        self.assertGreater(float(light(*down(84))), 0.99)
        self.assertGreater(float(light(*down(105))), 0.99)
        self.assertLess(float(light(*down(94))), 0.01)


if __name__ == "__main__":
    unittest.main()
