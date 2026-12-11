"""Behaviour of the pen-and-ink hand: where bark marks fall, what a nearer form hides, how trees grow."""
import math
import unittest

import numpy as np

from atelier.hands import pen_ink


def upright(width=40.0, height=400.0, x=200.0):
    ys = np.arange(500.0, 500.0 - height, -7.0)
    pts = np.c_[np.full(len(ys), x), ys]
    return pen_ink.Limb(pts, np.full(len(ys), width), "near", 0)


class BarkTest(unittest.TestCase):
    def test_marks_crowd_the_shadow_side_and_leave_the_lit_rim_as_paper(self):
        limb = upright()
        strokes = pen_ink.bark(limb, np.random.default_rng(3), 0.9, 1.0)
        centres = np.array([pts.mean(axis=0) for pts, _ in strokes])
        # light comes from the right, so the shadow side of an upright trunk is its left
        across = (centres[:, 0] - 200.0) / 20.0
        self.assertGreater((across < 0).sum(), 2 * (across > 0).sum())
        self.assertLess((across > 0.8).sum(), 0.03 * len(across))

    def test_marks_do_not_line_up_at_the_limbs_vertices(self):
        # reproduced bug: marks snapped to vertices stacked into rows like tank tread
        limb = upright()
        strokes = pen_ink.bark(limb, np.random.default_rng(4), 0.9, 1.0)
        ys = np.array([pts.mean(axis=0)[1] for pts, _ in strokes])
        offsets = np.mod(ys - 500.0, 7.0)
        hist, _ = np.histogram(offsets, bins=7, range=(0, 7))
        self.assertLess(hist.max(), 2.0 * hist.mean())


class SheetTest(unittest.TestCase):
    def test_a_farther_line_stops_at_a_nearer_trunk_and_a_near_one_does_not(self):
        sheet = pen_ink.Sheet(400, 300, supersample=2)
        sheet.reserve_bodies([upright(40, 480, 200)], "near", hides=("far",))
        across = [(np.array([[20.0, 150.0], [380.0, 150.0]]), 1.0)]
        sheet.lay(across, "far")
        cov = sheet.coverage()
        self.assertGreater(cov[150, 100], 0.3)
        self.assertLess(cov[150, 200], 0.05)
        sheet.lay(across, "near")
        self.assertGreater(sheet.coverage()[150, 200], 0.3)


class TreeTest(unittest.TestCase):
    def test_a_trunk_arched_left_ends_left_of_its_foot(self):
        out = []
        pen_ink.trunk(np.random.default_rng(1), (500, 900), 800, 60, -0.9, 0.3, "mid", out, kids=(1, 2),
                      maxlevel=2)
        main = next(L for L in out if L.level == 0)
        self.assertLess(main.pts[-1, 0], main.pts[0, 0] - 150)
        self.assertLess(main.pts[-1, 1], main.pts[0, 1] - 400)

    def test_a_split_trunk_divides_into_a_limb_near_its_own_girth(self):
        out = []
        pen_ink.trunk(np.random.default_rng(2), (500, 900), 900, 100, 0.0, 0.4, "near", out, kids=(1, 2),
                      maxlevel=2, split=0.3)
        main = next(L for L in out if L.level == 0)
        widest = max(L.wid[0] for L in out if L.level == 1)
        self.assertGreater(widest, 0.5 * main.wid[int(0.3 * (len(main.wid) - 1))])


class GrassTest(unittest.TestCase):
    def test_blades_lean_the_way_they_are_combed(self):
        lean = -2.2   # up and to the left
        strokes = pen_ink.combed_grass(np.random.default_rng(5), ((0, 200), (0, 200)), 300,
                                       lambda x, y: lean, lambda x, y: 15, 0.8)
        self.assertGreater(len(strokes), 300)
        d = np.array([pts[-1] - pts[0] for pts, _ in strokes])
        angles = np.arctan2(d[:, 1], d[:, 0])
        self.assertLess(abs(float(np.median(angles)) - lean), 0.2)
        self.assertGreater((d[:, 1] < 0).mean(), 0.95)


if __name__ == "__main__":
    unittest.main()
