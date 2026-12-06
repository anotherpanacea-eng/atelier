import unittest

import pytest
import numpy as np
from scipy import ndimage as ndi

from atelier.checks.contact_shapes import (ContactShape, Plate, folded_sheet, from_mask, hand,
                                             key, lace_strip)
from atelier.kit.mediums.photogram import Exposure, accent, expose, penumbra, print_photogram


def _disc(plate, c, r):
    yy, xx = np.mgrid[0:plate.H, 0:plate.W]
    return ((((xx + .5) / plate.ppm - c[0]) ** 2 + ((yy + .5) / plate.ppm - c[1]) ** 2) <= r * r).astype(np.float32)


def _edge_width(row):
    """Pixels over which a profile crosses 10%..90% of its range."""
    lo, hi = row.min(), row.max()
    a, b = lo + .1 * (hi - lo), lo + .9 * (hi - lo)
    return int(((row > a) & (row < b)).sum())


class ExposureTests(unittest.TestCase):
    def test_exposures_add(self):
        P = Plate(60, 40, ppm=3)
        s = from_mask(P, _disc(P, (30, 20), 8), name="d")
        one = expose(P, [Exposure([s], .5)], dust=0, scatter=0, creep=0, falloff=0)
        two = expose(P, [Exposure([s], .5), Exposure([s], .5)], dust=0, scatter=0, creep=0, falloff=0)
        np.testing.assert_allclose(two, 2 * one, rtol=1e-5)
        self.assertLess(one[60, 90], .01)            # under the opaque disc
        self.assertAlmostEqual(float(one[5, 5]), .5, places=3)

    def test_penumbra_grows_with_lift(self):
        P = Plate(80, 30, ppm=4)
        mask = np.zeros(P.shape, np.float32)
        mask[:, :P.W // 2] = 1
        widths = []
        for lift in (0.0, 10.0, 30.0):
            s = from_mask(P, mask, lift=lift, name="m")
            E = expose(P, [Exposure([s])], dust=0, scatter=0, creep=0, falloff=0, source=.08)
            widths.append(_edge_width(E[P.H // 2, P.W // 4: 3 * P.W // 4]))
        self.assertLessEqual(widths[0], 2)
        self.assertLess(widths[0], widths[1])
        self.assertLess(widths[1], widths[2])
        # width roughly lift * source: 30 mm * .08 = 2.4 mm = ~10 px
        self.assertTrue(6 <= widths[2] <= 16, widths)

    def test_penumbra_zero_width_is_identity(self):
        a = np.random.default_rng(0).random((20, 20)).astype(np.float32)
        np.testing.assert_array_equal(penumbra(a, np.zeros_like(a)), a)

    def test_translucency_transmits(self):
        P = Plate(60, 40, ppm=3)
        s = from_mask(P, _disc(P, (30, 20), 10), transmittance=.5, name="t")
        E = expose(P, [Exposure([s])], dust=0, scatter=0, creep=0, falloff=0)
        self.assertAlmostEqual(float(E[60, 90]), .5, places=2)


class PrintTests(unittest.TestCase):
    def setUp(self):
        self.P = Plate(150, 120, ppm=3)
        self.h = hand(self.P, (75, 118), 0, side="right", palm="down", spread=.5, length=.7, name="h")

    @pytest.mark.slow
    def test_negative_and_positive(self):
        neg = print_photogram(self.P, [Exposure([self.h])], seed=1)
        pos = print_photogram(self.P, [Exposure([self.h])], seed=1, mode="positive")
        palm = self.h.part("palm") > .9
        field = np.zeros(self.P.shape, bool)
        field[90:150, 60:120] = True
        field &= self.h.full("cover") < .01
        lum_n = neg.rgb.mean(axis=2)
        lum_p = pos.rgb.mean(axis=2)
        self.assertGreater(lum_n[palm].mean(), 200)          # what blocked the light stays white
        self.assertLess(lum_n[field].mean(), 70)
        self.assertLess(lum_p[palm].mean(), 90)              # the positive reverses it
        self.assertGreater(lum_p[field].mean(), 170)

    def test_opaque_shape_is_not_flat(self):
        neg = print_photogram(self.P, [Exposure([self.h])], seed=2)
        inner = self.h.full("cover") > .99
        lum = neg.rgb.mean(axis=2)[inner]
        self.assertGreater(lum.std(), 1.5)                   # paper, fog, scatter, translucency
        self.assertGreater(lum.mean(), 180)

    def test_moved_fringe_varies(self):
        a = self.h
        b = hand(self.P, (75, 118), 7, side="right", palm="down", spread=.5, length=.7, name="h2")
        prt = print_photogram(self.P, [Exposure([a], .55), Exposure([b], .45)], seed=3)
        only_a = (a.full("cover") > .99) & (b.full("cover") < .01)
        lum = prt.rgb.mean(axis=2)[only_a]
        self.assertTrue(only_a.sum() > 50)
        self.assertTrue(60 < lum.mean() < 200)               # a mid-grey ghost, not white or black
        self.assertGreater(lum.std(), 4)                     # and not an even bevel

    def test_determinism_and_names(self):
        ex = [Exposure([self.h])]
        a = print_photogram(self.P, ex, seed=5).rgb
        b = print_photogram(self.P, ex, seed=5).rgb
        np.testing.assert_array_equal(a, b)
        other = hand(self.P, (40, 118), 0, length=.7, name="h")
        with self.assertRaises(ValueError):
            print_photogram(self.P, [Exposure([self.h, other])])
        with self.assertRaises(ValueError):
            print_photogram(self.P, ex, mode="sepia")

    def test_accent_confined_to_part(self):
        prt = print_photogram(self.P, [Exposure([self.h])], seed=4)
        out = accent(prt, "h.index", strength=.8)
        changed = np.abs(out.astype(int) - prt.rgb.astype(int)).sum(axis=2) > 0
        part = self.h.part("index") > .5
        self.assertTrue(changed.any())
        self.assertFalse((changed & ~part).any())
        with self.assertRaises(KeyError):
            accent(prt, "h.sixth")


class HandTests(unittest.TestCase):
    def test_thumb_side(self):
        P = Plate(200, 200, ppm=2)
        cases = {("right", "down"): -1, ("left", "down"): 1, ("right", "up"): 1, ("left", "up"): -1}
        for (side, palm), sign in cases.items():
            j = hand(P, (100, 190), 0, side=side, palm=palm, forearm=0)["joints"] if False else \
                hand(P, (100, 190), 0, side=side, palm=palm, forearm=0).joints
            self.assertEqual(np.sign(j["thumb"][-1][0] - 100), sign, (side, palm))
            # the thumb is the outermost digit on its side
            xs = [j[f][-1][0] for f in ("index", "middle", "ring", "little")]
            self.assertTrue(all(sign * (j["thumb"][-1][0] - x) > 0 for x in xs))

    def test_five_digits_and_four_tips(self):
        P = Plate(200, 220, ppm=3)
        h = hand(P, (100, 210), 0, spread=.6, forearm=0)
        self.assertEqual(sorted(k for k in h.joints if k != "wrist"),
                         ["index", "little", "middle", "ring", "thumb"])
        for f in ("index", "middle", "ring", "little"):
            self.assertEqual(len(h.joints[f]), 4)
        # a row across the finger middles crosses four separate fingers
        y = int(h.joints["little"][2][1] * P.ppm)
        row = h.full("cover")[y] > .5
        runs = int(np.sum(row[1:] & ~row[:-1]))
        self.assertEqual(runs, 4)

    def test_curl_shortens_and_lifts(self):
        P = Plate(200, 220, ppm=2)
        flat = hand(P, (100, 210), 0, curl=0, forearm=0)
        bent = hand(P, (100, 210), 0, curl=.8, forearm=0)
        up = hand(P, (100, 210), 0, curl=.8, palm="up", forearm=0)
        def reach(h):
            return h.joints["middle"][0][1] - h.joints["middle"][-1][1]
        self.assertLess(reach(bent), .7 * reach(flat))
        self.assertGreater(up.joints["middle"][-1][2], 20)               # palm up: tips rise
        self.assertLess(bent.joints["middle"][-1][2], 14)                # palm down: tips stay low
        self.assertGreater(bent.joints["middle"][1][2], flat.joints["middle"][1][2] + 5)   # knuckles rise

    def test_parts_inside_and_validation(self):
        P = Plate(200, 220, ppm=2)
        h = hand(P, (100, 210), 20, side="left")
        cover = h.full("cover")
        for name in ("palm", "thumb", "index.distal", "little.proximal", "forearm"):
            self.assertTrue(np.all(h.part(name) <= cover + 1e-6), name)
            self.assertGreater(h.part(name).sum(), 0, name)
        for bad in (dict(side="middle"), dict(palm="sideways"), dict(spread=2), dict(curl=-.1)):
            with self.assertRaises(ValueError):
                hand(P, (100, 210), **bad)


class ObjectTests(unittest.TestCase):
    def test_objects_build(self):
        P = Plate(120, 120, ppm=3)
        lace = lace_strip(P, (10, 110), (110, 10), 30)
        k = key(P, (60, 60), 30)
        sheet = folded_sheet(P, (60, 60), (70, 90), 5)
        for s in (lace, k, sheet):
            self.assertIsInstance(s, ContactShape)
            self.assertGreater(s.cover.sum(), 100)
        self.assertTrue(0 < lace.transmittance[lace.cover > 0].mean() < 1)
        # folded: where the flap lies over the sheet, two layers pass less light than one
        both = (sheet.parts["flap"] > .99) & (sheet.parts["sheet"] > .99)
        one = (sheet.parts["sheet"] > .99) & (sheet.parts["flap"] < .01)
        self.assertLess(sheet.transmittance[both].mean(), sheet.transmittance[one].mean() - .1)
        self.assertEqual(float(k.transmittance.max()), 0.0)

    def test_offplate_shape_is_empty(self):
        P = Plate(50, 50, ppm=2)
        s = key(P, (500, 500))
        self.assertEqual(s.full("cover").sum(), 0)
        prt = print_photogram(P, [Exposure([s])], seed=1)
        self.assertEqual(prt.rgb.shape, (P.H, P.W, 3))


class ReviewRegressionTests(unittest.TestCase):
    def test_hand_is_stable_across_processes(self):
        import subprocess, sys
        code = ("from atelier.checks.contact_shapes import Plate, hand;"
                "h = hand(Plate(80, 90, ppm=2), (40, 85), length=.4, name='x');"
                "print(round(float(h.lift.sum()), 3))")
        outs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                               check=True).stdout for _ in range(2)}
        self.assertEqual(len(outs), 1)

    def test_creep_does_not_pass_a_pressed_object(self):
        P = Plate(60, 60, ppm=3)
        flat = from_mask(P, _disc(P, (30, 30), 12), lift=0.0, name="flat")
        raised = from_mask(P, _disc(P, (30, 30), 8), lift=20.0, gap=20.0, name="raised")
        a = expose(P, [Exposure([flat])], dust=0, scatter=0, falloff=0)
        b = expose(P, [Exposure([flat, raised])], dust=0, scatter=0, falloff=0)
        self.assertLessEqual(float(b[90, 90]), float(a[90, 90]) + 1e-6)

    def test_lace_stops_at_its_ends_and_bow_hole_is_open(self):
        P = Plate(100, 60, ppm=2)
        lace = lace_strip(P, (30, 10), (60, 10), 30)
        xs = np.where(lace.full("cover").any(axis=0))[0] / P.ppm
        self.assertGreaterEqual(xs.min(), 29.0)
        self.assertLessEqual(xs.max(), 61.0)
        k = key(Plate(100, 100, ppm=2), (50.75, 50.25), 0)
        cover = k.full("cover")
        hx, hy = 50.75 - 30.5 * 78 / 78, 50.25        # bow hole centre for angle 0, length 78
        self.assertLess(cover[int(hy * 2), int(hx * 2)], .05)


class ReviewRoundTwoTests(unittest.TestCase):
    def test_forearm_end_inside_box(self):
        P = Plate(200, 300, ppm=2)
        h = hand(P, (100, 120), 0, forearm=110)
        rows = np.where(h.full("cover").any(axis=1))[0] / P.ppm
        self.assertGreater(rows.max(), 120 + 110 + 25)     # rounded end, radius ~34 mm

    def test_lift_map_outside_outline_is_ignored(self):
        P = Plate(80, 40, ppm=3)
        m = np.zeros(P.shape, np.float32)
        m[:, :P.W // 2] = 1
        a = expose(P, [Exposure([from_mask(P, m, lift=30.0, name="a")])], dust=0, scatter=0, creep=0, falloff=0)
        b = expose(P, [Exposure([from_mask(P, m, lift=30.0 * m, name="a")])], dust=0, scatter=0, creep=0, falloff=0)
        np.testing.assert_allclose(a, b, atol=1e-5)

    def test_tremor_independent_of_order(self):
        P = Plate(150, 120, ppm=2)
        h1 = hand(P, (50, 118), 0, length=.6, name="one")
        h2 = hand(P, (110, 118), 0, length=.6, name="two")
        a = expose(P, [Exposure([h1, h2])], dust=0)
        b = expose(P, [Exposure([], 0.0), Exposure([h2, h1])], dust=0)
        np.testing.assert_allclose(a, b, atol=1e-5)

    def test_lace_parts_within_cover(self):
        P = Plate(100, 60, ppm=2)
        lace = lace_strip(P, (30, 10), (60, 10), 30)
        for name in ("cloth", "ground"):
            self.assertTrue(np.all(lace.part(name) <= lace.full("cover") + 1e-6))


class ReviewRoundThreeTests(unittest.TestCase):
    def test_faint_mask_matches_translucent_mask(self):
        P = Plate(80, 40, ppm=3)
        m = np.zeros(P.shape, np.float32)
        m[:, :P.W // 2] = 1
        a = expose(P, [Exposure([from_mask(P, .4 * m, lift=20.0, name="a")])], dust=0, scatter=0, creep=0, falloff=0)
        b = expose(P, [Exposure([from_mask(P, m, transmittance=.6, lift=20.0, name="a")])], dust=0, scatter=0, creep=0, falloff=0)
        np.testing.assert_allclose(a, b, atol=1e-4)

    def test_tiny_plate_one_stroke(self):
        P = Plate(10, 10, ppm=2)
        prt = print_photogram(P, [Exposure([], 1.0)], developer={"strokes": 1})
        self.assertEqual(prt.rgb.shape, (P.H, P.W, 3))

    def test_tent_defaults_unchanged(self):
        P = Plate(140, 260, ppm=1.5)
        a = hand(P, (70, 200), name="h")
        b = hand(P, (70, 200), name="h", tent=0.0, thumb_lift=0.0)
        np.testing.assert_array_equal(a.lift, b.lift)
        np.testing.assert_array_equal(a.cover, b.cover)
        self.assertEqual(a.pivot, b.pivot)

    def test_tented_hand_edges_soften_with_height(self):
        P = Plate(220, 300, ppm=3)
        h = hand(P, (110, 230), side="right", spread=.4, curl=.2, thumb=.55, tent=22.0,
                 thumb_lift=16.0, tremor=(0, 0), name="h")
        edge = (h.full("cover") > .1) & (h.full("cover") < .9)
        lift = h.full("lift")
        # part masks sit a pixel or two inside the smooth-union outline
        near = lambda part: ndi.maximum_filter(h.part(part), size=7) > .5

        def edge_lift(part):
            m = edge & near(part)
            self.assertTrue(m.any(), part)
            return float(np.median(lift[m]))

        pads = max(edge_lift(f"{f}.distal") for f in ("index", "middle", "ring"))
        thumb, wrist = edge_lift("thumb.distal"), edge_lift("wrist")
        self.assertLess(pads, 1.5)
        self.assertLess(pads * 6, thumb)
        self.assertLess(pads * 8, wrist)
        # one exposure: the printed edge is far wider at the wrist than at a fingertip pad
        E = expose(P, [Exposure([h])], dust=0, scatter=0, creep=0, falloff=0, source=.16)
        grad = np.hypot(*np.gradient(E))
        sharp = lambda part: float(np.percentile(grad[edge & near(part)], 90))
        self.assertGreater(sharp("middle.distal"), 2.5 * sharp("wrist"))
        self.assertGreater(sharp("middle.distal"), 1.5 * sharp("thumb.distal"))
        # it sways about the pads, not the wrist
        self.assertLess(h.pivot[1], 120)

    @pytest.mark.slow
    def test_tented_curled_fingers_stand_on_pads(self):
        P = Plate(300, 400, ppm=2)
        for c in (.5, .8, 1.0):
            h = hand(P, (150, 280), tent=20, curl=c, tremor=(0, 0), name="h")
            for f in ("index", "middle", "ring", "little"):
                tip_z = h.joints[f][-1][2]
                self.assertLess(tip_z, 9.0, (c, f))     # tip axis at its own radius: on the paper
        # a fist-curled knuckle out past the tip rises as the tent rises
        pip = [hand(P, (150, 280), tent=t, curl={"index": 1.0}, tremor=(0, 0),
                    name="h").joints["index"][1][2] for t in (5, 40)]
        self.assertGreater(pip[1], pip[0] + 1.0)
        thumb = [hand(P, (150, 280), tent=t, curl=1.0, tremor=(0, 0),
                      name="h").joints["thumb"][-1][2] for t in (5, 40)]
        self.assertGreater(thumb[1], thumb[0] + 5.0)
        self.assertEqual(hand(P, (150, 280), tent=20, name="h").joints["wrist"][2], 20.0)

    def test_tent_is_continuous_at_zero(self):
        P = Plate(200, 280, ppm=2)
        a = hand(P, (100, 220), tremor=(0, 0), name="h")
        b = hand(P, (100, 220), tent=1e-6, tremor=(0, 0), name="h")
        self.assertLess(float(np.abs(a.cover - b.cover).max()), 1e-3)
        self.assertLess(float(np.abs(a.lift - b.lift).max()), 1e-3)
        self.assertAlmostEqual(a.pivot[1], b.pivot[1], places=3)

    def test_tent_validation(self):
        P = Plate(60, 60, ppm=1)
        with self.assertRaises(ValueError):
            hand(P, (30, 50), palm="up", tent=10.0)
        with self.assertRaises(ValueError):
            hand(P, (30, 50), thumb_lift=-1.0)

    def test_offplate_hand_keeps_parts(self):
        P = Plate(60, 60, ppm=2)
        h = hand(P, (900, 900), name="h")
        prt = print_photogram(P, [Exposure([h])], seed=1)
        np.testing.assert_array_equal(accent(prt, "h.palm"), prt.rgb)


if __name__ == "__main__":
    unittest.main()
