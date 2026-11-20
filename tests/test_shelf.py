"""The study shelf hands a painter reading, never an importable module or a render profile."""
import tempfile
import unittest
from pathlib import Path

from atelier.method import shelf


class ShelfTest(unittest.TestCase):
    def test_copies_every_hand_as_reading_with_a_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            written = shelf.shelve(tmp)
            self.assertEqual(sorted(p.name for p in written),
                             sorted(f"{n}.py.txt" for n in shelf.available()))
            self.assertIn("engine", shelf.available())
            for path in written:
                text = path.read_text(encoding="utf-8")
                self.assertTrue(text.startswith(shelf.NOTE))
            self.assertEqual(list(Path(tmp).rglob("*.py")), [])

    def test_only_named_hands_and_only_hands(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual([p.name for p in shelf.shelve(tmp, ["pastel"])], ["pastel.py.txt"])
            with self.assertRaises(ValueError):
                shelf.shelve(tmp, ["scene_kit"])


if __name__ == "__main__":
    unittest.main()
