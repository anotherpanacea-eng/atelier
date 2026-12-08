"""Behaviour of the toned-ink hand: where snow lies, and which white sits over the ink."""
import unittest

import numpy as np

from atelier.hands import toned_ink


def cap_height(pts):
    polys = toned_ink.snow_cap(np.asarray(pts, float), 8, np.random.default_rng(1), lump=0.0)
    return max((max(p[1] for p in poly) - min(p[1] for p in poly) for poly in polys), default=0.0)


class SnowCapTest(unittest.TestCase):
    def test_snow_lies_on_level_lines_and_not_on_upright_ones(self):
        level = [(x, 100.0) for x in range(0, 200, 5)]
        upright = [(100.0, y) for y in range(0, 200, 5)]
        self.assertGreater(cap_height(level), 6)
        self.assertEqual(toned_ink.snow_cap(np.asarray(upright, float), 8, np.random.default_rng(1)), [])

    def test_snow_sits_above_the_line(self):
        level = np.asarray([(x, 100.0) for x in range(0, 200, 5)])
        poly = np.asarray(toned_ink.snow_cap(level, 8, np.random.default_rng(1), lump=0.0)[0])
        self.assertLess(poly[:, 1].min(), 95)
        self.assertLessEqual(poly[:, 1].max(), 101.6)


class LayTest(unittest.TestCase):
    def test_snow_covers_the_ink_and_sky_white_does_not(self):
        sheet = np.ones((1, 1, 3)) * np.asarray(toned_ink.PAPER, float)
        one = np.ones((1, 1))
        over = toned_ink.lay(sheet, one, over=one)[0, 0]
        back = toned_ink.lay(sheet, one, back=one)[0, 0]
        self.assertGreater(over.mean(), 180)
        self.assertLess(back.mean(), 60)

    def test_sky_white_is_cut_where_a_nearer_thing_stands(self):
        sheet = np.ones((1, 1, 3)) * np.asarray(toned_ink.PAPER, float)
        zero, one = np.zeros((1, 1)), np.ones((1, 1))
        img = toned_ink.lay(sheet, zero, back=one, hidden=one)
        self.assertTrue(np.array_equal(img, sheet.astype(np.uint8)))


if __name__ == "__main__":
    unittest.main()
