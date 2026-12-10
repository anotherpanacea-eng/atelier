"""Behaviour of the oil-pastel hand: flecked edges, packed tooth, one slant for hatching."""
import unittest

import numpy as np

from atelier.hands import oil_pastel as op


def sheet(seed=1):
    return op.Sheet(300, 200, np.random.default_rng(seed))


class StickTest(unittest.TestCase):
    def test_a_firm_stroke_is_nearly_solid_in_the_middle_and_flecked_at_the_edge(self):
        laid = op.stick(sheet(), [(20, 100), (280, 100)], 40, (240, 200, 160),
                        np.random.default_rng(2), pressure=0.9)
        middle = laid[96:104, 40:260].mean()
        edge = laid[121:127, 40:260].mean()  # the outer band, where the stick bears lightly
        self.assertGreater(middle, 0.85)
        self.assertGreater(edge, 0.02)
        self.assertLess(edge, 0.7)  # broken into flecks, not a hard edge

    def test_packed_tooth_takes_less_of_the_next_layer(self):
        fresh, packed = sheet(3), sheet(3)
        for k in range(4):
            op.stick(packed, [(20, 100), (280, 100)], 60, (80, 90, 150),
                     np.random.default_rng(10 + k), pressure=0.9)
        args = ([(20, 100), (280, 100)], 30, (250, 230, 200))
        on_fresh = op.stick(fresh, *args, np.random.default_rng(4), pressure=0.6)
        on_packed = op.stick(packed, *args, np.random.default_rng(4), pressure=0.6)
        band = (slice(88, 112), slice(30, 270))
        self.assertLess(on_packed[band].mean(), on_fresh[band].mean() - 0.1)

    def test_heavier_pressure_lays_more(self):
        light = op.stick(sheet(5), [(20, 100), (280, 100)], 30, (0, 0, 0),
                         np.random.default_rng(6), pressure=0.5)
        heavy = op.stick(sheet(5), [(20, 100), (280, 100)], 30, (0, 0, 0),
                         np.random.default_rng(6), pressure=1.0)
        self.assertGreater(heavy.sum(), light.sum() * 1.3)


class HatchTest(unittest.TestCase):
    def test_a_group_runs_down_to_the_left_at_the_shared_slant(self):
        sh = op.Sheet(300, 300, np.random.default_rng(7), tone=(0, 0, 0))
        op.hatch_group(sh, 150, 100, (255, 255, 255), np.random.default_rng(8), angle=1.05,
                       length=(60, 60), width=(4, 4), count=(3, 4), pressure=1.0)
        ys, xs = np.nonzero(sh.rgb[..., 0] > 128)
        slope = np.polyfit(xs, ys, 1)[0]
        self.assertLess(slope, -0.8)  # y grows as x falls: down to the left, steeper than 40 degrees


if __name__ == "__main__":
    unittest.main()
