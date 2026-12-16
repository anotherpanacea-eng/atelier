import importlib.util
import json
from pathlib import Path

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "calvino_submission.py"


def _load_mod():
    spec = importlib.util.spec_from_file_location("calvino_submission", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sub = _load_mod()

DRAW = """import argparse
from pathlib import Path
from PIL import Image

p = argparse.ArgumentParser()
p.add_argument("--out", default="picture.png")
p.add_argument("--seed", action="append", default=[])
p.add_argument("--set", action="append", default=[])
args = p.parse_args()
out = Path(args.out)
Image.new("RGB", (400, 300), {color!r}).save(out)
out.with_suffix(".passes.json").write_text(
    '{{"picture_seed": 1, "passes": [{{"name": "ink", "seed": 17, "digest": "{digest}"}}]}}')
"""


def _painted_run(root: Path, cities=("zoe", "trude"), color=(60, 40, 20)) -> Path:
    run = root / "run"
    for city in cities:
        d = run / city
        d.mkdir(parents=True)
        (d / "draw.py").write_text(DRAW.format(color=color, digest="same"))
        Image.new("RGB", (400, 300), color).save(d / "picture.png")
        (d / "picture.passes.json").write_text(json.dumps(
            {"picture_seed": 1, "passes": [{"name": "ink", "seed": 17, "digest": "same"}]}))
    (run / "check.json").write_text(json.dumps({c: "pass" for c in cities}))
    return run


def _filled(entry_dir: Path, **changes) -> None:
    path = entry_dir / "ENTRY.json"
    entry = json.loads(path.read_text())
    entry.update({"model": "Example 2", "lab": "Example Lab", "harness": "Own agent",
                  "harness_version": "1.0", "effort": "high", "division": "text-only",
                  "session": "fresh-per-city", "painted": "2026-12-16",
                  "contact": "someone", "notes": "",
                  "cost": {"amount": 3.5, "currency": "USD", "basis": "API list price"},
                  "licence": {"pictures_cc_by_4_0": True, "code_mit": True}})
    entry.update(changes)
    path.write_text(json.dumps(entry))


@pytest.fixture
def packed(tmp_path):
    run = _painted_run(tmp_path)
    out = tmp_path / "submissions" / "example-2"
    assert sub.main(["pack", "--run", str(run), "--out", str(out)]) == 0
    _filled(out)
    return out


def test_pack_ships_code_ledger_preview_and_hash_but_no_png(packed):
    from atelier.method import provenance
    files = sorted(p.relative_to(packed).as_posix() for p in packed.rglob("*") if p.is_file())
    assert files == ["ENTRY.json", "ENV.txt", "check.json",
                     "trude/draw.py", "trude/picture.jpg", "trude/picture.passes.json", "trude/pixels.sha256",
                     "zoe/draw.py", "zoe/picture.jpg", "zoe/picture.passes.json", "zoe/pixels.sha256"]
    want = provenance.pixel_hash(packed.parents[1] / "run" / "zoe" / "picture.png")
    assert (packed / "zoe" / "pixels.sha256").read_text().strip() == want


def test_pack_leaves_out_cities_that_did_not_pass(tmp_path):
    run = _painted_run(tmp_path)
    (run / "check.json").write_text(json.dumps({"zoe": "pass", "trude": "mismatch"}))
    out = tmp_path / "s" / "example-2"
    sub.main(["pack", "--run", str(run), "--out", str(out)])
    assert (out / "zoe").is_dir() and not (out / "trude").exists()


def test_filled_entry_validates(packed):
    report = sub.validate_dir(packed)
    assert report["problems"] == []
    assert report["cities"] == ["trude", "zoe"]


def test_unfilled_template_does_not_validate(tmp_path):
    run = _painted_run(tmp_path)
    out = tmp_path / "s" / "example-2"
    sub.main(["pack", "--run", str(run), "--out", str(out)])
    problems = sub.validate_dir(out)["problems"]
    assert any("division" in p for p in problems)
    assert any("licence" in p for p in problems)


@pytest.mark.parametrize("changes, words", [
    ({"division": "text-only", "image_generator": {"used": True, "tools": ["x"], "how": "y"}}, "enhanced"),
    ({"division": "enhanced"}, "enhanced"),
    ({"label": "someone-else"}, "folder name"),
    ({"licence": {"pictures_cc_by_4_0": True, "code_mit": False}}, "licence"),
    ({"painted": "yesterday"}, "date"),
    ({"surprise": 1}, "unknown fields"),
])
def test_entry_sheet_problems(packed, changes, words):
    _filled(packed, **changes)
    problems = sub.validate_dir(packed)["problems"]
    assert any(words in p for p in problems), problems


def _log_generation(city_dir: Path, data=b"generated", sha=None):
    import hashlib
    (city_dir / "gen").mkdir(exist_ok=True)
    (city_dir / "gen" / "base.png").write_bytes(data)
    (city_dir / "generations.json").write_text(json.dumps({"class": "E2", "generations": [
        {"model": "some-image-model", "prompt": "a base", "used": True,
         "output": {"file": "gen/base.png", "sha256": sha or hashlib.sha256(data).hexdigest()}}]}))


def _enhanced(packed):
    _filled(packed, division="enhanced", image_generator={"used": True, "tools": ["gen"], "how": "base"})
    for city in ("zoe", "trude"):
        _log_generation(packed / city)


def test_generator_entry_goes_in_enhanced_division(packed):
    _enhanced(packed)
    report = sub.validate_dir(packed)
    assert report["ok"], report["problems"]
    assert report["enhanced_cities"] == ["trude", "zoe"]


def test_generator_files_in_a_pure_entry_are_refused(packed):
    _log_generation(packed / "zoe")
    assert any("enhanced division" in p for p in sub.validate_dir(packed)["problems"])


def test_generator_files_must_match_the_log(packed):
    _enhanced(packed)
    _log_generation(packed / "zoe", sha="0" * 64)
    (packed / "trude" / "gen" / "extra.png").write_bytes(b"x")
    problems = sub.validate_dir(packed)["problems"]
    assert any("hash differs" in p for p in problems)
    assert any("extra.png: not in generations.json" in p for p in problems)


def test_enhanced_cities_may_read_images_but_not_the_network(packed):
    _enhanced(packed)
    (packed / "zoe" / "underpaint.py").write_text("from PIL import Image\nImage.open('gen/base.png')\n")
    assert sub.validate_dir(packed)["ok"]
    (packed / "zoe" / "fetch.py").write_text("import urllib.request\n")
    assert not sub.validate_dir(packed)["ok"]


def test_rerun_hands_enhanced_entries_to_the_enhanced_check(packed):
    _enhanced(packed)
    assert sub.main(["rerun", str(packed)]) == 2


@pytest.mark.parametrize("rel, data", [
    ("zoe/picture.png", b"x"),          # no PNGs: the hash stands in for them
    ("zoe/run.sh", b"curl evil"),
    ("payload.bin", b"x"),
    ("not-a-city/draw.py", b"x = 1\n"),
    ("zoe/.hidden.py", b"x = 1\n"),
    ("zoe/test_evil.py", b"x = 1\n"),       # pytest would collect these from anywhere
    ("zoe/conftest.py", b"x = 1\n"),
    ("zoe/lib/helper_test.py", b"x = 1\n"),
])
def test_files_outside_the_allowed_list_are_refused(packed, rel, data):
    (packed / rel).parent.mkdir(parents=True, exist_ok=True)
    (packed / rel).write_bytes(data)
    assert not sub.validate_dir(packed)["ok"]


def test_links_are_refused(packed):
    (packed / "zoe" / "helper.py").symlink_to(packed / "trude" / "draw.py")
    assert any("links" in p for p in sub.validate_dir(packed)["problems"])


@pytest.mark.parametrize("source, flag", [
    ("import urllib.request\n", "network"),
    ("import socket\n", "network"),
    ("from PIL import Image\nImage.open('ref.jpg')\n", "image_reads"),
    ("import atelier\n", "kit"),
])
def test_scan_flags_code_that_does_more_than_paint(packed, source, flag):
    (packed / "zoe" / "extra.py").write_text(source)
    report = sub.validate_dir(packed)
    assert flag in report["flagged"].get("zoe/extra.py", {}), report["flagged"]
    assert not report["ok"]


def test_env_must_name_versions(packed):
    (packed / "ENV.txt").write_text("python 3.12.1\nnumpy latest\npillow 11.0.0\n")
    problems = sub.validate_dir(packed)["problems"]
    assert any("numpy" in p for p in problems)
    assert any("scipy" in p for p in problems)


def test_taken_painter_label_is_refused(tmp_path):
    run = _painted_run(tmp_path)
    out = tmp_path / "s" / "fable"
    sub.main(["pack", "--run", str(run), "--out", str(out)])
    _filled(out)
    assert any("already" in p for p in sub.validate_dir(out)["problems"])


def test_oversized_preview_is_refused(packed):
    Image.new("RGB", (2400, 1600), "white").save(packed / "zoe" / "picture.jpg", quality=90)
    assert any("1600" in p for p in sub.validate_dir(packed)["problems"])


def test_sheet_shows_every_preview(packed, tmp_path):
    out = tmp_path / "sheet.jpg"
    assert sub.main(["sheet", str(packed), "--out", str(out)]) == 0
    with Image.open(out) as im:
        assert im.width == 7 * 320


def test_rerun_reproduces_a_packed_entry(packed, tmp_path):
    report_path = tmp_path / "rerun.json"
    assert sub.main(["rerun", str(packed), "--json", str(report_path)]) == 0
    report = json.loads(report_path.read_text())
    assert report["passed"] == 2
    assert report["cities"]["zoe"]["verdict"] == "pass"


def test_rerun_catches_a_recorded_hash_the_code_does_not_make(packed, tmp_path):
    (packed / "zoe" / "pixels.sha256").write_text("0" * 64 + "\n")
    report_path = tmp_path / "rerun.json"
    assert sub.main(["rerun", str(packed), "--json", str(report_path)]) == 1
    assert json.loads(report_path.read_text())["cities"]["zoe"]["verdict"] == "mismatch"


def test_rerun_catches_a_ledger_the_code_does_not_write(packed, tmp_path):
    (packed / "zoe" / "picture.passes.json").write_text(json.dumps(
        {"picture_seed": 1, "passes": [{"name": "ink", "seed": 17, "digest": "other"}]}))
    report_path = tmp_path / "rerun.json"
    sub.main(["rerun", str(packed), "--json", str(report_path)])
    city = json.loads(report_path.read_text())["cities"]["zoe"]
    assert city["verdict"] == "mismatch" and city["first_differing_pass"] == "ink"


def test_rerun_runs_nothing_when_invalid(packed, tmp_path):
    marker = tmp_path / "ran"
    (packed / "zoe" / "draw.py").write_text(f"import socket\nopen({str(marker)!r}, 'w')\n")
    assert sub.main(["rerun", str(packed)]) == 1
    assert not marker.exists()


@pytest.mark.parametrize("source", [
    "m = __import__('soc' + 'ket')\n",
    "exec('import socket')\n",
    "import importlib\n",
    "x = ().__class__.__mro__\n",
    "f = (1).__class__.__base__\n",
    "import subprocess\n",
    "import os\nos.system('true')\n",
])
def test_code_that_builds_imports_at_run_time_is_refused(packed, source):
    (packed / "zoe" / "draw.py").write_text(source)
    report = sub.validate_dir(packed)
    assert "dynamic" in report["flagged"]["zoe/draw.py"], report["flagged"]


def test_ordinary_painting_code_is_not_dynamic():
    src = (b"import argparse\nimport numpy as np\nclass P:\n    def __init__(self):\n        self.x = 1\n"
           b"        print(type(self).__name__, self.__class__.__name__)\n"
           b"import re\nr = re.compile('x')\na = argparse.Namespace(k=1)\nv = getattr(a, 'k')\nif __name__ == '__main__':\n    np.zeros(3)\n")
    assert sub.dynamic_names(src) == []
