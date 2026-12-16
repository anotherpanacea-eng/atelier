"""The enhanced division's check: logged files, clean rerun, the E1/E3 boundaries, and the gates
that keep enhanced pictures off the pure board."""
import hashlib
import json
import subprocess
import sys

import pytest
from pathlib import Path
from PIL import Image

from atelier.bench import calvino, enhanced

DRAW = '''
import argparse, json
from PIL import Image
{imports}
ap = argparse.ArgumentParser()
ap.add_argument("--seed", action="append", default=[])
ap.add_argument("--set", action="append", default=[])
ap.add_argument("--through")
ap.add_argument("--out", default="picture.png")
a = ap.parse_args()
layer = Image.new("RGB", (8, 6), (10, 20, 30))
if a.through == "layer":
    {layer}
else:
    {body}
from pathlib import Path
Path(a.out).with_suffix(".passes.json").write_text(json.dumps(
    {{"picture_seed": 1, "passes": [{{"name": "plan", "seed": 3, "digest": "abc"}}]}}))
'''

READS = 'Image.open("gen/out.png").convert("RGB").save(a.out)'
IGNORES = 'layer.save(a.out)'
PAINT_LAYER = 'layer.save(a.out)'


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _log(d, cls, calls, **extra):
    (d / "generations.json").write_text(json.dumps({"class": cls, "generations": calls, **extra}))


def _city(tmp_path, cls, body, layer=PAINT_LAYER, imports="", layer_through=None, helpers=None,
          kept=None, out=None):
    d = tmp_path / "entry" / "zoe"
    (d / "gen").mkdir(parents=True)
    (d / "draw.py").write_text(DRAW.format(body=body, layer=layer, imports=imports))
    for name, text in (helpers or {}).items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text)
    (out or Image.new("RGB", (8, 6), (200, 100, 50))).save(d / "gen" / "out.png")
    inputs = []
    if cls == "E3":
        Image.new("RGB", (8, 6), (10, 20, 30)).save(d / "gen" / "layer.png")
        inputs = [{"file": "layer.png", "sha256": _sha(d / "gen" / "layer.png"), "kept_as": "gen/layer.png"}]
    for name in kept or []:     # an input sent to the generator and kept beside its output
        Image.new("RGB", (8, 6), (5, 5, 5)).save(d / name)
        inputs.append({"file": Path(name).name, "sha256": _sha(d / name), "kept_as": name})
    extra = {"layer_through": layer_through} if layer_through else {}
    _log(d, cls, [{"output": {"file": "gen/out.png", "sha256": _sha(d / "gen" / "out.png")},
                   "inputs": inputs}], **extra)
    subprocess.run([sys.executable, "draw.py"], cwd=d, check=True)
    return d


def _verdict(d, **kw):
    return enhanced.check_city(d, **kw)["verdict"]


# ---------------------------------------------------------------- E2

def test_e2_passes_and_an_edited_generated_file_fails(tmp_path):
    d = _city(tmp_path, "E2", READS)
    assert _verdict(d) == "pass"
    Image.new("RGB", (8, 6), (0, 0, 0)).save(d / "gen" / "out.png")
    assert _verdict(d) == "log mismatch"


def test_e2_may_not_reach_the_network(tmp_path):
    assert _verdict(_city(tmp_path, "E2", READS, imports="import socket")) == "flagged"


def test_a_tampered_ledger_digest_fails(tmp_path):
    d = _city(tmp_path, "E2", READS)
    led = json.loads((d / "picture.passes.json").read_text())
    led["passes"][0]["digest"] = "edited"
    (d / "picture.passes.json").write_text(json.dumps(led))
    assert _verdict(d) == "mismatch"


def test_files_of_unused_calls_stay_out_of_the_rerun(tmp_path):
    d = _city(tmp_path, "E2", READS)
    log = json.loads((d / "generations.json").read_text())
    log["generations"][0]["used"] = False
    log["generations"].append({"output": {"file": "gen/other.png", "sha256": "0" * 64}, "inputs": []})
    Image.new("RGB", (8, 6)).save(d / "gen" / "other.png")
    log["generations"][1]["output"]["sha256"] = _sha(d / "gen" / "other.png")
    (d / "generations.json").write_text(json.dumps(log))
    assert _verdict(d) == "rerun failed"     # the script reads gen/out.png, now unused


