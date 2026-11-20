from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from atelier.checks.posable_figure import Identity, build_figure, pointing_pose
from atelier.kit.mediums import trois_crayons
from atelier.kit.mediums.drytools import ToolSheet


class ThreeChalkTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
