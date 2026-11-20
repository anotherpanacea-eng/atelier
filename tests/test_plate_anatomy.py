from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation

from atelier.checks import plate_anatomy, posable_figure
from atelier.kit.harness.compare_plate_anatomy import _pen_profile
from atelier.kit.mediums.scene_pen import SceneStudy, draw_from_scene


class PlateAnatomyTests(unittest.TestCase):
    def test_same_major_anchors_and_gaze_with_new_visible_planes(self):
        identity = posable_figure.Identity()
        for pose in (posable_figure.pointing_pose(), posable_figure.raised_palm_pose()):
            with self.subTest(pose=pose):
                control = posable_figure.build_figure(360, 480, identity, pose)
                scene = plate_anatomy.build_plate_figure(360, 480, identity, pose)
                for side in ("right", "left"):
                    for joint in ("shoulder", "elbow", "wrist"):
                        self.assertEqual(scene.figure_landmarks[side][joint],
                                         control.figure_landmarks[side][joint])
                for key, value in control.figure_landmarks["face"].items():
                    np.testing.assert_array_equal(scene.figure_landmarks["face"][key], value)
                self.assertFalse(scene.dabs)
                self.assertLessEqual(scene.size.max(), 3)
                for name in ("face", "eyes", "brows", "neck", "right_palm", "left_digits"):
                    self.assertGreater(np.count_nonzero(scene.ids == scene.parts[name]), 16)
                in_figure = scene.ids != scene.parts["ground"]
                self.assertTrue(np.isfinite(scene.figure_depth[in_figure]).all())
                self.assertFalse(np.isfinite(scene.figure_depth[~in_figure]).any())
                self.assertFalse(np.array_equal(in_figure, control.ids != control.parts["ground"]))

    def test_wrist_depth_and_visibility_survive_both_poses(self):
        for pose in (posable_figure.pointing_pose(), posable_figure.raised_palm_pose()):
            scene = plate_anatomy.build_plate_figure(480, 640, posable_figure.Identity(), pose)
            for side in ("right", "left"):
                with self.subTest(gesture=getattr(pose, side).hand):
                    wx, wy, _ = scene.figure_landmarks[side]["wrist"]
                    local = np.hypot(scene.xx-wx, scene.yy-wy) < 13
                    arm = scene.ids == scene.parts[side+"_forearm"]
                    palm = scene.ids == scene.parts[side+"_palm"]
                    seam = local & palm & binary_dilation(arm)
                    self.assertGreater(np.count_nonzero(seam), 5)
                    jump = []
                    for offset in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        shared = seam & np.roll(arm, offset, axis=(0, 1))
                        neighbor = np.roll(scene.figure_depth, offset, axis=(0, 1))[shared]
                        jump.extend(abs(scene.figure_depth[shared]-neighbor))
                    self.assertLess(np.median(jump), 1.)
                    self.assertLess(max(jump), 4.)

    def test_gesture_places_thumb_and_foreshortens_the_curled_fingers(self):
        identity = posable_figure.Identity()
        point = posable_figure.pointing_pose()
        scene = plate_anatomy.build_plate_figure(360, 480, identity, point)
        digits = {name: np.array(points) for name, points in
                  scene.figure_landmarks["left"]["digits"].items()}
        self.assertEqual(set(digits), {"index", "middle", "ring", "little", "thumb"})
        self.assertEqual(len({tuple(chain[-1, :2]) for chain in digits.values()}), 5)
        self.assertGreater(np.ptp(digits["middle"][:, 2]), 12)
        self.assertGreater(np.linalg.norm(digits["index"][-1, :2]-digits["index"][0, :2]),
                           1.5*np.linalg.norm(digits["middle"][-1, :2]-digits["middle"][0, :2]))
        thumb, index = (digits[name][-1] for name in ("thumb", "index"))
        self.assertGreater(thumb[2]-index[2], 10)
        self.assertGreater(np.linalg.norm(thumb[:2]-index[:2]), 9)
        thumb_id = scene.ids[round(thumb[1]), round(thumb[0])]
        self.assertEqual(thumb_id, scene.parts["left_digits"])
        resting = scene.ids == scene.parts["right_digits"]
        garment = np.isin(scene.ids, (scene.parts["bodice"], scene.parts["skirt"]))
        self.assertGreater(np.count_nonzero(resting & binary_dilation(garment)), 30)

    def test_identity_and_letterboxed_landmarks(self):
        pose, identity = posable_figure.pointing_pose(), posable_figure.Identity()
        scene = plate_anatomy.build_plate_figure(360, 480, identity, pose)
        variant = plate_anatomy.build_plate_figure(360, 480, replace(identity, face_w=.40), pose)
        self.assertFalse(np.array_equal(scene.ids == scene.parts["face"],
                                        variant.ids == variant.parts["face"]))
        wide = plate_anatomy.build_plate_figure(420, 480, identity, pose)
        np.testing.assert_allclose(wide.figure_landmarks["left"]["digits"]["index"],
                                   np.array(scene.figure_landmarks["left"]["digits"]["index"])+(30, 0, 0))

    def test_resting_hand_meets_waist_without_sinking_through_cloth(self):
        pose = posable_figure.pointing_pose()
        identity = posable_figure.Identity()
        scene = plate_anatomy.build_plate_figure(360, 480, identity, pose)
        # Move only the lower right arm aside, then read the actual
        # clothing depth where the hand otherwise covers it.
        moved_arm = replace(pose.right, elbow=(-120, 245, 28), wrist=(-81, 276, 38))
        uncovered = plate_anatomy.build_plate_figure(360, 480, identity, replace(pose, right=moved_arm))
        region = np.s_[257:348, 125:214]
        x, y = scene.xx[region], scene.yy[region]
        _, elbow, wrist = posable_figure._validate_arm(pose.right)
        joints, pads, _, _ = plate_anatomy._hand_model("right", wrist, elbow, pose.right)
        mirror = np.array((1, 1, -1))
        back_palm, _, back_digits, *_ = plate_anatomy._render_hand(
            x, y, {name: chain*mirror for name, chain in joints.items()},
            [(p*mirror, metric*mirror[:, None]*mirror) for p, metric in pads],
            wrist*mirror, pose.right)
        back = -np.maximum(back_palm, back_digits)
        cloth = np.isin(uncovered.ids[region], (scene.parts["bodice"], scene.parts["skirt"]))
        overlap = cloth & np.isfinite(back)
        gap = back[overlap] - uncovered.figure_depth[region][overlap]
        self.assertGreaterEqual(gap.min(), -.15)
        self.assertGreater(np.count_nonzero(gap <= 1), 40)
        expected = {scene.parts["right_digits"], scene.parts["right_nail"]}
        for name, chain in joints.items():
            cx, cy, _ = chain[-1]
            self.assertIn(scene.ids[round(cy), round(cx)], expected, name)

    def test_real_ink_partitions_cover_the_same_silhouette(self):
        pose, identity = posable_figure.pointing_pose(), posable_figure.Identity()
        profile = _pen_profile()
        with TemporaryDirectory() as output:
            for build in (posable_figure.build_figure, plate_anatomy.build_plate_figure):
                scene = build(240, 320, identity, pose)
                results = []
                for split in (False, True):
                    view, parts = plate_anatomy.ink_scene(scene, split=split)
                    study = SceneStudy(view, parts)
                    np.testing.assert_array_equal(study.F, scene.ids != scene.parts["ground"])
                    self.assertEqual(sum(mask.sum() for mask in study.part_masks.values()), study.F.sum())
                    if split:
                        arms = [tag for name, tag in scene.parts.items()
                                if name.endswith(("_arm", "_sleeve", "_forearm"))]
                        np.testing.assert_array_equal(study.part_masks["arms"], np.isin(scene.ids, arms))
                    path = Path(output)/f"{split}.png"
                    draw_from_scene(view, profile, path, parts=parts, seed=11)
                    with Image.open(path) as png:
                        results.append(np.array(png))
                self.assertGreater(np.count_nonzero(results[0] != results[1]), 100)


class NailFacingTests(unittest.TestCase):
    def test_index_nail_only_on_the_side_facing_the_viewer(self):
        # In the default pointing pose the left index shows its pad, not its
        # back, so it must carry no nail; the right index faces the viewer.
        scene = plate_anatomy.build_plate_figure(360, 480, posable_figure.Identity(),
                                                 posable_figure.pointing_pose())
        left = np.count_nonzero(scene.ids == scene.parts["left_nail"])
        right = np.count_nonzero(scene.ids == scene.parts["right_nail"])
        self.assertEqual(left, 0)
        self.assertGreater(right, 0)


if __name__ == "__main__":
    unittest.main()
