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
    return ImageFont.load_default(size=px)   # Pillow's bundled face: no system font needed


def _ground(d, w, h, textured=True, seed=3):
    d.rectangle([0, 0, w, h], fill=(236, 226, 200, 255))
    if textured:   # something behind the type to register on: a border of marks
        rng = np.random.default_rng(seed)
        for _ in range(160):
            x, y = rng.integers(0, w), rng.choice([rng.integers(0, 70), rng.integers(h - 70, h)])
            r = int(rng.integers(4, 12))
            d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(c) for c in rng.integers(60, 200, 3)) + (255,))


def _type(d, dx=0, dy=0, opaque=False, colour=(30, 40, 70, 255)):
    if opaque:
        d.rectangle([0, 0, 900, 600], fill=(236, 226, 200, 255))
    font = _font(110)
    d.text((60 + dx, 80 + dy), "Hold the", font=font, fill=colour)
    d.text((60 + dx, 260 + dy), "Line Fast", font=font, fill=colour)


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


def test_check_refuses_a_picture_of_another_design(tmp_path):
    pytest.importorskip("cv2")
    _design(tmp_path)
    other = Image.new("RGBA", (900, 600), (0, 0, 0, 0))
    _ground(ImageDraw.Draw(other), 900, 600, seed=11)
    d = ImageDraw.Draw(other)
    d.text((60, 80), "Other Words", font=_font(110), fill=(120, 30, 30, 255))
    d.text((60, 260), "Here Now", font=_font(110), fill=(120, 30, 30, 255))
    other.convert("RGB").save(tmp_path / "other.png")
    res = layers.check(tmp_path, tmp_path / "other.png", tmp_path / "out" / "other")
    assert not res["ok"] and "transform" in res["error"], res
    assert layers.main(["check", str(tmp_path), str(tmp_path / "other.png"),
                        "--out", str(tmp_path / "out" / "cli")]) == 1


def _shapes_design(tmp_path, w=900, h=600):
    """Cloth, a low-contrast pressed pattern (a border and a disc, few features to register on)
    and a front layer of type: the book cover's stack in small."""
    _write_layer(tmp_path / "layer-0.png", (w, h), lambda d: d.rectangle([0, 0, w, h], fill=(50, 100, 70, 255)))

    def pressed(d):
        d.rectangle([20, 20, w - 21, h - 21], outline=(0, 15, 5, 255), width=6)
        d.ellipse([560, 380, 760, 580], fill=(0, 15, 5, 255))
    _write_layer(tmp_path / "layer-1.png", (w, h), pressed)
    _write_layer(tmp_path / "layer-2.png", (w, h), lambda d: _type(d, colour=(225, 190, 90, 255)))
    design = Image.open(tmp_path / "layer-0.png")
    for f in ("layer-1.png", "layer-2.png"):
        design.alpha_composite(Image.open(tmp_path / f))
    design.convert("RGB").save(tmp_path / "design.png")
    (tmp_path / "layers.json").write_text(json.dumps({"width": w, "height": h, "layers": [
        {"name": "cloth", "depth": 0, "file": "layer-0.png"},
        {"name": "pressed", "depth": 1, "file": "layer-1.png"},
        {"name": "type", "depth": 2, "file": "layer-2.png"}]}))


def _compose(tmp_path, name, layers_and_offsets):
    out = Image.new("RGBA", (900, 600), (0, 0, 0, 0))
    for f, (dx, dy) in layers_and_offsets:
        out.alpha_composite(Image.open(tmp_path / f), dest=(dx, dy))
    out.convert("RGB").save(tmp_path / name)
    return tmp_path / name


