import unittest

import pytest
import numpy as np

from atelier.checks import anatomical_hand as ah
from atelier.checks import cheek_support, plate_anatomy, posable_figure


LIGHT = np.array((-.49, -.40, .77))


def _render(gesture="open", transform=np.diag((-1., 1, 1)), size=96, contact=None, press=0.):
    skeleton = ah.pose_hand(ah.proportions(), ah.gesture(gesture))
    shape = ah.HandShape(skeleton, forearm=np.array((0, 1.6, -.1)))
    placement = ah.Placement((size/2, size*.7, 0), transform, size/2.9)
    yy, xx = np.mgrid[0:size, 0:size] + .5
    return ah.render_hand(xx, yy, shape, placement, LIGHT, contact=contact, press=press), skeleton


class ProportionTests(unittest.TestCase):
    def test_seeded_and_varied(self):
        a, b = ah.proportions(seed=4), ah.proportions(seed=4)
        self.assertEqual(a, b)
        self.assertNotEqual(a.finger_lengths, ah.proportions(seed=5).finger_lengths)
        lengths = np.array(a.finger_lengths)
        self.assertEqual(int(np.argmax(lengths)), 1)            # middle finger longest
        self.assertLess(abs(lengths[0] - lengths[2]), .1)       # index ~ ring
        np.testing.assert_allclose(a.phalanges, (1, .65, .5), atol=.08)

    def test_ages_change_surface(self):
        young, old = ah.proportions(age="young"), ah.proportions(age="old")
        self.assertGreater(young.girth, old.girth)
        self.assertGreater(old.knob, young.knob)
        self.assertGreater(old.vein, young.vein)

    def test_validation(self):
        with self.assertRaises(ValueError):
            ah.proportions(age="ancient")
        with self.assertRaises(ValueError):
            ah.gesture("wave")
        with self.assertRaises(ValueError):
            ah.Gesture(working="toe")
        with self.assertRaises(ValueError):
            ah.Gesture(curl=float("nan"))
        with self.assertRaises(ValueError):
            ah.HandStyle(gestures=(("middle", "cup"),))
        with self.assertRaises(ValueError):
            ah.Placement((0, 0, 0), np.ones((3, 3)), 10)
        with self.assertRaises(ValueError):
            ah.Placement((np.nan, 0, 0), np.eye(3), 10)
        with self.assertRaises(ValueError):
            ah.Proportions(arc=float("nan"))
        with self.assertRaises(ValueError):
            ah.Proportions(pad=-1)
        with self.assertRaises(ValueError):
            ah.render_hand(
                np.zeros((2, 2)), np.zeros((2, 2)), ah.HandShape(ah.pose_hand()),
                ah.Placement((0, 0, 0), np.eye(3), 10), (0, 0, 0))


class PoseTests(unittest.TestCase):
    def test_cascade_curls_each_finger_more(self):
        skeleton = ah.pose_hand(ah.Proportions(), ah.gesture("relaxed"))
        bends = []
        for name in ah.FINGERS:
            d = skeleton.digits[name]
            first, last = d.joints[1] - d.joints[0], d.joints[3] - d.joints[2]
            cos = np.dot(first, last)/np.linalg.norm(first)/np.linalg.norm(last)
            bends.append(np.degrees(np.arccos(np.clip(cos, -1, 1))))
        self.assertTrue(all(b1 < b2 for b1, b2 in zip(bends, bends[1:])), bends)
        # Fingers flex toward the palm side (+z).
        self.assertGreater(skeleton.digits["middle"].joints[-1, 2], 0)

    def test_thumb_is_rolled_out_of_the_finger_plane(self):
        skeleton = ah.pose_hand(ah.Proportions(), ah.gesture("open"))
        thumb = skeleton.digits["thumb"].dorsal[1]
        index = skeleton.digits["index"].dorsal[0]
        angle = np.degrees(np.arccos(abs(np.dot(thumb, index))))
        self.assertGreater(angle, 55)
        # Rooted low in the thenar mound, near the wrist.
        self.assertGreater(skeleton.digits["thumb"].joints[0, 1], -.3)

    def test_pinch_closes_thumb_on_index(self):
        skeleton = ah.pose_hand(ah.Proportions(), ah.gesture("pinch"))
        gap = np.linalg.norm(skeleton.digits["thumb"].joints[-1] - skeleton.digits["index"].joints[-1])
        open_gap = np.linalg.norm(np.subtract(*(ah.pose_hand(ah.Proportions(), ah.gesture("open"))
                                                .digits[n].joints[-1] for n in ("thumb", "index"))))
        self.assertLess(gap, .3)
        self.assertLess(gap, .5*open_gap)
        for seed in range(4):
            sk = ah.pose_hand(ah.proportions(seed=seed), ah.gesture("pinch"))
            thumb, index = sk.digits["thumb"], sk.digits["index"]
            pads = (thumb.joints[-1] - .06*thumb.dorsal[-1]) - (index.joints[-1] - .07*index.dorsal[-1])
            self.assertLess(np.linalg.norm(pads), .16, seed)


