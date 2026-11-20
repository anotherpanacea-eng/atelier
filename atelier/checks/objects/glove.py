"""A glove lying flat, half inside out: the fingers and the back of the hand right side out, the wrist
turned back over the palm so that its inner face shows.

The palm and the wrist are one strip of cloth in material coordinates, from the wrist's hem to the
knuckles. Turning it back by a length d puts a fold d in from the hem and lays the hem's end of the
strip, reversed, over the hand: the same face that was outside is now on the inside, so the inner face
(the `_lining` part) is the one that shows. The fold is a rounded roll. Fingers and thumb are flattened
tubes with rounded tips and joint creases.
"""
import numpy as np

from atelier.checks.objects.cloth import PartNames, button as sew_button, cloth, orient, smoothstep
from atelier.checks.objects.geometry import Parts, color, place, unit
from atelier.checks.objects.kit import Item

LEATHER = color(30, 12, 40)
LEATHER_IN = color(52, 14, 70)
BUTTON = color(22, 4, 60)

# finger: (base x, base z, angle in degrees toward +z, length, width)
_FINGERS = ((.090, .031, 6.0, .063, .0245), (.095, .008, 1.0, .071, .0255),
            (.092, -.015, -4.0, .066, .0245), (.083, -.036, -10.0, .052, .0215))
_PALM = .095
_CUFF = .07


def _section(th, w, h, lift=.42):
    """A flattened glove section: across (z) and up (y), creased at the two side edges, its
    underside a little below the floor (the floor hides it)."""
    lens = np.sin(th) * (.4 + .6 * np.abs(np.sin(th)) ** .5)
    return np.stack([.5 * w * np.cos(th), h * lift + .5 * h * lens], -1)