def test_check_shows_a_front_layer_moved_off_a_layer_behind_it(tmp_path):
    # Too little behind the type to register on, so the transform is fitted on the type itself
    # and type moved as a whole scores as kept; the pressed layer's outline must show the move.
    pytest.importorskip("cv2")
    _shapes_design(tmp_path)
    kept = layers.check(tmp_path, tmp_path / "design.png", tmp_path / "out" / "kept")
    assert kept["ok"] and kept["registration"] == "whole_design", kept
    assert kept["back_layers"]["pressed"]["within_6px"] > 0.9

    moved = _compose(tmp_path, "moved.png", [("layer-0.png", (0, 0)), ("layer-1.png", (0, 0)),
                                             ("layer-2.png", (30, 25))])
    res = layers.check(tmp_path, moved, tmp_path / "out" / "moved")
    assert res["ok"] and res["front_edges_within_2px"] > 0.9, res   # the type alone looks kept
    assert res["back_layers"]["pressed"]["within_6px"] < 0.5          # the back says it moved


def _painted_ground(d, w, h):
    """An opaque ground with its marks painted on it: a border and a disc, few features."""
    d.rectangle([0, 0, w, h], fill=(236, 226, 200, 255))
    d.rectangle([20, 20, w - 21, h - 21], outline=(30, 40, 70, 255), width=6)
    d.ellipse([560, 380, 760, 580], fill=(230, 150, 60, 255))


def _ornament(d, dx=0, dy=0):
    """A small, busy mark with plenty of features to register on."""
    rng = np.random.default_rng(5)
    for _ in range(60):
        x, y = 640 + dx + int(rng.integers(0, 200)), 60 + dy + int(rng.integers(0, 200))
        r = int(rng.integers(4, 10))
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(c) for c in rng.integers(40, 220, 3)) + (255,))


@pytest.mark.parametrize("with_ornament", [False, True])
def test_check_shows_type_moved_over_marks_painted_on_an_opaque_ground(tmp_path, with_ornament):
    # The marks behind the type are painted on the ground layer itself, so its outline is only
    # the page's edge; its painted edges must still show the move. With a busy ornament that
    # moves with the type, the transform is fitted on the ornament and only the ground objects.
    pytest.importorskip("cv2")
    w, h = 900, 600
    spec = [("ground", 0, lambda d: _painted_ground(d, w, h), lambda d: _painted_ground(d, w, h))]
    if with_ornament:
        spec.append(("ornament", 1, _ornament, lambda d: _ornament(d, 30, 25)))
    spec.append(("type", len(spec), _type, lambda d: _type(d, dx=30, dy=25)))
    meta = {"width": w, "height": h, "layers": []}
    design, moved = Image.new("RGBA", (w, h)), Image.new("RGBA", (w, h))
    for i, (name, depth, draw, draw_moved) in enumerate(spec):
        _write_layer(tmp_path / f"layer-{i}.png", (w, h), draw)
        _write_layer(tmp_path / f"moved-{i}.png", (w, h), draw_moved)
        design.alpha_composite(Image.open(tmp_path / f"layer-{i}.png"))
        moved.alpha_composite(Image.open(tmp_path / f"moved-{i}.png"))
        meta["layers"].append({"name": name, "depth": depth, "file": f"layer-{i}.png"})
    design.convert("RGB").save(tmp_path / "design.png")
    moved.convert("RGB").save(tmp_path / "moved.png")
    (tmp_path / "layers.json").write_text(json.dumps(meta))

    kept = layers.check(tmp_path, tmp_path / "design.png", tmp_path / "out" / "kept")
    assert kept["ok"] and kept["back_layers"]["ground"]["within_6px"] > 0.9, kept
    assert kept["unverified_layers"] == []
    res = layers.check(tmp_path, tmp_path / "moved.png", tmp_path / "out" / "moved")
    assert res["ok"] and res["front_edges_within_2px"] > 0.9, res   # the type alone looks kept
    assert res["back_layers"]["ground"]["within_6px"] < 0.5
    assert "ground" in res["unverified_layers"]


def test_check_refuses_repeated_layer_names(tmp_path):
    pytest.importorskip("cv2")
    _shapes_design(tmp_path)
    meta = json.loads((tmp_path / "layers.json").read_text())
    meta["layers"][1]["name"] = "cloth"
    (tmp_path / "layers.json").write_text(json.dumps(meta))
    res = layers.check(tmp_path, tmp_path / "design.png", tmp_path / "out" / "x")
    assert not res["ok"] and "unique" in res["error"], res


