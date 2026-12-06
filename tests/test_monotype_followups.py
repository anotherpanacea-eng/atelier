import unittest

import pytest
import numpy as np
from scipy import ndimage

from atelier.kit.mediums import scene_monotype as MT

W, H = 200, 150
NEUTRAL = (235, 235, 235)
GREY_INK = (22, 22, 22)


def lum(rgb):
    return np.asarray(rgb, float) @ (.2126, .7152, .0722)


def redness(rgb):
    a = np.asarray(rgb, float)
    return a[..., 0] - .5 * (a[..., 1] + a[..., 2])


def room(door_x=None, window=True, marks=True):
    """A dim room: a mid-grey wall and floor, a cloth, a small row of bright dabs on the floor, a long
    thin bright line, a small very bright window, and optionally a lit door panel at door_x."""
    lab = np.zeros((H, W, 3))
    ids = np.zeros((H, W), np.int64)
    yy, xx = np.mgrid[0:H, 0:W]
    lab[..., 0] = np.where(yy < 95, 30.0, 22.0) + 6 * np.sin(xx / 17.0) * np.cos(yy / 23.0)
    ids[:] = np.where(yy < 95, 1, 2)
    parts = {"wall": 1, "floor": 2}
    cloth = ((xx - 60) / 18.0) ** 2 + ((yy - 70) / 14.0) ** 2 < 1
    lab[cloth, 0] = 40 + 18 * np.sin(xx[cloth] / 2.0)   # folds: thin lights inside the cloth
    ids[cloth], parts["cloth"] = 3, 3
    hand = ((xx - 150) / 16.0) ** 2 + ((yy - 110) / 11.0) ** 2 < 1
    lab[hand, 0] = 44
    ids[hand], parts["hand"] = 4, 4
    if marks:
        # Short bright strokes and dots, like the edges and toes of a row of small prints.
        for i in range(5):
            cx, cy = 25 + 14 * i, 125 - 3 * i
            lab[(np.abs(yy - cy) < .8) & (np.abs(xx - cx) < 2.5), 0] = 60
            lab[(np.abs(yy - cy - 4) < .8) & (np.abs(xx - cx - 1) < 1), 0] = 60
    lab[(np.abs(yy - 20 - .25 * (xx - 100)) < .8) & (xx > 100) & (xx < 190), 0] = 55
    if window:
        win = (yy > 15) & (yy < 45) & (xx > 8) & (xx < 30)
        lab[win, 0] = 98
        ids[win], parts["window"] = 5, 5
    if door_x is not None:
        door = (yy > 30) & (yy < 95) & (xx > door_x) & (xx < door_x + 22)
        lab[door, 0] = 60
        ids[door], parts["door"] = 6, 6
    form = np.zeros((H, W))
    return {"want": lab, "ids": ids, "form": form, "parts": parts}


KW = dict(seed=5, margin=0, paper=NEUTRAL, ink=GREY_INK)


