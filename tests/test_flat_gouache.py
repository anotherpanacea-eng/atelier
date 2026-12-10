"""Behaviour of the flat-brush gouache hand: cut ends, dry combs, a scumble that catches ridges."""
import unittest

import numpy as np

from atelier.hands import flat_gouache as fg


def sheet(seed=1):
    return fg.Sheet(400, 200, np.random.default_rng(seed))


class StrokeTest(unittest.TestCase):
    def test_a_loaded_brush_cuts_a_square_end_and_a_dry_one_breaks_into_a_comb(self):
        tail = (slice(80, 120), slice(330, 350))  # the last stretch of a pull from x=50 to x=350
        loaded = fg.stroke(sheet(), [(50, 100), (350, 100)], 40, (200, 50, 50),
                           np.random.default_rng(3), dry=0.0)
        dry = fg.stroke(sheet(), [(50, 100), (350, 100)], 40, (200, 50, 50),
                        np.random.default_rng(3), dry=0.6, load=0.9)
        self.assertGreater(loaded[tail].mean(), 0.45)
        self.assertLess(dry[tail].mean(), loaded[tail].mean() * 0.7)

    def test_the_brush_stops_at_a_cut_in_shape(self):
        avoid = np.zeros((200, 400), bool)
        avoid[:, 200:] = True
        laid = fg.stroke(sheet(), [(50, 100), (350, 100)], 40, (0, 0, 0),
                         np.random.default_rng(4), avoid=avoid)
        self.assertEqual(laid[:, 200:].max(), 0)
        self.assertGreater(laid[:, :200].max(), 0.9)


class ScumbleTest(unittest.TestCase):
    def test_a_dry_drag_catches_on_ridged_film_and_skips_smooth_paper(self):
        smooth, ridged = sheet(5), sheet(5)
        fg.fill(ridged, (0, 0, 400, 200), (60, 120, 200), np.random.default_rng(6), "h", dry=0.0)
        args = ([(20, 100), (380, 100)], 60, (245, 240, 222))
        on_smooth = fg.stroke(smooth, *args, np.random.default_rng(7), drag=True, load=0.6)
        on_ridged = fg.stroke(ridged, *args, np.random.default_rng(7), drag=True, load=0.6)
        band = (slice(80, 120), slice(40, 360))
        self.assertGreater(on_ridged[band].mean(), on_smooth[band].mean() + 0.1)
        self.assertLess(on_ridged[band].mean(), 0.9)  # broken, so the blue shows through


if __name__ == "__main__":
    unittest.main()
