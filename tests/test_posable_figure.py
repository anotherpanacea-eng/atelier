from dataclasses import replace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.ndimage import binary_dilation

from atelier.builders import posable_figure as figure
from atelier.builders.head2 import sitter2


class PosableFigureTests(unittest.TestCase):
    def setUp(self):
        self.identity = figure.Identity()
        self.raised = figure.raised_palm_pose()

    def test_identity_matches_across_poses_and_can_be_changed(self):
        raised = figure.build_figure(360, 480, self.identity, self.raised)
        pointed = figure.build_figure(360, 480, self.identity, figure.pointing_pose())
        altered = figure.build_figure(360, 480, replace(self.identity, face_w=.43), self.raised)
        head = np.isin(raised.ids, [raised.parts[key] for key in ("face", "hair", "features")])
        self.assertGreater(head.sum(), 1000)
        np.testing.assert_array_equal(head, np.isin(pointed.ids, [pointed.parts[key]
                                                                 for key in ("face", "hair", "features")]))
        np.testing.assert_array_equal(raised.ids[head], pointed.ids[head])
        np.testing.assert_array_equal(raised.want[head], pointed.want[head])
        self.assertFalse(np.array_equal(raised.ids == raised.parts["face"],
                                        altered.ids == altered.parts["face"]))
        arm = np.isin(raised.ids, [raised.parts["right_arm"], raised.parts["left_arm"]])
        np.testing.assert_array_equal(raised.ids[arm], altered.ids[arm])
        self.assertFalse(raised.dabs)
        self.assertGreaterEqual(raised.nid, max(raised.parts.values()))

    def test_visible_features_respect_hair_and_lens(self):
        identity = replace(self.identity, hair="loose", glasses=True)
        scene = figure.build_figure(360, 480, identity, self.raised)
        head = sitter2(360, 480, 179, 104, 106, hair="loose", glasses=True,
                       collar="open", light=tuple(figure.LIGHT), seed=3,
                       face_w=identity.face_w, jaw=identity.jaw, eye_w=identity.eye_w,
                       eye_tilt=identity.eye_tilt, bridge=identity.bridge)
        hair, rim, lens = (head[k] > .5 for k in ("hair", "rim", "lens"))
        self.assertTrue(hair.any())
        self.assertTrue(lens.any())
        features = np.maximum.reduce([head[k] for k in ("white", "iris", "pupil", "lid",
                                                       "brow", "lips", "mline", "rim")]) > .5
        np.testing.assert_array_equal(scene.ids == scene.parts["features"],
                                      (features & (head["face"] > .5) & ~hair) | rim)
        outside = rim & ~(head["face"] > .5)
        self.assertTrue(np.any(outside & hair))
        self.assertTrue(np.all(scene.ids[outside] == scene.parts["features"]))
        self.assertTrue(np.any(lens & (scene.ids == scene.parts["face"])))
        front = head["hair_front"] > .5
        self.assertTrue(np.all(scene.ids[hair & front & ~rim] == scene.parts["hair"]))

    def test_hand_calls_follow_anatomical_wrists(self):
        with patch.object(figure, "build_hand", wraps=figure.build_hand) as build_hand:
            scene = figure.build_figure(600, 480, self.identity, self.raised)
        self.assertEqual(build_hand.call_count, 2)
        for side, call in zip(("right", "left"), build_hand.call_args_list):
            arm = getattr(self.raised, side)
            wrist = np.array(arm.wrist)
            direction = wrist[:2] - np.array(arm.elbow[:2])
            angle = np.degrees(np.arctan2(direction[1], direction[0])) + 90
            self.assertEqual(call.args[:4], (600, 480, wrist[0] + 120, wrist[1]))
            self.assertAlmostEqual(call.kwargs["angle"], angle)
            self.assertEqual(call.kwargs["pose"], arm.hand)
            self.assertEqual(call.kwargs["side"], side)
            self.assertEqual(call.kwargs["forearm"], 0)
            self.assertAlmostEqual(call.args[4], 7.2 / .202)
            np.testing.assert_allclose(scene.figure_landmarks[side]["wrist"],
                                       (wrist[0] + 120, wrist[1], wrist[2]))
            joined = (binary_dilation(scene.ids == scene.parts[side + "_arm"])
                      & (scene.ids == scene.parts[side + "_hand"]))
            x, y = (int(v) for v in call.args[2:4])
            self.assertTrue(joined[y-15:y+16, x-15:x+16].any())
            tip = np.array(scene.figure_landmarks[side]["digits"]["index"][-1][:2])
            self.assertGreater((tip - (x, y)) @ (direction / np.linalg.norm(direction)), 16)

    def test_crossing_arms_depth_and_ties(self):
        def crossing(right_depth, left_depth):
            arms = figure.FigurePose(
                figure.Arm((120, 179, right_depth), (100, 215, right_depth),
                           (260, 275, right_depth)),
                figure.Arm((240, 179, left_depth), (260, 215, left_depth),
                           (100, 275, left_depth)),
            )
            return figure.build_figure(360, 480, self.identity, arms)

        for zr, zl, visible in ((48, 32, "right_arm"), (32, 48, "left_arm"),
                                (40, 40, "right_arm")):
            scene = crossing(zr, zl)
            self.assertEqual(scene.ids[245, 180], scene.parts[visible])

    def test_hand_occlusion_respects_face_and_back_hair_depth(self):
        identity = replace(self.identity, hair="loose")

        def render(wrist_x, z):
            arm = figure.Arm((120, 179, z), (wrist_x - 24, 221, z),
                             (wrist_x, 174, z), "open")
            return figure.build_figure(360, 480, identity, replace(self.raised, right=arm))

        back, front = render(175, 12), render(175, figure.FACE_Z)
        hand = front.ids == front.parts["right_hand"]
        self.assertGreater(np.count_nonzero(hand & (back.ids == back.parts["face"])), 20)
        arm = figure.Arm((120, 179, 12), (224, 165, 12), (230, 118, 12), "open")
        hair_pose = figure.build_figure(360, 480, identity, replace(self.raised, right=arm))
        baseline = figure.build_figure(360, 480, identity, self.raised)
        head = sitter2(360, 480, 179, 104, 106, hair="loose", collar="open",
                       light=tuple(figure.LIGHT), seed=3, face_w=identity.face_w,
                       jaw=identity.jaw, eye_w=identity.eye_w, eye_tilt=identity.eye_tilt,
                       bridge=identity.bridge)
        back_hair = (baseline.ids == baseline.parts["hair"]) & (head["hair_front"] <= .5)
        self.assertTrue(np.any((hair_pose.ids == hair_pose.parts["right_hand"]) & back_hair))

    def test_digit_depth_shares_the_wrist_origin(self):
        def render(z):
            arm = replace(self.raised.right, wrist=(72, 179, z))
            return figure.build_figure(360, 480, self.identity,
                                       replace(self.raised, right=arm)).figure_landmarks["right"]

        a, b = render(20), render(40)
        for digit in a["digits"]:
            np.testing.assert_allclose(np.asarray(b["digits"][digit]) - a["digits"][digit],
                                       np.tile((0, 0, 20), (4, 1)), atol=1e-10)

    def test_authored_elbow_and_wrist_change_visible_footprints(self):
        adjusted = replace(self.raised, right=replace(self.raised.right, elbow=(92, 239, 23),
                                                     wrist=(90, 193, 29), roll=20))
        a = figure.build_figure(360, 480, self.identity, self.raised)
        b = figure.build_figure(360, 480, self.identity, adjusted)
        self.assertEqual(b.figure_landmarks["right"]["wrist"], (90, 193, 29))
        for name in ("right_arm", "right_hand"):
            self.assertGreater(np.count_nonzero((a.ids == a.parts[name])
                                                != (b.ids == b.parts[name])), 100)

    def test_invalid_geometry_and_identity(self):
        for right in (replace(self.raised.right, wrist=self.raised.right.elbow),
                      replace(self.raised.right, wrist=(float("inf"), 150, 2)),
                      replace(self.raised.right, yaw=46)):
            with self.assertRaises(ValueError):
                figure.build_figure(360, 480, self.identity, replace(self.raised, right=right))
        for identity in (replace(self.identity, face_w=0), replace(self.identity, eye_w=float("nan"))):
            with self.assertRaises(ValueError):
                figure.build_figure(360, 480, identity, self.raised)


if __name__ == "__main__":
    unittest.main()
