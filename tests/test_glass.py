"""Behaviour of the glass hand: reflectance curve, viewing angles, additive light, Metelli's film rule."""
import unittest

import numpy as np

from atelier.hands import glass


class ReflectanceTest(unittest.TestCase):
    def test_face_on_is_about_four_percent_and_grazing_is_a_mirror(self):
        r = glass.reflectance([1.0, 0.0])
        self.assertAlmostEqual(r[0], 0.0426, places=3)
        self.assertAlmostEqual(r[1], 1.0)

    def test_reflectance_rises_as_the_look_gets_steeper(self):
        r = glass.reflectance(np.linspace(1, 0, 20))
        self.assertTrue(np.all(np.diff(r) > 0))

    def test_face_on_pane_is_strongest_at_the_eye_point(self):
        c = glass.pane_cosines(201, 101, 300)  # odd raster: a sample sits on the eye point
        self.assertAlmostEqual(c[50, 100], 1.0, places=9)
        self.assertLess(c[0, 0], c[50, 100])

    def test_turned_pane_reflects_more_on_its_far_side(self):
        c = glass.pane_cosines(200, 100, 300, yaw_deg=40)
        self.assertLess(c[50, -1], c[50, 0])
        r = glass.reflectance(c)
        self.assertGreater(r[50, -1], r[50, 0])

    def test_same_pane_in_other_units_gives_the_same_map(self):
        px = glass.pane_cosines(200, 100, 300, yaw_deg=30, pitch_deg=15, raster=(50, 25))
        cm = glass.pane_cosines(2.0, 1.0, 3.0, yaw_deg=30, pitch_deg=15, raster=(50, 25))
        np.testing.assert_allclose(px, cm, atol=1e-12)

    def test_combined_angles_turn_the_pane_as_one_rigid_plane(self):
        # Every point of a flat pane lies at the same distance from the eye along its normal, so
        # cos(angle) * (distance to the point) is constant across the pane.
        from scipy.spatial.transform import Rotation
        w, h, d, yaw, pitch = 120.0, 80.0, 200.0, 35.0, 25.0
        c = glass.pane_cosines(w, h, d, yaw_deg=yaw, pitch_deg=pitch, raster=(12, 8))
        rot = Rotation.from_euler("YX", [-yaw, pitch], degrees=True).as_matrix()
        u = (np.arange(12) + 0.5) * (w / 12) - w / 2
        v = (np.arange(8) + 0.5) * (h / 8) - h / 2
        uu, vv = np.meshgrid(u, v)
        pts = np.stack([uu, vv, np.zeros_like(uu)], -1) @ rot.T + [0, 0, d]
        expected = np.abs(pts @ rot[:, 2]) / np.linalg.norm(pts, axis=-1)
        np.testing.assert_allclose(c, expected, atol=1e-12)
        np.testing.assert_allclose(c * np.linalg.norm(pts, axis=-1), abs(d * rot[2, 2]), atol=1e-9)

    def test_cosines_stay_valid_when_turned_both_ways(self):
        c = glass.pane_cosines(120, 80, 200, yaw_deg=25, pitch_deg=-10)
        self.assertTrue(np.all((c > 0) & (c <= 1)))


class LightTest(unittest.TestCase):
    def test_reflection_adds_and_a_dark_reflected_thing_leaves_the_room(self):
        room = np.full((4, 4, 3), 0.2)
        street = np.full((4, 4, 3), 0.9)
        street[:2] = 0.0  # an awning behind the viewer
        out = glass.through_glass(room, street, np.full((4, 4), 0.1), tint=(1, 1, 1))
        np.testing.assert_allclose(out[:2], 0.18)          # only the room, dimmed by the glass
        np.testing.assert_allclose(out[2:], 0.18 + 0.09)   # room plus reflected street
        self.assertTrue(np.all(out[2:] > out[:2]))

    def test_which_reads_marks_where_the_room_wins(self):
        room = np.full((2, 2, 3), 0.05)
        street = np.array([[[0.9] * 3, [0.9] * 3], [[0.0] * 3, [0.9] * 3]])
        ratio = glass.which_reads(room, street, np.full((2, 2), 0.06))
        self.assertGreater(ratio[0, 0], 1.0)   # bright sky reflected over a dim shop: reflection wins
        self.assertLess(ratio[1, 0], 0.01)     # dark reflected thing: the room shows

    def test_linear_and_srgb_round_trip(self):
        v = np.linspace(0, 1, 11)
        np.testing.assert_allclose(glass.to_srgb(glass.to_linear(v)), v, atol=1e-9)


class FilmTest(unittest.TestCase):
    def test_metelli_recovers_a_film(self):
        alpha, t, a, b = 0.6, 0.8, 0.7, 0.2
        p, q = alpha * a + (1 - alpha) * t, alpha * b + (1 - alpha) * t
        out = glass.film(a, b, p, q)
        self.assertTrue(out["reads"])
        self.assertAlmostEqual(out["alpha"], alpha)
        self.assertAlmostEqual(out["t"], t)

    def test_ratio_is_the_michelson_contrast_ratio(self):
        first = glass.film(0.6, 0.2, 0.4, 0.2)["ratio"]
        second = glass.film(0.9, 0.01, 0.5, 0.1)["ratio"]
        self.assertAlmostEqual(first, (0.2 / 0.6) / (0.4 / 0.8))
        self.assertAlmostEqual(second, (0.4 / 0.6) / (0.89 / 0.91))
        self.assertLess(first, second)  # the second film looks clearer

    def test_black_under_the_film_has_zero_ratio(self):
        self.assertEqual(glass.film(0.5, 0.1, 0.0, 0.0)["ratio"], 0.0)

    def test_reversed_edge_does_not_read(self):
        out = glass.film(0.7, 0.2, 0.3, 0.5)
        self.assertFalse(out["reads"])
        self.assertIn("reverses", out["why"])

    def test_full_contrast_does_not_read(self):
        self.assertFalse(glass.film(0.7, 0.2, 0.8, 0.3)["reads"])

    def test_no_edge_no_answer(self):
        self.assertFalse(glass.film(0.4, 0.4, 0.5, 0.5)["reads"])


class GapTest(unittest.TestCase):
    def test_flat_dark_passage_opens_onto_less_than_an_edge(self):
        flat = np.full((40, 40, 3), 0.03)
        edged = np.full((40, 40, 3), 0.03)
        edged[:, 20:] = 0.5
        self.assertLess(glass.opens_onto(flat)["contrast"], glass.opens_onto(edged)["contrast"])
        self.assertEqual(glass.opens_onto(flat)["edges"], 0.0)
        self.assertGreater(glass.opens_onto(edged)["edges"], 0.0)

    def test_broken_strength_is_full_away_from_gaps_and_low_inside(self):
        s = glass.broken_strength((100, 160), [(50, 50, 20, 15)], floor=0.05, seed=3)
        self.assertLess(s[50, 50], 0.1)
        self.assertAlmostEqual(s[5, 150], 1.0)
        self.assertTrue(np.all((s >= 0.05 - 1e-9) & (s <= 1.0 + 1e-9)))
        np.testing.assert_array_equal(s, glass.broken_strength((100, 160), [(50, 50, 20, 15)],
                                                               floor=0.05, seed=3))


if __name__ == "__main__":
    unittest.main()
