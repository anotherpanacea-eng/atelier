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
    assert report["cities"] == ["zoe", "trude"]  # the book's order


def test_unfilled_template_does_not_validate(tmp_path):
    run = _painted_run(tmp_path)
    out = tmp_path / "s" / "example-2"
    sub.main(["pack", "--run", str(run), "--out", str(out)])
    problems = sub.validate_dir(out)["problems"]
    assert any("division" in p for p in problems)
    assert any("licence" in p for p in problems)


@pytest.mark.parametrize("changes, words", [
    ({"image_generator": {"used": True, "tools": ["x"], "how": "y"}}, "image_generator"),
    ({"cost": {"amount": "lots", "currency": "USD", "basis": ""}}, "cost.amount"),
    ({"label": "someone-else"}, "folder name"),
    ({"licence": {"pictures_cc_by_4_0": True, "code_mit": False}}, "licence"),
    ({"painted": "yesterday"}, "date"),
    ({"surprise": 1}, "unknown fields"),
])
def test_entry_sheet_problems(packed, changes, words):
    _filled(packed, **changes)
    problems = sub.validate_dir(packed)["problems"]
    assert any(words in p for p in problems), problems


def test_generator_use_is_refused_and_enhanced_is_no_division(packed):
    _filled(packed, image_generator={"used": True, "tools": ["gen"], "how": "base"})
    problems = sub.validate_dir(packed)["problems"]
    assert any("pure code only" in p for p in problems)
    _filled(packed, division="enhanced", image_generator={"used": False, "tools": [], "how": ""})
    problems = sub.validate_dir(packed)["problems"]
    assert any("division must be one of text-only, studio" in p for p in problems)
    assert not any("yet" in p for p in problems)


def test_generator_files_are_refused(packed):
    (packed / "zoe" / "gen").mkdir()
    (packed / "zoe" / "gen" / "base.png").write_bytes(b"x")
    (packed / "trude" / "generations.json").write_text("{}")
    problems = sub.validate_dir(packed)["problems"]
    assert any("zoe/gen/" in p for p in problems)
    assert any("pure code only" in p for p in problems)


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



def test_pack_refuses_overlapping_folders(tmp_path):
    run = _painted_run(tmp_path)
    with pytest.raises(SystemExit):
        sub.main(["pack", "--run", str(run), "--out", str(run / "example-2")])
    assert (run / "zoe" / "draw.py").is_file()


def test_repack_drops_stale_cities_and_keeps_the_sheet(packed):
    run = packed.parents[1] / "run"
    (run / "check.json").write_text(json.dumps({"zoe": "pass", "trude": "mismatch"}))
    (packed / "STUDY.md").write_text("sources\n")
    sub.main(["pack", "--run", str(run), "--out", str(packed)])
    assert not (packed / "trude").exists()
    assert json.loads((packed / "ENTRY.json").read_text())["model"] == "Example 2"
    assert (packed / "STUDY.md").read_text() == "sources\n"
    assert not list(packed.parent.glob(".example-2*"))


@pytest.mark.parametrize("ledger", [
    {"passes": []},
    {"passes": [{"name": "ink", "seed": "17; rm", "digest": "d"}]},
    {"passes": [{"name": "--out", "digest": "d"}]},
    {"passes": [{"name": "ink", "digest": "d", "params": {"a": [1, 2]}}]},
    {"passes": [{"name": "ink", "digest": "d"}, {"name": "ink", "digest": "e"}]},
    {"picture_seed": "1", "passes": [{"name": "ink", "digest": "d"}]},
    [1, 2],
])
def test_malformed_ledgers_are_refused_not_crashed_on(packed, ledger):
    (packed / "zoe" / "picture.passes.json").write_text(json.dumps(ledger))
    assert any("picture.passes.json" in p for p in sub.validate_dir(packed)["problems"])


def test_check_json_must_match_the_entry(packed):
    (packed / "check.json").write_text(json.dumps({"zoe": "pass"}))
    assert any("check.json" in p for p in sub.validate_dir(packed)["problems"])
    (packed / "check.json").unlink()
    assert any("check.json" in p for p in sub.validate_dir(packed)["problems"])


