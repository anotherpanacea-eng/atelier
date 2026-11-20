"""Procedural targets for the loaded-brush demo: a small still life on a folded woven cloth,
and plain shapes with normal maps. Generic test material only (no figures, no text)."""
import numpy as np
from scipy import ndimage as ndi


def _shade(nx, ny, nz, light=(-0.55, -0.6, 0.58)):
    l = np.asarray(light, np.float64)
    l = l / np.linalg.norm(l)
    return np.clip(nx * l[0] + ny * l[1] + nz * l[2], 0, 1)


def sphere(H, W, cx, cy, r):
    """Mask and normal map (x right, y down) of a sphere seen head on."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float64)
    dx, dy = (x - cx) / r, (y - cy) / r
    rr = dx * dx + dy * dy
    m = rr < 1.0
    nz = np.sqrt(np.clip(1.0 - rr, 0, 1))
    return m, np.stack([dx * m, dy * m, nz], -1)


def still_life(W=720, H=520, seed=5):
    """sRGB target (H, W, 3) in 0..1, masks and a normal map: a cream jug, two pears and a
    plum on a folded checked cloth against a dark wall."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:H, 0:W].astype(np.float64)
    img = np.zeros((H, W, 3))
    N = np.zeros((H, W, 3))
    N[..., 2] = 1.0
    # wall: warm dark grey, lighter upper left, a little mottled
    t = np.clip((x / W) * 0.6 + (y / H) * 0.4, 0, 1)
    mott = ndi.gaussian_filter(rng.normal(size=(H, W)), 18) * 6
    img[:] = np.array([0.36, 0.33, 0.29])[None, None] * (1.15 - 0.55 * t)[..., None] + 0.015 * mott[..., None]
    # cloth over the table, folds running across it
    top = 0.52 * H + 0.03 * H * np.sin(x / W * 3.0)
    cloth = y > top
    fold = np.zeros((H, W))
    for k in range(6):
        a = rng.uniform(-0.5, 0.5) + 0.45 * (k % 2)
        f = rng.uniform(0.012, 0.03)
        ph = rng.uniform(0, 2 * np.pi)
        amp = rng.uniform(8, 16)
        fold += amp * np.sin((x * np.cos(a) + y * np.sin(a)) * f + ph) * np.clip((y - top) / (0.25 * H), 0, 1)
    gy, gx = np.gradient(ndi.gaussian_filter(fold, 2))
    n = np.stack([-gx, -gy, np.ones_like(fold)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    sh = _shade(n[..., 0], n[..., 1], n[..., 2])
    # woven check in cloth coordinates, displaced by the folds
    u = x + 1.5 * fold
    v = (y - top) * 1.15 + 2.0 * fold
    bu = (np.mod(u, 64) < 22).astype(float)
    bv = (np.mod(v, 64) < 22).astype(float)
    tu = (np.abs(np.mod(u, 64) - 44) < 2).astype(float)
    tv = (np.abs(np.mod(v, 64) - 44) < 2).astype(float)
    base = np.array([0.58, 0.12, 0.10])
    dark = np.array([0.16, 0.20, 0.22])
    col = base[None, None] * (1 - 0.55 * bu - 0.55 * bv + 0.25 * bu * bv)[..., None] \
        + dark[None, None] * (0.5 * bu + 0.5 * bv)[..., None]
    col = col * (1 - 0.6 * np.maximum(tu, tv))[..., None] \
        + np.array([0.8, 0.7, 0.4]) * (0.6 * tu * (1 - tv))[..., None]
    cl = col * (0.35 + 0.95 * sh)[..., None]
    img[cloth] = cl[cloth]
    N[cloth] = n[cloth]
    masks = {"cloth": cloth}
    # jug: a turned body
    jx, jy, jw, jh = 0.36 * W, 0.50 * H, 0.10 * W, 0.20 * H
    prof = jw * (0.75 + 0.35 * np.sin(np.clip((y - (jy - jh)) / (1.6 * jh), 0, 1) * np.pi))
    jug = (np.abs(x - jx) < prof) & (y > jy - jh) & (y < jy + 0.55 * jh)
    jn = np.clip((x - jx) / np.maximum(prof, 1), -1, 1)
    jnorm = np.stack([jn, -0.15 * np.ones_like(jn), np.sqrt(1 - jn ** 2)], -1)
    js = _shade(jnorm[..., 0], jnorm[..., 1], jnorm[..., 2])
    jc = np.array([0.86, 0.80, 0.66])[None, None] * (0.25 + 0.85 * js)[..., None]
    spec = np.exp(-((jn + 0.45) / 0.08) ** 2) * (np.abs(y - (jy - 0.3 * jh)) < 0.45 * jh)
    jc = jc + 0.25 * spec[..., None]
    img[jug] = jc[jug]
    N[jug] = jnorm[jug]
    masks["jug"] = jug
    # fruit, each with a cool reflected rim and a warm turn
    fruit = np.zeros((H, W), bool)
    for (fx, fy, r, c) in [(0.56, 0.66, 0.07, (0.70, 0.62, 0.20)), (0.66, 0.70, 0.06, (0.62, 0.58, 0.18)),
                           (0.48, 0.77, 0.05, (0.30, 0.12, 0.25))]:
        sh_m = (((x - fx * W - 0.6 * r * W) / (1.2 * r * W)) ** 2
                + ((y - fy * H - 0.9 * r * W) / (0.45 * r * W)) ** 2) < 1
        img[sh_m & cloth & ~fruit] *= 0.55
        m, nn = sphere(H, W, fx * W, fy * H, r * W)
        s = _shade(nn[..., 0], nn[..., 1], nn[..., 2])
        warm = np.array(c)[None, None] * (0.2 + 0.95 * s)[..., None]
        rim = np.clip(0.9 - nn[..., 2], 0, 1) ** 2 * np.clip(nn[..., 0], 0, 1)
        warm = warm + np.array([0.10, 0.13, 0.18]) * rim[..., None]
        warm = warm + (np.clip(s - 0.93, 0, 1) * 3.0)[..., None]
        img[m] = warm[m]
        N[m] = nn[m]
        fruit |= m
    masks["fruit"] = fruit
    img = np.clip(img, 0, 1)
    img = np.stack([ndi.gaussian_filter(img[..., k], 0.7) for k in range(3)], -1)
    return img, masks, N
