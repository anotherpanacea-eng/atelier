"""Behaviour of the looking and measuring tools: crops, edges, survey, manner ruler, monotony mirror."""
import random
import tempfile
from pathlib import Path
import unittest

import pytest
import numpy as np
from PIL import Image

from atelier.method import look, manner, monotony, sheet


def step_image(blur=0):
    a = np.zeros((400, 400, 3))
    a[:, 200:] = 1.0
    if blur:
        from scipy import ndimage
        a = np.stack([ndimage.gaussian_filter(a[..., k], blur) for k in range(3)], 2)
    return a


def hatched(angle_deg, size=400, period=8):
    y, x = np.mgrid[0:size, 0:size].astype(float)
    t = np.radians(angle_deg)
    # Stripes running along angle_deg: the coordinate across them is the normal component.
    across = -x * np.sin(t) + y * np.cos(t)
    v = 0.5 + 0.5 * np.sin(2 * np.pi * across / period)
    return np.repeat(v[..., None], 3, 2)


class CropTest(unittest.TestCase):
    def test_same_seed_same_windows_inside_the_picture(self):
        a, b = sheet.crop_windows(4, 7), sheet.crop_windows(4, 7)
        self.assertEqual(a, b)
        self.assertNotEqual(a, sheet.crop_windows(4, 8))
        for x, y, size in a:
            self.assertTrue(0 <= x <= 1 and 0 <= y <= 1 and 0 < size <= 1)

    def test_each_window_cuts_the_same_place_from_every_picture(self):
        big = Image.new("RGB", (800, 600), (10, 20, 30))
        small = big.resize((400, 300))
        rows = sheet.crop_rows([big, small], sheet.crop_windows(2, 3))
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(row[0].width, 2 * row[1].width)

    def test_sheet_gets_one_row_per_crop(self):
        im = Image.new("RGB", (300, 200), (200, 100, 50))
        rows = [[im, im]] + sheet.crop_rows([im, im], sheet.crop_windows(3, 1))
        out = sheet.contact_sheet(rows, width=600)
        self.assertGreater(out.height, sheet.contact_sheet([[im, im]], width=600).height)


class LookTest(unittest.TestCase):
    def test_a_sharp_step_is_a_hard_edge_and_a_blurred_one_is_soft(self):
        hard, soft, _ = look.edge_cells(step_image())
        self.assertGreater(hard.sum(), 0)
        self.assertEqual(soft.sum(), 0)
        hard, soft, _ = look.edge_cells(step_image(blur=8))
        self.assertGreater(soft.sum(), hard.sum())

    def test_survey_tiles_cover_the_picture_at_full_detail(self):
        a = np.zeros((1600, 2400, 3))
        tiles = look.survey(a, tile=1200)
        self.assertEqual(len(tiles), 4)
        self.assertEqual(sum(t.shape[0] * t.shape[1] for _, t in tiles), 1600 * 2400)

    def test_views_keep_the_picture_size(self):
        a = step_image()
        for mode in look.MODES.values():
            self.assertEqual(mode(a).shape, a.shape)