def test_engine_packages_are_copied_and_stderr_is_kept(tmp_path):
    body = 'from engine.paint import go; go(a.out)'
    helper = 'from PIL import Image\ndef go(out):\n    Image.open("gen/out.png").save(out)\n'
    d = _city(tmp_path, "E2", body, helpers={"engine/__init__.py": "", "engine/paint.py": helper})
    assert _verdict(d) == "pass"
    (d / "engine" / "paint.py").write_text("def go(out):\n    raise RuntimeError('broken brush')\n")
    r = enhanced.check_city(d)
    assert r["verdict"] == "rerun failed" and "broken brush" in r["problems"][0]


def test_a_slow_rerun_is_reported_not_raised(tmp_path):
    d = _city(tmp_path, "E2", READS)
    (d / "draw.py").write_text("import time\ntime.sleep(5)\n")
    assert _verdict(d, timeout=1) == "rerun failed"


@pytest.mark.parametrize("log", [
    [],                                                                    # a list, not an object
    {"class": "E2", "generations": [{"inputs": []}]},                      # a used call, no output
    {"class": "E2", "generations": [{"output": {"file": "gen/out.png"}}]},  # no sha256
    {"class": "E2", "generations": [{"output": {"file": "../out.png", "sha256": "0" * 64}}]},
    {"class": "E2", "generations": [{"output": {"file": "gen/out.png", "sha256": "0" * 64}},
                                    {"output": {"file": "gen/out.png", "sha256": "1" * 64}}]},
])
def test_malformed_logs_are_refused(tmp_path, log):
    d = _city(tmp_path, "E2", READS)
    (d / "generations.json").write_text(json.dumps(log))
    assert _verdict(d) == "no log"


@pytest.mark.parametrize("body", [IGNORES, 'Image.open("gen/out.png").load(); layer.save(a.out)'])
def test_e2_must_need_its_generated_pixels(tmp_path, body):
    # ignoring the generated file, or opening it and throwing its pixels away, both fail
    assert _verdict(_city(tmp_path, "E2", body)) == "generated files unused"


EDGES = ('from PIL import ImageChops\n'
         '    g = Image.open("gen/out.png").convert("L")\n'
         '    ImageChops.difference(g, ImageChops.offset(g, 1, 0)).save(a.out)')


def _step():
    """A left-right step at x=3 of 8: inverting keeps its edges, mirroring moves them."""
    im = Image.new("RGB", (8, 6), (20, 20, 20))
    im.paste((230, 230, 230), (3, 0, 8, 6))
    return im


def test_e2_edge_tracing_counts_as_using_the_generated_pixels(tmp_path):
    # neighbour differences survive colour inversion, so the mirror must show the dependence
    assert _verdict(_city(tmp_path, "E2", EDGES, out=_step())) == "pass"


def test_e2_perturbation_keeps_mode_and_alpha(tmp_path):
    src = tmp_path / "a.png"
    im = Image.new("RGBA", (8, 6), (200, 100, 50, 0))
    im.paste((10, 10, 10, 255), (0, 0, 3, 6))
    im.save(src)
    import io
    for how in ("invert", "mirror"):
        out = Image.open(io.BytesIO(enhanced._perturbed(src, how)))
        assert out.mode == "RGBA" and out.size == (8, 6)
        assert sorted(out.getchannel("A").getdata()) == sorted(im.getchannel("A").getdata())
        assert out.tobytes() != im.tobytes()


def test_e2_reading_only_a_kept_input_fails(tmp_path):
    d = _city(tmp_path, "E2", 'Image.open("gen/in.png").convert("RGB").save(a.out)', kept=["gen/in.png"])
    assert _verdict(d) == "generated files unused"


def test_a_malformed_ledger_is_a_verdict_and_the_old_spelling_replays(tmp_path):
    d = _city(tmp_path, "E2", READS)
    (d / "picture.passes.json").rename(d / "picture.png.passes.json")
    assert _verdict(d) == "pass"
    (d / "picture.png.passes.json").write_text(json.dumps({"picture_seed": 1, "passes": [{"name": "p", "params": [1]}]}))
    assert _verdict(d) == "no ledger"