class Tint(unittest.TestCase):
    @pytest.mark.slow
    def test_tint_stays_near_its_part_and_colours_it(self):
        sc = room()
        part = sc["ids"] == 3
        for preset in MT.PRESETS:
            for mirror in (False, True):
                kw = dict(KW, mirror=mirror)
                plain = MT.render_monotype(sc, preset, **kw)
                tint = MT.render_monotype(sc, preset, accent=("cloth", (200, 20, 20)), accent_mode="tint", **kw)
                pou = MT.render_monotype(sc, preset, accent=("cloth", (200, 20, 20)), **kw)
                m = part[:, ::-1] if mirror else part
                self.assertGreater(redness(tint)[m].mean(), 60, (preset, mirror))
                # Far from the part, the tinted print is the plain print, and so is the poupee print.
                far = ~ndimage.binary_dilation(m, iterations=6)
                self.assertTrue(np.array_equal(tint[far], plain[far]), (preset, mirror))
                self.assertTrue(np.array_equal(pou[far], plain[far]), (preset, mirror))

    @pytest.mark.slow
    def test_a_scratch_cut_at_the_accent_changes_nothing_far_away(self):
        # A long thin light runs straight through the cloth: the stick is cut where it crosses the
        # part, and the rest of the line is scratched exactly as without an accent.
        sc = room()
        yy, xx = np.mgrid[0:H, 0:W]
        sc["want"][(np.abs(yy - 70) < .8) & (xx > 15) & (xx < 120), 0] = 70
        part = sc["ids"] == 3
        far = ~ndimage.binary_dilation(part, iterations=6)
        plain = MT.render_monotype(sc, "monotype", **KW)
        for mode in ("poupee", "tint"):
            a = MT.render_monotype(sc, "monotype", accent=("cloth", (200, 20, 20)), accent_mode=mode, **KW)
            self.assertTrue(np.array_equal(a[far], plain[far]), mode)

    @pytest.mark.slow
    def test_tint_lies_on_top_of_the_black(self):
        # A tint covers the print, so the part reads redder and more even than the poupee ink.
        sc = room()
        part = ndimage.binary_erosion(sc["ids"] == 3, iterations=3)
        tint = MT.render_monotype(sc, "monotype", accent=("cloth", (200, 20, 20)), accent_mode="tint", **KW)
        pou = MT.render_monotype(sc, "monotype", accent=("cloth", (200, 20, 20)), **KW)
        self.assertGreater(redness(tint)[part].mean(), redness(pou)[part].mean())

    @pytest.mark.slow
    def test_a_one_pixel_part_is_still_tinted(self):
        sc = room()
        sc["ids"][20:70, 120] = 7
        sc["parts"]["thread"] = 7
        kw = dict(KW, scratches=0, tint_wander=0)
        plain = MT.render_monotype(sc, "monotype", **kw)
        tint = MT.render_monotype(sc, "monotype", accent=("thread", (200, 20, 20)), accent_mode="tint", **kw)
        m = sc["ids"] == 7
        self.assertGreater(redness(tint)[m].mean(), redness(plain)[m].mean() + 40)

    def test_mode_is_checked(self):
        with self.assertRaises(ValueError):
            MT.render_monotype(room(), accent=("cloth", (200, 0, 0)), accent_mode="stencil")


class Scratches(unittest.TestCase):
    def test_no_scratch_inside_the_accent_part(self):
        sc = room()
        P = MT.PRESETS["monotype"]
        t = MT._tone(sc["want"][..., 0], P)(sc["want"][..., 0])
        rng = np.random.default_rng(1)
        part = sc["ids"] == 3
        plate = MT._Plate(P, rng, t, sc["form"], W / MT.REF_WIDTH, keep_clear=part)
        before = plate.ink.copy()
        plate.scratches()
        lifted = (before - plate.ink) / np.maximum(before, 1e-9) > .3
        self.assertFalse((lifted & part).any())
        # Without the keep-clear part the stick does go into the cloth's folds.
        plate2 = MT._Plate(P, np.random.default_rng(1), t, sc["form"], W / MT.REF_WIDTH)
        b2 = plate2.ink.copy()
        plate2.scratches()
        self.assertTrue((((b2 - plate2.ink) / np.maximum(b2, 1e-9) > .3) & part).any())

    def test_small_marks_are_not_scratched_but_lines_are(self):
        sc = room()
        P = MT.PRESETS["monotype"]
        L = sc["want"][..., 0]
        t = MT._tone(L, P)(L)
        yy, xx = np.mgrid[0:H, 0:W]
        dabs = (yy > 112) & (yy < 132) & (xx > 18) & (xx < 85)
        line = (np.abs(yy - 20 - .25 * (xx - 100)) < 1.5) & (xx > 110) & (xx < 180)
        plate = MT._Plate(P, np.random.default_rng(1), t, sc["form"], W / MT.REF_WIDTH)
        before = plate.ink.copy()
        plate.scratches()
        cut = (before - plate.ink) / np.maximum(before, 1e-9) > .2
        self.assertFalse((cut & dabs).any())
        self.assertTrue((cut & line).sum() > 20)
        # The previous stick (no mark filter) does scratch the dabs.
        legacy = MT.replace(P, scratch_min_len=0)
        pl = MT._Plate(legacy, np.random.default_rng(1), t, sc["form"], W / MT.REF_WIDTH)
        b2 = pl.ink.copy()
        pl.scratches()
        self.assertTrue((((b2 - pl.ink) / np.maximum(b2, 1e-9) > .2) & dabs).any())