def test_check_shows_a_back_layer_the_result_dropped(tmp_path):
    pytest.importorskip("cv2")
    _shapes_design(tmp_path)
    dropped = _compose(tmp_path, "dropped.png", [("layer-0.png", (0, 0)), ("layer-2.png", (0, 0))])
    res = layers.check(tmp_path, dropped, tmp_path / "out" / "dropped")
    assert res["ok"] and res["front_edges_within_2px"] > 0.9, res
    assert res["back_layers"]["pressed"]["within_6px"] < 0.2
    assert res["unverified_layers"] == ["pressed"]


def test_check_does_not_vouch_for_a_layer_it_cannot_see(tmp_path):
    # A blind deboss: the pressed layer is the cloth's own colour, so a flat result shows none of
    # it. Moving the type off it must not read as verified against it.
    pytest.importorskip("cv2")
    _shapes_design(tmp_path)
    blind = Image.open(tmp_path / "layer-1.png")
    a = blind.getchannel("A")
    blind = Image.new("RGBA", blind.size, (50, 100, 70, 255))
    blind.putalpha(a)
    blind.save(tmp_path / "layer-1.png")
    moved = _compose(tmp_path, "moved.png", [("layer-0.png", (0, 0)), ("layer-1.png", (0, 0)),
                                             ("layer-2.png", (30, 25))])
    res = layers.check(tmp_path, moved, tmp_path / "out" / "moved")
    assert res["ok"] and "pressed" in res["unverified_layers"], res


def test_degenerate_transforms_are_not_plausible():
    pytest.importorskip("cv2")
    collapse = np.array([[0.0, 0.0, 450.0], [0.0, 0.0, 300.0], [0.0, 0.0, 1.0]])  # all to one point
    squeeze = np.array([[1.0, 0.0, 0.0], [0.0, 1e-4, 0.0], [0.0, 0.0, 1.0]])       # to a line
    assert not layers._plausible(collapse, (900, 600), (900, 600))
    assert not layers._plausible(squeeze, (900, 600), (900, 600))
    assert layers._plausible(np.eye(3), (900, 600), (900, 600))


def test_check_reports_a_missing_layer_file_instead_of_crashing(tmp_path):
    pytest.importorskip("cv2")
    _design(tmp_path)
    (tmp_path / "layer-1.png").unlink()
    res = layers.check(tmp_path, tmp_path / "design.png", tmp_path / "out" / "x")
    assert not res["ok"] and "layer folder" in res["error"], res


def test_check_records_which_file_it_measured(tmp_path):
    pytest.importorskip("cv2")
    _design(tmp_path)
    res = layers.check(tmp_path, tmp_path / "design.png", tmp_path / "out" / "same")
    assert res["result"]["width"] == 900 and len(res["result"]["sha256"]) == 64, res


def _have_playwright():
    if not shutil.which("node"):
        return False
    return subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


_PAGE = """<!DOCTYPE html><html><head><style>
  @font-face{font-family:T;src:url(FONT)}
  body{margin:0} #page{position:relative;width:200px;height:100px}
  .layer{position:absolute;inset:0}
</style></head><body><div id="page">
  <section class="layer" data-layer="ground" data-depth="0" style="background:#123456"></section>
  <section class="layer" data-layer="mark" data-depth="1">
    <div style="position:absolute;left:150px;top:0;width:50px;height:100px;background:#fedcba"></div>
    <img src="IMG" style="position:absolute;left:0;top:0;width:40px;height:40px">
    <span style="font-family:T;position:absolute;left:60px;top:60px">Ag</span>
  </section></div></body></html>"""

render_test = pytest.mark.skipif(not _have_playwright(), reason="needs Node with Playwright")