def test_a_missing_ledger_is_reported(tmp_path):
    d = _city(tmp_path, "E2", READS)
    (d / "picture.passes.json").unlink()
    assert _verdict(d) == "no ledger"


# ---------------------------------------------------------------- E1

def test_e1_script_may_not_read_its_guides(tmp_path):
    assert _verdict(_city(tmp_path, "E1", READS)) == "E1 script reads an image"


def test_e1_helper_modules_and_aliases_are_scanned(tmp_path):
    helper = 'from PIL import Image\ndef peek():\n    return Image.open("gen/out.png")\n'
    d = _city(tmp_path, "E1", IGNORES, helpers={"helper.py": helper})
    assert _verdict(d) == "E1 script reads an image"
    d2 = _city(tmp_path / "b", "E1", 'opener = Image.open; opener("gen/out.png").save(a.out)')
    assert _verdict(d2) == "E1 script reads an image"


def test_e1_looking_only_passes(tmp_path):
    assert _verdict(_city(tmp_path, "E1", IGNORES)) == "pass"


# ---------------------------------------------------------------- E3

def test_e3_layer_must_be_what_the_script_paints(tmp_path):
    d = _city(tmp_path, "E3", READS, layer_through="layer")
    assert _verdict(d) == "pass"
    Image.new("RGB", (8, 6), (99, 99, 99)).save(d / "gen" / "layer.png")
    log = json.loads((d / "generations.json").read_text())
    log["generations"][0]["inputs"][0]["sha256"] = _sha(d / "gen" / "layer.png")
    (d / "generations.json").write_text(json.dumps(log))
    assert _verdict(d) == "E3 layer mismatch"


def test_e3_layer_may_not_read_itself_back(tmp_path):
    copy_back = 'Image.open("gen/layer.png").save(a.out)'
    d = _city(tmp_path, "E3", READS, layer=copy_back, layer_through="layer")
    assert _verdict(d) == "E3 layer mismatch"


@pytest.mark.parametrize("body", [IGNORES, 'Image.new("RGB", (8, 6), (1, 2, 3)).save(a.out)'])
def test_e3_picture_must_be_the_placed_finish(tmp_path, body):
    # the unchanged layer, or any picture other than the generator's output, fails
    d = _city(tmp_path, "E3", body, layer_through="layer")
    assert _verdict(d) == "E3 finish not placed"


def test_e3_unchanged_layer_fails_even_when_the_output_matches_it(tmp_path):
    d = _city(tmp_path, "E3", IGNORES, layer_through="layer")
    Image.new("RGB", (8, 6), (10, 20, 30)).save(d / "gen" / "out.png")   # the generator echoed the layer
    log = json.loads((d / "generations.json").read_text())
    log["generations"][0]["output"]["sha256"] = _sha(d / "gen" / "out.png")
    (d / "generations.json").write_text(json.dumps(log))
    assert _verdict(d) == "E3 finish not placed"


def test_e3_transparent_picture_fails(tmp_path):
    body = 'im = Image.open("gen/out.png").convert("RGBA"); im.putalpha(0); im.save(a.out)'
    assert _verdict(_city(tmp_path, "E3", body, layer_through="layer")) == "E3 finish not placed"


def test_e3_retry_keeps_one_layer(tmp_path):
    d = _city(tmp_path, "E3", READS, layer_through="layer")
    log = json.loads((d / "generations.json").read_text())
    failed = {"used": False, "inputs": log["generations"][0]["inputs"], "error": "timeout"}
    log["generations"].insert(0, failed)
    (d / "generations.json").write_text(json.dumps(log))
    assert _verdict(d) == "pass"


# ---------------------------------------------------------------- entries and boards

def test_a_requested_city_that_is_absent_is_missing(tmp_path):
    d = _city(tmp_path, "E2", READS)
    res = enhanced.check_entry(d.parent, ["zoe", "trude"])
    assert res["zoe"]["verdict"] == "pass" and res["trude"]["verdict"] == "missing"


