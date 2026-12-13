import importlib.util
import json
from pathlib import Path

import pytest
from PIL import Image

from atelier.bench import calvino

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "calvino_agentic.py"


def _load_mod():
    spec = importlib.util.spec_from_file_location("calvino_agentic", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


agentic = _load_mod()


def _write_passing_city(city_dir: Path, color=(60, 40, 20), digest="same"):
    city_dir.mkdir(parents=True, exist_ok=True)
    (city_dir / "draw.py").write_text(
        f"""import argparse
from pathlib import Path
from PIL import Image

p = argparse.ArgumentParser()
p.add_argument("--out", default="picture.png")
p.add_argument("--seed", action="append", default=[])
p.add_argument("--set", action="append", default=[])
p.add_argument("--through")
args = p.parse_args()
out = Path(args.out)
Image.new("RGB", (2000, 1200), {color!r}).save(out)
out.with_suffix(".passes.json").write_text(
    '{{"picture_seed": 1, "passes": [{{"name": "ink", "seed": 17, "digest": "{digest}"}}]}}',
    encoding="utf-8",
)
""",
        encoding="utf-8",
    )
    Image.new("RGB", (2000, 1200), color).save(city_dir / "picture.png")
    (city_dir / "picture.passes.json").write_text(
        json.dumps({"picture_seed": 1, "passes": [{"name": "ink", "seed": 17, "digest": digest}]}),
        encoding="utf-8",
    )
    (city_dir / "NOTES.md").write_text("ok\n", encoding="utf-8")


def test_setup_writes_kit_and_exact_packet(tmp_path):
    rc = agentic.main(["setup", "--label", "agy-test", "--root", str(tmp_path), "--cities", " zoe, trude , zoe "])
    assert rc == 0
    run = tmp_path / "agy-test"
    assert (run / "AGENTS.md").is_file()
    assert (run / "look").is_dir()
    assert '"agy-test"' in (run / "PROMPT.md").read_text(encoding="utf-8")
    assert "{LABEL}" not in (run / "PROMPT.md").read_text(encoding="utf-8")
    assert (run / "QUEUE.md").read_text(encoding="utf-8") == "# Cities to paint, in this order\n\n- [ ] zoe\n- [ ] trude\n"
    expected_zoe = calvino.packet(calvino.brief_path("zoe").read_text(encoding="utf-8"))
    assert (run / "zoe" / "PACKET.md").read_text(encoding="utf-8") == expected_zoe


def test_setup_preserves_painted_cities_and_ticks_queue(tmp_path):
    agentic.main(["setup", "--label", "agy-test", "--root", str(tmp_path), "--cities", "zoe,trude"])
    run = tmp_path / "agy-test"
    _write_passing_city(run / "zoe")
    (run / "zoe" / "PACKET.md").write_text("sentinel", encoding="utf-8")

    agentic.main(["setup", "--label", "agy-test", "--root", str(tmp_path), "--cities", "zoe,trude"])
    assert (run / "zoe" / "PACKET.md").read_text(encoding="utf-8") == "sentinel"
    assert (run / "QUEUE.md").read_text(encoding="utf-8") == "# Cities to paint, in this order\n\n- [x] zoe\n- [ ] trude\n"


@pytest.mark.parametrize("bad_label", ["", ".", "..", "../escape", "a/b", "a b"])
def test_setup_rejects_unsafe_labels(tmp_path, bad_label):
    with pytest.raises(SystemExit):
        agentic.main(["setup", "--label", bad_label, "--root", str(tmp_path), "--cities", "zoe"])


def test_setup_rejects_unknown_city(tmp_path):
    with pytest.raises(SystemExit):
        agentic.main(["setup", "--label", "agy-test", "--root", str(tmp_path), "--cities", "atlantis"])


def test_status_reports_missing_files_and_rejects_missing_run(tmp_path, capsys):
    with pytest.raises(SystemExit):
        agentic.main(["status", "--run", str(tmp_path / "nope")])

    agentic.main(["setup", "--label", "agy-test", "--root", str(tmp_path), "--cities", "zoe,trude,hypatia"])
    run = tmp_path / "agy-test"
    _write_passing_city(run / "zoe")
    (run / "trude" / "NOTES.md").write_text("failed\n", encoding="utf-8")
    capsys.readouterr()

    assert agentic.main(["status", "--run", str(run)]) == 0
    out = capsys.readouterr().out
    assert "1/3 cities finished" in out
    assert "todo: trude (missing draw.py, picture.png)" in out
    assert "todo: hypatia\n" in out


def test_collect_with_no_finished_cities_does_not_check_all_55(tmp_path, capsys):
    agentic.main(["setup", "--label", "agy-test", "--root", str(tmp_path), "--cities", "zoe,trude"])
    run = tmp_path / "agy-test"
    capsys.readouterr()

    rc = agentic.main(["collect", "--run", str(run)])
    assert rc == 1
    assert json.loads((run / "check.json").read_text(encoding="utf-8")) == {}
    assert "0/0 pass" in capsys.readouterr().out


def test_collect_writes_jpg_removes_stale_and_merges_subset(tmp_path, capsys):
    agentic.main(["setup", "--label", "agy-test", "--root", str(tmp_path), "--cities", "zoe,trude"])
    run = tmp_path / "agy-test"
    _write_passing_city(run / "zoe", color=(60, 40, 20))
    _write_passing_city(run / "trude", color=(20, 40, 60))

    assert agentic.main(["collect", "--run", str(run)]) == 0
    jpg = run / "entries" / "agy-test" / "zoe.jpg"
    assert jpg.is_file()
    with Image.open(jpg) as im:
        assert max(im.size) == 1600
    assert json.loads((run / "check.json").read_text(encoding="utf-8")) == {"trude": "pass", "zoe": "pass"}

    # Break zoe's ledger and re-collect only zoe: stale JPG removed, trude verdict preserved.
    (run / "zoe" / "picture.passes.json").write_text(
        json.dumps({"picture_seed": 1, "passes": [{"name": "ink", "seed": 17, "digest": "wrong"}]}),
        encoding="utf-8",
    )
    assert agentic.main(["collect", "--run", str(run), "--cities", "zoe"]) == 1
    assert not jpg.exists()
    assert (run / "entries" / "agy-test" / "trude.jpg").is_file()
    assert json.loads((run / "check.json").read_text(encoding="utf-8")) == {"trude": "pass", "zoe": "mismatch"}
