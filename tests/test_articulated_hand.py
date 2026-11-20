import unittest

import numpy as np

from atelier.checks.articulated_hand import _ellipsoid, _over, _shaft, build_hand
from atelier.checks.heads import hand
from atelier.kit.harness.compare_hands import comparison


class ArticulatedHandTests(unittest.TestCase):
    def test_mirror_and_determinism(self):
        right = build_hand(161, 160, 80, 100, 41, pose="relaxed", yaw=17, angle=12)
        left = build_hand(161, 160, 80, 100, 41, pose="relaxed", side="left",
                          yaw=-17, angle=-12, light=(.45, -.55, 1))
        repeat = build_hand(161, 160, 80, 100, 41, pose="relaxed", yaw=17, angle=12)
        for field in ("coverage", "tone"):
            np.testing.assert_array_equal(right[field], repeat[field])
            np.testing.assert_allclose(right[field][:, ::-1], left[field], atol=1e-6)
        for digit in ("index", "thumb", "little"):
            r = np.asarray(right["joints"][digit])
            np.testing.assert_allclose(left["joints"][digit], r * (-1, 1, 1) + (160, 0, 0))

    def test_neutral_palms_use_anatomical_handedness(self):
        for side, sign in (("right", 1), ("left", -1)):
            joints = build_hand(100, 100, 50, 65, 25, side=side)["joints"]
            self.assertGreater(sign * (joints["thumb"][-1][0] - joints["wrist"][0]), 0)

    def test_pose_geometry_yaw_and_roll(self):
        options = dict(width=150, height=155, x=70, y=105, scale=40, forearm=0)
        open_hand = build_hand(**options)["joints"]
        point = build_hand(**options, pose="point")["joints"]
        turned = build_hand(**options, pose="point", yaw=30, angle=90)["joints"]
        self.assertEqual(turned["wrist"], (70, 105, 0))
        for digit in ("thumb", "index", "middle", "ring", "little"):
            np.testing.assert_allclose(np.linalg.norm(np.diff(open_hand[digit], axis=0), axis=1),
                                       np.linalg.norm(np.diff(turned[digit], axis=0), axis=1))
            x, y, z = (np.asarray(point[digit]) - (70, 105, 0)).T
            np.testing.assert_allclose(turned[digit],
                np.column_stack((70-y, 105+x*np.sqrt(.75)+z*.5, -x*.5+z*np.sqrt(.75))))
        self.assertLess(point["index"][-1][1], point["middle"][-1][1] - 18)
        self.assertGreater(point["middle"][-1][2], point["index"][-1][2] + 12)

    def test_front_surface_wins_in_oblique_overlap(self):
        zero = np.array([[0.]])
        light = np.array([0., 0., 1.])
        oblique = _shaft(zero, zero, np.array([-2., 0, -2]), np.array([2., 0, 2]), 1, 1, light)
        sphere = _ellipsoid(zero, zero, np.array([0., 0, 1]), 25*np.eye(3), light)
        self.assertAlmostEqual(oblique[0].item(), np.sqrt(2))
        self.assertAlmostEqual(sphere[0].item(), 1.2)
        for order in ((oblique, sphere), (sphere, oblique)):
            depth, tone = np.full((1, 1), -np.inf), np.zeros((1, 1))
            for surface in order:
                _over(depth, tone, surface)
            self.assertAlmostEqual(depth.item(), np.sqrt(2))
            self.assertAlmostEqual(tone.item(), .26 + .71*np.sqrt(.5))

    def test_clipped_volume_and_bounds(self):
        # All joint centers are left of this crop, but the palm and arm
        # still enter it. Rendering in the crop must preserve the samples.
        full = build_hand(180, 160, 53.25, 98.75, 33, pose="grip", side="left", yaw=8)
        cut = build_hand(70, 135, -12.75, 88.75, 33, pose="grip", side="left", yaw=8)
        self.assertTrue(all(x < 0 for name, chain in cut["joints"].items() if name != "wrist"
                            for x, _, _ in chain))
        self.assertGreater(cut["coverage"].sum(), 0)
        for field in ("coverage", "tone"):
            np.testing.assert_array_equal(full[field][10:145, 66:136], cut[field])
            self.assertEqual(cut[field].dtype, np.float32)
            self.assertTrue(((0 <= cut[field]) & (cut[field] <= 1)).all())
        self.assertFalse(cut["tone"][cut["coverage"] == 0].any())
        off = build_hand(20, 30, -500, -500, 33)
        self.assertFalse(off["coverage"].any())
        self.assertFalse(off["tone"].any())
        self.assertEqual(off["joints"]["wrist"], (-500, -500, 0))

    def test_invalid_values_and_scaled_light(self):
        for controls in (dict(pose="unknown"), dict(side="other"), dict(scale=0),
                         dict(yaw=46), dict(x=float("inf")), dict(light=(0, 0, 0)),
                         dict(scale=1e308, forearm=10)):
            with self.subTest(controls=controls), self.assertRaises(ValueError):
                build_hand(**(dict(width=70, height=70, x=32, y=45, scale=20) | controls))
        for amplitude in (1e300, 1e-300):
            test = build_hand(70, 70, 32, 45, 20, light=(amplitude, 0, 0))
            ref = build_hand(70, 70, 32, 45, 20, light=(1, 0, 0))
            np.testing.assert_array_equal(test["tone"], ref["tone"])

    def test_plate_cells_have_both_builder_outputs(self):
        sheet = np.asarray(comparison())
        bg, low, high = np.array([239, 234, 222]), np.array([85, 57, 50]), np.array([239, 190, 155])
        original, _ = hand(320, 268, 163, 178 - .95*(75*.92/.86), 75*.92/.86, 0,
                           curl=0, spread=1, arm=.95 + .70*.86/.92)
        canvas = bg
        for mask, tone in original:
            canvas = canvas * (1-mask[..., None]) + (low + tone*(high-low))*mask[..., None]
        np.testing.assert_array_equal(sheet[74:342, 14:334], np.round(canvas))
        new = build_hand(320, 268, 163, 178, 75, pose="point", side="left", yaw=15, forearm=.70)
        alpha = new["coverage"][..., None]
        canvas = bg*(1-alpha) + (low + new["tone"][..., None]*(high-low))*alpha
        np.testing.assert_array_equal(sheet[662:930, 348:668], np.round(canvas))


if __name__ == "__main__":
    unittest.main()
