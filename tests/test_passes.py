"""Behaviour of the pass tools: states, branch, check and provenance replaying a ledger."""
import json
import tempfile
import textwrap
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from atelier.method import passes, provenance

# A tiny painter's script in the passes convention. MODE chooses how its generators are made:
# "own" gives each pass its own seeded generator (right); "shared" has pass a draw from pass b's
# generator, so b's seed moves a's marks; "ignored" records seeds but draws from one stream.
SCRIPT = textwrap.dedent('''
    import argparse, hashlib, json, zlib
    import numpy as np
    from PIL import Image

    MODE = "{mode}"

    def a_pass(surface, plan, rng, amount=0.3):
        ys, xs = rng.integers(0, 24, 40), rng.integers(0, 24, 40)
        surface[ys, xs] += amount

    def b_pass(surface, plan, rng, {b_setting}=0.5):
        ys, xs = rng.integers(0, 24, 40), rng.integers(0, 24, 40)
        surface[ys, xs] = surface[ys, xs] * (1 - {b_setting}) + {b_setting}

    PASSES = [("a", a_pass), ("b", b_pass)]

    def seed_for(picture, name):
        return int(np.random.SeedSequence([picture, zlib.crc32(name.encode())]).generate_state(1)[0])

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="plate.png")
    ap.add_argument("--seed", action="append", default=[])
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--through")
    o = ap.parse_args()
    picture, own, params = 7, {{}}, {{}}
    for s in o.seed:
        if "=" in s:
            k, v = s.split("=")
            own[k] = int(v)
        else:
            picture = int(s)
    for s in o.set:
        k, v = s.split("=")
        n, key = k.split(".")
        params.setdefault(n, {{}})[key] = float(v)
    surface = np.zeros((24, 24))
    seeds = {{n: own.get(n, seed_for(picture, n)) for n, _ in PASSES}}
    gens = {{n: np.random.default_rng(s) for n, s in seeds.items()}}
    if MODE == "shared":
        gens["a"] = gens["b"]
    if MODE == "ignored":
        one = np.random.default_rng(picture)
        gens = {{n: one for n in gens}}
    ledger = [{{"name": "plan", "seed": own.get("plan", seed_for(picture, "plan"))}}]
    for n, fn in PASSES:
        fn(surface, None, gens[n], **params.get(n, {{}}))
        ledger.append({{"name": n, "seed": seeds[n], "params": params.get(n, {{}}),
                        "digest": hashlib.sha256(np.round(surface, 6).tobytes()).hexdigest()[:16]}})
        if n == o.through:
            break
    Image.fromarray((np.clip(surface, 0, 1) * 255).astype(np.uint8)).save(o.out)
    with open(o.out.rsplit(".", 1)[0] + ".passes.json", "w") as f:
        json.dump({{"picture_seed": picture, "passes": ledger}}, f)
''')


def painter(folder, mode="own", b_setting="cover", medium=True):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / "draw.py"
    script.write_text(SCRIPT.format(mode=mode, b_setting=b_setting), encoding="utf-8")
    if medium:
        (folder / "MEDIUM.md").write_text("Passes: `a` (amount), `b` (cover).\n", encoding="utf-8")
    return script


def pixels(path):
    return np.asarray(Image.open(path))


