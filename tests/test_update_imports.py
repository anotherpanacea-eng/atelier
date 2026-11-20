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

    def test_trailing_comment_does_not_change_the_target(self):
        new = update_imports.rewrite("from atelier.builders import scene_kit   # noqa: E402\n"
                                     "from atelier.mediums import pastel  # noqa\n")
        self.assertIn("from atelier.kit import scene_kit  # noqa: E402", new)
        self.assertIn("from atelier.hands import pastel  # noqa", new)

    def test_file_paths_in_text_map_and_bare_folders_stay(self):
        new = update_imports.rewrite('"""See atelier/mediums/scene_splat.py and atelier/mediums."""\n')
        self.assertIn("atelier/kit/mediums/scene_splat.py", new)
        self.assertIn("and atelier/mediums.", new)

    def test_unrelated_text_is_left_alone(self):
        text = "from atelier.method import sheet\nimport numpy as np\n"
        self.assertEqual(update_imports.rewrite(text), text)


if __name__ == "__main__":
    unittest.main()