class Whorls(unittest.TestCase):
    def ridge_energy(self, plate, mask):
        h = plate.ink / plate.full
        hp = h - ndimage.gaussian_filter(h, .5)
        return float(np.abs(hp[mask]).mean())

    def test_whorls_only_on_skin(self):
        sc = room()
        P = MT.replace(MT.PRESETS["monotype"], fingers=200, finger_r=(4.0, 7.0))
        L = sc["want"][..., 0]
        t = MT._tone(L, P)(L)
        k = W / MT.REF_WIDTH * 3
        hand = sc["ids"] == 4
        wall = sc["ids"] == 1
        out = {}
        for tag, skin in (("none", None), ("hand", hand.astype(float))):
            plate = MT._Plate(P, np.random.default_rng(2), t, sc["form"], k, skin=skin)
            plate.fingers()
            out[tag] = plate
        self.assertGreater(out["none"].marks.get("finger", 0), 0)
        # Ridges only where skin is tagged: the wall is as smooth either way, the hand is not.
        inner = ndimage.binary_erosion(hand, iterations=3)
        e_wall = [self.ridge_energy(out[t], wall) for t in ("none", "hand")]
        self.assertLess(abs(e_wall[0] - e_wall[1]), .15 * max(e_wall))
        self.assertGreater(self.ridge_energy(out["hand"], inner), 1.3 * self.ridge_energy(out["none"], inner))

    def test_skin_parts_are_checked(self):
        with self.assertRaises(ValueError):
            MT.render_monotype(room(), skin_parts=("nobody",))
        with self.assertRaises(ValueError):
            MT.render_monotype(room(), skin_parts=(3,))
        a = MT.render_monotype(room(), skin_parts="hand", **KW)
        self.assertEqual(a.shape, (H, W, 3))


class Ghost(unittest.TestCase):
    @pytest.mark.slow
    def test_ghost_print_is_lighter(self):
        sc = room()
        a = lum(MT.render_monotype(sc, "monotype", **KW))
        g = lum(MT.render_monotype(sc, "monotype", ghost=True, **KW))
        self.assertGreater(g.mean(), a.mean() + 30)
        dark = sc["ids"] == 2
        self.assertLess(g[dark].mean(), 235 - 15)       # still a print, not blank paper

    def test_ghost_drops_thin_film_and_breaks_heavy(self):
        # A ramp of deposits from none to a full charge: the thin end must vanish, the heavy end
        # survive, and the surviving ink must be broken (a wide spread of values), not a flat tint.
        p = MT.PRESETS["monotype"]
        full = np.ones((120, 240))
        ink = np.tile(np.linspace(0, 1, 240), (120, 1))
        keep = MT._ghost_keep(p, np.random.default_rng(3), ink, None, full, 1.0)
        thin, heavy = keep[:, :28], keep[:, 200:]          # under half the floor; near full
        self.assertEqual(thin.max(), 0)
        self.assertGreater(heavy.mean(), .5)
        self.assertGreater(heavy.std(), .08)
        # Not proportional: a quarter charge keeps far less than a quarter of what a full one does.
        self.assertLess(keep[:, 55:65].mean(), .25 * heavy.mean())
        with self.assertRaises(ValueError):
            MT.render_monotype(room(), ghost=True, ghost_floor=1.5, **KW)

    @pytest.mark.slow
    def test_ghost_settings_do_not_change_first_pull(self):
        a = MT.render_monotype(room(), "monotype", **KW)
        b = MT.render_monotype(room(), "monotype", ghost_floor=.5, ghost_break=0, **KW)
        self.assertTrue(np.array_equal(a, b))

    @pytest.mark.slow
    def test_second_wipe(self):
        firm, other = room(door_x=110), room(door_x=140)
        a = MT.render_monotype(firm, "monotype", **KW)
        b = MT.render_monotype(firm, "monotype", second_wipe=(other, "door", .5), **KW)
        ghost_door = (other["ids"] == 6) & (firm["ids"] != 6)
        inner = ndimage.binary_erosion(ghost_door, iterations=3)
        self.assertGreater(lum(b)[inner].mean(), lum(a)[inner].mean() + 8)
        full = MT.render_monotype(firm, "monotype", second_wipe=(other, "door", 1.0), **KW)
        self.assertGreater(lum(full)[inner].mean(), lum(b)[inner].mean() + 4)
        far = ~ndimage.binary_dilation(other["ids"] == 6, iterations=8)
        self.assertTrue(np.array_equal(a[far], b[far]))
        # Without the press's squash, nothing at all changes outside the part's second position.
        kw = dict(KW, squash=0)
        a0 = MT.render_monotype(firm, "monotype", **kw)
        b0 = MT.render_monotype(firm, "monotype", second_wipe=(other, "door", .5), **kw)
        outside = other["ids"] != 6
        self.assertTrue(np.array_equal(a0[outside], b0[outside]))

    def test_second_wipe_is_checked(self):
        sc = room(door_x=110)
        for bad in ((room(door_x=140), "door"), (room(door_x=140), "door", 1.5), (room(door_x=140), "nothing", .5),
                    ({"want": np.zeros((40, 40, 3))}, "door", .5)):
            with self.assertRaises(ValueError, msg=str(bad[1:])):
                MT.render_monotype(sc, second_wipe=bad)


