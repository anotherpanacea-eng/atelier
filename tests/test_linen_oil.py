"""The painter-written oil medium on the hands shelf still runs as its note describes: the same seed
paints the same pixels, and a loaded stroke lays paint only where the brush went."""
import tempfile
import unittest

import numpy as np

from atelier.hands.linen_oil import Canvas, mix_pigments
from atelier.method import shelf


def paint(seed):
    c = Canvas(200, 160, seed=seed)
    color = mix_pigments({"naples_yellow": 0.7, "warm_white": 0.3}, rng=np.random.default_rng(1))
    c.flat_hog((40, 40), (160, 40), width=24, color=color, opacity=0.85, dryness=0.0)
    return c


class LinenOilTest(unittest.TestCase):
    def test_same_seed_paints_the_same_pixels(self):
        np.testing.assert_array_equal(paint(5).render(), paint(5).render())

    def test_a_loaded_stroke_covers_its_path_and_nothing_far_from_it(self):
        c = paint(5)
        self.assertGreater(c.coverage[36:44, 70:130].mean(), 0.2)
        self.assertEqual(c.coverage[120:, :].max(), 0.0)

    def test_it_is_shelved_as_reading_with_its_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            names = {p.name for p in shelf.shelve(tmp, ["linen_oil"])}
        self.assertEqual(names, {"linen_oil.py.txt", "linen_oil.md"})
