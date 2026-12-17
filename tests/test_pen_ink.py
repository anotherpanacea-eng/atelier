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


class KeepAll:
    """Keeps every joint and every piece of course line; otherwise a real generator."""
    def __init__(self, seed):
        self.g = np.random.default_rng(seed)

    def random(self):
        return 0.0

    def __getattr__(self, name):
        return getattr(self.g, name)


class SlopeRootTest(unittest.TestCase):
    def test_roots_on_a_sloped_bank_do_not_cross(self):
        # reproduced bug: on a 45 degree bank neighbouring roots rose into each other near the foot
        def cross(u, v):
            return u[0] * v[1] - u[1] * v[0]

        def crosses(p, q):
            for a, b in zip(p[:-1], p[1:]):
                for c, d in zip(q[:-1], q[1:]):
                    d1, d2 = cross(b - a, c - a), cross(b - a, d - a)
                    d3, d4 = cross(d - c, a - c), cross(d - c, b - c)
                    if d1 * d2 < 0 and d3 * d4 < 0:
                        return True
            return False
        bad = 0
        for seed in range(60):
            roots = pen_ink.heaved_roots(np.random.default_rng(seed), (300, 500), 100, math.pi / 4, count=6)
            bad += any(crosses(roots[i].pts, roots[i + 1].pts) for i in range(5))
        self.assertLess(bad, 6)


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
        strokes = pen_ink.brick_courses(corners, np.random.default_rng(8), courses=10, bricks=8,
                                        dark=lambda k, v: 0)
        joints = [p for p, w in strokes if len(p) == 2]
        heights = [abs(p[1][1] - p[0][1]) for p in joints]
        self.assertGreater(len(joints), 40)
        self.assertGreater(max(heights), 4 * min(heights))   # near joints tall, far ones short

    def test_a_wall_that_widens_away_crowds_toward_the_near_end_and_takes_tuples(self):
        corners = dict(nb=(0, 600), nt=(0, 400), fb=(1000, 1000), ft=(1000, 0))   # 200 near, 1000 far
        xs = np.array([pen_ink.wall_point(corners, k, 0.5)[0] for k in np.linspace(0, 1, 11)])
        gaps = np.diff(xs)
        self.assertTrue(np.all(gaps > 0))
        self.assertGreater(gaps[-1], 3 * gaps[0])      # not even spacing: perspective kept

    def test_bricks_shrink_in_length_as_fast_as_the_wall_converges(self):
        # reproduced bug: spacing assumed a 6:1 wall whatever its corners said
        for far_h in (500.0, 200.0):
            ratio = 1000.0 / far_h
            corners = dict(nb=np.array([0.0, 1000.0]), nt=np.array([0.0, 0.0]),
                           fb=np.array([1000.0, 500 + far_h / 2]), ft=np.array([1000.0, 500 - far_h / 2]))
            xs = [pen_ink.wall_point(corners, k, 0.0)[0] for k in np.linspace(0, 1, 43)]
            length = np.diff(xs)
            height = [1000 - (1000 - far_h) * x / 1000 for x in xs[:-1]]
            shape_near, shape_far = length[0] / height[0], length[-1] / height[-1]
            self.assertAlmostEqual(shape_near / shape_far, ratio, delta=0.1 * ratio)

    def test_head_joints_stagger_by_half_a_brick_course_to_course(self):
        corners = dict(nb=np.array([0.0, 100.0]), nt=np.array([0.0, 0.0]),
                       fb=np.array([400.0, 100.0 - 1e-3]), ft=np.array([400.0, 1e-3]))
        strokes = pen_ink.brick_courses(corners, KeepAll(3), courses=2, bricks=8, dark=lambda k, v: 0, nib=1.0)
        joints = [p for p, w in strokes if w == 0.75 and len(p) == 2]
        first = sorted(p[0][0] for p in joints if p[0][1] > 99)
        second = sorted(p[0][0] for p in joints if 49 < p[0][1] < 51)
        self.assertEqual(len(first), 8)
        self.assertEqual(len(second), 8)
        gap = first[1] - first[0]
        self.assertAlmostEqual(second[0] - first[0], gap / 2, delta=0.1 * gap)

    def test_a_course_line_is_unbroken_where_no_mortar_is_dropped(self):
        corners = dict(nb=np.array([0.0, 1000.0]), nt=np.array([0.0, 0.0]),
                       fb=np.array([400.0, 600.0]), ft=np.array([400.0, 400.0]))
        strokes = pen_ink.brick_courses(corners, KeepAll(8), courses=3, bricks=8,
                                        dark=lambda k, v: 0, nib=0.95)
        course = [p for p, w in strokes if w == 0.95]
        self.assertEqual(len(course), 3 * 14)
        for c in range(3):
            pieces = course[14 * c: 14 * (c + 1)]
            gaps = [np.hypot(*(b[0] - a[-1])) for a, b in zip(pieces, pieces[1:])]
            self.assertLess(max(gaps), 3.0)