def _tube(line, widths, heights, th, *, cap=0.0, crease=()):
    """A flattened tube along a floor path `line` ((n, 3), x and z on the floor): rings of
    `_section`; cap = the length of a rounded closed end; crease = positions (fractions) of
    joint creases. Returns the grid (rows, len(th), 3)."""
    line = np.asarray(line, dtype=float)
    seg = np.linalg.norm(np.diff(line, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    L = s[-1]
    G = np.zeros((len(line), len(th), 3))
    for i in range(len(line)):
        t = unit(line[min(i + 1, len(line) - 1)] - line[max(i - 1, 0)])
        across = unit(np.cross([0.0, 1.0, 0.0], t))
        k = 1.0
        if cap and s[i] > L - cap:
            k = np.sqrt(max(0.0, 1 - ((s[i] - (L - cap)) / cap) ** 2))
        dent = 1.0
        for c in crease:
            dent -= .07 * np.exp(-((s[i] / L - c) / .025) ** 2)
        w = widths[i] * max(k, 0.0) * dent
        h = heights[i] * max(k, .0) ** .7 * (1 + .08 * (dent - 1))
        sec = _section(th, w, h)
        G[i] = line[i] + sec[:, :1] * across + sec[:, 1:2] * np.array([0.0, 1.0, 0.0])
    return G


def glove(at=(0.0, 0.0, 0.0), yaw=0.0, *, turned=.5, col=LEATHER, lining=LEATHER_IN,
          button_col=BUTTON, hand="left", button=True, step=.003, seed=0, name="glove"):
    """A glove lying on the floor at at = (x, y, z), fingers toward +x before yaw (degrees, turning
    +x toward -z as in `place`). turned in [0, 1]: how much of the wrist is turned back over the
    palm (0: right side out; 1: the turned hem reaches the knuckles). hand: "left" or "right" (a
    left glove lying palm down has its thumb toward -z before yaw). Meshes `name_body`,
    `name_lining`, `name_cuff` and, when the cuff button is not turned under, `name_button`.
    info: turned, fold (the fold line, world points), edge (the turned hem, world points),
    outline (the glove's floor outline)."""
    if not 0 <= turned <= 1:
        raise ValueError("turned must be in [0, 1]")
    if hand not in ("left", "right"):
        raise ValueError("hand must be 'left' or 'right'")
    rng = np.random.default_rng(seed)
    P = PartNames(name)
    body, inner, cuff, btn = Parts(), Parts(), Parts(), Parts()
    mirror = -1.0 if hand == "left" else 1.0
    nth = max(24, int(np.pi * .085 / step))
    th = np.linspace(0, 2 * np.pi, nth + 1)[:-1]
    up = np.array([0.0, 1.0, 0.0])

    # ---- palm and wrist: one strip in material coordinates m (m = 0 at the wrist, < 0 the cuff)
    rho = .0026                                          # half the fold's thickness: the roll's radius
    d = turned * (_CUFF + _PALM - .006) / 2              # the length turned back
    xf = -_CUFF + d                                      # where the fold sits
    nm = max(30, int((_CUFF + _PALM) / step))
    m = np.linspace(-_CUFF, _PALM - .004, nm + 1)
    if d > 0:                                            # rows close together round the fold
        roll = xf - np.linspace(0, np.pi * rho, 12)
        m = np.unique(np.concatenate([m, roll[roll > -_CUFF]]))   # only material the glove has
    width = np.interp(m, [-_CUFF, -.03, 0, .05, _PALM], [.09, .082, .08, .094, .096])
    height = np.interp(m, [-_CUFF, 0, .05, _PALM - .015, _PALM], [.014, .016, .02, .018, .011])
    wrink = rng.uniform(0, 2 * np.pi, 6)
    G = np.zeros((len(m), nth, 3))
    for i, mm in enumerate(m):
        off, x = 0.0, mm
        if mm < xf:                                      # turned back: round the roll, then over the hand
            run = xf - mm
            a = min(np.pi, run / rho)
            x = xf - rho * np.sin(a) + max(0.0, run - np.pi * rho)
            off = rho * (1 - np.cos(a))
        bunch = 1.0
        if mm < xf:                                      # the turned layer bunches in soft rings
            f = (xf - mm) / max(d, 1e-6)
            env = smoothstep(.04, .3, f)
            bunch += env * (.035 * np.sin(2 * np.pi * f * 1.7 + wrink[0] + .8 * np.cos(th - wrink[3]))
                            + .025 * np.sin(2 * np.pi * f * 3.9 + wrink[4] + 1.4 * np.sin(th + wrink[5])))
            bunch += .025 * np.sin(3 * th + wrink[1] + 7 * f)
        else:
            bunch += .015 * np.sin(5 * th + wrink[2] + 30 * mm)
        w = width[i] * bunch + 2 * off
        h = height[i] * (1 + .3 * (bunch - 1)) + 2 * off
        xw = np.interp(x, [-_CUFF, _PALM], [-_CUFF, _PALM])
        sec = _section(th, w, h)
        G[i] = np.stack([np.full(nth, xw), sec[:, 1], sec[:, 0]], -1)
    # palm end: rounded off under the fingers
    knuckle = G[-1]
    cap = [knuckle]
    kc = knuckle.mean(0)
    for a in np.linspace(.3, 1, 4):
        cap.append(kc + (knuckle - kc) * np.cos(a * np.pi / 2) + np.array([.008 * np.sin(a * np.pi / 2), 0, 0]))
    cap = np.array(cap)
    # the right side faces out on the untouched part of the strip
    G = orient(G, G - G.mean(axis=1, keepdims=True) if d == 0 else _out_where(G, m, xf), closed=True)
    split = int(np.searchsorted(m, 0.0))
    cloth(cuff, inner, G[:split + 1], col, lining, thickness=.0011, closed=True)
    cloth(body, inner, G[split:], col, lining, thickness=.0011, closed=True)
    cloth(body, inner, orient(cap, cap - kc, closed=True), col, lining, thickness=.0011, closed=True)

    # ---- fingers and thumb: right side out, joint creases, rounded tips
    tips = []
    for k, (bx, bz, ang, length, w) in enumerate(_FINGERS):
        a = np.deg2rad(ang + rng.uniform(-2, 2))
        n = max(14, int(length / step))
        s = np.linspace(-.028, length, n + 1)
        curl = rng.uniform(-.004, .004)
        line = np.stack([bx + s * np.cos(a), np.zeros_like(s), bz + s * np.sin(a) + curl * (s / length) ** 2], -1)
        wid = w * np.interp(s, [-.028, 0, length * .7, length], [1.0, 1.0, .93, .9])
        hei = np.interp(s, [-.028, -.01, 0, length], [.017, .0165, .0135, .0115])
        g = _tube(line, wid, hei, th, cap=w * .55, crease=(.35, .68))
        g = orient(g, g - g.mean(axis=1, keepdims=True), closed=True)
        cloth(body, inner, g, col, lining, thickness=.0011, closed=True)
        tips.append(line[-1])
    # the thumb leaves the palm's side near the wrist and lies at an angle
    a = np.deg2rad(36.0)
    s = np.linspace(-.03, .056, max(14, int(.086 / step)) + 1)
    line = np.stack([.036 + s * np.cos(a), np.zeros_like(s), .03 + s * np.sin(a) - .008 * (s / .056) ** 2], -1)
    wid = np.interp(s, [-.03, 0, .056], [.034, .027, .024])
    hei = np.interp(s, [-.02, 0, .058], [.017, .014, .012])
    g = _tube(line, wid, hei, th, cap=.012, crease=(.5,))
    g = orient(g, g - g.mean(axis=1, keepdims=True), closed=True)
    cloth(body, inner, g, col, lining, thickness=.0011, closed=True)

    # ---- the cuff button: on the back of the cuff; turned under (hidden) once the fold passes it
    btn_m = -.035
    show_button = button and btn_m >= xf
    if show_button:
        i = int(np.argmin(np.abs(m - btn_m)))
        j = int(np.argmax(G[i, :, 1]))                   # the top of the section
        c = G[i, j]
        sew_button(btn, c + up * .0008, up, button_col, r=.0042, h=.002)

    def world(p):
        p = np.asarray(p, dtype=float).copy()
        p[..., 2] *= mirror
        return place(p, yaw=yaw, at=at)

    meshes = []
    for parts, mesh_name in ((body, P.body), (inner, P.lining), (cuff, P.cuff)):
        mesh = parts.mesh(mesh_name)
        mesh = _placed(mesh, world, mirror)
        meshes.append(mesh)
    if show_button:
        meshes.append(_placed(btn.mesh(P.button, size=3), world, mirror))
    fold_ring = G[int(np.argmin(np.abs(m - xf)))] if d > 0 else G[0]
    edge_ring = G[0]
    outline = np.concatenate([G.reshape(-1, 3), np.array(tips)])
    return Item(meshes, info={"turned": float(turned), "fold": world(fold_ring), "edge": world(edge_ring),
                              "outline": world(outline)})


def _out_where(G, m, xf):
    """Outward directions for the strip, counting only the untouched rows (the turned rows face
    the other way by construction)."""
    out = G - G.mean(axis=1, keepdims=True)
    out[m < xf] = 0.0
    return out


def _placed(mesh, world, mirror):
    """A mesh moved into the world; a mirror (left hand) flips the winding back."""
    from atelier.checks.objects.camera import Mesh
    v = world(mesh.vertices)
    t = mesh.triangles if mirror > 0 else mesh.triangles[:, ::-1]
    tg = world(mesh.tangents) - world(np.zeros(3))
    return Mesh(mesh.name, v, t, mesh.color, tg, mesh.size, mesh.firm)
