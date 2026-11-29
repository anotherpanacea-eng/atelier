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
        c = glass.pane_cosines(200, 100, 300)
        self.assertAlmostEqual(c[50, 100], 1.0, places=6)
        self.assertLess(c[0, 0], c[50, 100])

    def test_turned_pane_reflects_more_on_its_far_side(self):
        c = glass.pane_cosines(200, 100, 300, yaw_deg=40)
        self.assertLess(c[50, -1], c[50, 0])
        r = glass.reflectance(c)
        self.assertGreater(r[50, -1], r[50, 0])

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
