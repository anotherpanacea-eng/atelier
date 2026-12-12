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


    def test_in_shade_the_side_toward_the_light_is_grey_not_paper(self):
        limb = upright()
        def lit_half(lit):
            strokes = pen_ink.bark(limb, np.random.default_rng(6), 0.9, 1.0, lit=lit)
            across = np.array([(pts.mean(axis=0)[0] - 200.0) / 20.0 for pts, _ in strokes])
            return ((across > 0.2) & (across < 0.75)).sum()
        self.assertGreater(lit_half(0.0), 1.3 * lit_half(1.0))


class RootTest(unittest.TestCase):
    def test_roots_spread_from_the_foot_then_turn_downhill(self):
        roots = pen_ink.heaved_roots(np.random.default_rng(7), (300, 500), 100, math.pi / 2, count=4)
        self.assertEqual(len(roots), 4)
        ends = np.array([r.pts[-1] for r in roots])
        self.assertTrue(np.all(ends[:, 1] > 500))                       # all run down the bank
        self.assertGreater(ends[:, 0].max() - ends[:, 0].min(), 100)    # and spread sideways
        for r in roots:
            d = r.pts[-1] - r.pts[-2]
            self.assertLess(abs(math.atan2(d[1], d[0]) - math.pi / 2), 0.9)


class WallTest(unittest.TestCase):
    def test_equal_steps_in_depth_crowd_together_into_the_distance(self):
        u = [pen_ink.depth_fraction(k) for k in np.linspace(0, 1, 11)]
        gaps = np.diff(u)
        self.assertAlmostEqual(u[0], 0.0)
        self.assertAlmostEqual(u[-1], 1.0)
        self.assertTrue(np.all(np.diff(gaps) < 0))

    def test_courses_converge_on_the_far_end(self):
        corners = dict(nb=np.array([0.0, 1000.0]), nt=np.array([0.0, 0.0]),
                       fb=np.array([400.0, 600.0]), ft=np.array([400.0, 400.0]))
        strokes = pen_ink.brick_courses(corners, np.random.default_rng(8), courses=10, bricks=8, dark=lambda k, v: 0)
        near = pen_ink.wall_point(corners, 0.0, 0.5)[1] - pen_ink.wall_point(corners, 0.0, 0.4)[1]
        far = pen_ink.wall_point(corners, 1.0, 0.5)[1] - pen_ink.wall_point(corners, 1.0, 0.4)[1]
        self.assertGreater(abs(near), 4 * abs(far))

    def test_a_course_line_is_unbroken_where_no_mortar_is_dropped(self):
        class KeepAll:   # never drops a piece of course line; otherwise a real generator
            def __init__(self):
                self.g = np.random.default_rng(8)

            def random(self):
                return 0.0

            def __getattr__(self, name):
                return getattr(self.g, name)

        corners = dict(nb=np.array([0.0, 1000.0]), nt=np.array([0.0, 0.0]),
                       fb=np.array([400.0, 600.0]), ft=np.array([400.0, 400.0]))
        strokes = pen_ink.brick_courses(corners, KeepAll(), courses=3, bricks=8,
                                        dark=lambda k, v: 0, nib=0.95)
        course = [p for p, w in strokes if w == 0.95]
        self.assertEqual(len(course), 3 * 14)
        for c in range(3):
            pieces = course[14 * c: 14 * (c + 1)]
            gaps = [np.hypot(*(b[0] - a[-1])) for a, b in zip(pieces, pieces[1:])]
            self.assertLess(max(gaps), 3.0)


class GrowthTest(unittest.TestCase):
    def test_a_bramble_arcs_over_and_comes_down_with_filled_leaves(self):
        strokes = pen_ink.bramble(np.random.default_rng(9), (100, 500), 1, scale=1.0)
        stem = strokes[0][0]
        self.assertLess(stem[:, 1].min(), 500)           # it leaps up first
        self.assertGreater(stem[-1, 1], stem[:, 1].min() + 20)   # and comes back down
        self.assertGreater(stem[-1, 0], 100)             # the way it reaches
        self.assertTrue(any(w == 0 for _, w in strokes))

    def test_a_bramble_reaching_left_mirrors_one_reaching_right(self):
        for seed in range(5):
            strokes = pen_ink.bramble(np.random.default_rng(seed), (500, 500), -1, scale=1.0)
            stem = strokes[0][0]
            self.assertLess(stem[:, 1].min(), 500)           # it leaps up first
            self.assertLess(stem[-1, 0], 500)                # and ends up to the left
            self.assertLess(stem[1:, 0].max(), 505)          # never heading right

    def test_a_vein_does_not_cut_a_stroke_it_crosses(self):
        sheet = pen_ink.Sheet(60, 60, supersample=2)
        leaf = pen_ink.ivy_leaf(30, 30, 10, -math.pi / 2)
        stem = np.array([(5, 50), (55, 50)])
        vein = np.array([(30, 30), (30, 58)])    # runs past the leaf, across the stem
        sheet.lay([(leaf, 0), (stem, 2.0), (vein, -1.5)], "near")
        cov = sheet.coverage()
        self.assertGreater(cov[50, 30], 0.6)     # the stem is still inked where the vein crosses
        self.assertLess(cov[33, 30], 0.3)        # the vein is still paper inside the leaf
        self.assertGreater(cov[33, 26], 0.9)     # beside it the leaf is filled

    def test_a_leaf_vein_is_left_as_paper_inside_its_fill(self):
        sheet = pen_ink.Sheet(60, 60, supersample=2)
        leaf = pen_ink.ivy_leaf(30, 30, 20, -math.pi / 2)
        sheet.lay([(leaf, 0), (np.array([(30, 30), (30, 12)]), -1.5)], "near")
        cov = sheet.coverage()
        self.assertGreater(cov[30, 40], 0.9)
        self.assertLess(cov[20, 30], 0.3)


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
