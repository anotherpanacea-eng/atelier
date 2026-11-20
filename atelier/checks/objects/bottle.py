"""A pill bottle lying on its side, with a wrapped label and a few pills beside it.

The bottle is turned on a level axis: a flat base, the body, a curved shoulder, a short neck and
a cap of its own shape (a little narrower than the body, fluted round its side, bevelled at its
flat end). The label is a wrapped surface patch (atelier.checks.objects.label): square-ended, lying on
the cylinder, lit by the scene's light. The long highlight is a highlight path down the body at
the turn that sends the light toward the eye; it fades over the shoulder and runs weaker over
the matte label. The pills are small solids resting on the top. No dab is used for any of it.
"""
import numpy as np

from atelier.checks.objects.geometry import Parts, color, frame, lathe, unit
from atelier.checks.objects.highlight import HighlightPath
from atelier.checks.objects.kit import Item, LIGHT
from atelier.checks.objects.label import wrapped_label

AMBER = color(50, 50, 62)
CAP = color(86, 5, 250)
PAPER = color(90, 6, 92)
PILL = color(92, 4, 95)


def _profile(r, body, shoulder, neck, neck_r):
    prof = [(0.0, r * .93), (.0015, r)]
    prof += [(body, r)]
    for k in np.linspace(0, 1, 6)[1:]:                    # a quarter round from the body to the neck
        prof.append((body + shoulder * np.sin(k * np.pi / 2), neck_r + (r - neck_r) * np.cos(k * np.pi / 2)))
    prof.append((body + shoulder + neck, neck_r))
    return prof


def pill_bottle(at=(0.0, 0.0, 0.0), yaw=0.0, *, r=.019, body=.062, shoulder=.011, neck=.008, cap_len=.021,
                col=AMBER, cap_col=CAP, label_col=PAPER, pill_col=PILL, label=(.2, .8), wrap=(-135.0, 125.0),
                pills=3, light=LIGHT, eye=None, seed=0, name="bottle"):
    """A bottle lying on a level top at height at[1], the middle of its body over (at[0], at[2]),
    its axis along yaw (degrees from +x toward +z), base at the -axis end, cap at the +axis end.
    label = where the label runs along the body (fractions); wrap = its angular extent in degrees,
    measured from straight up toward +z of the axis frame. Meshes: `name`, `name_cap`,
    `name_label`, `name_pills`. info gives the axis, the label's geometry and the pills."""
    a = np.array([np.cos(np.deg2rad(yaw)), 0.0, np.sin(np.deg2rad(yaw))])
    up = np.array([0.0, 1.0, 0.0])
    e1, e2 = frame(a, up)                                    # e1 is straight up
    neck_r = .62 * r
    total = body + shoulder + neck
    centre = np.asarray(at, dtype=float) + up * r
    base = centre - a * (body / 2)
    rng = np.random.default_rng(seed)

    bottle = Parts()
    prof = _profile(r, body, shoulder, neck, neck_r)
    lathe(bottle, base, a, prof, col, n=36, ref=up, bottom=tuple(.92 * v for v in col), top=col)
    item = Item(info={"axis": a, "base": base, "r": r, "body": body, "neck": body + shoulder, "frame": (e1, e2)})

    cap = Parts()
    c0 = body + shoulder + .002
    cap_r = .97 * r

    def flutes(th):
        return 1 - .0175 * (1 - np.cos(30 * th))

    cap_prof = [(c0, cap_r), (c0 + cap_len - .003, cap_r), (c0 + cap_len - .0008, cap_r * .96), (c0 + cap_len, cap_r * .9)]
    lathe(cap, base, a, cap_prof, cap_col, n=60, ref=up, top=cap_col, bottom=cap_col, radius_fn=flutes)

    lab0, lab1 = body * label[0], body * label[1]
    th0, th1 = np.deg2rad(wrap[0]), np.deg2rad(wrap[1])
    label_mesh = wrapped_label(name + "_label", base, a, r, lab0, lab1, th0, th1, label_col, ref=up)
    item.info["label"] = {"base": base, "axis": a, "radius": r, "h": (lab0, lab1), "theta": (th0, th1), "ref": up}

    pill_parts = Parts()
    side = np.cross(up, a)                                    # across the axis, on the top, toward -z
    spots = [(total + cap_len + .008, .012, 0.0), (total + cap_len - .006, .03, 22.0), (body * .35, .036, 0.0)]
    pill_pts = []
    for along, off, tilt in spots[:pills]:
        rp, tp = .0046, .0032
        p = Parts()
        lathe(p, (0, 0, 0), (0, 1, 0), [(0, rp * .72), (.0008, rp * .97), (.0013, rp), (tp - .0013, rp),
                                         (tp - .0008, rp * .97), (tp, rp * .72)], pill_col, n=16,
              top=pill_col, bottom=pill_col, tangent="ring")
        spin = float(rng.uniform(0, 360))
        q = p.placed(roll=tilt, yaw=spin)
        v = np.array(q.vertices)
        where = base + a * along + side * off
        shift = np.array([where[0], at[1] - v[:, 1].min(), where[2]])
        q.vertices = list(v + shift)
        pill_parts.extend(q)
        pill_pts.append(where)
    item.meshes += [bottle.mesh(name), cap.mesh(name + "_cap"), label_mesh]
    if pills:
        item.meshes.append(pill_parts.mesh(name + "_pills", size=3))
    item.info["pills"] = np.array(pill_pts)

    # the long light down the body, where it turns the lamp toward the eye
    L = unit(np.asarray(light, dtype=float))
    view = unit(np.array([0.0, .35, -1.0]) if eye is None else np.asarray(eye, dtype=float) - centre)
    hv = unit(L + view)
    t = np.arctan2(hv @ e2, hv @ e1)
    radial = np.cos(t) * e1 + np.sin(t) * e2
    hs = np.r_[np.linspace(.003, body, 50), [hh for hh, _ in prof if hh > body]]
    rs = np.interp(hs, [hh for hh, _ in prof], [rr for _, rr in prof])
    slope = np.gradient(rs, hs)
    pts = base + hs[:, None] * a + (rs[:, None] + .0003) * radial
    nrm = unit(radial[None] - slope[:, None] * a[None])
    gain = np.where((hs > lab0) & (hs < lab1), .25, 1.0)
    item.highlights.append(HighlightPath(name + "_light", pts, nrm, color=(1.0, .93, .8), width=.0018,
                                         shine=6, gain=gain, seed=seed))
    return item

