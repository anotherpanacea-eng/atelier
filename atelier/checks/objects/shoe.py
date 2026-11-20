"""A court shoe lofted from fifteen stations heel to toe; it can stand or lie tipped on its side.

Two outer walls, the vamp over the toes, the lining (an inner wall wound the other way, so it
is lit from inside), the insole seen through the mouth, the sole and a slim heel. The mouth's
near edge can carry a light-driven highlight path.
"""
import numpy as np

from atelier.kit.scene_kit import sstep
from atelier.checks.objects.geometry import Parts, color, turn_x, turn_y, unit
from atelier.checks.objects.highlight import HighlightPath
from atelier.checks.objects.kit import Item

UPPER = color(30, 20, 322)
LINING = color(60, 24, 50)
SOLE = color(42, 20, 58)


def shoe(at=(0.0, 0.0), yaw=0.0, *, tipped=False, length=.25, heel=.055, col=UPPER, lining=LINING,
         sole=SOLE, flip=False, rim=True, name="shoe", seed=0):
    """A shoe on the floor at at = (x, z), its toe pointing along yaw (0 = +x, 90 = +z).
    tipped lays it on its side (rolled 82 degrees). Returns an Item with the shoe and its lining
    as two meshes (`name` and `name_lining`) and, if rim, a highlight path along the mouth."""
    k = length / .25
    t = np.linspace(0, 1, 15)
    ys = k * (heel * (1 - sstep(t, .16, .62)) + .007 * sstep(t, .84, 1.0))
    w = k * np.interp(t, [0, .05, .2, .4, .62, .8, .93, 1.0], [.017, .027, .031, .030, .042, .038, .022, .007])
    hu = k * np.interp(t, [0, .1, .35, .55, .66, .8, 1.0], [.060, .056, .036, .033, .040, .033, .011])
    hr = hu + k * .012 * sstep(t, .58, .72) * (1 - sstep(t, .8, 1.0))
    x = t * length
    sgn = -1.0 if flip else 1.0
    SL = np.stack([x, ys, -w * sgn], -1)
    SR = np.stack([x, ys, w * sgn], -1)
    TL = np.stack([x, ys + hu, -w * 1.04 * sgn], -1)
    TR = np.stack([x, ys + hu, w * 1.04 * sgn], -1)
    RG = np.stack([x, ys + hr, 0 * x], -1)
    mouth = int(np.searchsorted(t, .60))
    heel_top = np.array([(.012 * k, ys[1] - .002, -.016 * k), (.050 * k, ys[3] - .002, -.016 * k),
                         (.050 * k, ys[3] - .002, .016 * k), (.012 * k, ys[1] - .002, .016 * k)])
    heel_bot = np.array([(.022 * k, 0, -.007 * k), (.038 * k, 0, -.007 * k), (.038 * k, 0, .007 * k), (.022 * k, 0, .007 * k)])
    allp = [SL, SR, TL, TR, RG, heel_top, heel_bot]
    cx = np.array([length * .5, 0.0, 0.0])
    roll = (82.0 * sgn) if tipped else 0.0

    def T0(p):
        return turn_x(np.asarray(p, dtype=float) - cx, roll)

    low = min(float(T0(p)[:, 1].min()) for p in allp)

    def T(p):
        q = T0(p) - np.array([0.0, low, 0.0])
        return turn_y(q, yaw) + np.array([at[0], 0.0, at[1]])

    SL, SR, TL, TR, RG, heel_top, heel_bot = (T(p) for p in allp)
    ax = turn_y(turn_x(np.array([1.0, 0, 0]), roll), yaw)
    outer, inner = Parts(), Parts()
    lift = .0015
    for i in range(len(t) - 1):
        j = i + 1
        mid = .25 * (SL[i] + SR[i] + TL[j] + TR[j])
        for So, To in ((SL, TL), (SR, TR)):
            q = [So[i], So[j], To[j], To[i]]
            c = .25 * sum(q)
            outer.poly(q, col, ax, outward=c - mid)
            nrm = unit(c - mid)                   # the lining: the same wall a little inside, facing in
            inner.poly([p - lift * nrm for p in q], lining, ax, outward=mid - c)
        ins = [SL[i] + (TL[i] - SL[i]) * .12, SL[j] + (TL[j] - SL[j]) * .12,
               SR[j] + (TR[j] - SR[j]) * .12, SR[i] + (TR[i] - SR[i]) * .12]
        up_in = .25 * (TL[i] + TR[i] + TL[j] + TR[j]) - .25 * sum(ins)
        inner.poly(ins, lining, ax, outward=up_in)
        if i >= mouth:                            # the vamp over the toes, lined inside
            for Tx in (TL, TR):
                q = [Tx[i], Tx[j], RG[j], RG[i]]
                c = .25 * sum(q)
                outer.poly(q, col, ax, outward=c - mid)
                nrm = unit(c - mid)
                inner.poly([p - lift * nrm for p in q], lining, ax, outward=mid - c)
        q = [SL[i], SL[j], SR[j], SR[i]]
        outer.poly(q, sole, ax, outward=.25 * sum(q) - mid)
    back = [SL[0], SR[0], TR[0], TL[0]]
    outer.poly(back, col, TL[0] - SL[0], outward=-ax)
    hm = .5 * (heel_top.mean(0) + heel_bot.mean(0))
    heel_col = tuple(.8 * v for v in col)
    for i in range(4):
        j = (i + 1) % 4
        q = [heel_top[i], heel_top[j], heel_bot[j], heel_bot[i]]
        outer.poly(q, heel_col, heel_bot[0] - heel_top[0], outward=.25 * sum(q) - hm)
    outer.poly(list(heel_bot), heel_col, heel_bot[1] - heel_bot[0], outward=heel_bot.mean(0) - hm)
    item = Item([outer.mesh(name), inner.mesh(name + "_lining")],
                info={"points": np.concatenate([SL, SR, TL, TR, heel_bot]), "toe": .5 * (SL[-1] + TL[-1]),
                      "heel": heel_bot.mean(0), "axis": ax, "mouth": mouth})
    if rim:
        # the edge of the mouth, both sides round the heel: lit where it faces the lamp
        edge = np.concatenate([TL[mouth - 1::-1], TR[:mouth]])
        around = np.concatenate([TL[mouth - 1::-1] - SL[mouth - 1::-1], TR[:mouth] - SR[:mouth]])
        centre = .5 * (TL[:mouth].mean(0) + TR[:mouth].mean(0))
        side = edge - centre
        side = side - (side @ ax)[:, None] * ax * .5
        normals = unit(unit(around) + 1.2 * unit(side))
        item.highlights.append(HighlightPath(name + "_rim", edge, normals, color=(.98, .86, .74),
                                             width=.0035, shine=10, seed=seed))
    return item
