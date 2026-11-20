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
        self.assertEqual(new, source)   # the whole file waits for a person

    def test_a_held_import_holds_the_whole_file(self):
        for source in ("if ready: \\\n    import atelier.mediums.pastel\nx = atelier.mediums.pastel.Canvas\n",
                       "import atelier.mediums.pastel, atelier.mediums.mine\n"
                       "x = atelier.mediums.pastel.Canvas\n"):
            notes = []
            self.assertEqual(update_imports.rewrite(source, notes), source)
            self.assertEqual(len(notes), 1)

    def test_normalized_identifiers_are_held(self):
        notes = []
        source = "from atelier.mediums import pastel as \uff49\uff46\n"
        self.assertEqual(update_imports.rewrite(source, notes), source)
        self.assertEqual(len(notes), 1)
        notes = []
        source = "from atelier.mediums import pastel as \u00b5\n"
        self.assertEqual(update_imports.rewrite(source, notes), source)
        self.assertEqual(len(notes), 1)

    def test_comment_ending_in_backslash_does_not_join(self):
        new = update_imports.rewrite("# Source folder: C:\\\nfrom atelier.mediums import pastel\n")
        self.assertEqual(new, "# Source folder: C:\\\nfrom atelier.hands import pastel\n")

    def test_folder_named_like_a_moved_file_keeps_its_path(self):
        source = 'P = "atelier/mediums/pastel.py/notes.txt"\nQ = "atelier/methods.py/x"\n'
        self.assertEqual(update_imports.rewrite(source), source)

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


    def test_backslash_joined_import_is_reported(self):
        for source in ("if ready: \\\n    from atelier.mediums import pastel, drytools\n",
                       "if ready: \\\nfrom atelier.mediums import pastel, drytools\n"):
            notes = []
            self.assertEqual(update_imports.rewrite(source, notes), source)
            self.assertEqual(len(notes), 1)

    def test_files_that_never_moved_keep_their_paths(self):
        notes = []
        source = ('A = "atelier/mediums/local_palette.py"\n'
                  'B = "atelier/builders/__init__.py"\n'
                  "from atelier.mediums import local_palette\n"
                  "import atelier.builders.my_room\n")
        self.assertEqual(update_imports.rewrite(source, notes), source)
        self.assertEqual(len(notes), 2)
        self.assertIn("atelier/checks/plate_anatomy.py",
                      update_imports.rewrite('"atelier/builders/plate_anatomy.py"'))

    def test_crlf_split_without_final_newline(self):
        new = update_imports.rewrite("x = 1\r\nfrom atelier.mediums import pastel, drytools")
        self.assertEqual(new, "x = 1\r\nfrom atelier.hands import pastel\r\n"
                              "from atelier.kit.mediums import drytools")

    def test_cr_only_file_with_coding_cookie(self):
        raw = "#!/usr/bin/env python\r# -*- coding: latin-1 -*-\r# caf\xe9\r".encode("latin-1")
        text, encoding = update_imports.read_source(raw)
        self.assertEqual(encoding, "iso-8859-1")
        self.assertIn("caf\xe9", text)


    def test_wrapped_reference_holds_the_file(self):
        notes = []
        source = "import atelier.mediums.pastel\nC = (atelier\n     .mediums.pastel.Canvas)\n"
        self.assertEqual(update_imports.rewrite(source, notes), source)
        self.assertEqual(len(notes), 1)

    def test_cr_only_comment_then_import(self):
        new = update_imports.rewrite("# notes\rfrom atelier.mediums import pastel\rx = 1\r")
        self.assertEqual(new, "# notes\rfrom atelier.hands import pastel\rx = 1\r")

    def test_any_normalized_spelling_is_held(self):
        notes = []
        source = "from atelier.mediums import pastel as \uff50\uff41\uff53\uff54\uff45\uff4c\n"
        self.assertEqual(update_imports.rewrite(source, notes), source)
        self.assertEqual(len(notes), 1)

    def test_alias_of_atelier_holds_the_file(self):
        notes = []
        source = ("import atelier as studio\nimport atelier.mediums.pastel\n"
                  "C = studio.mediums.pastel.Canvas\n")
        self.assertEqual(update_imports.rewrite(source, notes), source)
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith("3:"))

    def test_held_reference_reports_its_source_line(self):
        notes = []
        source = ("from atelier.mediums import pastel, drytools\nimport atelier.mediums.pastel\n"
                  "C = (atelier\n     .mediums.pastel.Canvas)\n")
        self.assertEqual(update_imports.rewrite(source, notes), source)
        self.assertTrue(notes[0].startswith("3:"), notes)

    def test_decomposed_accent_is_held(self):
        notes = []
        source = "from atelier.mediums import pastel as cafe\u0301\n"
        self.assertEqual(update_imports.rewrite(source, notes), source)
        self.assertEqual(len(notes), 1)

    def test_path_from_package_file_holds_the_file(self):
        notes = []
        source = ("import atelier\nfrom atelier.mediums import pastel\n"
                  "P = Path(atelier.__file__).with_name('profiles') / 'pastel_scene.json'\n")
        self.assertEqual(update_imports.rewrite(source, notes), source)
        self.assertTrue(notes[0].startswith("3:"), notes)

if __name__ == "__main__":
    unittest.main()
