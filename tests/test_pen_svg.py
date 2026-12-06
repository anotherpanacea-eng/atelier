from collections import defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pytest
import numpy as np
from PIL import Image

from atelier.kit.scene_kit import layout_image
from atelier.kit.harness.compare_pen import PARTS, fixture
from atelier.kit.mediums import linework, scene_pen
from atelier.kit.mediums.pen_svg import SVG_NS, PenPaths, stroke_runs


NS = {"s": SVG_NS}


def paths_from_svg(path):
    root = ET.parse(path).getroot()
    groups = {}
    for group in root.findall("s:g", NS):
        runs = []
        for path in group.findall("s:path", NS):
            tokens = path.get("d").split()
            assert tokens[0] == "M" and tokens[3::3] == ["L"] * (len(tokens) // 3 - 1)
            runs.append(list(zip(map(float, tokens[1::3]), map(float, tokens[2::3]))))
        groups[group.get("id")] = runs
    return root, groups


class PenSVGTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.directory = Path(work.name)
        self.scene = fixture(320, 240)
        self.source = self.directory / "source.png"
        layout_image(self.scene).save(self.source)

    def assert_identical_pixels(self, a, b):
        with Image.open(a) as left, Image.open(b) as right:
            self.assertEqual((left.mode, left.size, left.tobytes()),
                             (right.mode, right.size, right.tobytes()))

    def test_hand_computed_page_clips_and_pen_lifts(self):
        def draw(points, widths=None):
            x, y = zip(*points)
            return list(stroke_runs(x, y, widths or [1] * len(x), 10, 8))

        self.assertEqual(draw([(-2, 4), (12, 4)]), [[(0, 4), (10, 4)]])
        self.assertEqual(draw([(2, 2), (-2, 2), (2, 2)]),
                         [[(2, 2), (0, 2)], [(0, 2), (2, 2)]])
        self.assertEqual(draw([(-1, 1), (1, -1)]), [])
        self.assertEqual(draw([(1, 1), (1, 1), (1, 1.00000001)]), [])
        self.assertEqual(draw([(1, 1), (2, 2), (3, 2), (4, 2), (5, 2)], [1, 1, 0, 1, 1]),
                         [[(1, 1), (2, 2)], [(4, 2), (5, 2)]])
        self.assertEqual(draw([(1, 1), (2, 2), (1, 3), (1, 1)]),
                         [[(1, 1), (2, 2), (1, 3), (1, 1)]])

    @pytest.mark.slow
    def test_scene_matches_actual_raster_source_and_png(self):
        original = self.directory / "plain.png"
        exported = self.directory / "export.png"
        svg = self.directory / "export.svg"
        observed = defaultdict(list)
        raster_stroke = linework.Layer.stroke
        raster_hatch, raster_contour = linework.pen_hatch, linework.pen_contours

        def classify(group, render):
            def paint(layer, *args):
                layer.test_group = group
                return render(layer, *args)
            return paint

        def record(layer, x, y, widths, v=255):
            raster_stroke(layer, x, y, widths, v)
            if v > 0 and np.all(np.asarray(widths) > 0):
                observed[layer.test_group].append(list(zip(x, y)))

        with (patch.object(linework.Layer, "stroke", record),
              patch.object(linework, "pen_hatch", classify("hatch", raster_hatch)),
              patch.object(linework, "pen_contours", classify("contour", raster_contour))):
            expected = scene_pen.draw_from_scene(self.scene, "pen", original, parts=PARTS)
        actual = scene_pen.draw_from_scene(self.scene, "pen", exported, parts=PARTS, svg_path=svg)
        self.assertEqual(expected, actual)
        self.assert_identical_pixels(original, exported)

        root, groups = paths_from_svg(svg)
        self.assertEqual(root.tag, f"{{{SVG_NS}}}svg")
        self.assertEqual(root.get("viewBox"), "0 0 320 240")
        self.assertEqual([g.get("id") for g in root.findall("s:g", NS)], ["hatch", "contour"])
        self.assertEqual({tag.rsplit("}", 1)[1] for tag in (n.tag for n in root.iter())},
                         {"svg", "g", "title", "path"})
        for name, runs in groups.items():
            self.assertGreater(len(runs), 1)
            for run in runs:
                self.assertGreaterEqual(len(run), 2)
                self.assertTrue(all(0 <= x <= 320 and 0 <= y <= 240 for x, y in run))
            # This diagnostic is interior to the page and all strokes are in bounds.
            self.assertTrue(all(0 <= x <= 320 and 0 <= y <= 240
                                for run in observed[name] for x, y in run))
            self.assertEqual(len(runs), len(observed[name]))
            for run, source in zip(runs, observed[name]):
                np.testing.assert_allclose(run, source, rtol=0, atol=.500001e-6)

    @pytest.mark.slow
    def test_image_png_parity_and_chalk_exclusion(self):
        size = self.scene.W, self.scene.H
        direction = {"chalk": [{"pts": [(0.1, 0.1), (0.5, 0.6), (0.9, 0.85)]}]}
        plain = self.directory / "plain.png"
        raster = self.directory / "chalk.png"
        svg, no_chalk_svg = self.directory / "chalk.svg", self.directory / "no_chalk.svg"
        report = linework.draw_from_image(self.source, "pen", plain, size, 7, direction)
        written = linework.draw_from_image(self.source, "pen", raster, size, 7, direction, svg_path=svg)
        no_chalk = self.directory / "no_chalk.png"
        linework.draw_from_image(self.source, "pen", no_chalk, size, 7, svg_path=no_chalk_svg)
        self.assertEqual(report["marks"], written["marks"])
        self.assertGreater(written["marks"]["chalk marks"], 0)
        self.assert_identical_pixels(plain, raster)
        self.assertNotEqual(raster.read_bytes(), no_chalk.read_bytes())
        self.assertEqual(svg.read_bytes(), no_chalk_svg.read_bytes())
        _, groups = paths_from_svg(svg)
        self.assertTrue(groups["hatch"] and groups["contour"])

    def test_zero_ink_stroke_and_hatch_pass(self):
        paths = PenPaths(10, 10)
        paths.record("contour", [1, 2], [1, 2], [1, 1], 0)
        self.assertEqual(paths.groups["contour"], [])
        profile = linework.load_profile("pen")
        profile["hatch"]["ink"] = 0
        svg = self.directory / "no_hatch.svg"
        report = scene_pen.draw_from_scene(self.scene, profile, self.directory / "no_hatch.png",
                                           parts=PARTS, svg_path=svg)
        self.assertGreater(report["marks"]["hatch strokes"], 0)
        _, groups = paths_from_svg(svg)
        self.assertEqual(groups["hatch"], [])
        self.assertTrue(groups["contour"])

    def test_incompatible_modes_and_paths_leave_existing_files_intact(self):
        out, study = self.directory / "out.png", self.directory / "study.png"
        out.write_bytes(b"out")
        study.write_bytes(b"study")
        source_contents = self.source.read_bytes()
        svg = self.directory / "out.svg"
        with self.assertRaisesRegex(ValueError, "requires the pen medium"):
            linework.draw_from_image(self.source, "burin", out, study_path=study, svg_path=svg)
        with self.assertRaisesRegex(ValueError, "contour_only"):
            scene_pen.draw_from_scene(self.scene, "pen", out, parts=PARTS, svg_path=svg,
                                      override={"part": "right", "method": "contour_only"})
        profile = self.directory / "profile.json"
        profile.write_text(json.dumps(linework.load_profile("pen")), encoding="utf-8")
        profile_contents = profile.read_bytes()
        symlink, hardlink = self.directory / "alias.svg", self.directory / "hard.svg"
        symlink.symlink_to(study)
        hardlink.hardlink_to(self.source)
        for protected in (out, study, self.source, profile, symlink, hardlink):
            with self.subTest(protected=protected), self.assertRaisesRegex(ValueError, "svg_path must differ"):
                linework.draw_from_image(self.source, profile, out, study_path=study, svg_path=protected)
        with self.assertRaisesRegex(ValueError, "svg_path must differ"):
            scene_pen.draw_from_scene(self.scene, "pen", out, parts=PARTS, svg_path=out)
        for svg_path in (None, svg):
            with self.subTest(svg_path=svg_path), self.assertRaisesRegex(ValueError, "dictionary, path, or bundled"):
                scene_pen.draw_from_scene(self.scene, 123, out, parts=PARTS, svg_path=svg_path)
        self.assertEqual(out.read_bytes(), b"out")
        self.assertEqual(study.read_bytes(), b"study")
        self.assertEqual(self.source.read_bytes(), source_contents)
        self.assertEqual(profile.read_bytes(), profile_contents)
        self.assertFalse(svg.exists())


if __name__ == "__main__":
    unittest.main()
