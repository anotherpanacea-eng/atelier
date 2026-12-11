"""Behaviour of the knife-oil hand: planes, skips, ridges, smears, raking light, warm shade."""
import unittest

import numpy as np

from atelier.hands import knife_oil as ko


def canvas(seed=1, tone=(110, 80, 60)):
    return ko.Canvas(240, 160, np.random.default_rng(seed), tone=tone)


ACROSS = ((20, 80), (220, 80))


class KnifeTest(unittest.TestCase):
    def test_a_loaded_blade_lays_one_solid_plane_with_a_hard_edge(self):
        cv = canvas()
        laid = ko.knife(cv, *ACROSS, 60, (230, 230, 240), np.random.default_rng(2))
        self.assertGreater(laid[60:100, 30:180].mean(), 0.97)
        col = laid[:, 100]
        self.assertLess(col[40], 0.05)  # beyond the blade: nothing
        rise = np.flatnonzero(col > 0.5)[0]
        self.assertGreater(col[rise + 2], 0.9)  # full within a couple of pixels: a hard edge

    def test_a_lightly_loaded_blade_skips_and_keeps_to_the_high_places(self):
        cv = canvas(3)
        cv.height[:, :120] = 0.9  # old ridged paint on the left, a smooth ground on the right
        laid = ko.knife(cv, *ACROSS, 60, (230, 230, 240), np.random.default_rng(4), load=0.4)
        ridged, smooth = laid[60:100, 30:110].mean(), laid[60:100, 130:200].mean()
        self.assertGreater(ridged, smooth * 2)
        self.assertLess(smooth, 0.6)  # broken, the ground shows

    def test_the_film_stands_higher_at_the_sides_and_the_lip_than_in_the_middle(self):
        cv = canvas(5)
        ko.knife(cv, *ACROSS, 60, (200, 190, 180), np.random.default_rng(6))
        h = cv.height
        middle = h[75:86, 60:140].mean()
        sides = np.r_[h[50:53, 60:140].ravel(), h[108:111, 60:140].ravel()].max()
        lip = h[60:100, 195:222].max(axis=1).mean()
        self.assertGreater(sides, middle + 0.1)
        self.assertGreater(lip, middle + 0.1)

    def test_paint_streaks_along_the_pull_not_across_it(self):
        cv = canvas(7)
        ko.knife(cv, *ACROSS, 60, (180, 170, 160), np.random.default_rng(8), streak=12)
        v = cv.rgb[56:104, 40:180].mean(axis=2)
        self.assertGreater(v.mean(axis=1).std(), 3 * v.mean(axis=0).std())

    def test_a_blade_through_wet_paint_drags_it_and_over_dry_paint_lays_clean(self):
        wet, dried = canvas(9, tone=(30, 30, 160)), canvas(9, tone=(30, 30, 160))
        wet.wet[:] = 1
        for cv in (wet, dried):
            ko.knife(cv, *ACROSS, 60, (240, 220, 40), np.random.default_rng(10), streak=0)
        band = (slice(70, 90), slice(60, 160))
        self.assertGreater(wet.rgb[band][..., 2].mean(), dried.rgb[band][..., 2].mean() + 25)
        self.assertLess(np.abs(dried.rgb[band] - (240, 220, 40)).mean(), 3)


class ReliefTest(unittest.TestCase):
    def test_a_ridge_is_lit_on_the_side_facing_the_light_and_flat_paint_is_unchanged(self):
        cv = canvas(11, tone=(120, 120, 120))
        cv.height[:, 100:140] = 0.8
        im = np.asarray(ko.relief(cv, light=(-1, 0)), float).mean(axis=2)
        self.assertGreater(im[80, 99:102].max(), 140)  # the left flank faces a light from the left
        self.assertLess(im[80, 138:141].min(), 110)
        self.assertAlmostEqual(im[80, 20:80].mean(), 120, delta=1)


class SplitTest(unittest.TestCase):
    def test_lit_planes_go_toward_the_cold_light_and_the_shade_keeps_its_warmth(self):
        leather = (150, 75, 40)
        lit, shade = ko.split(leather, lit=1.0), ko.split(leather, lit=0.0)
        self.assertGreater(lit[2] - lit[0], leather[2] - leather[0] + 60)  # much cooler in light
        self.assertGreater(lit.mean(), np.mean(leather))  # and paler
        self.assertGreater(shade[0], shade[2] + 40)  # the shade is still warm
        self.assertLess(shade.mean(), np.mean(leather))


class PoolTest(unittest.TestCase):
    def test_the_window_turns_over_onto_the_floor(self):
        window = [(100, 100), (200, 100), (200, 250), (100, 250)]
        pool = ko.floor_pool(window, foot_y=300, shear=-0.2, stretch=1.2)
        head, sill = pool[0], pool[3]
        self.assertGreater(head[1], sill[1])  # the window head lands farther out, nearer the eye
        self.assertAlmostEqual(sill[1], 300 + 1.2 * 50)
        self.assertAlmostEqual(head[0], 100 - 0.2 * 200)


if __name__ == "__main__":
    unittest.main()