class GrowthTest(unittest.TestCase):
    def test_brambles_arc_over_and_come_down_at_any_scale(self):
        # reproduced bug: most stems never came down, and fewer did the larger they were drawn
        for scale in (0.5, 1.0, 2.0):
            for seed in range(12):
                for reach in (1, -1):
                    strokes = pen_ink.bramble(np.random.default_rng(seed), (500, 500), reach, scale=scale)
                    stem = strokes[0][0]
                    self.assertLess(stem[:, 1].min(), 500)                           # leaps up
                    self.assertGreater(stem[-1, 1] - stem[:, 1].min(), 20 * scale)   # comes down
                    self.assertGreater(reach * (stem[-1, 0] - 500), 0)               # the way it reaches
                    self.assertTrue(any(w == 0 for _, w in strokes))

    def test_a_bramble_reaching_left_mirrors_one_reaching_right(self):
        for seed in range(6):
            right = pen_ink.bramble(np.random.default_rng(seed), (500, 500), 1)[0][0]
            left = pen_ink.bramble(np.random.default_rng(seed), (500, 500), -1)[0][0]
            self.assertLess(left[1:, 0].max(), 505)          # never heading right
            self.assertGreater(right[1:, 0].min(), 495)      # never heading left

    def test_limbs_heading_left_turn_no_more_than_their_mirror_images(self):
        # reproduced bug: a heading past -pi pulled toward its lean the long way round, into loops
        def worst_turn(ang, lean):
            out = []
            for seed in range(6):
                pen_ink.grow(np.random.default_rng(seed), (0, 0), ang, 300, 8, lean, "n", out, maxlevel=4)
            turns = []
            for limb in out:
                d = np.diff(limb.pts, axis=0)
                turns.append(np.ptp(np.unwrap(np.arctan2(d[:, 1], d[:, 0]))))
            return max(turns)
        left = worst_turn(-3.4, -3.4)
        mirror = math.pi - (-3.4) - 2 * math.pi          # the same heading reflected left to right
        right = worst_turn(mirror, mirror)
        self.assertLess(left, 2.5)
        self.assertLess(left, right + 1.0)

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


class ShadowTest(unittest.TestCase):
    def test_crossing_starts_at_the_shadow_edge_and_reaches_in(self):
        limb = upright()
        strokes = pen_ink.shadow_crossing(limb, np.random.default_rng(2))
        self.assertGreater(len(strokes), 100)
        starts = np.array([(p[0][0] - 200.0) / 20.0 for p, _ in strokes])
        ends = np.array([(p[-1][0] - 200.0) / 20.0 for p, _ in strokes])
        self.assertTrue(np.all(starts < -0.85))           # from the shadow edge (light is to the right)
        self.assertTrue(np.all(ends > starts))            # in toward the middle
        self.assertLess(np.median(ends), 0.0)             # most stop short of the lit half

    def test_rings_stay_inside_the_limb(self):
        # reproduced bug: rings centred near an edge ran out past it as bristles
        limb = upright(width=110.0)
        strokes = pen_ink.bark(limb, np.random.default_rng(5), 0.9, 1.0)
        rings = [p for p, _ in strokes if len(p) == 3]
        self.assertGreater(len(rings), 20)
        for p in rings:
            self.assertLessEqual(np.abs(p[:, 0] - 200.0).max(), 55.0 + 1e-6)

    def test_the_dense_side_fades_where_a_limb_runs_along_the_light(self):
        # reproduced bug: as a limb turned through the light's direction its dark edge jumped sides
        light = (0.0, -1.0)
        ys = np.zeros(80)
        level = pen_ink.Limb(np.c_[np.arange(80) * 5.0, ys + 300], np.full(80, 40.0), "near", 0)
        upright_limb = pen_ink.Limb(np.c_[ys + 200, 500 - np.arange(80) * 5.0], np.full(80, 40.0), "near", 0)
        def lopsided(limb, axis, centre):
            strokes = pen_ink.bark(limb, np.random.default_rng(1), 0.9, 1.0, light=light)
            across = np.array([p.mean(axis=0)[axis] - centre for p, _ in strokes])
            return abs((across > 0).sum() - (across < 0).sum()) / len(across)
        self.assertGreater(lopsided(level, 1, 300.0), 0.3)       # faces the light: one side dense
        self.assertLess(lopsided(upright_limb, 0, 200.0), 0.1)   # runs along it: sides alike

    def test_a_wide_foot_takes_as_many_marks_per_area_as_a_thin_top(self):
        n = 120
        pts = np.c_[np.full(n, 200.0), 1000 - np.arange(n) * 5.0]
        limb = pen_ink.Limb(pts, np.linspace(160, 40, n), "near", 0)
        strokes = pen_ink.bark(limb, np.random.default_rng(4), 0.9, 1.0, light=(1.0, 0.0))
        ys = np.array([p.mean(axis=0)[1] for p, _ in strokes])
        third = n * 5.0 / 3
        def per_area(lo, hi):
            w = lambda y: np.interp(y, [400, 1000], [40, 160])   # width is linear, so this is exact
            area = (w(lo) + w(hi)) / 2 * (hi - lo)
            return ((ys >= lo) & (ys < hi)).sum() / area
        bottom, top = per_area(1000 - third, 1000), per_area(1000 - 3 * third, 1000 - 2 * third)
        self.assertLess(max(bottom, top) / min(bottom, top), 1.3)


class SheetTest(unittest.TestCase):
    def test_a_trunks_foot_is_left_open_for_the_ground(self):
        # reproduced bug: a full circle reserved at the foot left a white crescent under the trunk
        sheet = pen_ink.Sheet(400, 600, supersample=1)
        trunk = upright(80, 300, 200)                     # foot at y=500
        sheet.reserve_bodies([trunk], "near", hides=("ground",))
        mask = np.asarray(sheet.reserve["ground"]) > 127
        self.assertTrue(mask[400, 200])                   # the body is reserved
        self.assertFalse(mask[530, 200])                  # below the foot is not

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
        j = int(0.3 * (len(main.pts) - 1))
        fork = [L for L in out if L.level == 1 and np.allclose(L.pts[0], main.pts[j])]
        self.assertTrue(fork)
        self.assertGreater(max(L.wid[0] for L in fork), 0.9 * main.wid[j])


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
