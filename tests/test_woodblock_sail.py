"""Behaviour of the woodblock hand and the sail check: fixed blocks pull repeatably, ink stays in
its block, reserved shapes print on bare paper, and the sail rigs keep their seam directions."""
import unittest

import numpy as np

from atelier.checks.sail import junk, sail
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

    def test_misregistration_clips_at_the_sheet_edge_instead_of_wrapping(self):
        white = np.ones((20, 20, 3), np.float32)
        edge = np.zeros((20, 20), np.float32)
        edge[:, 19] = 1
        for name in ("edge-0", "edge-1", "edge-2", "edge-3", "edge-4", "edge-5"):
            out = wb.impress(white, edge, (0, 0, 0), name=name, register=1)
            self.assertGreater(out[:, 0].min(), 0.99, name)

    def test_mirror_rows_do_not_wrap_round_the_sheet(self):
        m = np.zeros(SHAPE, np.float32)
        m[20:60, 150:] = 1                          # a shape touching the right edge
        for calm in (False, True):
            r = wb.mirror(m, 60, "edge", sway=4.0, calm=calm)
            self.assertLess(r[:, :20].max(), 0.05)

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

    def test_calm_mirror_stays_one_shape_below_the_waterline(self):
        boat = square(30, 70, 70, 90)
        r = wb.mirror(boat, 70, "boat", calm=True)
        self.assertLess(r[:70].sum(), 1e-3)
        rows = (r[72:105] > 0.5).any(axis=1)
        self.assertTrue(rows.all())                 # no sliver gaps inside the reflection

    def test_contour_draws_the_edge_not_the_fill(self):
        m = square(30, 90, 40, 120)
        c = wb.contour(m)
        self.assertGreater(c[30, 80], 0.5)
        self.assertLess(c[60, 80], 0.05)

    def test_mirror_lands_below_the_waterline(self):
        boat = square(40, 70, 70, 90)
        r = wb.mirror(boat, 70, "boat")
        self.assertLess(r[:70].sum(), 1e-3)
        self.assertGreater(r[75:100, 60:100].mean(), 0.3)


class SailTest(unittest.TestCase):
    def test_head_climbs_aft_to_a_peak_above_the_throat(self):
        s = sail((300, 600), 200)
        self.assertGreater(s["peak"][0], s["throat"][0])
        self.assertLess(s["peak"][1], s["throat"][1] - 50)

    def test_leech_flares_so_the_foot_is_the_widest_part(self):
        s = sail((300, 600), 200)
        widths = []
        for b in s["battens"]:
            widths.append(b[-1][0] - b[0][0])
        self.assertTrue(all(w2 >= w1 - 1 for w1, w2 in zip(widths, widths[1:])))
        self.assertAlmostEqual(s["clew"][0] - 300, 200)

    def test_battens_fan_from_the_yard_slope_to_flat(self):
        s = sail((300, 600), 200)
        slope = [(b[-1][1] - b[0][1]) / (b[-1][0] - b[0][0]) for b in s["battens"]]
        self.assertLess(slope[0], slope[-1])        # top batten climbs aft (y falls), bottom nearly flat
        self.assertLess(abs(slope[-1]), abs(slope[0]))

    def test_mast_stands_aft_of_the_luff_and_above_the_peak(self):
        s = sail((300, 600), 200)
        self.assertGreater(s["mast"][0][0], 300)
        self.assertLess(s["mast"][1][1], s["peak"][1])

    def test_junk_has_three_sails_growing_aft_with_the_tallest_peak_last(self):
        boat = junk((100, 700), 500)
        feet = [s["clew"][0] - s["outline"][0][0] for s in boat["sails"]]
        self.assertEqual(len(feet), 3)
        self.assertTrue(feet[0] < feet[1] < feet[2])
        peaks = [s["peak"][1] for s in boat["sails"]]
        self.assertEqual(min(peaks), peaks[2])
        for s in boat["sails"]:
            self.assertLess(s["bounds"][3], 700)    # every sail stands above the waterline


if __name__ == "__main__":
    unittest.main()
