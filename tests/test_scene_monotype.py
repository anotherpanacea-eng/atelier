import unittest

import pytest
import numpy as np
from scipy import ndimage

from atelier.checks import object_kit_room as R
from atelier.kit.mediums import scene_monotype as MT

W, H = 160, 120
NEUTRAL = (235, 235, 235)
GREY_INK = (22, 22, 22)


def two_walls():
    """A lit wall on the left, an unlit one on the right, a cloth on the lit side."""
    lab = np.zeros((H, W, 3))
    ids = np.zeros((H, W), np.int64)
    lab[:, :W // 2, 0], ids[:, :W // 2] = 85, 1
    lab[:, W // 2:, 0], ids[:, W // 2:] = 15, 2
    yy, xx = np.mgrid[0:H, 0:W]
    cloth = ((xx - 40) / 14.0) ** 2 + ((yy - 60) / 20.0) ** 2 < 1
    lab[cloth, 0], ids[cloth] = 45, 3
    form = np.where(xx < W // 2, np.pi / 2, 0.0)
    return {"want": lab, "ids": ids, "form": form, "parts": {"wall_lit": 1, "wall_dark": 2, "cloth": 3}}


def lum(rgb):
    return np.asarray(rgb, float) @ (.2126, .7152, .0722)


def redness(rgb):
    a = np.asarray(rgb, float)
    return a[..., 0] - .5 * (a[..., 1] + a[..., 2])


class Monotype(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = two_walls()

    @pytest.mark.slow
    def test_shape_and_determinism(self):
        for preset in MT.PRESETS:
            a = MT.render_monotype(self.scene, preset, seed=3)
            b = MT.render_monotype(self.scene, preset, seed=3)
            self.assertEqual(a.shape, (H, W, 3))
            self.assertEqual(a.dtype, np.uint8)
            self.assertTrue(np.array_equal(a, b), preset)
            c = MT.render_monotype(self.scene, preset, seed=4)
            self.assertFalse(np.array_equal(a, c), preset)

    @pytest.mark.slow
    def test_light_is_subtracted_where_the_scene_is_lit(self):
        ids = self.scene["ids"]
        for preset in MT.PRESETS:
            a = lum(MT.render_monotype(self.scene, preset, seed=1, margin=0, paper=NEUTRAL))
            lit, dark = a[ids == 1].mean(), a[ids == 2].mean()
            self.assertGreater(lit, dark + 60, preset)
            # The cloth (middle value) sits between the two walls.
            self.assertGreater(a[ids == 3].mean(), dark + 10, preset)
            self.assertLess(a[ids == 3].mean(), lit - 10, preset)
            # The unlit wall keeps its ink: no wipe crossed into it.
            self.assertLess(dark, 70, preset)

    def test_wipes_leave_a_haze(self):
        a = lum(MT.render_monotype(self.scene, "monotype", seed=1, margin=0, paper=NEUTRAL))
        lit = a[self.scene["ids"] == 1]
        # Lighter than the dark wall but never wiped wholly clean, and not flat.
        self.assertLess(np.median(lit), 233)
        self.assertGreater(lit.std(), 2.0)

    @pytest.mark.slow
    def test_accent_stays_on_its_part(self):
        ids = self.scene["ids"]
        part = ids == 3
        for preset in MT.PRESETS:
            for mirror in (False, True):
                kw = dict(seed=2, margin=0, paper=NEUTRAL, ink=GREY_INK, mirror=mirror)
                a = MT.render_monotype(self.scene, preset, accent=("clo", (200, 20, 20)), **kw)
                plain = MT.render_monotype(self.scene, preset, **kw)
                m = part[:, ::-1] if mirror else part
                r = redness(a)
                self.assertGreater(r[m].mean(), 25, (preset, mirror))
                self.assertLessEqual(np.abs(r[~m]).max(), 1, (preset, mirror))
                # Away from the part the print is untouched.
                far = ~ndimage.binary_dilation(m, iterations=4)
                self.assertTrue(np.array_equal(a[far], plain[far]), (preset, mirror))

    def test_accent_with_a_plate_mark(self):
        a = MT.render_monotype(self.scene, "monotype", seed=2, paper=NEUTRAL, ink=GREY_INK,
                               accent=("cloth", (200, 20, 20)))
        y0, x0, ph, pw = MT._plate_box(H, W, MT.PRESETS["monotype"].margin)
        _, ids, _ = MT._to_plate(self.scene["want"][..., 0], self.scene["ids"], self.scene["form"], ph, pw)
        r = redness(a)
        inner = r[y0:y0 + ph, x0:x0 + pw]
        self.assertGreater(inner[ids == 3].mean(), 25)
        self.assertLessEqual(np.abs(inner[ids != 3]).max(), 1)
        outside = np.ones((H, W), bool)
        outside[y0:y0 + ph, x0:x0 + pw] = False
        self.assertLessEqual(np.abs(r[outside]).max(), 1)

    @pytest.mark.slow
    def test_paper_tone(self):
        for paper in ((242, 232, 210), (222, 230, 238)):
            st = {}
            a = MT.render_monotype(self.scene, "monotype", seed=1, paper=paper, stats=st).astype(float)
            y0, x0, ph, pw = st["plate"]
            self.assertGreater(y0, 2)
            margin = np.concatenate([a[:y0 - 2].reshape(-1, 3), a[y0 + ph + 2:].reshape(-1, 3)])
            self.assertTrue(np.all(np.abs(margin.mean(0) - paper) < 4), (paper, margin.mean(0)))
            # The wiped lights take the paper's cast; the darks take the ink.
            lit = a[y0 + 5:y0 + ph - 5, x0 + 5:x0 + pw // 2 - 30].reshape(-1, 3).mean(0)
            self.assertEqual(np.argmax(lit), np.argmax(paper))

    def test_ink_colour(self):
        a = MT.render_monotype(self.scene, "monotype", seed=1, margin=0, ink=(20, 30, 90), paper=NEUTRAL)
        dark = a[self.scene["ids"] == 2].astype(float).mean(0)
        self.assertGreater(dark[2], dark[0] + 20)

    def test_errors(self):
        with self.assertRaises(ValueError):
            MT.render_monotype(self.scene, "etching")
        with self.assertRaises(ValueError):
            MT.render_monotype(self.scene, accent=("nothing", (200, 0, 0)))
        with self.assertRaises(ValueError):
            MT.render_monotype(self.scene, paper=(300, 0, 0))
        with self.assertRaises(ValueError):
            MT.render_monotype(self.scene, seed=-1)
        for bad in (dict(roller_width=0), dict(film=0), dict(density=0), dict(transfer=0), dict(margin=.4),
                    dict(paper=(40, 40, 40), ink=(40, 40, 40)), dict(paper=(0, 0, 0)), dict(rag_w=(0, 0)), dict(corner_w=(5, 2))):
            with self.assertRaises(ValueError, msg=bad):
                MT.render_monotype(self.scene, **bad)

    def test_flat_integer_film(self):
        a = MT.render_monotype(self.scene, "monotype", seed=1, film=1, roller_band=0, roller_lap=0)
        self.assertEqual(a.shape, (H, W, 3))

    def test_pure_black_ink_keeps_the_values(self):
        a = lum(MT.render_monotype(self.scene, "monotype", seed=1, margin=0, ink=(0, 0, 0), paper=NEUTRAL))
        ids = self.scene["ids"]
        self.assertGreater(a[ids == 1].mean(), a[ids == 2].mean() + 60)
        self.assertLess(a[ids == 2].mean(), 30)

    @pytest.mark.slow
    def test_kit_scene(self):
        scene = R.lamp_still_life_scene(W, H)
        st = {}
        a = MT.render_monotype(scene, "monotype", seed=1, stats=st)
        self.assertEqual(a.shape, (H, W, 3))
        self.assertGreater(st["marks"].get("rag", 0), 0)
        L = scene.want[..., 0]
        b = lum(MT.render_monotype(scene, "monotype", seed=1, margin=0))
        hi, lo = L > np.percentile(L, 80), L < np.percentile(L, 20)
        self.assertGreater(b[hi].mean(), b[lo].mean() + 40)


if __name__ == "__main__":
    unittest.main()
