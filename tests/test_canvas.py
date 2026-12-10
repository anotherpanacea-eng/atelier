"""The freehand canvas runner and its provenance check, and the freehand packet."""
import shutil
import subprocess
from pathlib import Path
from urllib.parse import parse_qsl

import pytest
from PIL import Image

from atelier.method import canvas, freehand

BRIEFS = Path(__file__).resolve().parents[1] / "docs" / "briefs" / "invisible-cities"

PAGE = """<!doctype html><canvas id="picture" width="120" height="80"></canvas><script>
const q = new URLSearchParams(location.search), seed = +(q.get('seed') || 1);
function rng(a){return()=>{a|=0;a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);
  t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}}
const R = rng(seed), c = document.getElementById('picture').getContext('2d');
for (let i = 0; i < 400; i++) { c.strokeStyle = `rgba(${R()*255|0},90,${R()*255|0},.5)`;
  c.lineWidth = 1 + R()*4; c.beginPath(); c.moveTo(R()*120, R()*80);
  c.quadraticCurveTo(R()*120, R()*80, R()*120, R()*80); c.stroke(); }
window.atelierLedger = {picture_seed: seed, passes: [{name: 'plan', seed: seed}]};
window.atelierDone = true;
</script>"""


def _have_browser():
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright')"], capture_output=True)
    return r.returncode == 0


needs_browser = pytest.mark.skipif(not _have_browser(), reason="needs Node with Playwright")


@pytest.mark.parametrize("line, kind", [
    ("fetch('x.png')", "network"),
    ("const ws = new WebSocket(u)", "network"),
    ("const im = new Image(); im.src = 'a.jpg'", "image_loads"),
    ("<img src='paper.jpg'>", "image_loads"),
    ("c.fillStyle = 'url(tex.png)'", "image_loads"),
    ("c.fillText('A', 0, 0)", "fonts"),
    ("<script src='p5.min.js'></script>", "libraries"),
    ("<SCRIPT\n SRC='p5.min.js'></SCRIPT>", "libraries"),
    ("fetch\n('x.png')", "network"),
])
def test_scan_flags_what_reaches_outside_the_page(line, kind):
    assert canvas.scan(line)[kind]


def test_scan_passes_a_page_that_only_draws():
    assert not any(canvas.scan(PAGE).values())
    assert not any(canvas.scan("createImageBitmap( myCanvas )").values())


def test_query_preserves_setting_values_and_flag_order():
    query = canvas.query(["3", "plan=9"], ["plan.color=#0a0&x=1+2"], "first pass")
    assert parse_qsl(query[1:]) == [
        ("seed", "3"), ("seed.plan", "9"), ("set.plan.color", "#0a0&x=1+2"),
        ("through", "first pass"),
    ]
    with pytest.raises(ValueError, match="NAME.key=value"):
        canvas.query([], ["plan.color"], None)


def test_flagged_page_is_not_rerun(tmp_path):
    page = tmp_path / "index.html"
    page.write_text(PAGE.replace("window.atelierDone", "fetch('x');window.atelierDone"))
    report = canvas.check(page, [tmp_path / "picture.png"])
    assert report["verdict"] == "flagged" and "outputs" not in report


@needs_browser
@pytest.mark.slow
def test_render_then_check_reproduces_and_catches_a_changed_picture(tmp_path):
    page = tmp_path / "my picture.html"
    page.write_text(PAGE.replace(
        "const R = rng(seed)", "const R = rng(location.pathname.endsWith('my%20picture.html') ? seed : 0)"))
    out = tmp_path / "picture.png"
    r = canvas.render(page, out, seeds=["3"], timeout_s=10)
    assert r["ok"] and Image.open(out).size == (120, 80)
    assert (tmp_path / "picture.png.passes.json").exists()
    assert canvas.check(page, [out], seeds=["3"])["verdict"] == "pass"
    # Another seed is another picture: the kept PNG no longer matches.
    assert canvas.check(page, [out], seeds=["4"])["verdict"] == "mismatch"
    page.write_text(PAGE.replace("window.atelierLedger =", "const unusedLedger ="))
    assert canvas.render(page, out, timeout_s=10)["ok"]
    assert not (tmp_path / "picture.png.passes.json").exists()


@needs_browser
@pytest.mark.slow
def test_page_that_never_finishes_is_reported(tmp_path):
    page = tmp_path / "index.html"
    page.write_text(PAGE.replace("window.atelierDone = true;", ""))
    r = canvas.render(page, tmp_path / "p.png", timeout_s=2)
    assert not r["ok"] and "atelierDone" in r["error"]


@needs_browser
@pytest.mark.slow
def test_uncaught_page_error_fails_even_after_done(tmp_path):
    page = tmp_path / "index.html"
    page.write_text(PAGE.replace("window.atelierDone = true;",
                                "window.atelierDone = true; throw Error('paint failed');"))
    out = tmp_path / "picture.png"
    report = canvas.render(page, out, timeout_s=5)
    assert not report["ok"] and any("paint failed" in error for error in report["errors"])
    assert not out.exists()


def test_check_reports_unreadable_output(tmp_path, monkeypatch):
    page = tmp_path / "index.html"
    page.write_text(PAGE)

    def fake_render(page, out, *args):
        Image.new("RGBA", (1, 1)).save(out)
        return {"ok": True}

    monkeypatch.setattr(canvas, "render", fake_render)
    report = canvas.check(page, [tmp_path / "missing.png"])
    assert report["verdict"] == "rerun failed" and "error" in report["outputs"][0]


@pytest.mark.parametrize("lang, needle", [("js", "atelier.method.canvas render"),
                                          ("python", "python draw.py")])
def test_freehand_packet_keeps_feeling_menu_and_size(lang, needle):
    brief = (BRIEFS / "20-valdrada.md").read_text(encoding="utf-8")
    text = freehand.packet(brief, lang)
    assert "mezzotint" in text and "1600" in text and "2560" in text
    assert "Valdrada was built on a lake" in text
    assert "## Things it might hold" in text and "## Leave out" in text
    assert needle in text
    # The full packet's ledger and traps stay out of freehand mode.
    assert "passes.json" not in text and "Traps" not in text


def test_freehand_revision_gives_the_traps_after_the_picture(tmp_path):
    brief = (BRIEFS / "06-tamara.md").read_text(encoding="utf-8")
    text = freehand.revision(brief)
    assert "Cute pictograms make it a children's book" in text
    assert "random stream in step" in text and "Keep it." in text
    # The traps arrive here, not in the first packet.
    assert "children's book" not in freehand.packet(brief, "js")
    assert freehand.main(["revise", str(BRIEFS / "06-tamara.md"), str(tmp_path)]) == 0
    assert (tmp_path / "REVISION.md").read_text(encoding="utf-8") == text


def test_freehand_house_rule_yields_to_a_brief_that_asks_for_faces():
    procopia = (BRIEFS / "48-procopia.md").read_text(encoding="utf-8")
    tamara = (BRIEFS / "06-tamara.md").read_text(encoding="utf-8")
    assert "No faces." not in freehand.packet(procopia)
    assert "No faces." in freehand.packet(tamara)
    moriana = (BRIEFS / "36-moriana.md").read_text(encoding="utf-8")
    assert "in an invented medium: a two-sided sheet" in freehand.packet(moriana)


def test_freehand_reports_invalid_size():
    brief = (BRIEFS / "20-valdrada.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="positive dimensions"):
        freehand.packet(brief.replace("1600x2560", "0x2560"))
