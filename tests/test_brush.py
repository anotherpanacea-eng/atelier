"""Behaviour of the loaded brush: paint transfer, depletion, dirtying, determinism, KM."""
import numpy as np
import pytest

from atelier.hands.brush import Brush, OilCanvas, form_strokes, hair_locks, km, plan_strokes
from atelier.kit.harness.brush_scenes import sphere


def _wet_canvas(seed=1):
    cv = OilCanvas(160, 90, seed=seed)
    b = Brush(24, seed=3)
    for y in (25, 45, 65):
        b.load((0.75, 0.2, 0.15), 1.0, clean=1.0)
        cv.drag(b, [[5, y], [155, y]], reach=10)
    return cv


def test_drag_conserves_paint_volume():
    cv = _wet_canvas()
    b = Brush(20, seed=4).load((0.9, 0.9, 0.85), 0.8, clean=1.0)
    before = cv.total_paint() + b.volume
    cv.drag(b, [[30, 25], [80, 60], [130, 30]], pickup=0.8, flow=0.0)
    after = cv.total_paint() + b.volume
    assert after == pytest.approx(before, rel=1e-6)


def test_drag_conserves_with_default_levelling_and_respects_capacity():
    cv = _wet_canvas()
    b = Brush(20, seed=4).load((0.9, 0.9, 0.85), 1.0, clean=1.0)
    before = cv.total_paint() + b.volume
    cv.drag(b, [[20, 10], [80, 80], [140, 20]], pickup=1.0)
    assert cv.total_paint() + b.volume == pytest.approx(before, rel=1e-5)
    assert (cv.h >= 0).all()
    assert (b.V <= 1.5 * b.vfull * b.hold + 1e-9).all()


def test_glaze_never_lightens_or_breaks_even_at_extremes():
    for ground in ((0.01, 0.01, 0.01), (0.9, 0.9, 0.9)):
        cv = OilCanvas(16, 16, ground=ground, seed=1)
        r0 = cv.rgb.copy()
        cv.glaze_layer((1.0, 0.5, 0.2), 0.4)
        assert np.isfinite(cv.rgb).all()
        assert (cv.rgb <= r0 + 1e-7).all()


def test_off_canvas_tools_leave_the_canvas_alone():
    cv = OilCanvas(32, 32, seed=1)
    h0, r0 = cv.h.copy(), cv.rgb.copy()
    cv.knife([[100, 100], [160, 110]], (0.5, 0.5, 0.5), width=30)
    cv.drag(Brush(10).load((0.2, 0.2, 0.2)), [[-80, -80], [-20, -60]])
    assert np.array_equal(cv.h, h0) and np.array_equal(cv.rgb, r0)


def test_km_mix_endpoints_and_weights():
    for c in ((0, 0, 0), (1, 1, 1), (1, 0, 0)):
        assert np.allclose(km.mix([c, c]), c)
    with pytest.raises(ValueError):
        km.mix([(0.1, 0.2, 0.3), (0.3, 0.2, 0.1)], [0, 0])
    with pytest.raises(ValueError):
        km.mix([(0.1, 0.2, 0.3), (0.3, 0.2, 0.1)], [1])
    assert np.isfinite(km.rgb(1e200, 1.0)) and km.rgb(1e200, 1.0) >= 0
    a = km.mix([(0.8, 0.1, 0.1), (0.1, 0.8, 0.1)], [1e308, 1e308])
    b = km.mix([(0.8, 0.1, 0.1), (0.1, 0.8, 0.1)], [1, 1])
    assert np.allclose(a, b)
    K, S = km.glaze_ks((1.0, 0.5, 0.3))
    R, T = km.film(K, S, 0.15, np.ones(3))
    assert np.isfinite(R).all() and np.isfinite(T).all()
    with pytest.raises(ValueError):
        Brush(8).load(None)
    with pytest.raises(ValueError):
        OilCanvas(16, 16).glaze_layer((np.nan, 0, 0), 1.0)


def test_white_over_white_stays_physical_and_knife_off_edge_drops_lip():
    cv = OilCanvas(80, 48, ground=(1, 1, 1), seed=1)
    b = Brush(16, seed=2)
    for y in (16, 30):
        b.load((1, 1, 1), 1.0, clean=1.0)
        cv.drag(b, [[5, y], [75, y]])
    assert (cv.rgb >= 0).all() and (cv.rgb <= 1).all()
    k = OilCanvas(40, 40, seed=1)
    k.knife([[5, 20], [120, 20]], (0.5, 0.5, 0.5), width=16)
    assert k.h[:, 37:].max() < 0.6


