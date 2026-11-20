"""A coat stand (a pole, three feet, three hooks) with a coat hung by its collar from one hook.

The coat's body is a shell of curved panels widening to the hem and open down the front, its
lining an inner shell wound the other way; the sleeves hang from the shoulders as tubes; the
collar is turned up round the hook; two buttons are small solids on the front."""
import numpy as np

from atelier.checks.objects.geometry import Parts, color, lathe, tube, unit
from atelier.checks.objects.kit import Item

CLOTH = color(36, 34, 6)
LINING = color(26, 24, 330)
WOOD = color(36, 14, 236)
BUTTON = color(62, 40, 60)


def coat_stand(at=(0.0, 0.0, 0.0), *, col=CLOTH, lining=LINING, pole_col=WOOD, button_col=BUTTON, h=1.85,
               open_k=1.0, coat=True, name="coat"):
    """A stand on the floor at at = (x, y, z) with a coat on its front hook (toward -z, the room).
    Meshes: `name_stand`, `name`, `name_lining`, `name_buttons`. info["feet"] = foot points,
    info["hook"] = the hook the coat hangs from."""
    x, y0, z = at
    stand = Parts()
    tube(stand, [(x, y0 + .05, z), (x, y0 + h, z)], .017, pole_col, n=8)
    lathe(stand, (x, y0 + h, z), (0, 1, 0), [(0, .017), (.012, .024), (.03, .016), (.04, 0.0)], pole_col, n=10)
    feet = []
    for ang in (90, 210, 330):
        a = np.deg2rad(ang)
        tip = (x + .28 * np.cos(a), y0 + .012, z + .28 * np.sin(a))
        tube(stand, [(x, y0 + .06, z), tip], .014, pole_col, n=6, caps=True)
        feet.append((tip[0], y0, tip[2]))
    for ang in (160, 20, 270):
        a = np.deg2rad(ang)
        tube(stand, [(x, y0 + h - .06, z), (x + .13 * np.cos(a), y0 + h - .02, z + .13 * np.sin(a))], .009,
             pole_col, n=6, caps=True)
    hook = np.array([x, y0 + h - .03, z - .12])
    item = Item([stand.mesh(name + "_stand", size=3)], info={"feet": np.array(feet), "hook": hook})
    if not coat:
        return item

    top_y, hem_y = hook[1] - .05, hook[1] - 1.10
    ys = np.linspace(top_y, hem_y, 9)
    rx = np.interp(ys, [hem_y, hem_y + .5, top_y - .22, top_y - .10, top_y], [.27, .24, .23, .16, .07])
    rz = np.interp(ys, [hem_y, top_y - .22, top_y], [.15, .13, .05])
    gapa = np.interp(ys, [hem_y, top_y - .4, top_y], [.30, .12, .05]) * open_k     # the opening, as an angle
    na = 12
    cx, cz = hook[0] - .02, hook[2] - .06                # hung off the hook, its back against the hook

    def pt(a, k, inset=0.0):
        return np.array([cx + (rx[k] - inset) * np.sin(a), ys[k], cz - (rz[k] - inset) * np.cos(a)])

    body, inside = Parts(), Parts()
    down = np.array([0.0, -1.0, 0.0])
    for side in (-1, 1):
        for j in range(len(ys) - 1):
            for i in range(na):
                a0 = side * (gapa[j] + (np.pi - gapa[j]) * i / na)
                a1 = side * (gapa[j] + (np.pi - gapa[j]) * (i + 1) / na)
                b0 = side * (gapa[j + 1] + (np.pi - gapa[j + 1]) * i / na)
                b1 = side * (gapa[j + 1] + (np.pi - gapa[j + 1]) * (i + 1) / na)
                q = [pt(a0, j), pt(a1, j), pt(b1, j + 1), pt(b0, j + 1)]
                mid = .25 * sum(q)
                out = mid - np.array([cx, mid[1], cz])
                body.poly(q, col, down, outward=out)
                qi = [pt(a0, j, .004), pt(a1, j, .004), pt(b1, j + 1, .004), pt(b0, j + 1, .004)]
                inside.poly(qi, lining, down, outward=-out)
    # sleeves from the shoulders, hanging
    for side in (-1, 1):
        sh = np.array([cx + side * .17, top_y - .17, cz - .02])
        el = sh + np.array([side * .07, -.33, -.05 + .03 * side])
        cu = el + np.array([side * .015, -.30, -.06])
        tube(body, [sh, .5 * (sh + el) + np.array([side * .02, 0, 0]), el, cu], [.065, .06, .055, .05], col, n=10,
             caps=True, tangent=down)
    # the collar, turned up round the hook
    cl = [(cx + .085 * np.sin(a), top_y + .02 * np.cos(a), cz - .06 * np.cos(a)) for a in np.linspace(-1.9, 1.9, 9)]
    tube(body, cl, .022, col, n=8, caps=True)
    # two buttons: small discs standing on the front panel by the opening
    buttons = Parts()
    for by in (top_y - .42, top_y - .62):
        k = int(np.argmin(np.abs(ys - by)))
        a = gapa[k] + .16
        surf = np.array([cx + rx[k] * np.sin(a), by, cz - rz[k] * np.cos(a)])
        nrm = unit(np.array([np.sin(a) / rx[k], 0.0, -np.cos(a) / rz[k]]))
        lathe(buttons, surf - nrm * .002, nrm, [(0, .011), (.005, .011), (.007, .008)], button_col, n=12,
              top=button_col, tangent="ring")
    item.meshes += [body.mesh(name), inside.mesh(name + "_lining"), buttons.mesh(name + "_buttons", size=3)]
    item.info.update({"hem_y": hem_y, "top_y": top_y, "centre": (cx, cz)})
    return item