class RenderTests(unittest.TestCase):
    def test_regions_and_nails_face_the_viewer(self):
        palm_view, _ = _render("open")
        back_view, _ = _render("open", np.diag((1., 1, -1)))
        for render in (palm_view, back_view):
            self.assertTrue(np.isfinite(render.depth).any())
            for label in (0, 1, 2):
                self.assertGreater(np.count_nonzero(render.labels == label), 20)
        # Nails show on the back of an open hand, not from the palm side.
        self.assertGreater(np.count_nonzero(back_view.labels == 3), 10)
        self.assertLess(np.count_nonzero(palm_view.labels == 3),
                        .25*np.count_nonzero(back_view.labels == 3))
        for name in ah.MARKS:
            self.assertEqual(palm_view.marks[name].shape, palm_view.depth.shape)
        self.assertGreater(palm_view.marks["joints"].max(), .3)
        self.assertGreater(palm_view.marks["hollow"].max(), .05)

    def test_wrist_has_no_depth_step(self):
        render, _ = _render("open", size=128)
        # A column through the wrist and forearm: depth changes smoothly.
        column = render.depth[:, 64]
        finite = np.isfinite(column)
        rows = np.flatnonzero(finite)
        rows = rows[(rows > 75) & (rows < 125)]
        steps = np.abs(np.diff(column[rows]))
        self.assertLess(steps.max(), 1.5)

    def test_contact_flattens_and_marks(self):
        size = 96
        surface = lambda px, py: np.full(np.shape(px), -2.0)   # a wall just behind the hand
        render, _ = _render("open", np.diag((1., 1, -1)), size, contact=surface, press=.5)
        free, _ = _render("open", np.diag((1., 1, -1)), size)
        self.assertGreater(render.marks["contact"].max(), .5)
        self.assertEqual(free.marks["contact"].max(), 0)

    def test_cast_shadow_separates_with_height(self):
        hand = np.full((40, 40), -np.inf)
        hand[18:22, 18:22] = 2.
        near = ah.cast_shadow(hand, np.zeros((40, 40)), LIGHT, 1.)
        far = ah.cast_shadow(hand + 10, np.zeros((40, 40)), LIGHT, 1.)
        self.assertGreater(near[20, 20], far[20, 20])
        cy, cx = np.unravel_index(np.argmax(far), far.shape)
        self.assertGreater(cx, 22)   # light from the upper left throws it right


class BuilderOptInTests(unittest.TestCase):
    @pytest.mark.slow
    def test_plate_figure_opt_in(self):
        pose, identity = posable_figure.pointing_pose(), posable_figure.Identity()
        legacy = plate_anatomy.build_plate_figure(240, 320, identity, pose)
        self.assertFalse(hasattr(legacy, "mark_hints"))
        scene = plate_anatomy.build_plate_figure(240, 320, identity, pose, hands=ah.HandStyle())
        self.assertEqual(set(scene.mark_hints), set(ah.MARKS))
        for side in ("right", "left"):
            for part in ("palm", "digits"):
                self.assertGreater(np.count_nonzero(scene.ids == scene.parts[f"{side}_{part}"]), 10)
            self.assertEqual(set(scene.figure_landmarks[side]["digits"]), set(ah.DIGITS))
        # The hand laid on the body presses the cloth.
        self.assertGreater(scene.mark_hints["contact"].max(), .3)
        with self.assertRaises(ValueError):
            plate_anatomy.build_plate_figure(240, 320, identity, pose, hands="anatomical")
        cupped = plate_anatomy.build_plate_figure(
            240, 320, identity, pose, hands=ah.HandStyle(gestures=(("left", "cup"),)))
        self.assertFalse(np.array_equal(cupped.ids, scene.ids))

    @pytest.mark.slow
    def test_cheek_hover_touch_rest(self):
        identity = posable_figure.Identity(hair="loose")
        with self.assertRaises(ValueError):
            cheek_support.build_cheek_pose(180, 246, identity, support="hover")
        with self.assertRaises(ValueError):
            cheek_support.build_cheek_pose(180, 246, identity, gaze_target=(0, 0))
        contact = {}
        for support in ("hover", "touch", "rest"):
            scene = cheek_support.build_cheek_pose(180, 246, identity, support=support,
                                                   hands=ah.HandStyle(), gaze_target=(330, 300))
            self.assertGreater(np.count_nonzero(scene.ids == scene.parts["right_hand"]), 50)
            contact[support] = float(scene.mark_hints["contact"].sum())
        self.assertLess(contact["hover"], .02*contact["touch"])
        self.assertGreater(contact["rest"], .5*contact["touch"])
        self.assertGreater(contact["touch"], 0)


if __name__ == "__main__":
    unittest.main()
