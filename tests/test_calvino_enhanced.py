"""The enhanced division's check: logged files, clean rerun, and the E1/E3 boundaries."""
import hashlib
import json
import subprocess
import sys

import pytest
from PIL import Image

from atelier.bench import enhanced

DRAW = '''
import argparse, json
from PIL import Image
ap = argparse.ArgumentParser()
ap.add_argument("--seed", action="append", default=[])
ap.add_argument("--set", action="append", default=[])
ap.add_argument("--through")
ap.add_argument("--out", default="picture.png")
a = ap.parse_args()
layer = Image.new("RGB", (8, 6), (10, 20, 30))
if a.through == "layer":
    layer.save(a.out)
else:
    {body}
from pathlib import Path
Path(a.out).with_suffix(".passes.json").write_text(json.dumps(
    {{"picture_seed": 1, "passes": [{{"name": "plan", "seed": 3}}]}}))
'''

READS = 'Image.open("gen/out.png").convert("RGB").save(a.out)'
IGNORES = 'layer.save(a.out)'


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _city(tmp_path, cls, body, layer_through=None):
    d = tmp_path / "entry" / "zoe"
    (d / "gen").mkdir(parents=True)
    (d / "draw.py").write_text(DRAW.format(body=body))
    Image.new("RGB", (8, 6), (200, 100, 50)).save(d / "gen" / "out.png")
    inputs = []
    if cls == "E3":
        Image.new("RGB", (8, 6), (10, 20, 30)).save(d / "gen" / "layer.png")
        inputs = [{"file": "layer.png", "sha256": _sha(d / "gen" / "layer.png"), "kept_as": "gen/layer.png"}]
    log = {"class": cls, "generations": [{"output": {"file": "gen/out.png", "sha256": _sha(d / "gen" / "out.png")},
                                          "inputs": inputs}]}
    if layer_through:
        log["layer_through"] = layer_through
    (d / "generations.json").write_text(json.dumps(log))
    subprocess.run([sys.executable, "draw.py"], cwd=d, check=True)
    return d


def test_e2_passes_and_an_edited_generated_file_fails(tmp_path):
    d = _city(tmp_path, "E2", READS)
    assert enhanced.check_city(d)["verdict"] == "pass"
    Image.new("RGB", (8, 6), (0, 0, 0)).save(d / "gen" / "out.png")
    assert enhanced.check_city(d)["verdict"] == "log mismatch"


def test_e1_script_may_not_read_its_guides(tmp_path):
    assert enhanced.check_city(_city(tmp_path, "E1", READS))["verdict"] == "E1 script reads an image"


def test_e1_looking_only_passes(tmp_path):
    assert enhanced.check_city(_city(tmp_path, "E1", IGNORES))["verdict"] == "pass"


def test_e3_layer_must_be_what_the_script_paints(tmp_path):
    d = _city(tmp_path, "E3", READS, layer_through="layer")
    assert enhanced.check_city(d)["verdict"] == "pass"
    # a layer the script did not paint, logged as sent, is caught
    Image.new("RGB", (8, 6), (99, 99, 99)).save(d / "gen" / "layer.png")
    log = json.loads((d / "generations.json").read_text())
    log["generations"][0]["inputs"][0]["sha256"] = _sha(d / "gen" / "layer.png")
    (d / "generations.json").write_text(json.dumps(log))
    assert enhanced.check_city(d)["verdict"] == "E3 layer mismatch"


def test_sheet_refuses_an_entry_without_logs(tmp_path):
    d = tmp_path / "pure" / "zoe"
    d.mkdir(parents=True)
    Image.new("RGB", (8, 6)).save(d / "picture.png")
    with pytest.raises(SystemExit):
        enhanced.main(["sheet", str(tmp_path / "s.jpg"), "--entry", f"x={tmp_path / 'pure'}",
                       "--entry", f"y={tmp_path / 'pure'}"])
