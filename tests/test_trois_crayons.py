from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pytest
import numpy as np
from PIL import Image

from atelier.checks.plate_anatomy import build_plate_figure
from atelier.checks.posable_figure import Identity, build_figure, pointing_pose
from atelier.kit.mediums import trois_crayons
from atelier.kit.mediums.drytools import ToolSheet


class ThreeChalkTests(unittest.TestCase):
    @pytest.mark.slow
    def test_writer_swatches_and_fixed_seed_ablation_on_real_plate(self):
        scene = build_figure(180, 240, Identity(), pointing_pose())
        tools = {"sanguine": "conte", "dark": "charcoal", "white": "pastel_pencil"}
        ground = scene.ids == scene.parts["ground"]
        face_and_hand = np.isin(scene.ids, [scene.parts[name] for name in
                                         ("face", "features", "left_hand")])
        observed = []

        class RecordingSheet(ToolSheet):
            def __init__(self, *args):
                super().__init__(*args)
                self.calls = defaultdict(list)
                observed.append(self.calls)

            def mark(self, tool, cx, cy, ang, ha, hb, w, col, press, curv, phase,
                     opacity, **kwargs):
                self.calls[tool].append((cx, cy, ang, ha, hb, w, tuple(col), press,
                                         curv, phase, opacity, kwargs["r"]))
                return super().mark(tool, cx, cy, ang, ha, hb, w, col, press, curv,
                                    phase, opacity, **kwargs)

        def pixels(rgb):
            return (255 * rgb + .5).astype(np.uint8)

        with patch.object(trois_crayons, "ToolSheet", RecordingSheet), TemporaryDirectory() as out:
            path = Path(out) / "native" / "study.png"
            stats, rgb = trois_crayons.render(scene, path, seed=9)
            full = observed[0]
            self.assertEqual(stats["size"], [180, 240])
            with Image.open(path) as image:
                self.assertEqual(image.mode, "RGB")
                np.testing.assert_array_equal(np.asarray(image), pixels(rgb))
            for role, tool in tools.items():
                with self.subTest(role=role):
                    self.assertGreater(stats["marks_by_role"][role], 0)
                    self.assertEqual({call[6] for call in full[tool]}, {trois_crayons.SWATCHES[role]})
                    ablated_stats, ablated = trois_crayons.render(scene, seed=9, omit=(role,))
                    self.assertNotIn(tool, observed[-1])
                    self.assertEqual(ablated_stats["marks_by_role"][role], 0)
                    self.assertEqual(dict(observed[-1]),
                                     {other: calls for other, calls in full.items() if other != tool})
                    np.testing.assert_array_equal(ablated[ground], rgb[ground])
                    changed = np.max(np.abs(pixels(ablated).astype(int) - pixels(rgb)), axis=-1)
                    self.assertGreater(np.count_nonzero(changed[face_and_hand] >= 3), 10)


    @pytest.mark.slow
    def test_default_plate_keeps_paper_white_light_and_fine_hatching(self):
        scene = build_plate_figure(300, 400, Identity(), pointing_pose())
        widths = defaultdict(list)

        class WidthSheet(ToolSheet):
            def mark(self, tool, cx, cy, ang, ha, hb, w, *args, **kwargs):
                widths[tool].append(w)
                return super().mark(tool, cx, cy, ang, ha, hb, w, *args, **kwargs)

        with patch.object(trois_crayons, "ToolSheet", WidthSheet):
            stats, rgb = trois_crayons.render(scene, seed=4)
        ground = scene.ids == scene.parts["ground"]
        figure = ~ground
        paper = np.asarray(trois_crayons.PAPER)
        # The toned sheet is the middle value: much of the figure stays near bare paper.
        near_paper = np.max(np.abs(rgb - paper), axis=-1) < .06
        self.assertGreater(near_paper[figure].mean(), .2)
        # The ground stays bare (only the tooth's relief changes it).
        self.assertLess(np.max(np.abs(rgb[ground] - paper)), .06)
        # White sits only on the lightest places, never in the figure's shadows.
        value = trois_crayons._values(scene, figure, (300 * 400 / (1200 * 1600)) ** .5)
        whiter = (rgb.sum(-1) > paper.sum() + .25) & figure
        self.assertTrue(whiter.any())
        self.assertGreater(np.median(value[whiter]), np.percentile(value[figure], 75))
        self.assertGreater(stats["marks_by_kind"]["cross"], 0)
        self.assertGreater(stats["marks_by_kind"]["hatch"], stats["marks_by_kind"]["cross"])
        # Hatching and contours are fine strokes at plate size.
        self.assertLess(np.median(widths["conte"]), 2.0)

    @pytest.mark.slow
    def test_cross_hatching_only_in_the_deepest_darks(self):
        scene = build_plate_figure(300, 400, Identity(), pointing_pose())
        plans = []
        original = trois_crayons._draw

        def keep_plan(sheet, plan, ctx, omitted):
            plans.append((plan, ctx))
            return original(sheet, plan, ctx, omitted)

        with patch.object(trois_crayons, "_draw", keep_plan):
            trois_crayons.render(scene, seed=2)
        plan, ctx = plans[0]
        crossed = 0
        for step in plan.steps:
            if step[0] == "marks" and step[2] == "cross":
                m = step[3]
                dark = trois_crayons._sample(ctx["dark"], m["x"], m["y"])
                self.assertGreater(dark.min(), .74)
                crossed += len(dark)
        self.assertGreater(crossed, 0)

    @pytest.mark.slow
    def test_accent_part_is_redder_and_unknown_accent_rejected(self):
        scene = build_plate_figure(240, 320, Identity(), pointing_pose())
        _, plain = trois_crayons.render(scene, seed=5)
        stats, pushed = trois_crayons.render(scene, seed=5, accent="right_sleeve")
        self.assertEqual(stats["accent_parts"], ["right_sleeve"])
        sleeve = scene.ids == scene.parts["right_sleeve"]

        def redness(rgb):
            return float((rgb[..., 0] - rgb[..., 1:].mean(-1))[sleeve].mean())

        self.assertGreater(redness(pushed), redness(plain) + .03)
        with self.assertRaises(ValueError):
            trois_crayons.render(scene, accent="nowhere")

    def test_rejects_nonfinite_or_misshapen_scene_arrays(self):
        for name, bad in (("press", np.nan), ("hatch", np.inf), ("form", np.nan),
                          ("want", np.nan)):
            with self.subTest(name=name):
                scene = build_figure(64, 80, Identity(), pointing_pose())
                getattr(scene, name)[3, 4] = bad
                with TemporaryDirectory() as out:
                    path = Path(out) / "x.png"
                    with self.assertRaises(ValueError):
                        trois_crayons.render(scene, path)
                    self.assertFalse(path.exists())
        scene = build_figure(64, 80, Identity(), pointing_pose())
        scene.press = scene.press[:-1]
        with self.assertRaises(ValueError):
            trois_crayons.render(scene)

    @pytest.mark.slow
    def test_same_seed_same_pixels(self):
        scene = build_figure(96, 128, Identity(), pointing_pose())
        _, a = trois_crayons.render(scene, seed=3)
        _, b = trois_crayons.render(scene, seed=3)
        _, c = trois_crayons.render(scene, seed=4)
        np.testing.assert_array_equal(a, b)
        self.assertFalse(np.array_equal(a, c))


    @pytest.mark.slow
    def test_marks_stay_inside_soft_edged_regions(self):
        from atelier.kit.scene_kit import Scene
        scene = Scene(96, 128)
        scene.parts = {"warm": 11, "grey": 12}
        scene.ids[:, :48] = 11
        scene.ids[:, 48:] = 12
        ramp = np.linspace(30, 80, 128)[:, None]
        scene.want[..., 0] = ramp
        scene.want[:, :48, 1:] = (20, 22)
        scene.hatch[:] = .3
        scene.form[:] = .3
        regions = []

        class RegionSheet(ToolSheet):
            def mark(self, tool, cx, cy, *args, **kwargs):
                before = self.rgb.copy()
                super().mark(tool, cx, cy, *args, **kwargs)
                changed = np.any(self.rgb != before, axis=-1)
                # Each mark touches one region only (the writer sees compact labels).
                regions.append(len(np.unique(scene.ids[changed])) > 1)

        with patch.object(trois_crayons, "ToolSheet", RegionSheet):
            trois_crayons.render(scene, seed=3, accent="warm")
        self.assertTrue(regions)
        self.assertFalse(any(regions))

    def test_rejects_non_array_buffers(self):
        for name in ("want", "ids"):
            with self.subTest(name=name):
                scene = build_figure(64, 80, Identity(), pointing_pose())
                setattr(scene, name, getattr(scene, name).tolist())
                with self.assertRaises(ValueError):
                    trois_crayons.render(scene)


    @pytest.mark.slow
    def test_accent_resolves_source_ids_and_sparse_ids_are_cheap(self):
        from atelier.kit.harness.scenes import head_study
        scene = head_study(96, 128)
        self.assertTrue(hasattr(scene, "src_ids"))
        _, plain = trois_crayons.render(scene, seed=2)
        _, pushed = trois_crayons.render(scene, seed=2, accent="face")
        self.assertFalse(np.array_equal(plain, pushed))

        from atelier.kit.scene_kit import Scene
        sparse = Scene(40, 40)
        sparse.ids[:, :20] = 100_000_000
        sparse.ids[:, 20:] = 7
        sparse.want[..., 0] = np.linspace(30, 80, 40)[:, None]
        stats, rgb = trois_crayons.render(sparse, seed=1)
        self.assertTrue(np.isfinite(rgb).all())


    @pytest.mark.slow
    def test_shared_native_ground_overlapping_accents_and_huge_ids(self):
        from atelier.kit.scene_kit import Scene

        def two_regions(native=(11, 11)):
            scene = Scene(64, 64)
            scene.ids[:, :32], scene.ids[:, 32:] = native
            scene.src_ids = np.zeros((64, 64), np.int64)
            scene.src_ids[:, 32:] = 1
            scene.src_to_scene_ids = {0: native[0], 1: native[1]}
            scene.parts = {"ground": 0, "subject": 1}
            scene.want[..., 0] = np.linspace(25, 80, 64)[:, None]
            scene.want[..., 1:] = (18, 20)
            return scene

        scene = two_regions()
        ground = scene.src_ids == 0
        _, rgb = trois_crayons.render(scene, seed=1)
        _, bare = trois_crayons.render(scene, seed=1, omit=("sanguine", "dark", "white"))
        np.testing.assert_array_equal(rgb[ground], bare[ground])
        self.assertFalse(np.array_equal(rgb[~ground], bare[~ground]))

        scene.parts = {"ground": 0, "subject": 1, "detail": 1}
        stats, _ = trois_crayons.render(scene, seed=1, accent=["subject", "detail"])
        self.assertEqual(stats["accent_parts"], ["subject", "detail"])

        small = Scene(48, 48)
        small.ids[8:40, 8:40] = 11
        small.want[..., 0] = np.linspace(25, 80, 48)[:, None]
        huge = Scene(48, 48)
        huge.ids = huge.ids.astype(np.int64)
        huge.ids[8:40, 8:40] = 2**53 + 1
        huge.want[..., 0] = small.want[..., 0]
        a, _ = trois_crayons.render(small, seed=2)
        b, _ = trois_crayons.render(huge, seed=2)
        self.assertEqual(a["marks_by_kind"], b["marks_by_kind"])


    def _plan(self, scene, **kwargs):
        plans = []
        original = trois_crayons._draw

        def keep_plan(sheet, plan, ctx, omitted):
            plans.append((plan, ctx))
            return original(sheet, plan, ctx, omitted)

        with patch.object(trois_crayons, "_draw", keep_plan):
            stats, rgb = trois_crayons.render(scene, **kwargs)
        return plans[0][0], plans[0][1], stats, rgb

    @pytest.mark.slow
    def test_lit_edges_left_to_paper_and_darks_at_turns_and_contact(self):
        scene = build_plate_figure(300, 400, Identity(), pointing_pose())
        plan, ctx, stats, _ = self._plan(scene, seed=2)
        light = ctx["light2"]
        self.assertIsNotNone(light)
        emph = np.maximum(ctx["contact"], ctx["turn"])
        shadow = ctx["drawn"] & (ctx["dark"] > .3)
        contours = 0
        for step in plan.steps:
            if step[0] != "marks":
                continue
            m = step[3]
            if step[2] == "contour":
                # A pull runs along its edge; its outward normal is the tangent turned back.
                facing_light = np.sin(m["angle"]) * light[0] - np.cos(m["angle"]) * light[1] > .15
                lit = trois_crayons._sample(ctx["lit"], m["x"], m["y"]) > .2
                self.assertFalse(np.any(facing_light & lit))
                contours += len(m["x"])
            if step[2] == "turn":
                # The darkest strokes sit on turns and contacts, far above the shadows' mean.
                self.assertGreater(trois_crayons._sample(emph, m["x"], m["y"]).mean(),
                                   1.8 * emph[shadow].mean())
        self.assertGreater(contours, 0)
        self.assertGreater(stats["marks_by_kind"]["turn"], 0)
        # The depth gives contact shadow: a hand resting on the skirt darkens the skirt.
        skirt = scene.ids == scene.parts["skirt"]
        self.assertGreater(ctx["contact"][skirt].max(), .5)

    @pytest.mark.slow
    def test_skin_strokes_are_irregular_and_pressure_varied(self):
        scene = build_plate_figure(300, 400, Identity(), pointing_pose())
        plan, ctx, _, _ = self._plan(scene, seed=2)
        strokes = [step[3] for step in plan.steps
                   if step[0] == "marks" and step[1] == "sanguine" and step[2] == "stroke"]
        self.assertTrue(strokes)
        m = strokes[0]
        self.assertGreater(m["press"].std() / m["press"].mean(), .3)
        # Not ruled: the angle departs from the local hatch direction by varied amounts.
        local = trois_crayons._sample(ctx["angle"], m["x"], m["y"])
        off = np.angle(np.exp(2j * (m["angle"] - local))) / 2
        self.assertGreater(off.std(), .1)
        self.assertGreater(np.ptp(m["curv"]), 0)

    @pytest.mark.slow
    def test_accent_is_modelled_by_its_own_light(self):
        from atelier.kit.scene_kit import Scene
        scene = Scene(96, 128)
        scene.parts = {"cloth": 11}
        scene.ids[16:112, 16:80] = 11
        # A red cloth lit from the top: lighter above, deep red below.
        scene.want[..., 0] = np.linspace(70, 22, 128)[:, None]
        scene.want[..., 1:] = (48, 34)
        scene.hatch[:] = 1.2
        _, rgb = trois_crayons.render(scene, seed=3, accent="cloth")
        lum = rgb.mean(-1)
        top, bottom = lum[24:48, 24:72].mean(), lum[80:104, 24:72].mean()
        self.assertGreater(top, bottom + .08)
        # Its lightest part takes white, as an accent's own highlight, not flesh's.
        plan, ctx, _, _ = self._plan(scene, seed=3, accent="cloth")
        white = [st[3] for st in plan.steps if st[0] == "marks" and st[2] == "light"]
        self.assertTrue(white and np.any(white[0]["y"] < 48))

    @pytest.mark.slow
    def test_mark_hints_strengthen_or_lose_darks_and_are_optional(self):
        from atelier.kit.scene_kit import Scene

        def scene():
            s = Scene(96, 128)
            s.parts = {"block": 11}
            s.ids[16:112, 16:80] = 11
            s.want[..., 0] = np.linspace(65, 35, 128)[:, None]
            s.hatch[:] = .4
            return s

        _, plain = trois_crayons.render(scene(), seed=4)
        band = np.zeros((128, 96))
        band[60:76, 16:80] = 1.
        hinted = scene()
        hinted.mark_hints = {"contact": band, "unrelated": np.ones((5, 5))}
        _, pushed = trois_crayons.render(hinted, seed=4)
        self.assertLess(pushed[60:76, 20:76].mean(), plain[60:76, 20:76].mean() - .02)
        ignored = scene()
        ignored.mark_hints = {"unrelated": band}
        _, same = trois_crayons.render(ignored, seed=4)
        np.testing.assert_array_equal(same, plain)
        weighted = scene()
        weighted.mark_hints = {"weight": (band.astype(bool), .5)}
        _, half = trois_crayons.render(weighted, seed=4)
        self.assertLess(half[60:76, 20:76].mean(), plain[60:76, 20:76].mean())
        lost = scene()
        lost.mark_hints = {"lost": np.ones((128, 96))}
        stats, _ = trois_crayons.render(lost, seed=4)
        self.assertNotIn("contour", stats["marks_by_kind"])
        self.assertNotIn("found", stats["marks_by_kind"])
        for bad in ({"contact": np.ones((10, 10))}, {"contact": np.full((128, 96), np.nan)},
                    ["contact"]):
            with self.subTest(bad=type(bad).__name__):
                broken = scene()
                broken.mark_hints = bad
                with self.assertRaises(ValueError):
                    trois_crayons.render(broken, seed=4)


    def test_strokes_stay_in_their_region_and_flat_planes_cast_contact(self):
        from atelier.kit.scene_kit import Scene
        scene = Scene(64, 64)
        scene.parts = {"left": 11, "right": 12}
        scene.ids[:, :32], scene.ids[:, 32:] = 11, 12
        scene.want[..., 0] = 40.
        scene.want[..., 1:] = (20, 22)
        scene.hatch[:] = 0.
        # Two flat planes, the left well in front of the right.
        scene.figure_depth = np.where(np.arange(64)[None, :] < 32, 10., 0.) * np.ones((64, 1))
        plan, ctx, _, _ = self._plan(scene, seed=1)
        self.assertGreater(ctx["contact"][:, 32:36].mean(), .3)
        self.assertEqual(ctx["contact"][:, :32].max(), 0)
        # A faint tone on the right takes no strokes of its own, so any pull there would
        # have strayed from a stroke begun on the left: the region guard drops them.
        density = np.full((64, 64), .001)
        density[:, :32] = 1.
        local = trois_crayons._Plan()
        trois_crayons._strokes(local, ctx, "sanguine", density, np.random.default_rng(0))
        m = local.steps[0][3]
        self.assertGreater(len(m["x"]), 0)
        self.assertTrue(np.all(m["x"] < 32))
        # Two flat planes with a hair of tilt still cast contact.
        scene.figure_depth = scene.figure_depth + 1e-12 * np.arange(64)[None, :]
        _, tilted, _, _ = self._plan(scene, seed=1)
        self.assertGreater(tilted["contact"][:, 32:36].mean(), .3)

    def test_self_occlusion_shadows_only_the_far_side(self):
        from atelier.kit.scene_kit import Scene
        scene = Scene(64, 64)
        scene.parts = {"sheet": 11}
        scene.ids[:] = 11
        scene.want[..., 0] = 40.
        x = np.arange(64)[None, :] * np.ones((64, 1))
        scene.figure_depth = .01 * x + .2 * (x >= 32)
        _, ctx, _, _ = self._plan(scene, seed=1)
        self.assertGreater(ctx["contact"][:, 31].mean(), .5)
        self.assertLess(ctx["contact"][:, 32:].max(), .01)

    @pytest.mark.slow
    def test_constant_accent_keeps_its_value(self):
        from atelier.kit.scene_kit import Scene

        def flat(lightness):
            s = Scene(48, 48)
            s.parts = {"cloth": 11}
            s.ids[:, :24] = 11
            s.ids[:, 24:] = 12
            s.want[..., 0] = np.where(np.arange(48)[None, :] < 24, lightness, 50.)
            s.want[..., 1:] = (48, 34)
            return s

        _, light = trois_crayons.render(flat(85.), seed=2, accent="cloth")
        _, dark = trois_crayons.render(flat(25.), seed=2, accent="cloth")
        self.assertGreater(light[:, 4:20].mean(), dark[:, 4:20].mean() + .05)

    def test_local_value_stretches_each_accent_to_its_own_range(self):
        value = np.zeros((4, 8))
        value[:, :4] = np.linspace(.1, .3, 4)
        value[:, 4:] = np.linspace(.6, .9, 4)
        ids = np.where(np.arange(8) < 4, 1, 2)[None, :] * np.ones((4, 1), int)
        out = trois_crayons._local_value(value, ids, np.ones((4, 8), bool))
        for half in (slice(0, 4), slice(4, 8)):
            self.assertLess(out[:, half].min(), .05)
            self.assertGreater(out[:, half].max(), .95)


    def test_contact_holds_at_plate_size_for_flat_and_sloped_folds(self):
        from types import SimpleNamespace

        def contact(depth, ids):
            drawn = np.ones(depth.shape, bool)
            fin = np.isfinite(depth) & drawn
            scale = trois_crayons._surface_slope(depth, fin, ids)
            scene = SimpleNamespace(ids=ids)
            _, c, _ = trois_crayons._structure(scene, drawn, np.zeros(depth.shape), depth, scale, 1.)
            return c

        H, W = 64, 1200
        x = np.arange(W)[None, :] * np.ones((H, 1))
        one = np.ones((H, W), np.int64)
        two = np.where(x < 600, 1, 2).astype(np.int64)
        # Two flat planes, and a flat fold in one region: contact on the far side whatever
        # the plate size or the depth of the jump.
        for depth, ids in ((np.where(x < 600, 10., 0.), two), (np.where(x < 600, 3e4, 0.), two),
                           (.2 * (x < 600), one)):
            c = contact(depth, ids)
            self.assertGreater(c[:, 600:604].mean(), .3)
            self.assertLess(c[:, :600].max(), .01)
        # A sloped fold: the near side stays clean however far it runs.
        c = contact(.01 * x + .2 * (x >= 600), one)
        self.assertGreater(c[:, 599].mean(), .5)
        self.assertLess(c[:, 600:].max(), 1e-9)


    def _flesh_scene(self, lightness, parts=None):
        from atelier.kit.scene_kit import Scene
        s = Scene(300, 400)
        s.parts = parts or {"arm": 11}
        s.ids[25:375, 25:275] = 11
        s.want[..., 0] = lightness
        s.want[..., 1:] = (14, 18)
        s.hatch[:] = 1.
        return s

    @pytest.mark.slow
    def test_crease_hints_darken_lit_flesh_and_leave_the_rest(self):
        band = np.zeros((400, 300))
        band[196:200, 25:275] = 1.  # a crease is a thin line
        # A tone that runs from light to dark, so the plate has white, strokes and contours.
        ramp = np.linspace(85., 45., 400)[:, None] * np.ones((1, 300))
        plain = self._flesh_scene(ramp)
        _, before = trois_crayons.render(plain, seed=5)
        hinted = self._flesh_scene(ramp)
        hinted.mark_hints = {"crease": band}
        _, after = trois_crayons.render(hinted, seed=5)
        inside = band > 0
        self.assertGreater(before.mean(-1)[inside].mean() - after.mean(-1)[inside].mean(), .04)
        far = np.ones((400, 300), bool)
        far[120:280] = False
        np.testing.assert_array_equal(before[far], after[far])

    @pytest.mark.slow
    def test_flesh_tone_is_graded_not_split(self):
        # A hard step in the Scene's value across one form is drawn as a graded turn.
        step = np.where(np.arange(300)[None, :] < 150, 82., 62.) * np.ones((400, 1))
        _, rgb = trois_crayons.render(self._flesh_scene(step), seed=5)
        lum = rgb.mean(-1)[50:350]
        cols = [lum[:, a:b].mean() for a, b in ((35, 65), (128, 146), (154, 172), (235, 265))]
        self.assertGreater(cols[0] - cols[3], .03)
        self.assertLess(abs(cols[1] - cols[2]), .65 * (cols[0] - cols[3]))

    @pytest.mark.slow
    def test_hair_is_massed_not_striped(self):
        stripes = 40 + 25 * (np.sin(np.arange(300) / 5.) > 0)[None, :] * np.ones((400, 1))
        hair = self._flesh_scene(stripes, parts={"hair": 11})
        hair.want[..., 1:] = (1, 2)
        cloth = self._flesh_scene(stripes, parts={"cloth": 11})
        cloth.want[..., 1:] = (1, 2)
        plan, _, _, massed = self._plan(hair, seed=5)
        mass = [step[3] for step in plan.steps if step[0] == "marks" and step[2] == "mass"]
        self.assertTrue(mass and len(mass[0]["x"]) > 0)
        inside = hair.ids == 11
        self.assertTrue(np.all(inside[mass[0]["y"].astype(int), mass[0]["x"].astype(int)]))
        _, striped = trois_crayons.render(cloth, seed=5)

        def stripe_strength(rgb):
            col = rgb.mean(-1)[50:350, 40:260].mean(0)
            pattern = (np.sin(np.arange(40, 260) / 5.) > 0).astype(float)
            return abs(np.corrcoef(col, pattern)[0, 1])

        self.assertLess(stripe_strength(massed), .5 * stripe_strength(striped))

    def test_a_tone_change_in_one_place_leaves_strokes_elsewhere(self):
        scene = self._flesh_scene(60.)
        _, ctx, _, _ = self._plan(scene, seed=1)
        a = np.full((400, 300), .5)
        b = a.copy()
        b[:, :120] = .9
        plans = []
        for density in (a, b):
            plan = trois_crayons._Plan()
            trois_crayons._strokes(plan, ctx, "sanguine", density, np.random.default_rng(3))
            m = plan.steps[0][3]
            right = m["x"] >= 170
            plans.append({k: v[right] for k, v in m.items() if k != "swatch"})
        for key in plans[0]:
            np.testing.assert_array_equal(plans[0][key], plans[1][key])

    def test_unseen_source_resolved_hair_is_not_an_error(self):
        from atelier.kit.scene_kit import Scene
        scene = Scene(64, 64)
        scene.ids[16:48, 16:48] = 11
        scene.src_ids = np.where(scene.ids == 11, 1, 0).astype(np.int64)
        scene.src_to_scene_ids = {0: 0, 1: 11}
        scene.parts = {"body": 1, "hair": 2}
        scene.want[..., 0] = np.linspace(30, 80, 64)[:, None]
        stats, rgb = trois_crayons.render(scene, seed=1)
        self.assertTrue(np.isfinite(rgb).all())

    def test_own_light_and_massing_keep_regions_apart(self):
        field = np.zeros((4, 8))
        field[:, :4] = np.linspace(.2, .4, 4)
        field[:, 4:] = np.linspace(.6, .9, 4)
        ids = np.where(np.arange(8) < 4, 1, 2)[None, :] * np.ones((4, 1), int)
        own = trois_crayons._own_light(field, ids, np.ones((4, 8), bool), 100)
        np.testing.assert_allclose(own[:, :4], .4)
        np.testing.assert_allclose(own[:, 4:], .9)

        from atelier.kit.scene_kit import Scene
        scene = Scene(64, 64)
        scene.ids[8:56, 8:56] = 11
        scene.src_ids = np.zeros((64, 64), np.int64)
        scene.src_ids[8:56, 8:32] = 1
        scene.src_ids[8:56, 32:56] = 2
        scene.src_to_scene_ids = {0: 0, 1: 11, 2: 11}
        scene.parts = {"front_hair": 1, "back_hair": 2}
        scene.want[..., 0] = np.where(np.arange(64)[None, :] < 32, 70., 25.)
        plan, ctx, _, _ = self._plan(scene, seed=1)
        left, right = ctx["scene"].ids[30, 20], ctx["scene"].ids[30, 44]
        self.assertNotEqual(left, right)
        for step in plan.steps:
            if step[0] == "marks" and step[2] == "mass":
                m = step[3]
                labels = trois_crayons._sample(ctx["scene"].ids, m["x"], m["y"])
                self.assertTrue(set(np.unique(labels)) <= {left, right})

    @pytest.mark.slow
    def test_a_fold_on_a_lit_plane_keeps_its_dark(self):
        # A light grey cloth with one slightly darker fold: the fold is drawn, not left
        # as blank paper with the rest of the lit plane.
        tone = np.full((400, 300), 78.)
        tone[:, 146:154] = 70.
        cloth = self._flesh_scene(tone, parts={"cloth": 11})
        cloth.want[..., 1:] = (1, 2)
        plan, _, _, rgb = self._plan(cloth, seed=3)
        folds = [step[3] for step in plan.steps if step[0] == "marks" and step[2] == "fold"]
        self.assertTrue(folds and len(folds[0]["x"]) > 0)
        self.assertTrue(np.all(np.abs(folds[0]["x"] - 150) < 30))
        lum = rgb.mean(-1)[60:340]
        self.assertGreater(lum[:, 60:100].mean() - lum[:, 146:154].mean(), .03)

    @pytest.mark.slow
    def test_an_outer_edge_facing_the_light_gathers_no_black(self):
        scene = build_plate_figure(300, 400, Identity(), pointing_pose())
        plan, ctx, _, rgb = self._plan(scene, seed=2)
        _, no_dark = trois_crayons.render(scene, seed=2, omit=("dark",))
        light, unit, drawn = ctx["light2"], ctx["unit"], ctx["drawn"]
        to_paper = trois_crayons.ndi.distance_transform_edt(drawn)
        gy, gx = np.gradient(trois_crayons.ndi.gaussian_filter(to_paper, max(1., 2 * unit)))
        out = -(gx * light[0] + gy * light[1]) / (np.hypot(gx, gy) + 1e-9)
        # Hair is a dark local colour drawn as a mass, not shading, so it keeps its tone.
        hair = np.isin(scene.ids, [v for k, v in scene.parts.items() if "hair" in k])
        hair = trois_crayons.ndi.binary_dilation(hair, iterations=6)
        rim = drawn & (out > .4) & (to_paper < 18 * unit) & (ctx["contact"] < .05) & ~hair
        self.assertGreater(rim.sum(), 50)
        # Judged on the painted pixels, so a mark reaching in from outside the rim counts.
        # Only the faint, broken outline of a lit edge (lost and found) may touch it.
        darkened = (no_dark.mean(-1) - rgb.mean(-1))[rim]
        self.assertLess(np.percentile(darkened, 90), .02)
        self.assertLess(darkened.mean(), .015)
        found = [st[3] for st in plan.steps if st[0] == "marks" and st[2] == "found"]
        self.assertTrue(found)
        # Each found pull sits by the paper, on an edge turned toward the light.
        paper_near = trois_crayons.ndi.binary_dilation(~drawn, iterations=max(3, int(4 * unit) + 2))
        for m in found:
            self.assertTrue(np.all(trois_crayons._sample(paper_near.astype(float), m["x"], m["y"]) > .5))
            self.assertTrue(np.all(trois_crayons._sample(np.clip(out, -1, 1), m["x"], m["y"]) > -.2))
        for m in found:
            self.assertLess(m["opacity"].max(), .6)  # faint by opacity

    @pytest.mark.slow
    def test_a_fold_takes_no_white_and_moves_no_other_stroke(self):
        tone = np.full((400, 300), 92.)
        plain = self._flesh_scene(tone.copy(), parts={"cloth": 11})
        plain.want[..., 1:] = (1, 2)
        tone[:, 146:154] = 86.
        folded = self._flesh_scene(tone, parts={"cloth": 11})
        folded.want[..., 1:] = (1, 2)
        p0, _, _, _ = self._plan(plain, seed=4)
        p1, ctx, _, _ = self._plan(folded, seed=4)

        def whites(plan):
            return [s[3] for s in plan.steps if s[0] == "marks" and s[2] == "light"][0]

        w = whites(p1)
        fold_core = np.zeros((400, 300))
        fold_core[:, 148:152] = 1.
        self.assertFalse(np.any(trois_crayons._sample(fold_core, w["x"], w["y"]) > .5))
        # Far from the fold the white strokes are exactly the same.
        a, b = whites(p0), w
        far = lambda m: (m["x"] < 90) | (m["x"] > 210)
        np.testing.assert_array_equal(a["x"][far(a)], b["x"][far(b)])
        np.testing.assert_array_equal(a["y"][far(a)], b["y"][far(b)])

    def test_tapered_strokes_ease_in_and_out_and_sometimes_break(self):
        from types import SimpleNamespace
        H, W = 200, 200
        ctx = {"unit": 1., "H": H, "W": W, "drawn": np.ones((H, W), bool), "angle": np.zeros((H, W)),
               "press": np.ones((H, W)), "grain": np.ones((H, W)),
               "scene": SimpleNamespace(ids=np.ones((H, W), np.int64))}

        def lay(**kw):
            plan = trois_crayons._Plan()
            trois_crayons._strokes(plan, ctx, "dark", np.ones((H, W)), np.random.default_rng(3), cell=40.,
                                   length=(20., 24.), group=(1, 1), pulls=6, kind="fold", **kw)
            return plan.steps[0][3]

        def strokes(m):
            # A stroke's pulls share a phase, stepped by 97 per station.
            press = {round(float(ph), 4): float(pr) for ph, pr in zip(m["phase"], m["press"])}
            return [[press.get(round(b + 97 * k, 4)) for k in range(6)] for b in m["phase"]
                    if round(float(b) - 97, 4) not in press and round(float(b) - 97 * 2, 4) not in press]

        whole = {st[0]: st for st in strokes(lay()) if None not in st}
        self.assertGreater(len(whole), 5)
        for st in whole.values():
            self.assertLess(st[0], st[2])
            self.assertLess(st[5], st[3])
        # The same strokes, laid again with breaks: both ends kept, some middle pulls gone.
        broken = {st[0]: st for st in strokes(lay(breaks=.4)) if st[0] in whole}
        self.assertEqual(set(broken), set(whole))
        self.assertTrue(all(st[5] is not None for st in broken.values()))
        self.assertTrue(any(None in st[1:5] for st in broken.values()))

    def test_a_lit_hand_keeps_modelling_on_its_shadow_side(self):
        ids = np.zeros((128, 256), np.int64)
        ids[20:108, 100:112] = 5  # a thin flesh strip
        ids[20:108, 140:150] = 6  # a thin neutral strip
        drawn = ids > 0
        warm = np.where(ids == 5, .9, 0.)
        no_accent = np.zeros(ids.shape, bool)
        for light, near, far in (((1., 0.), 100, 111), ((-1., 0.), 111, 100)):
            band = trois_crayons._shadow_side_band(ids, drawn, warm, no_accent, np.array(light), 1.)
            with self.subTest(light=light):
                # The side turned from the light carries the band; the lit side does not.
                self.assertGreater(band[30:98, near].mean(), .5)
                self.assertLess(band[30:98, far].mean(), .1)
                self.assertEqual(band[ids == 6].max(), 0)


if __name__ == "__main__":
    unittest.main()
