"""Behaviour of the legibility probe: scoring against labels, the changed region, packs and the page."""
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from atelier.method import probe


def room(bridge=False):
    """100x100 labels: far wall at the top, a near floor (reachable) and a far floor (cut off) with a
    gap between, and optionally a bridge strip across the gap that joins them."""
    far = np.zeros((100, 100), bool)
    far[0:40, 20:80] = True
    walk = np.zeros((100, 100), np.uint8)
    walk[80:100, 0:100] = 255
    walk[40:55, 20:80] = 255 if bridge else 120
    if bridge:
        walk[55:80, 45:55] = 255
    return {"far": far, "walk": walk, "depth": None}


class ScoreTest(unittest.TestCase):
    def test_far_wall_hit_and_miss(self):
        labels = room()
        self.assertTrue(probe.score({"far_wall": [0.5, 0.2]}, labels)["far_hit"])
        self.assertFalse(probe.score({"far_wall": [0.5, 0.9]}, labels)["far_hit"])

    def test_walking_across_a_gap_is_caught(self):
        out = probe.score({"route": [[0.5, 0.95], [0.5, 0.45]]}, room())
        self.assertGreater(out["longest_gap"], 15)
        self.assertFalse(out["end_reachable"])

    def test_the_same_route_is_sound_once_a_bridge_joins_the_floors(self):
        out = probe.score({"route": [[0.5, 0.95], [0.5, 0.45]]}, room(bridge=True))
        self.assertEqual(out["longest_gap"], 0)
        self.assertTrue(out["end_reachable"])

    def test_first_look_and_route_on_the_revision(self):
        changed = np.zeros((100, 100), bool)
        changed[55:80, 45:55] = True
        out = probe.score({"first_look": [0.5, 0.65], "route": [[0.5, 0.95], [0.5, 0.45]]},
                          room(bridge=True), changed)
        self.assertEqual(out["first_on"], "changed")
        self.assertGreater(out["used_change"], 0.3)

    def test_summary_averages_per_plate(self):
        rows = [("a", {"far_hit": True, "first_on": "far"}), ("a", {"far_hit": False, "first_on": "far"})]
        self.assertEqual(probe.summarize(rows)["a"]["far_hit"], 0.5)
        self.assertEqual(probe.summarize(rows)["a"]["first_on"], {"far": 2})


class ChangedRegionTest(unittest.TestCase):
    def test_marks_only_differing_pixels_and_refuses_a_moved_camera(self):
        a = np.zeros((10, 10, 3), np.uint8)
        b = a.copy()
        b[2, 3] = 9
        self.assertEqual(probe.changed_region(a, b).sum(), 1)
        with self.assertRaises(ValueError):
            probe.changed_region(a, np.zeros((10, 11, 3), np.uint8))


class PackAndPageTest(unittest.TestCase):
    def plates(self, tmp):
        paths = []
        for i in range(3):
            p = Path(tmp) / f"arm_{i}.png"
            Image.new("RGB", (40, 60), (i * 60, 0, 0)).save(p)
            paths.append(p)
        return paths

    def test_pack_gives_each_reader_one_plate_and_keeps_the_key_apart(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = probe.pack(Path(tmp) / "readers", self.plates(tmp), per_plate=2, seed=3)
            readers = Path(tmp) / "readers"
            self.assertEqual(len(key["readers"]), 6)
            for name in key["readers"]:
                self.assertEqual(sorted(p.name for p in (readers / name).iterdir()), ["plate.png", "plate_grid.png"])
            self.assertTrue((readers / "PROMPT.md").read_text().count("far wall"))

    def test_page_hides_plate_names_and_scores_through_the_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            plates = self.plates(tmp)
            html = Path(tmp) / "page" / "probe.html"
            html.parent.mkdir()
            key = probe.page(html, plates, seed=5)
            text = html.read_text()
            self.assertNotIn("arm_", text)
            self.assertEqual(sorted(key["plates"]), ["P1", "P2", "P3"])
            lab = Path(tmp) / "labels_0"
            lab.mkdir()
            Image.fromarray(np.full((60, 40), 255, np.uint8)).save(lab / "far.png")
            Image.fromarray(np.zeros((60, 40), np.uint8)).save(lab / "walk.png")
            code = next(c for c, p in key["plates"].items() if p.endswith("arm_0.png"))
            answers = Path(tmp) / "answers.json"
            answers.write_text(json.dumps({"answers": [{"plate": code, "far_wall": [0.5, 0.5]}]}))
            got = probe._answers(answers)
            self.assertEqual(probe.labels_for(tmp, probe._plate_of(key, code)), lab)
            self.assertTrue(probe.score(got[code], probe.load_labels(lab))["far_hit"])


if __name__ == "__main__":
    unittest.main()
