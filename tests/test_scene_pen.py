import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pytest
import numpy as np
from PIL import Image

from atelier.kit.scene_kit import Scene, lch
from atelier.kit.harness.compare_pen import PARTS, OVERRIDE, fixture, compare
from atelier.kit.harness.scenes import _from_masks
from atelier.kit.mediums import linework, scene_pen


def pixels(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def edges(study):
    result = []
    for chain in study.chains:
        for a, b in zip(chain, chain[1:]):
            result.append(tuple(sorted((tuple(a), tuple(b)))))
    return result


class ScenePenTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)

    def render(self, S, name, profile="pen", **kwargs):
        path = self.out / name
        report = scene_pen.draw_from_scene(S, profile, path, parts=PARTS, **kwargs)
        return pixels(path), report

    def test_authored_boundaries_holes_and_unselected_ids(self):
        S = fixture(160, 120)
        # An invisible division in ground must not create a pen boundary.
        S.mask((S.yy < 8) & (S.xx > 40), lch(82, 0, 0))
        study = scene_pen.SceneStudy(S, PARTS)
        self.assertFalse(study.F[60, 51])  # center of the opening
        planned = edges(study)
        self.assertEqual(len(planned), len(set(planned)))
        seam = [e for e in planned if e[0][1] == e[1][1] == 79.5]
        self.assertGreater(len(seam), 60)
        self.assertTrue(any(43 < a[1] < 63 and 46 < a[0] < 74 for e in planned for a in e))
        self.assertFalse(any(a[0] < 12 for e in planned for a in e))

    def test_thin_strip_grouped_ids_and_no_frame(self):
        S = Scene(64, 48)
        S.parts = {}
        a = S.mask(S.xx < 20, lch(25, 0, 0))
        b = S.mask(S.xx == 20, lch(25, 0, 0))
        c = S.mask(S.xx > 20, lch(25, 0, 0))
        S.parts.update(left=a, thin=b, right=c)
        planned = edges(scene_pen.SceneStudy(S, ("left", "thin", "right")))
        self.assertEqual(len(planned), len(set(planned)))
        self.assertEqual({a[1] for e in planned for a in e}, {19.5, 20.5})
        self.assertEqual(len(planned), 2 * S.H)
        S.parts = {"group": [a, b], "right": c}
        grouped = edges(scene_pen.SceneStudy(S, ("group", "right")))
        self.assertEqual({a[1] for e in grouped for a in e}, {20.5})

    def test_source_ids_follow_current_visibility(self):
        S = Scene(64, 48)
        src_ids = np.full((48, 64), 7, np.int32)
        _from_masks(S, np.full((48, 64, 3), .4), src_ids, np.zeros((48, 64)), {})
        S.parts = {"source": 7}
        original = scene_pen.SceneStudy(S, ("source",)).F
        self.assertTrue(original.all())
        S.mask(S.xx >= 32, lch(80, 0, 0))
        visible = scene_pen.SceneStudy(S, ("source",)).F
        self.assertTrue(visible[:, :32].all())
        self.assertFalse(visible[:, 32:].any())
        S.mask(np.ones((48, 64), bool), lch(80, 0, 0))
        with self.assertRaises(ValueError):
            scene_pen.SceneStudy(S, ("source",))
        del S.src_to_scene_ids
        with self.assertRaises(ValueError):
            scene_pen.SceneStudy(S, ("source",))

    def test_flow_reaches_real_hatch_planning_and_form_fallback(self):
        S = fixture(160, 120)
        fields = []
        original = linework.streamlines

        def record(theta, *args, **kwargs):
            fields.append(theta.copy())
            return original(theta, *args, **kwargs)

        with patch.object(linework, "streamlines", side_effect=record):
            self.render(S, "flow.png")
        self.assertGreater(len(fields), 0)
        delta = np.angle(np.exp(2j * (fields[0][35, 42] - fields[0][35, 110]))) / 2
        self.assertGreater(abs(delta), .1)
        expected = linework.hatch_field(scene_pen.SceneStudy(S, PARTS), -52, .35, False)
        np.testing.assert_allclose(fields[0], expected)
        del S.hatch
        S.form[:] = .25
        study = scene_pen.SceneStudy(S, PARTS)
        np.testing.assert_allclose(study.flow[study.F], .25)
        S.form = np.full((S.H, S.W), 1e308, np.float64)
        self.assertTrue(np.isfinite(scene_pen.SceneStudy(S, PARTS).flow).all())

    @pytest.mark.slow
    def test_override_is_exactly_local_and_keeps_only_paper_and_contour(self):
        S = fixture(160, 120)
        before = copy.deepcopy(S.__dict__)
        profile = copy.deepcopy(linework.load_profile("pen"))
        saved_profile = copy.deepcopy(profile)
        base, normal = self.render(S, "base.png", profile, seed=np.uint64(4))
        changed, report = self.render(S, "changed.png", profile, seed=4, override=OVERRIDE)
        reference = copy.deepcopy(profile)
        reference["wash"]["absorb"] = [0, 0, 0]
        reference["hatch"]["ink"] = 0
        contour, _ = self.render(S, "contour.png", reference, seed=4)
        mask = scene_pen.SceneStudy(S, PARTS).part_masks["right"]
        np.testing.assert_array_equal(changed[~mask], base[~mask])
        np.testing.assert_array_equal(changed[mask], contour[mask])
        self.assertTrue(np.any(changed[mask] != base[mask]))
        self.assertEqual(normal["marks"], report["marks"])
        self.assertGreater(report["suppressed_pixels"]["wash"], 0)
        self.assertGreater(report["suppressed_pixels"]["hatch"], 0)
        for layer in ("wash", "hatch"):
            single = copy.deepcopy(profile)
            if layer == "wash":
                single["wash"]["absorb"] = [0, 0, 0]
            else:
                single["hatch"]["ink"] = 0
            without, _ = self.render(S, f"without-{layer}.png", single, seed=4)
            self.assertTrue(np.any(without[mask] != base[mask]), layer)
        repeated, _ = self.render(S, "repeated.png", profile, seed=4, override=OVERRIDE)
        np.testing.assert_array_equal(changed, repeated)
        self.assertEqual(profile, saved_profile)
        for key, value in before.items():
            if isinstance(value, np.ndarray):
                np.testing.assert_array_equal(getattr(S, key), value)
            else:
                self.assertEqual(getattr(S, key), value)
        json.dumps(normal)
        json.dumps(report)

    def test_no_photo_inference_and_explicit_png(self):
        S = fixture(128, 96)
        with patch.object(linework, "Study", side_effect=AssertionError("inference")), \
             patch.object(linework, "load_source", side_effect=AssertionError("loading")), \
             patch.object(linework, "canny", side_effect=AssertionError("edges")), \
             patch.object(linework, "edge_tangent_flow", side_effect=AssertionError("flow")):
            self.render(S, "no-suffix")
        with Image.open(self.out / "no-suffix") as im:
            self.assertEqual(im.format, "PNG")
            self.assertEqual(im.size, (128, 96))

    def test_scaling_defaults_and_nested_values(self):
        P = copy.deepcopy(linework.load_profile("pen"))
        P["hatch"]["layers"][0].update(width=2, wobble=3, gap=5, where="ground")
        scaled = scene_pen._scaled_profile(P, 400)
        self.assertEqual(scaled["line"]["width"], P["line"]["width"] / 2)
        self.assertEqual(scaled["line"]["wobble"], P["line"]["wobble"] / 2)
        self.assertEqual(scaled["hatch"]["layers"][0]["width"], 1)
        self.assertEqual(scaled["hatch"]["layers"][0]["min_len"], 3)
        self.assertEqual(scaled["hatch"]["layers"][0]["reach"], 15)
        self.assertEqual(scaled["paper"], P["paper"])
        self.assertEqual(scaled["chalk"], P["chalk"])
        self.assertNotIn("min_len", P["hatch"]["layers"][0])

    def test_invalid_inputs_write_nothing(self):
        cases = []
        for override in ({}, {"part": "missing", "method": "contour_only"},
                         {"part": "right", "method": "nope"},
                         dict(OVERRIDE, extra=1)):
            cases.append((fixture(64, 48), "pen", {"override": override}))
        for parts in ((), ("missing",), ("left", "left"), "left"):
            cases.append((fixture(64, 48), "pen", {"parts": parts}))
        for key in ("want", "hatch"):
            S = fixture(64, 48)
            getattr(S, key).flat[0] = np.nan
            cases.append((S, "pen", {}))
        S = fixture(64, 48)
        S.ids = S.ids[:, :-1]
        cases.append((S, "pen", {}))
        S = fixture(64, 48)
        S.parts["right"] = S.parts["left"]
        cases.append((S, "pen", {}))
        S = fixture(64, 48)
        S.dab(10, 10, 0, 20, 2, lch(10, 0, 0))
        cases.append((S, "pen", {}))
        for block, key, value in (("paper", "color", [np.nan, 0, 0]),
                                  ("line", "smooth", 0), ("hatch", "width", -1)):
            P = copy.deepcopy(linework.load_profile("pen"))
            P[block][key] = value
            cases.append((fixture(64, 48), P, {}))
        cases.append((fixture(64, 48), "burin", {}))
        cases.append((fixture(64, 48), "pen", {"seed": -1}))
        for i, (S, P, kwargs) in enumerate(cases):
            with self.subTest(case=i):
                path = self.out / f"invalid-{i}.png"
                options = {"parts": PARTS, **kwargs}
                with self.assertRaises(ValueError):
                    scene_pen.draw_from_scene(S, P, path, **options)
                self.assertFalse(path.exists())

    @pytest.mark.slow
    def test_comparison_panel_and_crop_pixels(self):
        metadata = compare(self.out)
        sheet = pixels(self.out / "comparison.png")
        self.assertEqual(len(metadata["panels"]), 4)
        for panel in metadata["panels"]:
            original = pixels(self.out / panel["file"])
            x0, y0, x1, y1 = panel["full_box"]
            np.testing.assert_array_equal(sheet[y0:y1, x0:x1], original)
            x0, y0, x1, y1 = panel["crop_box"]
            expected = Image.fromarray(original).crop(metadata["crop"]).resize((x1-x0, y1-y0), Image.Resampling.LANCZOS)
            np.testing.assert_array_equal(sheet[y0:y1, x0:x1], np.asarray(expected))
        saved = json.loads((self.out / "comparison.json").read_text())
        self.assertEqual(saved["override"], OVERRIDE)
        self.assertEqual(set(saved["versions"]), {"python", "numpy", "scipy", "Pillow"})


if __name__ == "__main__":
    unittest.main()
