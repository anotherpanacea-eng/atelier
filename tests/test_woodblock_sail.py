"""Behaviour of the woodblock hand and the sail check: fixed blocks pull repeatably, ink stays in
its block, reserved shapes print on bare paper, and the sail rigs keep their seam directions."""
import unittest

import numpy as np

from atelier.checks.sail import sail
from atelier.hands import woodblock as wb

SHAPE = (120, 160)


def square(y0, y1, x0, x1):
    m = np.zeros(SHAPE, np.float32)
    m[y0:y1, x0:x1] = 1
    return m


class PressTest(unittest.TestCase):
    def test_same_block_and_ink_pull_identically(self):
        paper = wb.washi(SHAPE)
        block = wb.carve(square(20, 80, 30, 120), "b")
        a = wb.impress(paper, block, (0.3, 0.4, 0.6), name="b")
        b = wb.impress(paper, block, (0.3, 0.4, 0.6), name="b")
        np.testing.assert_array_equal(a, b)

    def test_ink_stays_inside_its_block_and_only_darkens(self):
        paper = wb.washi(SHAPE)
        out = wb.impress(paper, square(40, 80, 50, 110), (0.2, 0.3, 0.5), name="b", register=0)
        np.testing.assert_array_equal(out[:30], paper[:30])
        self.assertTrue(np.all(out <= paper + 1e-6))
        self.assertLess(out[60, 80].mean(), paper[60, 80].mean() * 0.6)

    def test_changing_one_blocks_ink_changes_only_that_block(self):
        paper = wb.washi(SHAPE)
        sky, sea = square(0, 60, 0, 160), square(60, 120, 0, 160)
        base = wb.impress(paper, sky, (0.6, 0.75, 0.9), name="sky", register=0)
        day = wb.impress(base, sea, (0.7, 0.8, 0.9), name="sea", register=0)
        night = wb.impress(base, sea, (0.2, 0.25, 0.4), name="sea", register=0)
        np.testing.assert_array_equal(day[:60], night[:60])
        self.assertLess(night[90].mean(), day[90].mean())

    def test_reserved_shape_prints_on_bare_paper(self):
        paper = wb.washi(SHAPE)
        sail = square(30, 90, 60, 90)
        out = wb.impress(paper, wb.reserve(square(0, 120, 0, 160), sail), (0.3, 0.4, 0.6), name="sky", register=0)
        np.testing.assert_allclose(out[60, 75], paper[60, 75])

    def test_bokashi_grades_from_top_to_bottom(self):
        d = wb.bokashi(SHAPE, 10, 100)
        self.assertEqual(d[0, 0], 1.0)
        self.assertEqual(d[-1, 0], 0.0)
        self.assertTrue(np.all(np.diff(d[:, 5]) <= 0))

    def test_mirror_lands_below_the_waterline(self):
        boat = square(40, 70, 70, 90)
        r = wb.mirror(boat, 70, "boat")
        self.assertLess(r[:70].sum(), 1e-3)
        self.assertGreater(r[75:100, 60:100].mean(), 0.3)


class SailTest(unittest.TestCase):
    def test_panelled_seams_run_vertically(self):
        s = sail((300, 500), 300, 120, style="panelled")
        for seam in s["seams"]:
            xs, ys = zip(*seam)
            self.assertGreater(max(ys) - min(ys), 5 * (max(xs) - min(xs)))

    def test_battened_seams_run_across_and_the_head_is_wider(self):
        s = sail((300, 500), 300, 120, style="battened", lean=0)
        for seam in s["seams"]:
            xs, ys = zip(*seam)
            self.assertGreater(max(xs) - min(xs), 3 * (max(ys) - min(ys)))
        top, bottom = s["seams"][0], s["seams"][-1]
        self.assertGreater(top[-1][0] - top[0][0], bottom[-1][0] - bottom[0][0])

    def test_outline_is_closed_and_sits_on_the_foot(self):
        s = sail((300, 500), 300, 120)
        self.assertEqual(s["outline"][0], s["outline"][-1])
        self.assertAlmostEqual(s["bounds"][3], 500)
        self.assertAlmostEqual(s["bounds"][1], 200)

    def test_belly_bows_the_leeward_edge(self):
        flat = sail((300, 500), 300, 120, belly=0, lean=0)["bounds"][2]
        full = sail((300, 500), 300, 120, belly=0.1, lean=0)["bounds"][2]
        self.assertGreater(full, flat + 10)


if __name__ == "__main__":
    unittest.main()
