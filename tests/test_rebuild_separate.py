import json
import re
import shutil
import struct
import zlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from atelier.rebuild import separate
from atelier.rebuild.separate import SeparateError, knock_out, label_inks, trace


def _flat_design():
    """Navy ground, a cream disc, a red bar: three inks with known areas, plus JPEG-like noise."""
    rng = np.random.default_rng(1)
    a = np.zeros((120, 160, 3), float) + (15, 21, 37)
    yy, xx = np.mgrid[:120, :160]
    a[(yy - 50) ** 2 + (xx - 60) ** 2 < 30 ** 2] = (253, 245, 228)
    a[90:105, 20:140] = (201, 36, 53)
    a += rng.normal(0, 6, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


@pytest.fixture
def fake_potrace(monkeypatch):
    """Stand in for potrace: record each PBM it is given (as a bool array, True = traced black)
    and write an SVG in potrace's --flat shape whose one path names the PBM's black-pixel count."""
    seen = {}

    def run(cmd, check):
        pbm, svg = cmd[-1], cmd[cmd.index("-o") + 1]
        a = np.asarray(Image.open(pbm).convert("L")) < 128
        seen[Path(svg).name] = a
        colour = cmd[cmd.index("-C") + 1]
        h, w = a.shape
        Path(svg).write_text(
            f'<svg width="{w}pt" height="{h}pt" viewBox="0 0 {w} {h}">'
            f'<g transform="translate(0,{h}) scale(0.1,-0.1)" fill="{colour}">'
            f'<path d="M0 0" data-black="{int(a.sum())}"/></g></svg>')

    monkeypatch.setattr(separate.shutil, "which", lambda name: "/fake/potrace")
    monkeypatch.setattr(separate.subprocess, "run", run)
    return seen


def test_inks_are_recovered_in_area_order_and_reproducible():
    lab, hexes, report = label_inks(_flat_design(), 3)
    rgb = [tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in hexes]
    assert np.allclose(rgb[0], (15, 21, 37), atol=8)    # ground is the largest ink
    assert np.allclose(rgb[1], (253, 245, 228), atol=8)  # disc
    assert np.allclose(rgb[2], (201, 36, 53), atol=8)    # bar
    assert (lab == 2).sum() == pytest.approx(15 * 120, rel=0.05)
    assert all(r < 15 for r in report["residual"])
    lab2, hexes2, _ = label_inks(_flat_design(), 3)
    assert hexes2 == hexes and np.array_equal(lab2, lab)


def test_smoothing_warns_when_it_erases_fine_strokes():
    a = np.zeros((80, 80, 3), np.uint8)
    a[:] = (15, 21, 37)
    a[:, 10:70:6] = (201, 36, 53)  # two-pixel hatching
    a[:, 11:70:6] = (201, 36, 53)
    img = Image.fromarray(a)
    lab, _, report = label_inks(img, 2, smooth=5)
    assert report["warnings"] and "smooth" in report["warnings"][0]
    lab0, _, report0 = label_inks(img, 2, smooth=0)
    assert report0["warnings"] == [] and (lab0 == 1).sum() == report0["area_before_smooth"][1]


def test_knock_out_clears_only_the_box_and_keeps_listed_inks():
    lab = np.array([[0, 1, 2, 2], [2, 1, 0, 2], [2, 2, 2, 2]])
    out = knock_out(lab, [(0, 0, 3, 2)], ink=0, keep=[1])
    assert out.tolist() == [[0, 1, 0, 2], [0, 1, 0, 2], [2, 2, 2, 2]]
    assert lab[0, 2] == 2  # input untouched


@pytest.mark.parametrize("box", [(240, 160, 180, 25), (0, 0, 5, 9), (-1, 0, 2, 2), (2, 0, 2, 2)])
def test_bad_boxes_are_refused(box):
    with pytest.raises(SeparateError):
        knock_out(np.zeros((3, 4), int), [box], ink=0, keep=[])


def test_transparency_needs_a_matte():
    rgba = np.zeros((20, 20, 4), np.uint8)
    rgba[..., :3] = (120, 180, 90)          # hidden colour under alpha 0
    rgba[5:15, 5:15] = (200, 30, 50, 255)
    img = Image.fromarray(rgba, "RGBA")
    with pytest.raises(SeparateError):
        label_inks(img, 2)
    _, hexes, _ = label_inks(img, 2, matte="#000000")
    assert "#78b45a" not in hexes and hexes[0] == "#000000"


def test_trace_writes_every_ink_with_right_polarity_and_size(tmp_path, fake_potrace):
    lab, hexes, _ = label_inks(_flat_design(), 3)
    files = trace(lab, hexes, tmp_path, scale=2, ground=0, trap=0)
    assert sorted(files) == ["art.svg", "ink-0.svg", "ink-1.svg", "ink-2.svg"]
    for i in range(3):
        a = fake_potrace[f"ink-{i}.svg"]
        assert a.shape == (240, 320)                                    # scale x input size
        assert a.sum() == pytest.approx(4 * (lab == i).sum(), rel=0.03)  # black = this ink only
    art = (tmp_path / "art.svg").read_text()
    head = re.match(r"<svg[^>]*>", art).group(0)
    assert 'width="160px"' in head and 'viewBox="0 0 320 240"' in head
    for i in range(3):  # every film has the same header as art.svg, so they stack 1:1
        assert (tmp_path / f"ink-{i}.svg").read_text().startswith(head)
    assert art.index('id="ink-1"') < art.index('id="ink-2"')  # largest first


def test_exported_films_overlap_by_the_trap(tmp_path, fake_potrace):
    lab = np.zeros((10, 10), int)
    lab[:, 6:] = 1
    trace(lab, ["#000000", "#ffffff"], tmp_path, scale=1, ground=0, trap=1)
    g, top = fake_potrace["ink-0.svg"], fake_potrace["ink-1.svg"]
    assert top.sum() == 40 and g.sum() == 70 and (g & top).sum() == 10  # ground runs 1 px under


def test_rerun_keeps_files_the_tool_did_not_write(tmp_path, fake_potrace):
    lab = np.zeros((10, 10), int)
    lab[:, 6:] = 1
    mine = ("ink-9.svg", "ink-31.pbm")  # names an earlier run with a larger K could leave
    others = ("ink-lettering.svg", "ink-master.pbm", "ink-2026.svg", "ink-01.svg", "ink-32.svg")
    for name in mine + others:
        (tmp_path / name).write_text("x")
    trace(lab, ["#000000", "#ffffff"], tmp_path, scale=1)
    assert all((tmp_path / n).exists() for n in others)
    assert not any((tmp_path / n).exists() for n in mine)


def test_tiny_ink_missed_by_the_sample_is_found():
    a = np.zeros((1024, 1024, 3), np.uint8)
    a[30:35, 30:35] = 255
    lab, hexes, _ = label_inks(Image.fromarray(a), 2)  # default settings
    assert hexes == ["#000000", "#ffffff"] and (lab == 1).sum() >= 20  # smoothing rounds corners
    lab0, _, _ = label_inks(Image.fromarray(a), 2, smooth=0)
    assert (lab0 == 1).sum() == 25


def test_smooth_zero_keeps_a_one_pixel_stroke():
    a = np.zeros((80, 80, 3), np.uint8)
    a[40, :] = (201, 36, 53)
    lab, _, report = label_inks(Image.fromarray(a), 2, smooth=0)
    assert (lab == 1).sum() == 80 and report["warnings"] == []


def _png(width, height, bit_depth, colour_type, rows, trns):
    """Encode a PNG by hand, so the test controls bit depth and the tRNS chunk exactly."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\0" + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, bit_depth, colour_type, 0, 0, 0))
            + chunk(b"tRNS", trns) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@pytest.mark.parametrize("depth", [2, 4, 8, 16])
def test_key_colour_transparency_in_grey_pngs_is_refused(tmp_path, depth):
    # 8x8 grey: left half white (the transparent key), right half black
    top = (1 << depth) - 1
    px = [top] * 4 + [0] * 4
    if depth < 8:
        bits = "".join(format(v, f"0{depth}b") for v in px)
        row = int(bits, 2).to_bytes(len(bits) // 8, "big")
    else:
        row = b"".join(v.to_bytes(depth // 8, "big") for v in px)
    f = tmp_path / f"g{depth}.png"
    f.write_bytes(_png(8, 8, depth, 0, [row] * 8, top.to_bytes(2, "big")))
    img = Image.open(f)
    for matte in (None, "#000000"):
        with pytest.raises(SeparateError):
            label_inks(img, 2, matte=matte)


def test_rgb_key_colour_transparency_is_refused():
    img = Image.fromarray(np.zeros((8, 8, 3), np.uint8))
    img.info["transparency"] = (0, 0, 0)
    with pytest.raises(SeparateError):
        label_inks(img, 1, matte="#ffffff")


def test_palette_transparency_uses_the_matte():
    a = np.zeros((20, 20), np.uint8)
    a[5:15, 5:15] = 1
    img = Image.fromarray(a, "P")
    img.putpalette([120, 180, 90, 200, 30, 50])
    img.info["transparency"] = 0
    with pytest.raises(SeparateError):
        label_inks(img, 2)
    _, hexes, _ = label_inks(img, 2, matte="#000000")
    assert hexes == ["#000000", "#c81e32"]


def test_trap_spreads_under_inks_above_only():
    lab = np.zeros((9, 9), int)
    lab[2:7, 2:7] = 1
    lab[4, 4] = 2
    m = separate.ink_masks(lab, 3, trap=1)
    assert m[0][2, 2] and m[0][6, 6] and not m[0][3, 3]  # ground spreads 1 px under the inks above
    assert m[1][3:6, 3:6].all() and not m[1][1, 1]  # ink 1 under ink 2, not over the ground
    assert m[2].sum() == 1               # the top ink does not spread


def test_cli_rerun_removes_stale_films_and_records_parameters(tmp_path, fake_potrace):
    src = tmp_path / "in.png"
    _flat_design().save(src)
    out = tmp_path / "out"
    assert separate.main([str(src), "3", str(out), "--seed", "4"]) == 0
    first = (out / "art.svg").read_text()
    assert separate.main([str(src), "3", str(out), "--seed", "4"]) == 0
    assert (out / "art.svg").read_text() == first  # a rerun is identical
    # knock the red bar out: its film must disappear from the folder, not linger
    assert separate.main([str(src), "3", str(out), "--seed", "4", "--knock", "10,85,150,110",
                          "--knock", "0,0,2,2"]) == 0
    info = json.loads((out / "inks.json").read_text())
    assert info["area"][2] == 0 and not (out / "ink-2.svg").exists()
    assert info["boxes"] == [[10, 85, 150, 110], [0, 0, 2, 2]] and info["scale"] == 2
    assert sorted(info["files"]) == sorted(p.name for p in out.glob("*.svg"))


def test_cli_refuses_bad_input_without_writing(tmp_path, fake_potrace, capsys):
    src = tmp_path / "in.png"
    _flat_design().save(src)
    out = tmp_path / "out"
    assert separate.main([str(src), "3", str(out), "--knock", "240,160,180,25"]) == 2
    assert separate.main([str(src), "3", str(out), "--keep", "9"]) == 2
    assert separate.main([str(src), "0", str(out)]) == 2
    assert separate.main([str(src), "3", str(out), "--ground", "1,0"]) == 2
    assert not out.exists()
    assert "corners" in capsys.readouterr().err


def test_cli_refuses_output_inside_the_checkout(tmp_path, fake_potrace):
    src = tmp_path / "in.png"
    _flat_design().save(src)
    repo = Path(separate.__file__).resolve().parents[2]
    assert separate.main([str(src), "3", str(repo / "out-test-should-not-exist")]) == 2
    assert not (repo / "out-test-should-not-exist").exists()


@pytest.mark.skipif(shutil.which("potrace") is None, reason="needs potrace")
def test_real_potrace_traces_each_ink(tmp_path):
    lab, hexes, _ = label_inks(_flat_design(), 3)
    trace(lab, hexes, tmp_path)
    text = (tmp_path / "art.svg").read_text()
    assert text.count('<g id="ink-') == 2 and all(h in text for h in hexes)
    assert "<path" in (tmp_path / "ink-2.svg").read_text()