def test_pure_check_sends_enhanced_folders_away(tmp_path):
    d = _city(tmp_path, "E1", IGNORES)
    assert calvino.check_entry(d.parent, ["zoe"])["zoe"] == "enhanced"


def _pic(root, slug, log=None):
    d = root / slug
    d.mkdir(parents=True)
    Image.new("RGB", (8, 6)).save(d / "picture.jpg")
    if log is not None:
        (d / "generations.json").write_text(json.dumps(log))
    return root


GOOD = {"class": "E2", "generations": [{"output": {"file": "gen/a.png", "sha256": "0" * 64}}]}


@pytest.mark.parametrize("argv", [
    lambda t: ["sheet", "--entry", f"x={_pic(t / 'a', 'zoe')}", "--entry", f"y={_pic(t / 'b', 'zoe', GOOD)}"],
    lambda t: ["sheet", "--entry", f"x={_pic(t / 'a', 'zoe', {})}", "--entry", f"y={_pic(t / 'b', 'zoe', GOOD)}"],
    lambda t: ["sheet", "--entry", f"x={_pic(t / 'a', 'zoe', GOOD)}", "--entry", f"x={_pic(t / 'b', 'zoe', GOOD)}"],
    lambda t: ["exhibition", "--enhanced", f"x={_pic(t / 'a', 'zoe', GOOD)}", "--pure", f"y={_pic(t / 'b', 'zoe', GOOD)}"],
])
def test_sheets_refuse_pictures_on_the_wrong_side(tmp_path, argv):
    cmd, *rest = argv(tmp_path)
    with pytest.raises(SystemExit, match="generations.json|twice|pure entry"):
        enhanced.main([cmd, str(tmp_path / "s.jpg"), *rest, "--city", "zoe"])


def test_exhibition_writes_a_sidecar_that_elo_refuses(tmp_path):
    enh, pure = _pic(tmp_path / "a", "zoe", GOOD), _pic(tmp_path / "b", "zoe")
    out = tmp_path / "ex.jpg"
    assert enhanced.main(["exhibition", str(out), "--enhanced", f"x={enh}", "--pure", f"y={pure}",
                          "--city", "zoe"]) == 0
    assert json.loads(out.with_suffix(".division.json").read_text())["division"] == "exhibition"
    with pytest.raises(SystemExit, match="exhibition"):
        calvino.read_key(out.with_suffix(".key.json"))


def test_pure_sheet_and_both_tallies_refuse_enhanced_work(tmp_path):
    enh, pure = _pic(tmp_path / "a", "zoe", GOOD), _pic(tmp_path / "b", "zoe")
    with pytest.raises(SystemExit, match="enhanced"):
        calvino.main(["sheet", str(tmp_path / "s.jpg"), "--entry", f"x={enh}", "--entry", f"y={pure}"])
    out = tmp_path / "ex.jpg"
    enhanced.main(["exhibition", str(out), "--enhanced", f"x={enh}", "--pure", f"y={pure}", "--city", "zoe"])
    votes = tmp_path / "v.json"
    votes.write_text(json.dumps({"judge": "owner", "kind": "human", "votes": {"zoe": "A"}}))
    key = str(out.with_suffix(".key.json"))
    for main, cmd in ((calvino.main, "tally"), (calvino.main, "elo"), (enhanced.main, "tally")):
        with pytest.raises(SystemExit, match="exhibition"):
            main([cmd, str(votes), key] if cmd == "tally" else [cmd, key, str(votes)])


def test_tally_reads_a_judging_page_key():
    key = {"walls": {"w01": {"A": "p1", "B": "p2", "board": "enhanced"},
                     "w02": {"A": "p2", "B": "p3", "board": "exhibition"}},
           "pics": {"p1": {"arm": "e2"}, "p2": {"arm": "e3"}, "p3": {"arm": "fable"}}}
    out = enhanced.tally({"votes": {"w01": "A", "w02": "tie"}}, key)
    assert out["enhanced"]["e2"] == {"won": 1, "lost": 0, "tied": 0}
    assert out["exhibition"]["fable"]["tied"] == 1
