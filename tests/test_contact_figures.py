from dataclasses import replace
import unittest

import numpy as np
from scipy.ndimage import binary_dilation

from atelier.builders import contact_figures as figures
from atelier.builders.posable_figure import Identity


class ContactFigureTests(unittest.TestCase):
    def test_rendered_contacts_and_wrist_joins_in_each_pose(self):
        for preset in figures.PRESETS:
            with self.subTest(preset=preset):
                scene = figures.build_contact_scene(480, 640, preset)
                info = scene.contact
                x, y = info["xy"]
                local = np.hypot(scene.xx-x, scene.yy-y) < 42
                nparts = set(scene.parts.values())
                self.assertTrue(set(np.unique(scene.ids)).issubset(nparts))
                self.assertFalse(scene.dabs)
                self.assertTrue(np.isfinite(scene.want).all())
                for who in ("a", "b"):
                    self.assertTrue(np.any(scene.ids == scene.parts[who+"_face"]))
                for role in ("caster", "receiver"):
                    self.assertGreater(np.count_nonzero(local & (scene.ids == scene.parts[info[role]])), 20)
                self.assertGreater(sum(abs(gap) <= 2 for gap in info["gaps"]), 4)
                self.assertTrue(info["shadow_mask"].any())
                for name, ((wx, wy), radius) in info["wrists"].items():
                    wrist = np.hypot(scene.xx-wx, scene.yy-wy) <= 1.8*radius
                    forearm = scene.ids == scene.parts[name+"_forearm"]
                    hand = scene.ids == scene.parts[name+"_hand"]
                    self.assertGreater(np.count_nonzero(wrist & binary_dilation(hand) & forearm), 2, name)
                if preset == "seated_rest":
                    self.assertTrue(np.any(scene.ids == scene.parts["bench"]))

    def test_contact_patches_measure_opposed_roots_and_neighboring_surfaces(self):
        for preset in figures.PRESETS:
            with self.subTest(preset=preset):
                solids, _, _, pose = figures._geometry(preset)
                # Wider local sampling includes neighboring digits or sleeve
                # surfaces, so a passing pad alone cannot hide penetration.
                gaps = figures._contact_gaps(pose, 24, 2, receiver=solids[pose.receiver],
                                            caster=solids[pose.caster])
                self.assertGreater(len(gaps), 25)
                self.assertGreater(gaps.min(), -2)
                tangent = replace(pose, pad_b=replace(
                    pose.pad_b, center=pose.pad_b.center - min(figures._contact_gaps(pose))*pose.normal))
                self.assertAlmostEqual(figures._contact_gaps(tangent).min(), 0, places=10)
                separated = replace(tangent, pad_b=replace(
                    tangent.pad_b, center=tangent.pad_b.center + 9*pose.normal))
                inserted = replace(tangent, pad_b=replace(
                    tangent.pad_b, center=tangent.pad_b.center - 4*pose.normal))
                self.assertGreater(figures._contact_gaps(separated).min(), 8)
                self.assertLess(figures._contact_gaps(inserted).min(), -3.9)

    def test_lower_hand_clears_opposing_forearm_near_contact(self):
        solids, _, _, contact = figures._geometry("hand_on_hand")
        steps = np.arange(-32, 32.5, .5)
        x, y = np.meshgrid(contact.point[0] + steps, contact.point[1] + steps)
        front_light = (0, 0, 1)
        reverse = np.diag((1, 1, -1))
        intervals = []
        for part in (contact.receiver, "b_right_forearm"):
            front, _ = figures._front(solids[part], x, y, front_light)
            back, _ = figures._front(solids[part], x, y, front_light, reverse)
            intervals.append((-back, front))
        (hand_back, hand_front), (arm_back, arm_front) = intervals
        shared = np.isfinite(hand_front) & np.isfinite(arm_front)
        self.assertTrue(shared.any())
        overlap = np.minimum(hand_front[shared], arm_front[shared])
        overlap -= np.maximum(hand_back[shared], arm_back[shared])
        self.assertLessEqual(overlap.max(), 2)

    def test_geometry_owns_pixels_even_if_submission_order_changes(self):
        y, x = np.mgrid[-2:3, -2:3].astype(float)
        base = figures._oval((0, 0, 1), (3., 3., 3.))

        def center_owner(z, order):
            other = replace(base, center=np.array((0, 0, z)))
            shapes = {11: base, 12: other}
            depth, region = np.full_like(x, -np.inf), np.full(x.shape, 99)
            for code in order:
                front, _ = shapes[code].front(x, y, (0, 0, 1))
                figures._offer(depth, region, np.isfinite(front), front, code)
            return region[2, 2]

        for order in ((11, 12), (12, 11)):
            self.assertEqual(center_owner(.9, order), 11)
            self.assertEqual(center_owner(1.1, order), 12)
            self.assertEqual(center_owner(1., order), 11)

    def test_ray_witness_mirrors_and_a_projected_gap_has_no_contact_shadow(self):
        # Sphere radius one, touching a receiving plane at z=0.
        y, x = np.mgrid[-3:3.125:.125, -3:3.125:.125]
        points = np.stack((x, y, np.zeros_like(x)), axis=-1)
        ball = figures._oval((0, 0, 1), (1., 1., 1.))
        receiver = figures._oval((0, 0, -15), (40., 40., 15.))
        pose = figures._Contact("plane", "ball", np.zeros(3), np.array((0., 0., 1.)),
                                receiver, ball)
        shadows = []
        rise = np.sqrt(1 - .57**2)
        for light in ((.57, 0., rise), (-.57, 0., rise)):
            delta = points - ball.center
            half = -delta @ np.array(light)
            det = half**2 - (np.sum(delta**2, axis=-1) - 1)
            known = (det >= 0) & (half + np.sqrt(np.maximum(det, 0)) > .025)
            actual = figures._light_hits(points.reshape(-1, 3), (ball,), light).reshape(x.shape)
            np.testing.assert_array_equal(actual, known)
            shadow = figures._contact_shadow(x, y, np.zeros_like(x), np.ones(x.shape, bool),
                                             (ball,), pose, light, 8)
            self.assertTrue(shadow.any())
            shadows.append(shadow)
        np.testing.assert_allclose(shadows[0], shadows[1][:, ::-1], atol=1e-12)
        self.assertFalse(np.array_equal(shadows[0], shadows[1]))

        far = replace(ball, center=ball.center + (0, 0, 9))
        separated = replace(pose, pad_b=far)
        straight_light = (0., 0., 1.)
        self.assertTrue(figures._light_hits(points.reshape(-1, 3), (far,), straight_light).any())
        self.assertFalse(figures._contact_shadow(
            x, y, np.zeros_like(x), np.ones(x.shape, bool), (far,), separated, straight_light, 8).any())

    def test_shadow_toggle_changes_only_visible_receiver_at_a_fixed_key(self):
        for preset in figures.PRESETS:
            with self.subTest(preset=preset):
                lit = figures.build_contact_scene(300, 400, preset)
                no_shadow = figures.build_contact_scene(300, 400, preset, shadows=False)
                np.testing.assert_array_equal(lit.ids, no_shadow.ids)
                changed = np.any(lit.want != no_shadow.want, axis=-1)
                self.assertTrue(changed.any())
                self.assertFalse(np.any(changed & (lit.ids != lit.parts[lit.contact["receiver"]])))
                self.assertFalse(np.any(changed & ~lit.contact["shadow_mask"]))
                self.assertTrue(np.all(lit.want[..., 0][changed] <= no_shadow.want[..., 0][changed]))

    def test_identity_scale_and_invalid_parameters(self):
        original = figures.build_contact_scene(240, 320, "hand_on_hand")
        variant = figures.build_contact_scene(240, 320, "hand_on_hand",
                                               identity_a=Identity(jaw=.4, face_w=.41))
        self.assertFalse(np.array_equal(variant.ids == variant.parts["a_face"],
                                        original.ids == original.parts["a_face"]))
        wide = figures.build_contact_scene(280, 320, "hand_on_hand")
        np.testing.assert_allclose(wide.contact["xy"], np.array(original.contact["xy"]) + (20, 0))
        for args, kwargs in (
            ((127, 320, "hand_on_hand"), {}), ((240, 320, "not a pose"), {}),
            ((240, 320, "hand_on_hand"), {"light": (1, 0, 0)}),
            ((240, 320, "hand_on_hand"), {"light": (1, 0, float("nan"))}),
            ((240, 320, "hand_on_hand"), {"identity_a": "sitter"}),
            ((240, 320, "hand_on_hand"), {"shadows": 1}),
        ):
            with self.subTest(args=args, kwargs=kwargs), self.assertRaises(ValueError):
                figures.build_contact_scene(*args, **kwargs)


if __name__ == "__main__":
    unittest.main()