class CheckTest(unittest.TestCase):
    def test_own_generators_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = passes.check(painter(Path(tmp) / "p"), Path(tmp) / "out")
            self.assertTrue(report["ok"])
            self.assertEqual([p["pass"] for p in report["passes"]], ["a", "b"])
            self.assertEqual(report["warnings"], [])

    def test_a_shared_generator_moves_the_earlier_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = passes.check(painter(Path(tmp) / "p", mode="shared"), Path(tmp) / "out")
            self.assertFalse(report["ok"])
            b = next(p for p in report["passes"] if p["pass"] == "b")
            self.assertFalse(b["upstream_unchanged"])
            self.assertEqual(b["first_difference"], "a")

    def test_recorded_but_unused_seeds_are_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = passes.check(painter(Path(tmp) / "p", mode="ignored"), Path(tmp) / "out")
            self.assertFalse(report["ok"])
            self.assertFalse(all(p["seed_honoured"] for p in report["passes"]))

    def test_a_setting_the_medium_does_not_name_is_warned(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = passes.check(painter(Path(tmp) / "p", b_setting="opacity"), Path(tmp) / "out")
            self.assertEqual(len(report["warnings"]), 1)
            self.assertIn("opacity", report["warnings"][0])
            self.assertTrue(report["ok"])  # a warning is for a person to read, not a failure

    def test_without_a_medium_note_settings_are_not_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = passes.check(painter(Path(tmp) / "p", medium=False), Path(tmp) / "out")
            self.assertIsNone(report["medium"])
            self.assertIn("not checked", report["warnings"][0])


class StatesAndBranchTest(unittest.TestCase):
    def test_last_state_is_the_full_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "st"
            report = passes.states(painter(Path(tmp) / "p"), out)
            self.assertEqual(report["passes"], ["a", "b"])
            self.assertTrue((out / "states.jpg").exists())
            np.testing.assert_array_equal(pixels(out / report["states"][-1]), pixels(out / "full.png"))
            self.assertFalse(np.array_equal(pixels(out / report["states"][0]), pixels(out / "full.png")))

    def test_branch_keeps_everything_before_the_varied_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "br"
            report = passes.branch(painter(Path(tmp) / "p"), "b", out, seeds=[3, 4],
                                   settings=["cover=0.2,0.9"], crop_seed=1)
            self.assertEqual(len(report["branches"]), 4)
            self.assertTrue(report["all_upstream_unchanged"])
            base = json.loads((out / "base.passes.json").read_text())
            for b in report["branches"]:
                led = json.loads((out / b["image"]).with_suffix(".passes.json").read_text())
                self.assertEqual(led["passes"][1]["digest"], base["passes"][1]["digest"])
                self.assertNotEqual(led["passes"][2]["digest"], base["passes"][2]["digest"])

    def test_branch_reports_a_shared_generator(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = passes.branch(painter(Path(tmp) / "p", mode="shared"), "b", Path(tmp) / "br",
                                   seeds=[3], crops=0)
            self.assertFalse(report["all_upstream_unchanged"])

    def test_unknown_pass_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                passes.branch(painter(Path(tmp) / "p"), "glaze", Path(tmp) / "br", seeds=[3])


class PainterBranchTest(unittest.TestCase):
    def test_two_painters_over_one_underpainting(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = painter(Path(tmp) / "first")
            other = painter(Path(tmp) / "second")
            other.write_text(other.read_text().replace("cover=0.5", "cover=0.95"))  # its own b
            out = Path(tmp) / "br"
            report = passes.branch(base, "b", out, painters=[other.parent], crop_seed=2)
            self.assertTrue(report["all_upstream_unchanged"])
            self.assertNotIn(str(other), json.dumps(report))  # who painted what stays in the key
            key = json.loads((out / "KEY.json").read_text())
            self.assertEqual(key["images"]["branch-01.png"]["script"], str(other))
            self.assertEqual(sorted(key["sheet_order"]), ["base.png", "branch-01.png"])
            self.assertEqual(key["crop_seed"], 2)
            self.assertNotIn("crop_seed", report)  # the seed would reveal the sheet order
            self.assertFalse(np.array_equal(pixels(out / "base.png"), pixels(out / "branch-01.png")))

    def test_a_painter_who_changed_the_underpainting_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = painter(Path(tmp) / "first")
            other = painter(Path(tmp) / "second")
            other.write_text(other.read_text().replace("amount=0.3", "amount=0.6"))
            report = passes.branch(base, "b", Path(tmp) / "br", painters=[other], crops=0)
            self.assertFalse(report["all_upstream_unchanged"])


    def test_a_painter_who_moved_the_pass_earlier_is_reported(self):
        base = {"passes": [{"name": "a", "digest": "1"}, {"name": "b", "digest": "2"}]}
        moved = {"passes": [{"name": "b", "digest": "3"}, {"name": "a", "digest": "4"}]}
        self.assertFalse(passes._upstream(base, moved, "b"))


class SettingsColumnTest(unittest.TestCase):
    SOURCE = ("def lay(surface, plan, rng, brush=1, strength=1): pass\n"
              "PASSES = [('lay', lay)]\n")

    def test_prose_outside_the_settings_column_does_not_declare_a_setting(self):
        note = ("## Palette\n\nAccents go to full strength.\n\n## Passes\n\n"
                "| Pass | What it does | Settings |\n| --- | --- | --- |\n"
                "| `lay` | lays in the sky | `brush` |\n")
        warnings = passes.setting_warnings(self.SOURCE, note)
        self.assertEqual(len(warnings), 1)
        self.assertIn("strength", warnings[0])


class ProvenanceLedgerTest(unittest.TestCase):
    def test_a_branch_reproduces_from_its_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = painter(Path(tmp) / "p")
            passes.run(script, script.parent / "k.png", ["--seed", "b=5", "--set", "b.cover=0.8"])
            report = provenance.check(script, ["k.png"], ledger=script.parent / "k.passes.json")
            self.assertEqual(report["verdict"], "pass")
            self.assertIsNone(report["first_differing_pass"])

    def test_an_absolute_output_path_reruns_in_the_scratch_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = painter(Path(tmp) / "p")
            out = script.parent / "k.png"
            passes.run(script, out, ["--seed", "b=5"])
            before = out.stat().st_mtime_ns
            report = provenance.check(script, [str(out)], ledger=script.parent / "k.passes.json")
            self.assertEqual(report["verdict"], "pass")
            self.assertIsNone(report["first_differing_pass"])
            self.assertEqual(out.stat().st_mtime_ns, before)

    def test_a_planted_mismatch_names_the_first_differing_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = painter(Path(tmp) / "p")
            passes.run(script, script.parent / "k.png", ["--seed", "b=5"])
            led = script.parent / "k.passes.json"
            data = json.loads(led.read_text())
            data["passes"][2]["seed"] = 6  # the ledger now claims a seed the picture was not made with
            led.write_text(json.dumps(data))
            report = provenance.check(script, ["k.png"], ledger=led)
            self.assertEqual(report["verdict"], "mismatch")
            self.assertEqual(report["first_differing_pass"], "b")


if __name__ == "__main__":
    unittest.main()
