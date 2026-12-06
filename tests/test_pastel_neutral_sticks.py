import copy
import unittest

import pytest
import numpy as np
from scipy import ndimage as ndi

from atelier.kit import scene_kit
from atelier.kit.harness.compare_pastel_neutral import GREY_CARD, neutral_room, profile
from atelier.hands import pastel


def _render(neutral, paper=None, size=(240, 180), seed=4):
    scene, accent = neutral_room(*size)
    _, img = scene_kit.render(scene, profile(neutral), None, seed=seed, paper=paper)
    return pastel.rgb2lab(img), accent


class NeutralSticksBoxTests(unittest.TestCase):
    def test_off_leaves_every_box_as_it_was(self):
        for name in ("pastel_scene", "pastel_photo"):
            C = pastel.load_profile(name)["colour"]
            off = dict(C, neutral_sticks=False)
            for build in (pastel.stick_box2, pastel.stick_box3):
                box, fam = build(C)
                box_off, fam_off = build(off)
                np.testing.assert_array_equal(box, box_off)
                np.testing.assert_array_equal(fam, fam_off)
                self.assertGreaterEqual(np.hypot(box[:, 1], box[:, 2]).min(), C["stick_min_chroma"] - 1e-9)

    def test_on_appends_a_grey_ladder_after_the_coloured_sticks(self):
        C = pastel.load_profile("pastel_scene")["colour"]
        base, fam = pastel.stick_box3(C)
        box, fam_on = pastel.stick_box3(dict(C, neutral_sticks=True))
        n = len(base)
        np.testing.assert_array_equal(box[:n], base)
        np.testing.assert_array_equal(fam_on[:n], fam)
        grey = box[n:]
        self.assertEqual(len(grey), len(C["stick_L"]))
        np.testing.assert_array_equal(grey[:, 1:], 0.0)
        np.testing.assert_array_equal(grey[:, 0], sorted(C["stick_L"]))
        self.assertTrue((fam_on[n:] == pastel.NEUTRAL).all())
        own, _ = pastel.stick_box3(dict(C, neutral_sticks=True, neutral_L=[90, 10, 50, 50]))
        np.testing.assert_array_equal(own[n:, 0], [10, 50, 90])

    @pytest.mark.slow
    def test_bad_settings_are_refused(self):
        C = pastel.load_profile("pastel_scene")["colour"]
        for bad in ({"neutral_sticks": "yes"}, {"neutral_sticks": 1}, {"neutral_sticks": True, "neutral_L": []},
                    {"neutral_sticks": True, "neutral_L": [50, 120]}, {"neutral_sticks": True, "neutral_L": [float("nan")]},
                    {"neutral_sticks": True, "neutral_L": True}, {"neutral_sticks": True, "neutral_L": 50},
                    {"neutral_sticks": True, "neutral_L": "50"}, {"neutral_sticks": True, "neutral_L": [True, False]},
                    {"neutral_sticks": True, "neutral_L": [[10, 20]]}, {"neutral_sticks": True, "neutral_L": ["50"]}):
            with self.assertRaises(ValueError):
                pastel.stick_box3(dict(C, **bad))


@pytest.mark.slow
class NeutralRoomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.off, cls.accent = _render(False)
        cls.on, _ = _render(True)
        cls.on_grey, _ = _render(True, paper=GREY_CARD)
        # strokes overrun a part's edge a little: judge the greys away from the accent
        cls.grey = ~ndi.binary_dilation(cls.accent, iterations=6)

    def test_greys_stay_grey_with_neutral_sticks(self):
        a, b = np.abs(self.on[self.grey, 1]).mean(), np.abs(self.on[self.grey, 2]).mean()
        self.assertLess(a, 1.5)  # only the coral card, showing in the tooth
        self.assertLess(b, 1.5)
        a, b = np.abs(self.on_grey[self.grey, 1]).mean(), np.abs(self.on_grey[self.grey, 2]).mean()
        self.assertLess(a, 0.2)
        self.assertLess(b, 0.2)

    def test_default_box_tints_the_greys(self):
        self.assertGreater(np.abs(self.off[self.grey, 1]).mean(), 3.0)

    def test_the_accent_stays_red(self):
        for lab in (self.off, self.on, self.on_grey):
            a, b = lab[self.accent, 1].mean(), lab[self.accent, 2].mean()
            self.assertGreater(np.hypot(a, b), 30)
            self.assertTrue(0 < np.rad2deg(np.arctan2(b, a)) < 60)

    def test_deterministic(self):
        again, _ = _render(True)
        np.testing.assert_array_equal(again, self.on)
        scene, _ = neutral_room(240, 180)
        P = profile(True)
        before = copy.deepcopy(P)
        _, img1 = scene_kit.render(scene, P, None, seed=4)
        _, img2 = scene_kit.render(scene, P, None, seed=4)
        np.testing.assert_array_equal(img1, img2)
        self.assertEqual(P, before)


if __name__ == "__main__":
    unittest.main()