class Openings(unittest.TestCase):
    def check_room_spread(self, sc, opening=None):
        P = MT.PRESETS["monotype"]
        L = sc["want"][..., 0]
        win = sc["ids"] == 5
        new = MT._tone(L, P, opening)(L)
        old = MT._tone(L, MT.replace(P, white=0))(L)
        rest = ~win
        # The room's mid-tones get more of the scale ...
        self.assertGreater(np.percentile(new[rest], 95) - np.percentile(new[rest], 5),
                           1.5 * (np.percentile(old[rest], 95) - np.percentile(old[rest], 5)))
        # ... and the window still prints lightest, near paper, with a gradation.
        self.assertGreater(np.percentile(new[win], 5), np.percentile(new[rest], 99))
        self.assertGreater(new[win].std(), .0005)

    def test_light_above_paper_white_does_not_set_the_scale(self):
        sc = room()
        yy = np.mgrid[0:H, 0:W][0]
        win = sc["ids"] == 5
        sc["want"][win, 0] = 105 + 30 * (45 - yy[win]) / 30.0
        self.check_room_spread(sc)
        st = {}
        MT.render_monotype(sc, "monotype", stats=st, **KW)
        self.assertTrue(st["opening"])

    @pytest.mark.slow
    def test_a_named_opening_does_not_set_the_scale(self):
        sc = room()
        sc["want"][sc["ids"] == 5, 0] = np.linspace(90, 99, int((sc["ids"] == 5).sum()))
        self.check_room_spread(sc, opening=sc["ids"] == 5)
        st = {}
        MT.render_monotype(sc, "monotype", stats=st, **KW)
        self.assertFalse(st["opening"])          # below paper white and not named: unchanged
        MT.render_monotype(sc, "monotype", stats=st, openings="window", **KW)
        self.assertTrue(st["opening"])
        with self.assertRaises(ValueError):
            MT.render_monotype(sc, openings="skylight")

    def test_a_scene_without_an_opening_is_unchanged(self):
        sc = room()
        P = MT.PRESETS["monotype"]
        L = sc["want"][..., 0]
        self.assertTrue(np.array_equal(MT._tone(L, P)(L), MT._tone(L, MT.replace(P, white=0))(L)))
        lo, hi = np.percentile(L, [P.lo_pct, P.hi_pct])
        self.assertTrue(np.array_equal(MT._tone(L, P)(L), np.clip((L - lo) / max(hi - lo, 1e-6), 0, 1)))


class Velvet(unittest.TestCase):
    @pytest.mark.slow
    def test_full_ground_is_even_at_large_size(self):
        Wb, Hb = 1600, 160
        lab = np.zeros((Hb, Wb, 3))
        lab[..., 0] = 5
        lab[:, Wb // 2:, 0] = 90
        sc = {"want": lab}
        a = lum(MT.render_monotype(sc, "mezzotint", seed=3, margin=0, paper=NEUTRAL, ink=GREY_INK))
        ground = a[20:-20, 40:Wb // 2 - 200]
        # Velvet: deep and even, no light specks from the paper grain.
        self.assertLess(ground.mean(), 40)
        self.assertLess(ground.std(), 2.0)
        self.assertLess(np.percentile(ground, 99.9) - np.median(ground), 8)


if __name__ == "__main__":
    unittest.main()