def _page(folder, img="pic.png", font="../../docs/handoff/fonts/grotesk.woff2", **subs):
    folder.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (4, 4), (0, 255, 0)).save(folder / "pic.png")
    html = _PAGE.replace("IMG", img).replace("FONT", font)
    for k, v in subs.items():
        html = html.replace(k, v)
    (folder / "index.html").write_text(html, encoding="utf-8")
    return folder / "index.html"


@pytest.mark.slow
@render_test
def test_render_loads_allowed_files_through_a_symlinked_folder(tmp_path):
    fonts = layers.SHARED_FONTS / "grotesk.woff2"
    real = tmp_path / "real"
    page = _page(real / "design", font=fonts.as_uri())
    (tmp_path / "link").symlink_to(real, target_is_directory=True)
    res = layers.render(tmp_path / "link" / "design" / "index.html", tmp_path / "out")
    assert res["ok"], res
    mark = np.asarray(Image.open(tmp_path / "out" / res["layers"][1]["file"]).convert("RGBA"))
    assert tuple(mark[20, 20]) == (0, 255, 0, 255)          # the picture beside the page loaded
    assert mark[50, 175, 3] == 255 and mark[50, 100, 3] == 0  # the mark alone, ground transparent
    assert res["width"] == 200 and res["height"] == 100
    design = np.asarray(Image.open(tmp_path / "out" / "design.png").convert("RGB"))
    assert tuple(design[50, 100]) == (0x12, 0x34, 0x56)
    depth = np.asarray(Image.open(tmp_path / "out" / "depth.png"))
    assert depth[50, 175] == 255 and depth[50, 100] == 40


@pytest.mark.slow
@render_test
def test_render_fails_on_a_font_it_could_not_load(tmp_path):
    page = _page(tmp_path / "design", font="missing.woff2")
    res = layers.render(page, tmp_path / "out")
    assert not res["ok"] and res["failed"] + res["fonts_failed"], res


@pytest.mark.slow
@render_test
def test_render_refuses_layers_out_of_order_repeated_names_and_a_painted_page(tmp_path):
    fonts = (layers.SHARED_FONTS / "grotesk.woff2").as_uri()
    page = _page(tmp_path / "a", font=fonts, **{'data-depth="1"': 'data-depth="0"',
                                                'data-depth="0" style': 'data-depth="1" style'})
    res = layers.render(page, tmp_path / "out")
    assert not res["ok"] and any("back to front" in p for p in res["problems"]), res
    page = _page(tmp_path / "c", font=fonts, **{'data-layer="mark"': 'data-layer="ground"'})
    res = layers.render(page, tmp_path / "out")
    assert not res["ok"] and any("unique" in p for p in res["problems"]), res
    for i, paint in enumerate(["body{margin:0;background:#fff}",
                               "body{margin:0} #page{background:linear-gradient(#fff,#eee)}"]):
        page = _page(tmp_path / f"b{i}", font=fonts, **{"body{margin:0}": paint})
        res = layers.render(page, tmp_path / "out")
        assert not res["ok"] and any("background" in p for p in res["problems"]), res


@pytest.mark.slow
@render_test
def test_render_catches_a_font_that_only_the_design_size_asks_for(tmp_path):
    # At the browser's first size the page uses a good font; at the design's own width a media
    # query switches to a missing one. The render must see what the screenshots see.
    fonts = (layers.SHARED_FONTS / "grotesk.woff2").as_uri()
    page = _page(tmp_path / "design", font=fonts, **{
        "body{margin:0}": "body{margin:0} @font-face{font-family:M;src:url(missing.woff2)}"
                          " @media (max-width:400px){span{font-family:M !important}}"})
    res = layers.render(page, tmp_path / "out")
    assert not res["ok"] and (res["failed"] or res["fonts_failed"]), res


@pytest.mark.slow
@render_test
def test_render_refuses_the_network_and_outside_files_and_says_so(tmp_path):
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
    assert not res["ok"], res
    assert seen == []                                   # no request reached the network
    assert any(u.startswith("http://127.0.0.1") for u in res["refused"])
    assert any(u.endswith("outside.png") for u in res["refused"])
