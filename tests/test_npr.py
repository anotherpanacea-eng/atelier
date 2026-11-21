import numpy as np
import pytest

from atelier.kit.npr import exemplar as E
from atelier.kit.npr import guides as G
from atelier.kit.npr import lines as L
from atelier.kit.npr import mesh as M
from atelier.kit.npr import route as R
from atelier.kit.npr import tone as T
from atelier.kit.npr.synth import synthesize


def sphere(h=80, w=80, r=30, cx=40, cy=40):
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    d = r * r - (xx - cx) ** 2 - (yy - cy) ** 2
    return np.where(d > 0, np.sqrt(np.maximum(d, 0)), np.nan)


def test_normals_of_a_sphere():
    depth = sphere()
    n = G.normals_from_depth(depth)
    yy, xx = np.mgrid[0:80, 0:80].astype(float)
    inner = np.hypot(xx - 40, yy - 40) < 22
    expect = np.stack((xx - 40, yy - 40, np.nan_to_num(depth)), -1)
    expect /= np.linalg.norm(expect, axis=-1, keepdims=True)
    assert np.mean(np.sum(n[inner] * expect[inner], -1)) > .995
    assert np.allclose(n[~np.isfinite(depth)], (0, 0, 1))


def test_normals_do_not_straddle_a_jump():
    depth = np.zeros((20, 20))
    depth[:, 10:] = 50
    n = G.normals_from_depth(depth, jump=5)
    assert np.allclose(n[..., 2], 1)


def test_inflate_zero_on_boundary_and_peaks_inside():
    m = np.zeros((40, 40), bool)
    m[5:35, 5:35] = True
    z = G.inflate(m)
    assert z[~m].max() == 0
    assert z[20, 20] == z.max() > z[6, 20] > 0


def test_cast_shadow_falls_away_from_the_light():
    depth = np.zeros((60, 60))
    depth[25:35, 25:35] = 20          # a block on a ground
    sh = G.cast_shadow(depth, (1, 0, .5))   # light from the right
    assert sh[30, 15:24].mean() > .5        # left of the block is shaded
    assert sh[30, 37:46].mean() < .05       # right of it is lit


def test_lpe_guides_keys_and_split():
    g = G.lpe_guides(np.nan_to_num(sphere(), nan=-1.0), (-1, -1, 1), mask=np.isfinite(sphere()))
    for k in ("full", "diffuse", "shade", "split", "shadow", "ao", "rim", "spec", "normal"):
        assert k in g
    assert g["split"][25, 25] > .9 and g["split"][58, 58] < .2


def test_xtoon_levels():
    ramp = np.tile(np.linspace(0, 1, 200), (10, 1))
    out = T.xtoon(ramp, levels=3, softness=.01)
    plateaus = np.unique(np.round(out, 2))
    assert {0.0, 0.5, 1.0} <= set(plateaus)
    assert np.mean(np.isin(np.round(out, 2), (0, .5, 1))) > .75
    with pytest.raises(ValueError):
        T.xtoon(ramp, levels=1)


def test_principal_direction_crosses_a_cylinder():
    yy, xx = np.mgrid[0:60, 0:60].astype(float)
    depth = np.sqrt(np.maximum(25 ** 2 - (xx - 30) ** 2, 0)) + 1.0   # axis along y
    angle, strength = T.principal_directions(depth, sigma=2)
    a = angle[20:40, 22:38]
    # Most curved direction is along x (angle 0 or pi), with clear anisotropy.
    assert np.mean(np.abs(np.cos(a))) > .95
    assert np.mean(strength[20:40, 22:38]) > .8
    s_angle, coh = T.stroke_directions(depth, sigma=2)
    assert np.mean(np.abs(np.cos(s_angle[20:40, 22:38]))) > .95


def test_grid_mesh_drops_jump_triangles():
    depth = np.zeros((10, 10))
    depth[:, 5:] = 100
    v, f = M.grid_mesh(depth, step=1, jump=4)
    assert len(v) == 100
    z = v[f][..., 2]
    assert np.all(np.ptp(z, axis=1) <= 4)
    full_v, full_f = M.grid_mesh(np.zeros((10, 10)), step=1)
    assert len(full_f) == 2 * 81
    assert len(f) == 2 * 81 - 2 * 9


