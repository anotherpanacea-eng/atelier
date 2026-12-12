import json
import shutil
import subprocess

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from atelier.handoff import layers


def _write_layer(path, size, draw):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    draw(ImageDraw.Draw(im))
    im.save(path)


def test_depth_map_puts_nearer_layers_over_farther_ones(tmp_path):
    size = (40, 20)
    _write_layer(tmp_path / "back.png", size, lambda d: d.rectangle([0, 0, 39, 19], fill=(9, 9, 9, 255)))
    _write_layer(tmp_path / "front.png", size, lambda d: d.rectangle([20, 0, 39, 19], fill=(9, 9, 9, 255)))
    # Listed front first: the map must still order by depth, not by list order.
    spec = [{"name": "front", "depth": 2, "file": "front.png"}, {"name": "back", "depth": 0, "file": "back.png"}]
    depth = layers.depth_map(spec, tmp_path, *size)
    assert depth[10, 5] == 40   # back layer only: darkest grey, distinct from empty (0)
    assert depth[10, 30] == 255  # front layer covers it: lightest


def _font(px):
    try:
        return ImageFont.truetype("DejaVuSerif.ttf", px)
    except OSError:
        pytest.skip("DejaVu Serif not installed")


def _ground(d, w, h, textured=True):
    d.rectangle([0, 0, w, h], fill=(236, 226, 200, 255))
    if textured:   # something behind the type to register on: a border of marks
        rng = np.random.default_rng(3)
        for _ in range(160):
            x, y = rng.integers(0, w), rng.choice([rng.integers(0, 70), rng.integers(h - 70, h)])
            r = int(rng.integers(4, 12))
            d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(c) for c in rng.integers(60, 200, 3)) + (255,))


def _type(d, dx=0, dy=0, opaque=False):
    if opaque:
        d.rectangle([0, 0, 900, 600], fill=(236, 226, 200, 255))
    font = _font(110)
    d.text((60 + dx, 80 + dy), "Hold the", font=font, fill=(30, 40, 70, 255))
    d.text((60 + dx, 260 + dy), "Line Fast", font=font, fill=(30, 40, 70, 255))


def _design(tmp_path, textured=True, opaque=False):
    """A small two-layer design: a ground and a front layer of type."""
    w, h = 900, 600
    _write_layer(tmp_path / "layer-0.png", (w, h), lambda d: _ground(d, w, h, textured))
    _write_layer(tmp_path / "layer-1.png", (w, h), lambda d: _type(d, opaque=opaque))
    design = Image.open(tmp_path / "layer-0.png")
    design.alpha_composite(Image.open(tmp_path / "layer-1.png"))
    design.convert("RGB").save(tmp_path / "design.png")
    (tmp_path / "layers.json").write_text(json.dumps({"width": w, "height": h, "layers": [
        {"name": "ground", "depth": 0, "file": "layer-0.png"},
        {"name": "type", "depth": 1, "file": "layer-1.png"}]}))
    return design.convert("RGB")


def test_check_finds_the_type_after_a_camera_move_and_rejects_a_shifted_copy(tmp_path):
    cv2 = pytest.importorskip("cv2")
    design = _design(tmp_path)
    src = np.asarray(design)[..., ::-1]
    # A "photograph": the design in perspective on a larger table, with grain.
    quad = np.float32([[180, 140], [1020, 90], [1060, 760], [150, 700]])
    hom = cv2.getPerspectiveTransform(np.float32([[0, 0], [900, 0], [900, 600], [0, 600]]), quad)
    shot = cv2.warpPerspective(src, hom, (1200, 860), borderValue=(150, 180, 205))
    shot = np.clip(shot + np.random.default_rng(1).normal(0, 4, shot.shape), 0, 255).astype(np.uint8)
    cv2.imwrite(str(tmp_path / "shot.png"), shot)
    good = layers.check(tmp_path, tmp_path / "shot.png", tmp_path / "out" / "shot")
    assert good["ok"], good
    assert good["front_edges_within_2px"] > 0.9
    assert good["registration"] == "behind_front"
    assert good["front_edges_within_2px"] > good["shifted_6px"] + 0.3

    # The same picture with the second line of type moved: the transform still fits on the
    # first line, and the moved line's edges no longer land.
    moved = design.copy()
    moved.paste(Image.new("RGB", (900, 200), (236, 226, 200)), (0, 250))
    ImageDraw.Draw(moved).text((110, 300), "Line Fast", font=_font(110), fill=(30, 40, 70))
    moved.save(tmp_path / "moved.png")
    bad = layers.check(tmp_path, tmp_path / "moved.png", tmp_path / "out" / "moved")
    assert bad["ok"], bad
    assert bad["front_edges_within_2px"] < good["front_edges_within_2px"] - 0.2