def test_signed_normal_map_and_hair_stay_inside():
    H = W = 60
    N = np.zeros((H, W, 3))
    N[..., 0] = 1.0                                       # every normal points right
    st = form_strokes(N, None, mode="across", spacing=15, length=20, seed=1)
    for s in st:
        d = s.path[-1] - s.path[0]
        assert abs(d[1]) < 0.2 * abs(d[0])
    m = np.zeros((H, W), bool)
    m[:, 27:33] = True
    locks = hair_locks(np.full((H, W), np.pi / 2), m, n=8, length=40, width=12, strands=5, seed=2)
    for s in locks:
        xi = np.rint(s.path[:, 0]).astype(int)
        yi = np.rint(s.path[:, 1]).astype(int)
        assert m[np.clip(yi, 0, H - 1), np.clip(xi, 0, W - 1)].all()


def test_same_seed_same_pixels_and_seed_matters():
    def paint(seed):
        cv = OilCanvas(120, 80, seed=seed)
        b = Brush(16, seed=seed).load((0.3, 0.4, 0.7))
        cv.drag(b, [[10, 40], [110, 45]], pressure=[1.0, 0.6])
        return cv.render_raking()
    assert np.array_equal(paint(5), paint(5))
    assert not np.array_equal(paint(5), paint(6))


def test_load_depletes_along_the_stroke_and_breaks_over_tooth():
    cv = OilCanvas(400, 60, seed=2)
    b = Brush(24, seed=1).load((0.95, 0.95, 0.9), 1.0, clean=1.0)
    cv.drag(b, [[10, 30], [390, 30]], reach=3.0, dry=0.15, flow=0.0)
    band = cv.h[22:38]
    first, last = band[:, 30:120], band[:, 260:350]
    assert first.mean() > 2.0 * last.mean()
    cov_first, cov_last = (first > 1e-3).mean(), (last > 1e-3).mean()
    assert cov_last < cov_first
    # where the starved end touches, it touches the tops of the weave
    g = cv.grain[22:38, 260:350]
    hit = last > 1e-3
    assert hit.any() and (~hit).any()
    assert g[hit].mean() > g[~hit].mean()


def test_brush_dirties_and_carries_into_next_stroke():
    cv = _wet_canvas()
    b = Brush(20, seed=4).load((0.95, 0.95, 0.95), 0.5, clean=1.0)
    c0 = np.array(b.color())
    cv.drag(b, [[10, 10], [150, 80]], pickup=0.9)
    c1 = np.array(b.color())
    assert c1[0] - c1[2] > c0[0] - c0[2] + 0.02         # pinker: it took up the red
    # the next stroke on clean ground shows the dirt it carries
    cv2 = OilCanvas(160, 60, seed=1)
    b.load((0.95, 0.95, 0.95), 0.5, clean=0.0)
    cv2.drag(b, [[10, 30], [150, 30]])
    lit = km.lin_to_srgb(cv2.rgb[24:36, 20:60].reshape(-1, 3).astype(np.float64)).mean(0)
    assert lit[0] > lit[2]


def test_km_sanity():
    c = (0.4, 0.6, 0.2)
    assert np.allclose(km.mix([c, c]), c, atol=1e-6)
    green = km.mix([(0.95, 0.85, 0.1), (0.1, 0.2, 0.7)])
    assert np.argmax(green) == 1
    cv = OilCanvas(40, 40, seed=1)
    r0 = cv.rgb.copy()
    cv.glaze_layer((0.8, 0.5, 0.2), 0.5)
    r1 = cv.rgb.copy()
    assert (r1 <= r0 + 1e-6).all()
    cv.glaze_layer((0.8, 0.5, 0.2), 0.5)
    assert (cv.rgb <= r1 + 1e-6).all() and cv.rgb.mean() < r1.mean()


def test_knife_flattens_and_ridges():
    a = OilCanvas(200, 120, seed=3)
    b = OilCanvas(200, 120, seed=3)
    a.knife([[20, 60], [180, 60]], (0.6, 0.65, 0.6), width=40, pressure=0.5)
    br = Brush(40, seed=1).load((0.6, 0.65, 0.6), 1.0)
    b.drag(br, [[20, 60], [180, 60]], flow=0.0)
    inner = (slice(50, 70), slice(50, 140))
    assert a.h[inner].mean() > 0.02
    assert np.std(a.h[inner] + 0.15 * a.grain[inner]) < np.std(b.h[inner] + 0.15 * b.grain[inner])
    side = a.h[38:44, 50:140].max(0).mean()
    assert side > a.h[inner].mean()