def test_buffer_lines_find_a_silhouette():
    depth = sphere()
    out = L.buffer_lines(depth, G.normals_from_depth(depth))
    yy, xx = np.mgrid[0:80, 0:80]
    r = np.hypot(xx - 40, yy - 40)
    assert out["outline"][(r > 27) & (r < 31)].mean() > .15
    assert out["outline"][r < 20].max() < .05
    assert out["all"].shape == depth.shape


def test_lost_and_found_fades_the_lit_side():
    a = np.zeros((40, 80), np.float32)
    a[20, :] = 1
    light = np.zeros((40, 80))
    light[:, :40] = 1                     # left half lit
    out = L.lost_and_found(a, light, seed=1, reach=1)
    assert out[19:22, 50:78].sum() > 1.5 * out[19:22, 2:30].sum()


def test_clean_lines_drops_specks_and_frame():
    depth = sphere()
    lines = {"outline": np.zeros((80, 80), np.float32), "crease": np.zeros((80, 80), np.float32),
             "suggestive": np.zeros((80, 80), np.float32)}
    lines["suggestive"][40, 40] = 1       # a speck
    lines["outline"][0, :] = 1            # the frame
    out = L.clean_lines(lines, depth, min_component=5)
    assert out["suggestive"].sum() == 0 and out["outline"].sum() == 0


def _stripes(h=48, w=48, seed=0):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    base = .5 + .4 * np.sin(xx / 2.0) * (yy / h)
    return np.clip(np.stack([base + .05 * rng.standard_normal((h, w))] * 3, -1), 0, 1).astype(np.float32)


def test_synthesis_reproduces_source_with_equal_guides():
    style = _stripes()
    yy, xx = np.mgrid[0:48, 0:48].astype(np.float32)
    guide = np.stack((xx / 48, yy / 48), -1) * 4
    out = synthesize(style, guide, guide, patch=5, levels=2, em_iters=(3, 3), seed=1, output="copy")
    assert np.mean(np.abs(out.image - style)) < .03


def test_synthesis_copies_exemplar_pixels_and_is_deterministic():
    style = E.procedural_exemplar(96, seed=2)
    ex = E.drawing_guides(style)
    tgt = np.full((64, 64), ex.paper, np.float32)
    tgt[16:48, 16:48] = ex.dark + .3 * (ex.paper - ex.dark)
    src = ex.guides["tone"][..., None] * 4
    a = synthesize(ex.style, src, tgt[..., None] * 4, patch=5, seed=4, output="copy")
    b = synthesize(ex.style, src, tgt[..., None] * 4, patch=5, seed=4, output="copy")
    assert np.array_equal(a.image, b.image)
    flat = ex.style.reshape(-1, 3)
    src_px = flat[a.nnf[..., 0] * ex.style.shape[1] + a.nnf[..., 1]]
    assert np.allclose(src_px, a.image)
    # Marks, not a flat fill: many distinct source patches, darker inside the square.
    assert len(np.unique(a.nnf.reshape(-1, 2), axis=0)) > 500
    lum = E.luminance(a.image)
    assert lum[20:44, 20:44].mean() < lum[:10].mean() - .05
    assert lum[20:44, 20:44].std() > .02


def test_synthesis_validates():
    s = np.zeros((20, 20, 3), np.float32)
    with pytest.raises(ValueError):
        synthesize(s, np.zeros((20, 20)), np.zeros((10, 10, 2)))
    with pytest.raises(ValueError):
        synthesize(s, np.zeros((20, 20)), np.zeros((10, 10)), patch=4)
    with pytest.raises(ValueError):
        synthesize(s, np.zeros((20, 20)), np.zeros((10, 10)), output="blend")


def test_procedural_exemplar_and_guides():
    st = E.procedural_exemplar(128, seed=0)
    assert st.shape == (128, 128, 3) and st.dtype == np.float32
    assert np.array_equal(st, E.procedural_exemplar(128, seed=0))
    ex = E.drawing_guides(st)
    assert ex.dark < ex.paper <= ex.light
    assert ex.guides["orient"].shape == (128, 128, 2)
    rot = E.rotations(st, angles=(0, 45, 90))
    assert rot.shape[0] <= 128 and rot.shape[1] > 128