class MannerTest(unittest.TestCase):
    @pytest.mark.slow
    def test_pictures_are_described_side_by_side_with_no_difference_to_chase(self):
        import contextlib, io, json
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.png", Path(tmp) / "b.png"
            look.to_image(hatched(30)).save(a)
            look.to_image(hatched(120)).save(b)
            buf, one = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(buf):
                manner.main([str(a), "--against", str(b), str(b)])
            with contextlib.redirect_stdout(one):
                manner.main([str(a)])
        single = json.loads(one.getvalue())  # one picture keeps its numbers at the top level
        self.assertIn("mixes90", single["palette"])
        self.assertIn("not targets", single["note"])
        out = json.loads(buf.getvalue())
        self.assertIn("not targets", out["note"])
        self.assertEqual([p["path"] for p in out["pictures"]], [str(a), str(b), str(b)])
        self.assertNotIn("minus", buf.getvalue())
        low, high = out["pictures"][0]["quarters"]["tone_in_patch"]["p50"]
        self.assertLessEqual(low, high)

    @pytest.mark.slow
    def test_warm_and_cool_pictures_read_apart_at_equal_lightness(self):
        warm = manner.measure(np.tile([0.75, 0.45, 0.25], (200, 300, 1)))["colour"]
        cool_rgb = [0.25, 0.572, 0.75]
        self.assertLess(abs(look.lightness(np.array([[[0.75, 0.45, 0.25]]]))[0, 0]
                            - look.lightness(np.array([[cool_rgb]]))[0, 0]), 0.005)
        cool = manner.measure(np.tile(cool_rgb, (200, 300, 1)))["colour"]
        self.assertEqual((warm["warm"], warm["cool"]), (1.0, 0.0))
        self.assertEqual((cool["warm"], cool["cool"]), (0.0, 1.0))

    @pytest.mark.slow
    def test_quarters_read_edges_with_the_whole_picture_s_ruler(self):
        q = manner.quarters(step_image())
        self.assertGreater(manner.measure(step_image())["edges"]["share"], 0)
        self.assertGreater(q["edges"]["share"][1], 0)  # the middle edge is not cut away

    @pytest.mark.slow
    def test_a_pattern_that_fills_every_quarter_reads_the_same_in_each(self):
        whole = manner.measure(hatched(30, size=600))
        q = manner.quarters(hatched(30, size=600))
        for group, key in (("tone_in_patch", "p50"), ("direction", "coherence")):
            low, high = q[group][key]
            self.assertAlmostEqual(low, whole[group][key], delta=0.1 * whole[group][key] + 0.01)
            self.assertAlmostEqual(high, whole[group][key], delta=0.1 * whole[group][key] + 0.01)

    @pytest.mark.slow
    def test_an_edge_on_the_midline_counts_in_one_half_only_and_edgeless_quarters_add_nothing(self):
        q = manner.quarters(step_image())
        whole = manner.measure(step_image())["edges"]["share"]
        # a vertical edge: the left quarters read alike, so do the right ones, and the edge cells
        # split between the two sides with none counted twice
        low, high = q["edges"]["share"]
        self.assertAlmostEqual(low + high, 2 * whole, delta=0.002)
        self.assertEqual(q["edges"]["hard"], [1.0, 1.0])
        square = np.zeros((400, 400, 3))
        square[40:120, 40:120] = 1.0          # edges in the top-left quarter only
        self.assertEqual(manner.quarters(square)["edges"]["hard"], [1.0, 1.0])

    def test_quarter_directions_wrap_round_180_degrees(self):
        self.assertEqual(manner._arc([7.5, 172.5, 7.5, 172.5]), [172.5, 7.5])
        self.assertEqual(manner._arc([40.0, 60.0]), [40.0, 60.0])

    def test_quarters_cover_every_pixel_and_skip_quarters_with_no_colour(self):
        thin = np.full((5, 1000, 3), 0.5)
        thin[-1] = [0.9, 0.5, 0.1]
        self.assertGreater(manner.quarters(thin)["colour"]["chroma_p90"][1], 0)
        a = np.full((200, 200, 3), 0.5)
        a[:100, :100] = [0.9, 0.5, 0.1]
        self.assertEqual(manner.quarters(a)["colour"]["warm"], [1.0, 1.0])

    @pytest.mark.slow
    def test_broken_colour_at_one_lightness_reads_as_broken(self):
        y, x = np.mgrid[0:300, 0:300]
        checks = ((x // 6 + y // 6) % 2).astype(bool)
        broken = np.where(checks[..., None], [0.62, 0.40, 0.45], [0.38, 0.47, 0.60])
        flat = np.tile([0.5, 0.45, 0.5], (300, 300, 1))
        self.assertGreater(manner.measure(broken)["colour"]["broken"],
                           manner.measure(flat)["colour"]["broken"] + 1)

    def test_a_flat_field_is_one_mix_with_no_tone_in_the_patch(self):
        m = manner.measure(np.full((200, 300, 3), 0.5))
        self.assertEqual(m["palette"]["mixes90"], 1)
        self.assertEqual(m["edges"]["hard"], 0.0)  # a number, as callers read it before
        self.assertAlmostEqual(m["tone_in_patch"]["p90"], 0, places=3)

    @pytest.mark.slow
    def test_direction_follows_the_hatching(self):
        for angle in (0, 45, 90, 135):
            got = manner.measure(hatched(angle))["direction"]["dominant"]
            turn = abs((got - angle + 90) % 180 - 90)
            self.assertLess(turn, 16, (angle, got))


class MonotonyTest(unittest.TestCase):
    def test_stamped_strokes_on_a_grid_read_as_the_same_everywhere(self):
        strokes = [{"points": [[x, y], [x + 20, y]], "width": 4, "pressure": 0.5}
                   for x in range(0, 400, 40) for y in range(0, 400, 40)]
        m = monotony.mirror(strokes)
        for name in ("length", "angle", "width", "pressure"):
            self.assertEqual(m[name], 1.0)
        self.assertLess(m["placement"]["nn_spread"], 0.05)
        self.assertGreater(m["placement"]["clark_evans"], 1.5)

    def test_varied_strokes_at_chance_places_read_as_varied(self):
        rng = random.Random(4)
        strokes = []
        for _ in range(120):
            x, y = rng.uniform(0, 400), rng.uniform(0, 400)
            ang, ln = rng.uniform(0, np.pi), rng.uniform(4, 120)
            ex, ey = x + ln * np.cos(ang), y + ln * np.sin(ang)
            sag = rng.uniform(0, 0.6) * ln
            mid = [(x + ex) / 2 - sag * np.sin(ang), (y + ey) / 2 + sag * np.cos(ang)]
            strokes.append({"points": [[x, y], mid, [ex, ey]],
                            "width": rng.uniform(1, 30), "pressure": rng.uniform(0.1, 1)})
        m = monotony.mirror(strokes)
        self.assertEqual(m["same_everywhere"], [])
        self.assertGreater(m["placement"]["nn_spread"], 0.3)


class ReviewRegressionTest(unittest.TestCase):
    def test_look_refuses_to_write_over_its_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "pic.png"
            Image.new("RGB", (40, 30), (200, 100, 50)).save(src)
            before = src.read_bytes()
            with self.assertRaises(SystemExit):
                look.main([str(src), "--mode", "value", "--out", str(src)])
            self.assertEqual(src.read_bytes(), before)

    def test_alternating_bands_still_read_as_edges(self):
        band = np.repeat(np.tile([0.0, 0.0, 1.0, 1.0], 40), 4)
        pic = np.repeat(np.repeat(band[None, :, None], 64, axis=0), 3, axis=2)
        hard, soft, _ = look.edge_cells(pic, cell=4)
        self.assertGreater(hard[:, 4:-4].mean(), 0.3)

    def test_crops_cover_the_same_square_on_portrait_and_landscape_and_never_vanish(self):
        wide, tall, tiny = (Image.new("RGB", s) for s in ((400, 200), (200, 400), (2, 2)))
        for row in sheet.crop_rows([wide, tall, tiny], sheet.crop_windows(5, 1)):
            self.assertEqual(row[0].size, (50, 50))
            self.assertEqual(row[1].size, (50, 50))
            self.assertGreater(min(row[2].size), 0)

    def test_centres_on_one_line_have_no_clark_evans_ratio(self):
        self.assertIsNone(monotony.placement([[0, 0], [10, 0], [20, 0]])["clark_evans"])

    def test_colours_logged_as_fractions_are_rescaled_not_read_as_all_the_same(self):
        rng = random.Random(4)
        strokes = [{"points": [[i, 0], [i + 5, 3]], "color": [rng.random(), rng.random(), rng.random()]}
                   for i in range(40)]
        m = monotony.mirror(strokes)
        self.assertNotIn("color", m["same_everywhere"])
        self.assertIn("note", m)

    def test_two_point_strokes_report_no_bend(self):
        strokes = [{"points": [[i, 0], [i + 5, i % 7]]} for i in range(20)]
        self.assertIsNone(monotony.mirror(strokes).get("bent"))

    def test_straight_strokes_are_not_reported_as_the_same_everywhere_for_it(self):
        rng = random.Random(7)
        strokes = []
        for _ in range(80):
            x, y, ln = rng.uniform(0, 400), rng.uniform(0, 400), rng.uniform(5, 90)
            ang = rng.uniform(0, np.pi)
            strokes.append({"points": [[x + t * ln * np.cos(ang), y + t * ln * np.sin(ang)]
                                       for t in (0, 0.3, 0.6, 1)], "width": rng.uniform(1, 20)})
        m = monotony.mirror(strokes)
        self.assertEqual(m["bent"], 0.0)
        self.assertEqual(m["same_everywhere"], [])

    def test_a_small_step_counts_in_a_dark_picture_but_not_in_a_full_range_one(self):
        dark = np.full((200, 200, 3), 0.05)
        dark[:, 100:] = 0.08       # OKLab L 0.158 to 0.193: under the full-range threshold
        full = dark.copy()
        full[:, :20], full[:, 180:] = 0.0, 1.0   # the same step in a picture that spans the scale
        for pic, expected in ((dark, True), (full, False)):
            hard, soft, _ = look.edge_cells(pic, cell=4)
            self.assertEqual(bool((hard | soft)[:, 23:27].any()), expected)

    def test_a_closed_loop_counts_as_bent(self):
        loop = {"points": [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]}
        line = {"points": [[0, 0], [5, 0], [10, 0], [20, 0]]}
        still = {"points": [[3, 3]] * 4}
        self.assertEqual(monotony.mirror([loop, line, still])["bent"], 0.5)

    def test_a_change_of_hue_at_equal_lightness_is_an_edge(self):
        a = np.tile([0.75, 0.40, 0.40], (200, 200, 1))
        a[:, 100:] = [0.30, 0.57, 0.57]
        L = look.lightness(a)
        self.assertLess(abs(L[0, 0] - L[0, -1]), 0.02)
        hard, soft, _ = look.edge_cells(a, cell=4)
        self.assertTrue(hard[:, 23:27].any())

