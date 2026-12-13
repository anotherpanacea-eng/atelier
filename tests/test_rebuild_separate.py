import shutil

import numpy as np
import pytest
from PIL import Image

from atelier.rebuild.separate import knock_out, label_inks, trace


def _flat_design():
    """Navy ground, a cream disc, a red bar: three inks with known areas, plus JPEG-like noise."""
    rng = np.random.default_rng(1)
    a = np.zeros((120, 160, 3), float) + (15, 21, 37)
    yy, xx = np.mgrid[:120, :160]
    a[(yy - 50) ** 2 + (xx - 60) ** 2 < 30 ** 2] = (253, 245, 228)
    a[90:105, 20:140] = (201, 36, 53)
    a += rng.normal(0, 6, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def test_inks_are_recovered_in_area_order():
    lab, hexes = label_inks(_flat_design(), 3)
    rgb = [tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in hexes]
    assert np.allclose(rgb[0], (15, 21, 37), atol=8)    # ground is the largest ink
    assert np.allclose(rgb[1], (253, 245, 228), atol=8)  # disc
    assert np.allclose(rgb[2], (201, 36, 53), atol=8)    # bar
    assert (lab == 2).sum() == pytest.approx(15 * 120, rel=0.05)


def test_knock_out_clears_box_but_keeps_listed_inks():
    lab = np.array([[0, 1, 2], [2, 1, 0]])
    out = knock_out(lab, [(0, 0, 3, 2)], ink=0, keep=[1])
    assert out.tolist() == [[0, 1, 0], [0, 1, 0]]
    assert lab.tolist() == [[0, 1, 2], [2, 1, 0]]  # input untouched


@pytest.mark.skipif(shutil.which("potrace") is None, reason="needs potrace")
def test_trace_writes_one_layer_per_non_ground_ink(tmp_path):
    lab, hexes = label_inks(_flat_design(), 3)
    art = trace(lab, hexes, tmp_path)
    text = art.read_text()
    assert text.count('<g id="ink-') == 2
    assert hexes[0] in text and hexes[1] in text and hexes[2] in text