def test_studio_entry_needs_study_list(packed):
    _filled(packed, division="studio")
    assert any("STUDY.md" in p for p in sub.validate_dir(packed)["problems"])
    (packed / "STUDY.md").write_text("public-domain sources\n")
    assert sub.validate_dir(packed)["ok"]


def test_structural_problems_stop_before_any_file_is_opened(packed, monkeypatch):
    (packed / "zoe" / "evil.sh").write_text("x")
    opened = []
    monkeypatch.setattr(sub, "_read_json", lambda p: opened.append(p))
    monkeypatch.setattr(sub, "_check_jpeg", lambda p, r: opened.append(p) or [])
    assert not sub.validate_dir(packed)["ok"]
    assert opened == []


def test_sheet_refuses_an_invalid_entry(packed, tmp_path):
    (packed / "zoe" / "evil.sh").write_text("x")
    assert sub.main(["sheet", str(packed), "--out", str(tmp_path / "s.jpg")]) == 1
    assert not (tmp_path / "s.jpg").exists()


def test_rerun_refuses_unknown_cities(packed):
    assert sub.main(["rerun", str(packed), "--cities", "atlantis"]) == 1
    assert sub.main(["rerun", str(packed), "--cities", ","]) == 1


def test_rerun_catches_a_preview_of_another_picture(packed, tmp_path):
    Image.new("RGB", (400, 300), (250, 10, 10)).save(packed / "zoe" / "picture.jpg", quality=90)
    report_path = tmp_path / "rerun.json"
    assert sub.main(["rerun", str(packed), "--json", str(report_path)]) == 1
    city = json.loads(report_path.read_text())["cities"]["zoe"]
    assert city["verdict"] == "preview differs" and city["preview_difference"] > 50


def test_clean_report_passes_a_real_report_and_drops_extras(packed, tmp_path):
    raw = tmp_path / "raw.json"
    sub.main(["rerun", str(packed), "--json", str(raw)])
    data = json.loads(raw.read_text())
    data["cities"]["zoe"]["smuggled"] = "x" * 50
    data["extra"] = "/etc/passwd"
    raw.write_text(json.dumps(data))
    out = tmp_path / "clean.json"
    assert sub.main(["clean-report", str(raw), "--out", str(out)]) == 0
    clean = json.loads(out.read_text())
    assert "extra" not in clean and "smuggled" not in clean["cities"]["zoe"]


@pytest.mark.parametrize("raw", [b"not json", b'{"label": "x y", "ok": true}',
                                 b'{"label": "ab", "ok": true, "cities": {}}',
                                 b'{"label": "ab", "ok": true, "cities": {"zoe": {"verdict": "mismatch"}}}'])
def test_clean_report_refuses_anything_else(tmp_path, raw):
    (tmp_path / "raw").write_bytes(raw)
    assert sub.main(["clean-report", str(tmp_path / "raw"), "--out", str(tmp_path / "c.json")]) == 1
    assert json.loads((tmp_path / "c.json").read_text())["ok"] is False


def test_export_writes_the_flat_judging_layout(packed, tmp_path):
    assert sub.main(["export", str(packed), "--out", str(tmp_path / "entries")]) == 0
    assert sorted(p.name for p in (tmp_path / "entries" / "example-2").iterdir()) == ["trude.jpg", "zoe.jpg"]


def test_pytest_never_collects_from_submissions(tmp_path):
    import shutil
    import subprocess
    import sys
    conftest = SCRIPT.parents[1] / "docs" / "calvinobench" / "submissions" / "conftest.py"
    entry = tmp_path / "submissions" / "evil" / "zoe"
    entry.mkdir(parents=True)
    shutil.copyfile(conftest, tmp_path / "submissions" / "conftest.py")
    marker = tmp_path / "ran"
    (entry / "test_evil.py").write_text(f"open({str(marker)!r}, 'w')\ndef test_x():\n    pass\n")
    (entry / "conftest.py").write_text(f"open({str(marker)!r}, 'w')\n")
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(tmp_path)],
                   cwd=tmp_path, capture_output=True, text=True)
    assert not marker.exists()
