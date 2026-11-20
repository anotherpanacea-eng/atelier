"""The study shelf hands a painter reading, never an importable module or a render profile."""
import tempfile
import unittest
from pathlib import Path

from atelier.method import shelf


class ShelfTest(unittest.TestCase):
    def test_copies_every_hand_as_reading_with_a_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            written = shelf.shelve(tmp)
            self.assertIn("engine", shelf.available())
            names = {p.relative_to(Path(tmp) / "hands").as_posix() for p in written}
            self.assertIn("engine.py.txt", names)
            self.assertIn("three_chalk.md", names)
            self.assertIn("brush/canvas.py.txt", names)
            for path in written:
                text = path.read_text(encoding="utf-8")
                if path.suffix == ".txt":
                    self.assertTrue(text.startswith(shelf.NOTE))
            self.assertEqual(list(Path(tmp).rglob("*.py")), [])

    def test_package_subfolders_are_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            hands = Path(tmp) / "hands_src"
            (hands / "marks" / "inner").mkdir(parents=True)
            (hands / "marks" / "__init__.py").write_text("", encoding="utf-8")
            (hands / "marks" / "inner" / "strokes.py").write_text("x = 1\n", encoding="utf-8")
            (hands / "marks" / "design.py").mkdir()
            old = shelf.HANDS
            shelf.HANDS = hands
            try:
                written = shelf.shelve(Path(tmp) / "study", ["marks"])
            finally:
                shelf.HANDS = old
            names = {p.relative_to(Path(tmp) / "study" / "hands").as_posix() for p in written}
            self.assertIn("marks/inner/strokes.py.txt", names)

    def test_only_named_hands_and_only_hands(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual([p.name for p in shelf.shelve(tmp, ["pastel"])], ["pastel.py.txt"])
            with self.assertRaises(ValueError):
                shelf.shelve(tmp, ["scene_kit"])


if __name__ == "__main__":
    unittest.main()