def test_helpers_return_strokes_inside_masks():
    m, N = sphere(120, 120, 60, 60, 45)
    for mode in ("along", "across"):
        st = form_strokes(N, m, mode=mode, spacing=12, length=20, seed=1)
        assert st
        for s in st:
            xi = np.clip(np.rint(s.path[:, 0]).astype(int), 0, 119)
            yi = np.clip(np.rint(s.path[:, 1]).astype(int), 0, 119)
            assert m[yi, xi].all()
    # across a sphere runs roughly radially; along runs roughly round it
    st = form_strokes(N, m, mode="across", spacing=15, length=24, seed=2)
    radial = []
    for s in st:
        d = s.path[-1] - s.path[0]
        r = s.path.mean(0) - 60
        if np.hypot(*r) > 15 and np.hypot(*d) > 5:
            radial.append(abs(np.dot(d, r)) / np.hypot(*d) / np.hypot(*r))
    assert np.mean(radial) > 0.7
    yy, xx = np.mgrid[0:120, 0:120]
    flow = np.full((120, 120), np.pi / 2)
    locks = hair_locks(flow, m, n=6, length=40, width=12, strands=4, clump=0.8, seed=1)
    assert len({s.group for s in locks}) >= 4
    one = [s for s in locks if s.group == locks[0].group]
    tips = np.array([s.path[-1] for s in one])
    roots = np.array([s.path[0] for s in one])
    if len(one) > 2:
        assert np.ptp(tips[:, 0]) < np.ptp(roots[:, 0]) + 1.0


def test_plan_strokes_follow_isophotes():
    y, x = np.mgrid[0:100, 0:100].astype(float)
    tgt = np.repeat((x / 100.0)[..., None], 3, -1)       # luminance ramps left to right
    st = plan_strokes(tgt, 6, None, max_len=6, rng=np.random.default_rng(0))
    assert st
    dirs = [s.path[-1] - s.path[0] for s in st if len(s.path) > 2]
    vert = np.mean([abs(d[1]) / (np.hypot(*d) + 1e-9) for d in dirs])
    assert vert > 0.9


@pytest.mark.slow
def test_autopaint_runs_small_and_reduces_error():
    y, x = np.mgrid[0:64, 0:80].astype(float)
    tgt = np.stack([0.2 + 0.6 * (x / 80), 0.3 + 0.0 * x, 0.6 - 0.4 * (y / 64)], -1)
    cv = OilCanvas(80, 64, seed=1)
    e0 = np.abs(km.lin_to_srgb(cv.rgb.astype(float)) - tgt).mean()
    cv.autopaint(tgt, radii=(8, 4), seed=1)
    e1 = np.abs(km.lin_to_srgb(cv.rgb.astype(float)) - tgt).mean()
    assert e1 < 0.6 * e0


def test_relief_scales_height_not_colour():
    def run(relief):
        cv = OilCanvas(120, 50, seed=3)
        b = Brush(18, seed=1).load((0.8, 0.7, 0.5), 1.0, clean=1.0)
        cv.drag(b, [[10, 25], [110, 25]], relief=relief, flow=0.0)
        return cv
    lo, hi = run(0.2), run(1.0)
    assert lo.total_paint() < 0.35 * hi.total_paint()
    # colour comes from the paint laid, not its height (contact with the weave differs a little)
    assert np.abs(lo.rgb - hi.rgb).mean() < 0.01


@pytest.mark.slow
def test_autopaint_keeps_darks_thin_and_lights_thick():
    tgt = np.zeros((60, 100, 3))
    tgt[:, :50] = 0.15
    tgt[:, 50:] = 0.9
    cv = OilCanvas(100, 60, seed=2)
    cv.autopaint(tgt, radii=(8, 4), seed=3)
    dark, light = cv.h[8:52, 6:42].mean(), cv.h[8:52, 58:94].mean()
    assert dark < 0.5 * light
    cv2 = OilCanvas(100, 60, seed=2)
    cv2.autopaint(tgt, radii=(8, 4), seed=3)
    assert np.array_equal(cv.h, cv2.h)


def test_bad_inputs_raise():
    with pytest.raises(ValueError):
        Brush(0)
    with pytest.raises(ValueError):
        Brush(10, shape="fan")
    cv = OilCanvas(20, 20)
    with pytest.raises(ValueError):
        cv.drag(Brush(5).load((1, 1, 1)), [[np.nan, 0]])
    with pytest.raises(ValueError):
        cv.glaze_layer((1, 1, 1), 0.5, mask=np.ones((3, 3)))
