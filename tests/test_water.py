"""Behaviour of the water hand: reflectance by look-down angle, reflection polarity, glitter streaks."""
import unittest

import numpy as np

from atelier.hands import water


class ReflectanceTest(unittest.TestCase):
    def test_straight_down_is_about_two_percent_and_the_horizon_is_a_mirror(self):
        r = water.reflectance([1.0, 0.0])
        self.assertAlmostEqual(r[0], 0.0204, places=3)
        self.assertAlmostEqual(r[1], 1.0)

    def test_far_water_reflects_more_than_near_water(self):
        r = water.reflectance(water.row_cosines(np.arange(500, 1000), horizon_row=500, focal=1200))
        self.assertTrue(np.all(np.diff(r) < 0))
        self.assertAlmostEqual(r[0], 1.0)


class PolarityTest(unittest.TestCase):
    def test_sail_darker_than_day_sky_reflects_dark_and_lit_sail_against_night_sky_reflects_light(self):
        refl, body = 0.3, 0.05
        self.assertLess(water.reflection_reads(thing=0.4, sky=0.8, body=body, refl=refl), 0)
        self.assertGreater(water.reflection_reads(thing=0.08, sky=0.01, body=body, refl=refl), 0)

    def test_polarity_follows_thing_against_sky_whatever_the_water_body(self):
        for body in (0.0, 0.02, 0.3, 0.9):
            for refl in (0.05, 0.5, 0.95):
                self.assertLess(water.reflection_reads(0.2, 0.6, body, refl), 0)
                self.assertGreater(water.reflection_reads(0.6, 0.2, body, refl), 0)

    def test_uniform_darkening_keeps_day_polarity(self):
        refl, body = 0.4, 0.1
        day = water.reflection_reads(0.4, 0.8, body, refl)
        k = 0.12  # any one multiply of every light in the scene
        night = water.reflection_reads(0.4 * k, 0.8 * k, body * k, refl)
        self.assertAlmostEqual(float(day), float(night))

    def test_rgb_inputs_agree_with_their_luminance(self):
        thing, sky = water.to_linear([0.9, 0.8, 0.6]), water.to_linear([0.2, 0.25, 0.4])
        self.assertGreater(water.reflection_reads(thing, sky, water.to_linear([0.05, 0.08, 0.1]), 0.5), 0)


class GlitterTest(unittest.TestCase):
    shape, horizon, focal = (800, 1200), 300, 1000.0

    def test_calm_water_puts_the_mirror_image_straight_below_the_light(self):
        light = (700, 280)
        s = water.glitter_slopes(self.shape, self.horizon, self.focal, light)
        r, c = np.unravel_index(np.nanargmin(s), s.shape)
        self.assertLess(s[r, c], 0.2)
        self.assertLessEqual(abs(c - light[0]), 1)
        self.assertLessEqual(abs(r - (2 * self.horizon - light[1])), 2)

    def test_streak_is_taller_than_wide_and_rougher_water_lengthens_it(self):
        s = water.glitter_slopes(self.shape, self.horizon, self.focal, (600, 290))
        top, bottom, left, right = water.streak_extent(s, 4.0)
        self.assertGreater(bottom - top, 3 * (right - left))
        calm = water.streak_extent(s, 2.0)
        self.assertGreater(bottom - top, calm[1] - calm[0])

    def test_nothing_glitters_above_the_horizon(self):
        s = water.glitter_slopes(self.shape, self.horizon, self.focal, (600, 290))
        self.assertTrue(np.isnan(s[: self.horizon + 1]).all())


if __name__ == "__main__":
    unittest.main()
