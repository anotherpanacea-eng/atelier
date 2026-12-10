from dataclasses import replace
from itertools import product
import unittest
from unittest.mock import patch

import pytest
import numpy as np
from scipy.ndimage import binary_dilation

from atelier.checks import cheek_support
from atelier.checks.posable_figure import Identity


class CheekSupportTests(unittest.TestCase):
    @pytest.mark.slow
    def test_both_contacts_and_wrist_seams_across_supported_identities(self):
        width, height = cheek_support.DESIGN
        y, x = np.mgrid[:height, :width].astype(float)
        corners = [Identity(face_w=fw, jaw=jaw, hair=hair)
                   for fw, jaw, hair in product((.29, .45), (.12, .45), ("loose", "pinned"))]
        for identity in [Identity(), *corners]:
            with self.subTest(identity=identity):
                angles = []
                jaw_patches = []
                for support in ("touch", "rest"):
                    scene = cheek_support.build_cheek_pose(width, height, identity, support=support)
                    hand = scene.ids == scene.parts["right_hand"]
                    forearm = scene.ids == scene.parts["right_forearm"]
                    face = np.isin(scene.ids, (scene.parts["face"], scene.parts["features"]))
                    head, anchors = cheek_support._head(x, y, identity, support, 3)
                    depth, _, wrist, elbow, _ = cheek_support._arm(x, y, support, anchors)
                    with np.errstate(invalid="ignore"):          # -inf behind the head on both sides
                        gap = depth - head["depth"]
                    near = (gap >= 0) & (gap < 4) & head["face_mask"] & hand
                    cheek, jaw = [(abs(x-u) < 20) & (abs(y-v) < 10) for u, v, _ in anchors]
                    join = np.hypot(x-wrist[0], y-wrist[1]) < 18
                    face_to_hand = binary_dilation(face) & hand
                    self.assertGreater(np.count_nonzero(near & cheek), 0)
                    self.assertTrue(np.any(face_to_hand & cheek))
                    self.assertTrue(np.any(binary_dilation(hand) & forearm & join))
                    # Trace the same arm and palm alone, then identify pixels where
                    # that palm is still the front surface in the complete hand.
                    with patch.dict(cheek_support.FINGERS, {support: ()}):
                        palm_depth, *_ = cheek_support._arm(x, y, support, anchors)
                    jaw_patches.append(np.count_nonzero(near & jaw & (palm_depth == depth)))
                    vx, vy = wrist[:2] - elbow[:2]
                    angles.append(abs(np.arctan2(vx, -vy)))
                    if support == "rest":
                        self.assertTrue(np.any(face_to_hand & jaw))
                self.assertGreater(jaw_patches[1], jaw_patches[0])
                self.assertLess(angles[1], angles[0])

    @pytest.mark.slow
    def test_head_lowers_and_leans_and_landmarks_fit_uniformly(self):
        identity = Identity(hair="loose")
        touch = cheek_support.build_cheek_pose(360, 492, identity, support="touch")
        rest = cheek_support.build_cheek_pose(360, 492, identity)
        # Track the visible face, independently of the reported cheek landmark.
        def centroid(scene):
            region = np.isin(scene.ids, (scene.parts["face"], scene.parts["features"]))
            y, x = np.where(region)
            return np.array((x.mean(), y.mean()))

        self.assertLess(centroid(rest)[0], centroid(touch)[0])
        self.assertGreater(centroid(rest)[1], centroid(touch)[1])
        doubled = cheek_support.build_cheek_pose(720, 984, identity)
        wider = cheek_support.build_cheek_pose(520, 492, identity)

        def points(scene):
            marks = scene.cheek_landmarks
            joints = [p for digit in marks["digits"].values() for p in digit]
            return np.array([marks[k] for k in ("cheek", "jaw", "wrist", "elbow")] + joints)

        self.assertEqual(set(rest.cheek_landmarks["digits"]), set(cheek_support.DIGITS))
        self.assertTrue(all(len(chain) == 4 for chain in rest.cheek_landmarks["digits"].values()))
        np.testing.assert_allclose(points(doubled), 2*points(rest))
        np.testing.assert_allclose(points(wider), points(rest) + (80, 0))

    @pytest.mark.slow
    def test_scene_is_deterministic_with_native_regions_and_visible_iris(self):
        identity = Identity(eye_w=.01, glasses=True)
        scene = cheek_support.build_cheek_pose(360, 492, identity, seed=7)
        again = cheek_support.build_cheek_pose(360, 492, identity, seed=7)
        np.testing.assert_array_equal(scene.ids, again.ids)
        np.testing.assert_array_equal(scene.want, again.want)
        self.assertEqual(scene.cheek_landmarks, again.cheek_landmarks)
        self.assertEqual(set(np.unique(scene.ids)), set(scene.parts.values()))
        self.assertGreaterEqual(scene.nid, max(scene.parts.values()))
        self.assertFalse(scene.dabs)
        self.assertTrue(np.isfinite(scene.want).all())
        head, _ = cheek_support._head(scene.xx, scene.yy, identity, "rest", 7)
        iris = (head["iris"] > .5) & (scene.ids == scene.parts["features"])
        rim = (head["rim"] > .5) & (scene.ids == scene.parts["features"])
        self.assertTrue(iris.any())
        self.assertTrue(rim.any())
        arm = np.isin(scene.ids, (scene.parts["right_forearm"], scene.parts["right_hand"]))
        outside = (head["rim"] > .5) & ~head["face_mask"] & ~arm
        self.assertTrue(np.any(outside & (head["hair"] > .5)))
        self.assertTrue(np.all(scene.ids[outside] == scene.parts["features"]))
        # The sleeve covers the forearm up to a cuff; only the lower forearm is bare.
        elbow, wrist = (np.array(scene.cheek_landmarks[k]) for k in ("elbow", "wrist"))
        for t, part in ((.4, "jacket"), (.85, "right_forearm")):
            px, py = np.round(elbow + t*(wrist - elbow)).astype(int)
            self.assertEqual(scene.ids[py, px], scene.parts[part])

    def test_invalid_inputs_and_small_size(self):
        for identity in (object(), replace(Identity(), face_w=.28), replace(Identity(), jaw=.46)):
            with self.assertRaises(ValueError):
                cheek_support.build_cheek_pose(64, 64, identity)
        for kwargs in ({"support": False}, {"support": "other"}, {"seed": -1}, {"seed": True}):
            with self.assertRaises(ValueError):
                cheek_support.build_cheek_pose(64, 64, Identity(), **kwargs)
        with self.assertRaisesRegex(ValueError, "dimensions"):
            cheek_support.build_cheek_pose(63, 64, Identity())
        scene = cheek_support.build_cheek_pose(64, 64, Identity())
        self.assertEqual(scene.ids.shape, (64, 64))


if __name__ == "__main__":
    unittest.main()
