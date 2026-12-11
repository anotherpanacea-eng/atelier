"""Repaint where the plan changed: only the changed area takes new paint."""
import unittest

import numpy as np

from atelier.method import repaint as rp


class RepaintTest(unittest.TestCase):
    def setUp(self):
        self.old = np.zeros((100, 120))
        self.new = self.old.copy()
        self.new[40:50, 60:70] = 1.0  # the plan changed in one small square
        rng = np.random.default_rng(1)
        self.kept = rng.integers(0, 255, (100, 120, 3)).astype(np.uint8)
        self.again = rng.integers(0, 255, (100, 120, 3)).astype(np.uint8)  # a full rerender differs everywhere

    def test_outside_the_grown_change_the_kept_plate_is_untouched(self):
        w = rp.area(rp.plan_change([self.old], [self.new]), grow=8, feather=3)
        out = rp.repaint(self.kept, self.again, w)
        far = w == 0
        self.assertTrue(far.any())
        self.assertTrue((out[far] == self.kept[far]).all())
        self.assertGreater((~far).sum(), 100)  # some margin round the square was scraped

    def test_where_the_plan_changed_the_repaint_is_taken_whole(self):
        w = rp.area(rp.plan_change([self.old], [self.new]), grow=8, feather=3)
        out = rp.repaint(self.kept, self.again, w)
        self.assertTrue((out[40:50, 60:70] == self.again[40:50, 60:70]).all())

    def test_the_edge_of_the_area_is_soft(self):
        w = rp.area(rp.plan_change([self.old], [self.new]), grow=8, feather=3)
        ring = w[45, 70:85]
        self.assertTrue(((ring > 0.05) & (ring < 0.95)).any())

    def test_small_plan_differences_below_tol_are_ignored_and_no_change_means_no_repaint(self):
        nudged = self.old + 1e-4
        self.assertFalse(rp.plan_change([self.old], [nudged], tol=1e-3).any())
        w = rp.area(rp.plan_change([self.old], [self.old]))
        self.assertTrue((rp.repaint(self.kept, self.again, w) == self.kept).all())

    def test_a_change_in_any_plan_array_counts(self):
        depth = np.ones((100, 120))
        mat = np.zeros((100, 120, 3))
        mat2 = mat.copy()
        mat2[5, 5, 2] = 1
        changed = rp.plan_change([depth, mat], [depth, mat2])
        self.assertEqual(int(changed.sum()), 1)

    def test_the_margin_is_grown_before_any_feather(self):
        changed = np.zeros((20, 20), bool)
        changed[10, 10] = True
        w = rp.area(changed, grow=2, feather=0)
        self.assertEqual(w[10, 12], 1.0)
        self.assertEqual(w[10, 13], 0.0)

    def test_a_plan_of_another_size_is_refused(self):
        with self.assertRaises(ValueError):
            rp.repaint(self.kept, self.again, np.ones((100, 1)))

    def test_a_depth_that_becomes_known_counts_as_a_change(self):
        old = np.full((4, 4), np.nan)
        new = old.copy()
        new[1, 1] = 2.0
        self.assertEqual(int(rp.plan_change([old], [new]).sum()), 1)


if __name__ == "__main__":
    unittest.main()
