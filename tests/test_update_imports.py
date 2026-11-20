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

    def test_parenthesised_and_tab_separated_imports(self):
        new = update_imports.rewrite("from atelier.mediums import (pastel,\n    drytools)\n"
                                     "from atelier.mediums import pastel\tas P\n")
        self.assertIn("from atelier.hands import pastel\n", new)
        self.assertIn("from atelier.kit.mediums import drytools\n", new)
        self.assertIn("from atelier.hands import pastel as P\n", new)
        for line in new.splitlines():
            exec(line, {})

    def test_bare_old_package_import_is_reported(self):
        notes = []
        update_imports.rewrite("import atelier.builders\nimport atelier.harness.run as run\n", notes)
        self.assertEqual(len(notes), 1)
        self.assertIn("atelier.builders", notes[0])
        self.assertIn("import atelier.kit.harness.run as run",
                      update_imports.rewrite("import atelier.harness.run as run\n"))

    def test_paths_match_whole_components_and_both_separators(self):
        new = update_imports.rewrite('A = "atelier/objects_local/assets.json"\n'
                                     'B = "atelier/methods.py"\n'
                                     'C = r"atelier\\profiles\\pastel_scene.json"\n'
                                     'D = "atelier\\\\profiles\\\\pen.json"\n'
                                     'E = "atelier/objects-legacy/assets.json"\n'
                                     'F = "atelier/mediums/pastel.backup/notes.txt"\n')
        self.assertIn("atelier/objects_local/assets.json", new)
        self.assertIn("atelier/kit/methods.py", new)
        self.assertIn(r"atelier\kit\profiles\pastel_scene.json", new)
        self.assertIn(r'"atelier\\kit\\profiles\\pen.json"', new)
        self.assertIn("atelier/objects-legacy/assets.json", new)
        self.assertIn("atelier/mediums/pastel.backup/notes.txt", new)

    def test_unsafe_imports_are_reported_and_left_alone(self):
        source = ("from atelier import mediums as M\n"
                  "if ready: from atelier.mediums import pastel\n"
                  "from atelier.mediums import *\n"
                  "from atelier.mediums import (pastel,  # noqa\n    drytools)\n"
                  "from atelier.builders import heads\n")
        notes = []
        new = update_imports.rewrite(source, notes)
        self.assertEqual(len(notes), 4)
        self.assertEqual(new.splitlines()[:5], source.splitlines()[:5])
        self.assertEqual(new.splitlines()[5], "from atelier.checks import heads")

    def test_later_alias_still_wins(self):
        new = update_imports.rewrite("from atelier.mediums import pastel, drytools as M, engine as M\n")
        scope = {}
        for line in new.splitlines():
            exec(line, scope)
        self.assertEqual(scope["M"].__name__, "atelier.hands.engine")

    def test_non_ascii_before_the_import_end(self):
        new = update_imports.rewrite("from atelier.mediums import pastel as médium  # keep this\n")
        self.assertEqual(new, "from atelier.hands import pastel as médium  # keep this\n")

    def test_unrelated_text_is_left_alone(self):
        text = "from atelier.method import sheet\nimport numpy as np\n"
        self.assertEqual(update_imports.rewrite(text), text)

    def test_form_feeds_and_unicode_separators_keep_lines_in_step(self):
        source = ("# section\x0c break\n"
                  "from atelier.mediums import pastel\n"
                  "X = 'a\u2028b'\n"
                  "from atelier.builders import heads\n")
        new = update_imports.rewrite(source)
        self.assertEqual(new, source.replace("atelier.mediums", "atelier.hands")
                         .replace("atelier.builders", "atelier.checks"))

    def test_crlf_split_import_keeps_crlf(self):
        new = update_imports.rewrite("from atelier.mediums import pastel, drytools\r\nx = 1\r\n")
        self.assertEqual(new, "from atelier.hands import pastel\r\n"
                              "from atelier.kit.mediums import drytools\r\nx = 1\r\n")

    def test_bom_is_kept_and_unparseable_file_is_untouched(self):
        new = update_imports.rewrite("\ufefffrom atelier.mediums import pastel\n")
        self.assertEqual(new, "\ufefffrom atelier.hands import pastel\n")
        notes = []
        broken = "from atelier.mediums import pastel\ndef (:\n  'atelier/profiles/pen.json'\n"
        self.assertEqual(update_imports.rewrite(broken, notes), broken)
        self.assertEqual(len(notes), 1)
        self.assertIn("does not parse", notes[0])

    def test_split_folders_map_only_their_py_files(self):
        source = ('A = "atelier/mediums/pastel.png"\n'
                  'B = "atelier/methods.json"\n'
                  'C = "atelier.methods.json"\n'
                  'D = "atelier/mediums/pastel.py"\n'
                  'E = "atelier/profiles/pen.json"\n'
                  'F = "See atelier/builders/heads.py."\n')
        new = update_imports.rewrite(source)
        for kept in ('"atelier/mediums/pastel.png"', '"atelier/methods.json"', '"atelier.methods.json"'):
            self.assertIn(kept, new)
        self.assertIn('"atelier/hands/pastel.py"', new)
        self.assertIn('"atelier/kit/profiles/pen.json"', new)
        self.assertIn("atelier/checks/heads.py.", new)

    def test_split_import_with_trailing_comment_is_reported(self):
        notes = []
        source = "from atelier.mediums import pastel, drytools  # noqa: F401\n"
        self.assertEqual(update_imports.rewrite(source, notes), source)
        self.assertEqual(len(notes), 1)
        self.assertIn("comment", notes[0])

    def test_main_reads_declared_encoding_and_skips_folders(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg.py").mkdir()
            script = root / "draw.py"
            script.write_bytes("# -*- coding: latin-1 -*-\n# caf\xe9\nfrom atelier.mediums import pastel\n"
                               .encode("latin-1"))
            update_imports.main([tmp, "--apply"])
            self.assertEqual(script.read_bytes().decode("latin-1").splitlines()[2],
                             "from atelier.hands import pastel")


if __name__ == "__main__":
    unittest.main()
