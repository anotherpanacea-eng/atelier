"""Behaviour of the intaglio hand: tone from line density, rebites, and replayable plate states."""
import unittest

import numpy as np

from atelier.hands import intaglio


class ToneTest(unittest.TestCase):
    def test_crossing_layers_multiply_the_light(self):
        self.assertAlmostEqual(float(intaglio.combine(0.5, 0.5)), 0.75)

    def test_spacing_for_gives_the_tone_back(self):
        for layers in (1, 2, 3):
            s = intaglio.spacing_for(0.6, layers, 1.2)
            tone = intaglio.combine(*[intaglio.coverage(1.2, s)] * layers)
            self.assertAlmostEqual(float(tone), 0.6, places=9)

    def test_rebite_reaches_the_target_over_existing_lines(self):
        s = intaglio.rebite_spacing(0.3, 0.6, 1.0, layers=2)
        new = intaglio.coverage(1.0, s)
        self.assertAlmostEqual(float(intaglio.combine(0.3, new, new)), 0.6, places=9)
        with self.assertRaises(ValueError):
            intaglio.rebite_spacing(0.6, 0.3, 1.0)


def speckle(mask):
    def draw(rng):
        return rng.random(mask.shape) * mask
    return draw


class PlateTest(unittest.TestCase):
    def test_a_later_pass_leaves_everything_outside_it_alone(self):
        everywhere = np.ones((20, 20))
        corner = np.zeros((20, 20))
        corner[:5, :5] = 1
        plate = intaglio.Plate((20, 20)).etch("first state", 1, speckle(everywhere)).rebite("corner", 7, speckle(corner))
        first, second = plate.state(1), plate.state()
        self.assertTrue(np.array_equal(first[5:, :], second[5:, :]))
        self.assertTrue(np.all(second[:5, :5] >= first[:5, :5]))
        self.assertTrue(np.array_equal(plate.state(1), first))

    def test_burnish_clears_exactly_its_area(self):
        hole = np.zeros((10, 10), bool)
        hole[2:4, 2:4] = True
        plate = intaglio.Plate((10, 10)).etch("ground", 3, speckle(np.ones((10, 10)))).burnish("bridge", hole)
        ink = plate.state()
        self.assertTrue(np.all(ink[hole] == 0))
        self.assertTrue(np.array_equal(ink[~hole], plate.state(1)[~hole]))
        self.assertEqual([p["kind"] for p in plate.ledger()], ["etch", "burnish"])

    def test_a_heavier_wipe_film_darkens_the_same_state(self):
        ink = np.zeros((4, 4))
        self.assertLess(intaglio.pull(ink, film=0.2).mean(), intaglio.pull(ink, film=0.02).mean())


if __name__ == "__main__":
    unittest.main()
