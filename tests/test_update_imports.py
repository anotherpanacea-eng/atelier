"""Old atelier paths in outside scripts map to the role layout, and moved names still import."""
import importlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import update_imports  # noqa: E402


class UpdateImportsTest(unittest.TestCase):
    def test_rewritten_imports_resolve(self):
        old = "\n".join([
            "from atelier.builders import scene_kit, heads as H",
            "from atelier.mediums import pastel, drytools",
            "from atelier.mediums.engine import Canvas",
            "from atelier.objects.camera import Camera",
            "import atelier.harness.scenes as scenes",
            "from atelier import methods",
            "P = 'atelier/profiles/pastel_scene.json'",
        ])
        new = update_imports.rewrite(old)
        self.assertNotRegex(new, r"atelier\.(builders|mediums|objects|harness)\b")
        self.assertIn("atelier/kit/profiles/pastel_scene.json", new)
        for line in new.splitlines():
            if line.startswith(("from atelier", "import atelier")):
                exec(line, {})
        self.assertTrue((Path(importlib.import_module("atelier").__file__).parent
                         / "kit" / "profiles" / "pastel_scene.json").is_file())

    def test_unrelated_text_is_left_alone(self):
        text = "from atelier.method import sheet\nimport numpy as np\n"
        self.assertEqual(update_imports.rewrite(text), text)


if __name__ == "__main__":
    unittest.main()