def test_check_sees_the_whole_front_layer_moved(tmp_path):
    pytest.importorskip("cv2")
    _design(tmp_path)
    moved = Image.new("RGBA", (900, 600), (0, 0, 0, 0))
    _ground(ImageDraw.Draw(moved), 900, 600)
    _write_layer(tmp_path / "moved-type.png", (900, 600), lambda d: _type(d, dx=30, dy=25))
    moved.alpha_composite(Image.open(tmp_path / "moved-type.png"))
    moved.convert("RGB").save(tmp_path / "moved.png")
    res = layers.check(tmp_path, tmp_path / "moved.png", tmp_path / "out" / "moved")
    assert res["ok"] and res["registration"] == "behind_front", res
    assert res["front_edges_within_2px"] < 0.5


def test_check_warns_when_it_can_only_register_on_the_type(tmp_path):
    pytest.importorskip("cv2")
    _design(tmp_path, textured=False)
    res = layers.check(tmp_path, tmp_path / "design.png", tmp_path / "out" / "same")
    assert res["ok"] and res["registration"] == "whole_design" and "warning" in res, res


def test_check_calls_an_opaque_front_layer_unmeasurable(tmp_path):
    pytest.importorskip("cv2")
    _design(tmp_path, opaque=True)
    res = layers.check(tmp_path, tmp_path / "design.png", tmp_path / "out" / "same")
    assert not res["ok"] and res["unmeasurable"], res


def _have_playwright():
    if not shutil.which("node"):
        return False
    return subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


@pytest.mark.slow
@pytest.mark.skipif(not _have_playwright(), reason="needs Node with Playwright")
def test_render_writes_each_layer_alone_and_loads_only_allowed_files(tmp_path):
    import http.server
    import threading

    seen = []

    class Recorder(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(404)
            self.end_headers()

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Recorder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    outside = tmp_path / "outside.png"
    Image.new("RGB", (4, 4), (255, 0, 0)).save(outside)
    design_dir = tmp_path / "design"
    design_dir.mkdir()
    page = design_dir / "index.html"
    page.write_text("""<!DOCTYPE html><html><head><style>
      body{margin:0} #page{position:relative;width:200px;height:100px}
      .layer{position:absolute;inset:0}
    </style></head><body><div id="page">
      <section class="layer" data-layer="ground" data-depth="0" style="background:#123456"></section>
      <section class="layer" data-layer="mark" data-depth="1">
        <div style="position:absolute;left:150px;top:0;width:50px;height:100px;background:#fedcba"></div>
        <img src="http://127.0.0.1:PORT/x.png" style="position:absolute;left:0;top:0;width:40px;height:40px">
        <img src="../outside.png" style="position:absolute;left:0;top:60px;width:40px;height:40px">
      </section></div></body></html>""".replace("PORT", str(server.server_address[1])))
    try:
        res = layers.render(page, tmp_path / "out")
    finally:
        server.shutdown()
    assert res["ok"], res
    assert seen == []                                   # no request reached the network
    assert [l["file"] for l in res["layers"]] == ["layer-0.png", "layer-1.png"]
    assert [l["name"] for l in res["layers"]] == ["ground", "mark"]
    mark = np.asarray(Image.open(tmp_path / "out" / res["layers"][1]["file"]).convert("RGBA"))
    assert mark[50, 175, 3] == 255 and mark[50, 75, 3] == 0  # the mark alone, ground transparent
    assert mark[80, 20, 3] == 0                          # the file outside the folder never loaded
    design = np.asarray(Image.open(tmp_path / "out" / "design.png").convert("RGB"))
    assert tuple(design[50, 75]) == (0x12, 0x34, 0x56)
    depth = np.asarray(Image.open(tmp_path / "out" / "depth.png"))
    assert depth[50, 175] > depth[50, 75]
