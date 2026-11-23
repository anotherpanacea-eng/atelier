"""Glazed oil medium: repaints any composition as a 19th-century landscape oil.

Pipeline (each step after a published method, see __init__.py):
  1. haze planes      depth -> 3-5 flat aerial-perspective planes (painters' simplification)
  2. palette snap     colours pulled into a period-pigment KM gamut (km.py)
  3. toned ground     warm imprimatura, KM layer
  4. underpainting    thin burnt-umber monochrome, KM glaze by darkness
  5. body strokes     Hertzmann 1998 multi-scale curved strokes; brush size capped by depth plane;
                      sky and water forced horizontal and blended
  6. glazes           warm veil over everything, deeper in shadows (Gifford), KM layer formula
  7. surface          LIC bristle grain along stroke field (Cabral & Leedom 1993), impasto only
                      in the top lights (IMPaSTo-style height), plain-weave canvas, raking light,
                      varnish
Inputs: target sRGB image; optional depth (0 near .. 1 far, sky = 1) and masks.
"""
import numpy as np, cv2, math
from scipy import ndimage as ndi
from . import km, brush

def lum(lin):
    return (np.asarray(lin, np.float32) @ np.array([0.2126, 0.7152, 0.0722], np.float32)).astype(np.float32)

# ------------------------------------------------------------------ 1. haze planes
def haze_planes(lin, depth, sun_xy, planes=(0.0, 0.25, 0.5, 0.75, 0.93), strength=0.55, sky=None):
    """Quantise depth into flat planes; each plane is pulled toward the horizon
    sky colour (warm toward the sun, cooler away) and loses local contrast."""
    H, W = depth.shape
    # horizon sky colour: median of sky pixels just above the land line
    if sky is not None and sky.any():
        rows = np.where(sky.any(1))[0]
        band = sky.copy(); band[: max(rows.max() - H // 12, 0)] = False
        hz = np.median(lin[band], 0) if band.any() else np.median(lin[sky], 0)
    else:
        hz = np.median(lin[depth > 0.9], 0)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dsun = np.hypot((xx - sun_xy[0]) / W, (yy - sun_xy[1]) / W)
    warm = np.clip(1 - dsun / 0.6, 0, 1)[..., None]
    cool = hz * np.array([0.82, 0.88, 1.12], np.float32)
    warmc = hz * np.array([1.12, 1.0, 0.82], np.float32)
    hcol = cool * (1 - warm) + warmc * warm
    q = np.digitize(depth, planes[1:]).astype(np.float32) / (len(planes) - 1)
    q = cv2.GaussianBlur(q, (0, 0), 2.0)  # soften plane seams
    f = (q ** 1.4 * strength)[..., None]
    land = np.ones_like(depth, bool) if sky is None else ~sky
    out = lin.copy()
    # contrast loss per plane: blend toward a blurred version
    blur = cv2.GaussianBlur(lin, (0, 0), 3.0)
    dc = (q ** 1.2 * 0.6)[..., None]
    out = out * (1 - dc) + blur * dc
    out = out * (1 - f) + hcol * f
    out[~land] = lin[~land]
    return out, q

# ------------------------------------------------------------------ foliage massing
def foliage_mask(lin, sky, depth, scale=1.0):
    L = lum(lin)
    m = cv2.GaussianBlur(L, (0, 0), 2 * scale)
    v = cv2.GaussianBlur((L - m) ** 2, (0, 0), 3 * scale)
    tex = np.sqrt(v) / (m + 0.02)
    f = (tex > 0.22) & ~sky & (depth < 0.9)
    f = cv2.morphologyEx(f.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    f = cv2.morphologyEx(f, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    return cv2.GaussianBlur(f.astype(np.float32), (0, 0), 3)

def mass_foliage(lin, fmask, rng, scale=1.0):
    """Hudson River foliage: a dark mass, lit clumps on the light side, no confetti.
    Value comes from a smoothed luminance; clumps from thresholded blurred noise
    so lit dabs gather into leaf-clusters (after Durand, Cropsey details)."""
    H, W, _ = lin.shape
    hard = (fmask > 0.5).astype(np.float32)
    def mblur(img, sg):
        num = cv2.GaussianBlur(img * (hard[..., None] if img.ndim == 3 else hard), (0, 0), sg)
        den = cv2.GaussianBlur(hard, (0, 0), sg) + 1e-4
        return num / (den[..., None] if img.ndim == 3 else den)
    col = mblur(lin, 5 * scale)
    L = lum(mblur(lin, 7 * scale))
    clump = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 2.2 * scale)
    clump = clump / (clump.std() + 1e-6)
    sel = fmask > 0.5
    lo, hi = (np.quantile(L[sel], [0.3, 0.75]) if sel.any() else (0.05, 0.2))
    t = np.clip((L - lo) / (hi - lo + 1e-6), 0, 1)      # 0 = in shadow, 1 = lit side
    lit = (clump + 1.6 * (t - 0.5) * 2 > 0.6).astype(np.float32)
    lit = cv2.GaussianBlur(lit, (0, 0), 0.8)
    dark = col * 0.68                                    # the mass
    light = col * (1.18 + 0.15 * clump[..., None].clip(0, 2))  # lit dabs
    mid = col * 0.92
    out = dark * (1 - t[..., None]) + mid * t[..., None]
    out = out * (1 - lit[..., None]) + light * lit[..., None]
    # sky holes: keep bright gaps from the original where it was much lighter
    hole = (lum(lin) > lum(col) * 1.8) & (lum(lin) > hi * 2)
    hole = cv2.GaussianBlur(hole.astype(np.float32), (0, 0), 0.7)[..., None]
    out = out * (1 - hole) + lin * hole
    return lin * (1 - hard[..., None]) + out * hard[..., None]

# ------------------------------------------------------------------ helpers
def sobel_dir(ref_lum, sigma):
    g = cv2.GaussianBlur(ref_lum, (0, 0), sigma)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    # structure tensor smoothing for a coherent flow
    jxx = cv2.GaussianBlur(gx * gx, (0, 0), sigma * 1.5)
    jyy = cv2.GaussianBlur(gy * gy, (0, 0), sigma * 1.5)
    jxy = cv2.GaussianBlur(gx * gy, (0, 0), sigma * 1.5)
    ang = 0.5 * np.arctan2(2 * jxy, jxx - jyy)  # gradient orientation
    mag = np.sqrt(np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) + 1e-12)
    # stroke direction is perpendicular to the gradient
    return ang + np.pi / 2, mag

# ------------------------------------------------------------------ 5. body strokes
def paint_layer(canvas, ref, R, flow_ang, flow_mag, horiz_mask, height, dirmap, thick, rng,
                T=0.035, maxlen=12, minlen=2, opacity=0.92, jitter=0.03, skip=None,
                grid_scale=1.0, impasto_thresh=None, lum_ref=None):
    H, W, _ = canvas.shape
    diff = np.abs(canvas - ref).sum(-1)
    step = max(1, int(R * grid_scale))
    strokes = []
    for y0 in range(0, H, step):
        for x0 in range(0, W, step):
            cell = diff[y0:y0 + step, x0:x0 + step]
            if skip is not None and skip[min(y0 + step // 2, H - 1), min(x0 + step // 2, W - 1)]:
                continue
            if cell.mean() < T:
                continue
            iy, ix = np.unravel_index(cell.argmax(), cell.shape)
            strokes.append((y0 + iy, x0 + ix))
    order = rng.permutation(len(strokes))
    lw = max(1, int(round(R)))
    for k in order:
        y, x = strokes[k]
        c = ref[y, x].copy()
        # painterly variation: value and temperature jitter
        c = c * (1 + rng.normal(0, jitter)) + rng.normal(0, jitter * 0.3, 3) * c.mean()
        c = np.clip(c, 0, 1)
        pts = [(x, y)]
        px, py = float(x), float(y)
        hz = horiz_mask[y, x]
        dx_prev, dy_prev = 0.0, 0.0
        L = maxlen * (2 if hz else 1)
        for i in range(L):
            ix, iy = int(px), int(py)
            if not (0 <= ix < W and 0 <= iy < H):
                break
            if i > minlen and np.abs(ref[iy, ix] - canvas[iy, ix]).sum() < np.abs(ref[iy, ix] - c).sum():
                break
            if hz:
                a = rng.normal(0, 0.06)
            else:
                if flow_mag[iy, ix] < 1e-4 and i > 0:
                    a = math.atan2(dy_prev, dx_prev)
                else:
                    a = flow_ang[iy, ix]
            dx, dy = math.cos(a), math.sin(a)
            if dx * dx_prev + dy * dy_prev < 0:
                dx, dy = -dx, -dy
            if i > 0:  # curvature filter
                dx, dy = 0.6 * dx + 0.4 * dx_prev, 0.6 * dy + 0.4 * dy_prev
                n = math.hypot(dx, dy) + 1e-9; dx /= n; dy /= n
            px += R * dx; py += R * dy
            dx_prev, dy_prev = dx, dy
            pts.append((int(round(px)), int(round(py))))
        if len(pts) < 2:
            pts.append((pts[0][0] + 1, pts[0][1]))
        pts_np = np.array(pts, np.int32)
        x0 = max(pts_np[:, 0].min() - lw - 2, 0); x1 = min(pts_np[:, 0].max() + lw + 3, W)
        y0 = max(pts_np[:, 1].min() - lw - 2, 0); y1 = min(pts_np[:, 1].max() + lw + 3, H)
        if x1 <= x0 or y1 <= y0:
            continue
        m = np.zeros((y1 - y0, x1 - x0), np.uint8)
        # taper: draw slightly thinner at the ends by two passes
        cv2.polylines(m, [pts_np - [x0, y0]], False, 255, thickness=lw, lineType=cv2.LINE_AA)
        a = (m.astype(np.float32) / 255.0) * opacity
        if a.max() == 0:
            continue
        sub = canvas[y0:y1, x0:x1]
        sub[:] = sub * (1 - a[..., None]) + c * a[..., None]
        # stroke direction for the bristle field (doubled-angle encoding)
        ang = math.atan2(pts_np[-1, 1] - pts_np[0, 1], pts_np[-1, 0] - pts_np[0, 0] + 1e-9)
        dsub = dirmap[y0:y1, x0:x1]
        dsub[:] = dsub * (1 - a[..., None]) + np.array([math.cos(2 * ang), math.sin(2 * ang)], np.float32) * a[..., None]
        # paint thickness: thin overall; impasto only in the top lights
        t = thick
        if impasto_thresh is not None and lum(c) > impasto_thresh:
            t = thick * 6
        hsub = height[y0:y1, x0:x1]
        hsub[:] = hsub * (1 - 0.5 * a) + t * a
    return len(strokes)

def trace_layer(canvas, ref, R, flow_ang, flow_mag, horiz_mask, fol_mask, rng, T, maxlen, skip, jitter):
    """Hertzmann start points + curved tracing; returns stroke groups for the brush."""
    H, W, _ = canvas.shape
    diff = np.abs(canvas - ref).sum(-1)
    step = max(1, int(R))
    starts = []
    for y0 in range(0, H, step):
        for x0 in range(0, W, step):
            cy = min(y0 + step // 2, H - 1); cx = min(x0 + step // 2, W - 1)
            if skip is not None and skip[cy, cx]:
                continue
            cell = diff[y0:y0 + step, x0:x0 + step]
            if cell.mean() < T:
                continue
            iy, ix = np.unravel_index(cell.argmax(), cell.shape)
            starts.append((y0 + iy, x0 + ix))
    groups = {"fol": [], "hz": [], "gen": []}
    for k in rng.permutation(len(starts)):
        y, x = starts[k]
        c = ref[y, x].astype(np.float64)
        c = np.clip(c * (1 + rng.normal(0, jitter)) + rng.normal(0, jitter * 0.3, 3) * c.mean(), 0, 1)
        hz = bool(horiz_mask[y, x]); fo = fol_mask[y, x] > 0.5
        L = maxlen * (2 if hz else 1)
        if fo:
            L = max(2, maxlen // 3)
        pts = [(x + 0.5, y + 0.5)]
        px, py = float(x), float(y); dxp, dyp = 0.0, 0.0
        stepl = R * (0.7 if fo else 1.0)
        for i in range(L):
            ix, iy = int(px), int(py)
            if not (0 <= ix < W and 0 <= iy < H):
                break
            if i > 1 and np.abs(ref[iy, ix] - canvas[iy, ix]).sum() < np.abs(ref[iy, ix] - c).sum():
                break
            if hz:
                a = rng.normal(0, 0.05)
            elif fo:
                a = flow_ang[iy, ix] + rng.normal(0, 0.5) if i == 0 else math.atan2(dyp, dxp) + rng.normal(0, 0.35)
            else:
                a = flow_ang[iy, ix] if flow_mag[iy, ix] > 1e-4 or i == 0 else math.atan2(dyp, dxp)
            dx, dy = math.cos(a), math.sin(a)
            if dx * dxp + dy * dyp < 0:
                dx, dy = -dx, -dy
            if i > 0:
                dx, dy = 0.6 * dx + 0.4 * dxp, 0.6 * dy + 0.4 * dyp
                n = math.hypot(dx, dy) + 1e-9; dx /= n; dy /= n
            px += stepl * dx; py += stepl * dy; dxp, dyp = dx, dy
            pts.append((px, py))
        if len(pts) < 2:
            a = flow_ang[y, x]
            pts.append((x + 0.5 + math.cos(a) * R * 0.8, y + 0.5 + math.sin(a) * R * 0.8))
        groups["fol" if fo else ("hz" if hz else "gen")].append((pts, c))
    return groups

def render_group(canvas, height, dirmap, strokes, width, thick, opac, rng, pickup, dry, ts, te, nb, imp=None, impf=5.0):
    if not strokes:
        return
    offs = np.zeros(len(strokes) + 1, np.int64)
    allp = []
    for i, (p, c) in enumerate(strokes):
        allp.extend(p); offs[i + 1] = offs[i] + len(p)
    pts = np.array(allp, np.float64)
    cols = np.array([c for _, c in strokes], np.float32)
    n = len(strokes)
    widths = (width * rng.uniform(0.75, 1.25, n)).astype(np.float64)
    th = np.full(n, thick, np.float64)
    if imp is not None:
        th[lum(cols) > imp] *= impf
    op = np.clip(opac * rng.uniform(0.85, 1.0, n), 0, 1).astype(np.float64)
    seeds = rng.randint(0, 1 << 30, n).astype(np.int64)
    brush.render(canvas, height, dirmap, pts, offs, cols.astype(np.float64), widths, op, th, seeds,
                 pickup, dry, ts, te, nb)

# ------------------------------------------------------------------ 7. surface
def lic(noise, dirmap, length=10):
    """Line integral convolution of noise along the stroke direction field."""
    H, W = noise.shape
    ang = 0.5 * np.arctan2(dirmap[..., 1], dirmap[..., 0])
    dx, dy = np.cos(ang).astype(np.float32), np.sin(ang).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    acc = noise.copy(); n = 1
    for sgn in (1, -1):
        px, py = xx.copy(), yy.copy()
        for i in range(length):
            px += sgn * dx; py += sgn * dy
            acc += cv2.remap(noise, px, py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            n += 1
    return acc / n

def weave(H, W, period=7.0, rng=None):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    jit = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 6) * 2.0
    u = (xx + jit) / period * np.pi; v = (yy - jit) / period * np.pi
    warp = np.abs(np.sin(u)) * (0.5 + 0.5 * np.sign(np.sin(v)) * np.cos(u * 0) )
    weft = np.abs(np.sin(v)) * (0.5 - 0.5 * np.sign(np.sin(u)))
    w = np.maximum(np.abs(np.sin(u)) * (np.sin(v) > 0), np.abs(np.sin(v)) * (np.sin(u) <= 0))
    thread = 0.85 + 0.15 * cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 20)
    return (w * thread).astype(np.float32)

def shade(height, light=(-0.6, -0.7, 0.55), strength=2.5):
    gx = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=3) * strength
    gy = cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=3) * strength
    n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    l = np.array(light, np.float32); l /= np.linalg.norm(l)
    diff = n @ l
    h = l + np.array([0, 0, 1], np.float32); h /= np.linalg.norm(h)
    spec = np.clip(n @ h, 0, 1) ** 60
    return diff / l[2], spec

# ------------------------------------------------------------------ driver
def paint(target_srgb, depth=None, sky=None, water=None, foliage=None, detail=None, sun_xy=None, seed=1, scale=1.0,
          haze=0.5, ground=("lead_white", "raw_sienna", "yellow_ochre"), log=print):
    rng = np.random.RandomState(seed)
    H, W, _ = target_srgb.shape
    lin = km.srgb_to_lin(target_srgb.astype(np.float32))
    if depth is None:
        depth = np.zeros((H, W), np.float32)
    if sky is None:
        sky = depth > 0.97
    if water is None:
        water = np.zeros((H, W), bool)
    if sun_xy is None:
        L = lum(lin) * sky
        sun_xy = np.unravel_index(cv2.GaussianBlur(L, (0, 0), 15).argmax(), L.shape)[::-1]
    # 1-2. haze planes + palette
    tgt, plane = haze_planes(lin, depth, sun_xy, strength=haze, sky=sky)
    fmask = foliage_mask(tgt, sky, depth, scale) if foliage is None else cv2.GaussianBlur(foliage.astype(np.float32), (0, 0), 1.5 * scale)
    if detail is None:
        detail = np.zeros((H, W), bool)
    tgt = mass_foliage(tgt, fmask, rng, scale)
    tgt = km.to_palette(tgt, 0.6).astype(np.float32)
    log("haze+palette done")
    # 3. toned ground (imprimatura): white + a little raw sienna + ochre
    conc = np.zeros(len(km.NAMES), np.float32)
    conc[km.NAMES.index(ground[0])] = 0.82
    conc[km.NAMES.index(ground[1])] = 0.10
    conc[km.NAMES.index(ground[2])] = 0.08
    canvas = (np.ones((H, W, 3), np.float32) * km.mix_R(conc)).astype(np.float32)
    # 4. underpainting: burnt umber glaze, thickness by darkness of a blurred target
    dark = 1 - np.clip(lum(cv2.GaussianBlur(tgt, (0, 0), 6 * scale)) / 0.5, 0, 1)
    K, S = km.glaze_KS("burnt_umber", 1.0)
    canvas = km.layer_over(canvas, K, S, (dark ** 1.3 * 1.2)[..., None]).astype(np.float32)
    under = canvas.copy()
    log("ground+underpainting done")
    # 5. body strokes, coarse to fine
    height = np.zeros((H, W), np.float32)
    dirmap = np.zeros((H, W, 2), np.float32)
    horiz = (sky | water)
    tl = lum(tgt)
    imp = np.quantile(tl, 0.965)
    radii = [r * scale for r in (28, 14, 7, 3.5, 1.8)]
    canvas = canvas.astype(np.float64); height = height.astype(np.float64); dirmap = dirmap.astype(np.float64)
    for li, R in enumerate(radii):
        ref = cv2.GaussianBlur(tgt, (0, 0), max(R * 0.5, 0.6)).astype(np.float32)
        ang, mag = sobel_dir(lum(ref), max(R * 0.6, 1.0))
        skip = None
        if li >= 2:
            skip = (sky | (plane > 0.97)) & ~detail
        if li == 4:
            skip = (sky | water | (plane > 0.9)) & ~detail
        g = trace_layer(canvas.astype(np.float32), ref, R, ang, mag, horiz, fmask, rng,
                        T=(0.0 if li == 0 else 0.018 + 0.006 * li), maxlen=10 if li < 3 else 6,
                        skip=skip, jitter=0.025 + 0.01 * li)
        th = 0.25 + 0.15 * li
        impx = imp if li >= 2 else None
        render_group(canvas, height, dirmap, g["hz"], 2.2 * R, th * 0.5, 0.9, rng, pickup=0.6, dry=0.3, ts=0.2, te=0.3, nb=14)
        render_group(canvas, height, dirmap, g["gen"], 2.0 * R, th, 0.95, rng, pickup=0.35, dry=0.5, ts=0.15, te=0.35, nb=10, imp=impx)
        render_group(canvas, height, dirmap, g["fol"], 1.7 * R, th, 0.97, rng, pickup=0.15, dry=0.6, ts=0.25, te=0.6, nb=6, imp=impx)
        if li == 1:
            sm = cv2.GaussianBlur(tgt, (0, 0), 2.0 * scale)
            drag = cv2.blur(canvas.astype(np.float32), (int(41 * scale) | 1, 1))
            sb = sm * 0.8 + drag * 0.2
            m = cv2.GaussianBlur(sky.astype(np.float32), (0, 0), 2)[..., None]
            canvas = canvas * (1 - m) + sb * m
        log(f"layer R={R:.1f}: fol {len(g['fol'])} hz {len(g['hz'])} gen {len(g['gen'])}")
    canvas = canvas.astype(np.float32); height = height.astype(np.float32); dirmap = dirmap.astype(np.float32)
    body = canvas.copy()
    # 6. glazes: warm veil (raw sienna) everywhere, deeper in shadows
    L = lum(canvas)
    veil = 0.05 + 0.15 * (1 - np.clip(L / 0.2, 0, 1)) ** 1.5
    K, S = km.glaze_KS("raw_sienna", 0.5)
    canvas = km.layer_over(canvas, K, S, veil[..., None])
    deep = 0.12 * (1 - np.clip(L / 0.05, 0, 1)) ** 1.5   # brown-black glaze deepens the darkest darks
    K, S = km.glaze_KS("burnt_umber", 1.0)
    canvas = km.layer_over(canvas, K, S, deep[..., None]).astype(np.float32)
    # 7. surface
    noise = rng.normal(0, 1, (H, W)).astype(np.float32)
    grain = lic(noise, dirmap, length=int(6 * scale) + 4)
    grain = grain / (grain.std() + 1e-6)
    paint_h = cv2.GaussianBlur(height, (0, 0), 0.8) + grain * 0.06 * (0.4 + height)
    wv = weave(H, W, period=4.0 * scale, rng=rng)
    thin = np.clip(1 - height / 0.6, 0, 1) * 0.5
    thin = np.maximum(thin, cv2.GaussianBlur(sky.astype(np.float32), (0, 0), 4) * 0.9)
    total_h = paint_h + wv * 0.12 * thin
    # glaze pools in weave valleys: thin areas get slightly darker in the valleys
    canvas = canvas * (1 - 0.035 * thin[..., None] * (1 - wv[..., None]))
    canvas = canvas * (1 + 0.025 * grain[..., None] * (1 - thin[..., None] * 0.5))
    diff, spec = shade(total_h, strength=0.7 / scale)
    lit = canvas * (0.9 + 0.1 * diff[..., None]) + spec[..., None] * 0.03
    # varnish: faint warm tone + gentle contrast
    lit = lit * np.array([1.0, 0.985, 0.94], np.float32)
    out = km.lin_to_srgb(lit)
    return dict(fmask=fmask, final=out, under=km.lin_to_srgb(under), body=km.lin_to_srgb(body),
                target=km.lin_to_srgb(tgt), height=total_h)