def test_route_renders_with_buffer_lines():
    depth = sphere(64, 64, 24, 32, 32)
    ex = E.drawing_guides(E.procedural_exemplar(96, seed=1))
    res = R.render(depth, (-.5, -.5, .7), ex, lines="buffer", seed=0,
                   synth_args=dict(patch=5, levels=2, em_iters=(2, 1), pm_iters=2))
    assert res.rgb.shape == (64, 64, 3) and res.rgb.dtype == np.uint8
    lum = res.rgb.mean(-1)
    # Shadow side (lower right) darker than the lit side (upper left) of the ball.
    assert lum[40:48, 40:48].mean() < lum[18:26, 18:26].mean()


def test_lit_sphere_exemplar_carries_guides():
    ls = E.lit_sphere(E.procedural_exemplar(96, seed=1), size=64, seed=0,
                      synth_args=dict(patch=5, levels=2, em_iters=(2, 1), pm_iters=2))
    for k in ("full", "split", "nx", "ny", "mask", "tone", "orient"):
        assert k in ls.guides
    depth = sphere(48, 48, 18, 24, 24)
    res = R.render(depth, (-.5, -.5, .7), ls, lines=None,
                   synth_args=dict(patch=5, levels=2, em_iters=(2, 1), pm_iters=2))
    assert res.rgb.shape == (48, 48, 3)
    assert "normal" not in ls.guides      # the route does not mutate the exemplar


@pytest.mark.skipif(L.find_blender() is None, reason="Blender not installed")
def test_blender_lines_find_a_sphere_silhouette():
    depth = sphere(120, 120, 45, 60, 60)
    out = L.blender_lines(depth, step=1, thickness=2.0)
    yy, xx = np.mgrid[0:120, 0:120]
    r = np.hypot(xx - 60, yy - 60)
    assert out["outline"][(r > 42) & (r < 48)].mean() > .15
    assert out["outline"][r < 35].max() < .1


def test_find_blender_respects_env(monkeypatch, tmp_path):
    monkeypatch.setenv("ATELIER_BLENDER", str(tmp_path / "missing.exe"))
    assert L.find_blender() is None
    assert L.blender_lines(np.zeros((8, 8))) is None


def test_principal_direction_of_a_cylinder_along_x():
    yy, xx = np.mgrid[0:60, 0:60].astype(float)
    depth = np.sqrt(np.maximum(25 ** 2 - (yy - 30) ** 2, 0)) + 1.0   # axis along x, curved in y
    angle, strength = T.principal_directions(depth, sigma=2)
    assert np.mean(np.abs(np.sin(angle[22:38, 20:40]))) > .95


def test_backlight_and_weighted_vote_are_finite():
    g = G.lpe_guides(np.nan_to_num(sphere(), nan=-1.0), (0, 0, -1), mask=np.isfinite(sphere()))
    assert np.isfinite(g["spec"]).all() and g["spec"].max() == 0
    style = _stripes()
    tgt = np.zeros((32, 32, 1), np.float32)
    tgt[8:12, 8:12] = 50                     # a patch nothing in the source can match
    out = synthesize(style, np.zeros((48, 48, 1), np.float32), tgt, patch=5, levels=1, em_iters=(2,),
                     output="weighted", seed=0)
    assert np.isfinite(out.image).all()


def test_inflate_boundary_is_zero():
    m = np.zeros((20, 20), bool)
    m[4:16, 4:16] = True
    z = G.inflate(m)
    assert z[4, 10] == 0 and z[10, 10] > 0


def test_buffer_lines_raised_block_all_sides():
    depth = np.zeros((40, 40))
    depth[10:30, 10:30] = 20
    out = L.buffer_lines(depth)["outline"]
    for side in (out[10, 12:28], out[29, 12:28], out[12:28, 10], out[12:28, 29]):
        assert side.mean() > .3
    flat = L.buffer_lines(np.zeros((20, 20)))["outline"]
    assert flat.max() < .05


def test_smoothed_mesh_keeps_original_cuts_and_zero_em_level():
    depth = np.zeros((20, 20))
    depth[:, 10:] = 12
    v, f = M.grid_mesh(L.smooth_surface(depth, 3, jump=8), step=1, jump=8, cut_depth=depth)
    xs = v[f][..., 0]
    assert not np.any((xs.min(1) <= 9) & (xs.max(1) >= 10))
    style = _stripes()
    g = np.zeros((48, 48, 1), np.float32)
    out = synthesize(style, g, np.zeros((25, 23, 1), np.float32), patch=3, levels=2, em_iters=(1, 0),
                     output="vote")
    assert out.image.shape[:2] == (25, 23)
