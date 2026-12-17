"""The method pages: every relative link resolves, the method README reaches every page, and the
lessons page looks at a picture at the size the packet gives."""
import re
from pathlib import Path

from atelier.bench import calvino

METHOD = Path(__file__).resolve().parents[1] / "docs" / "method"
# Pages a reader enters from outside this folder: the repo README links freehand mode, and the
# knife-oil hand note names repaint.md.
ENTERED_ELSEWHERE = {"freehand-canvas.md", "repaint.md"}


def links(page):
    """(target as written, path it points to) for every relative link on a method page."""
    for target in re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
        path = target.split("#", 1)[0]
        if path and not re.match(r"[a-z]+:", path):
            yield target, page.parent / path


def test_every_relative_link_on_a_method_page_resolves():
    broken = [f"{page.name}: {target}" for page in sorted(METHOD.glob("*.md"))
              for target, path in links(page) if not path.exists()]
    assert broken == []


def test_the_method_readme_reaches_every_method_page():
    seen, todo = set(), [METHOD / "README.md"]
    while todo:
        page = todo.pop()
        if page.name not in seen:
            seen.add(page.name)
            todo += [path for _, path in links(page) if path.suffix == ".md" and path.is_file()
                     and path.resolve().parent == METHOD.resolve()]
    assert {p.name for p in METHOD.glob("*.md")} - seen - ENTERED_ELSEWHERE == set()


def test_the_lessons_page_looks_at_the_size_the_packet_gives():
    packet = calvino.packet(calvino.brief_path("zoe").read_text(encoding="utf-8"))
    width = re.search(r"Look at your picture at (\d+) pixels wide", packet).group(1)
    lessons = (METHOD / "lessons.md").read_text(encoding="utf-8")
    assert re.search(rf"\b{width} (px|pixels) wide", lessons)
