"""Neutral test rooms for the object kit: each object alone, and one interior with all of them.

A plain floor and back wall, one light (the object kit's default), metre layouts and cameras.
Used by the object kit's tests and by atelier.kit.harness.compare_object_kit.
"""
import numpy as np

from atelier.checks.objects import room
from atelier.checks.objects.bottle import pill_bottle
from atelier.checks.objects.camera import Camera
from atelier.checks.objects.chair import chair
from atelier.checks.objects.coat_stand import coat_stand
from atelier.checks.objects.drape import drape, strap
from atelier.checks.objects.geometry import Parts, box_corners, color, cuboid
from atelier.checks.objects.glass import drinking_glass
from atelier.checks.objects.kit import LIGHT, Item, render_items
from atelier.checks.objects.radiator import radiator
from atelier.checks.objects.shoe import shoe
from atelier.checks.objects.table import small_table

SILK = color(40, 44, 8)
SILK_BACK = color(28, 34, 2)


def neutral_room(back=1.6):
    return [room.floor(size=8), room.wall(z=back, width=8)]


def plinth(at=(0.0, 0.0), size=(.36, .32, .26), name="plinth"):
    """A plain grey block to stand small things on; its top is at size[1]."""
    w, h, d = size
    parts = Parts()
    cuboid(parts, box_corners((at[0] - w / 2, 0, at[1] - d / 2), size), (.62, .62, .6), tangent=(1, 0, 0))
    return Item([parts.mesh(name, size=1)], info={"top": h})


def chair_with_drape(at=(0.0, 0.0, 0.9), yaw=-16.0, seed=5):
    """The chair with a cloth left over its top rail and a strap hanging from the cloth."""
    c = chair(at, yaw, back_h=1.0)
    r0, r1 = c.info["rail"]
    along = (r1 - r0) / np.linalg.norm(r1 - r0)
    e0, e1 = r0 + along * .03 + (0, .002, 0), r1 - along * .10 + (0, .002, 0)
    back = c.info["back_dir"]
    cloth = drape(e0, e1, back, (0, -1, 0), SILK, lining=SILK_BACK, on_len=.04, hang=.30, folds=2.0, amp=.02,
                  n=14, seed=seed, name="drape")
    hang_from = e0 + (e1 - e0) * .2 - back * .03
    tie = strap(hang_from, color(36, 40, 8), name="strap")
    return c + cloth + tie


def shoes(upright=(-.12, .9), tipped=(.16, .84)):
    return (shoe(upright, 38.0, name="shoe_upright", seed=1)
            + shoe(tipped, 160.0, tipped=True, flip=True, name="shoe_tipped", seed=2))


def _cam(eye, target, vfov):
    return Camera(eye, target, vfov=vfov)


def single(name, *, light=LIGHT):
    """(items, camera, room meshes) for one object alone in the neutral room."""
    back = 1.6
    if name == "coat_stand":
        return [coat_stand((0, 0, .95))], _cam((.7, 1.3, -1.25), (-.02, .95, .85), 54), neutral_room(back)
    if name == "chair":
        return [chair_with_drape()], _cam((.5, 1.15, -.5), (0, .6, .9), 48), neutral_room(back)
    if name == "small_table":
        return [small_table((0, .9))], _cam((.55, .95, -.15), (0, .38, .9), 44), neutral_room(back)
    if name == "radiator":
        return ([radiator((-.42, 0, back), .84, (1, 0, 0), (0, 0, -1))],
                _cam((.55, .95, .3), (0, .45, back), 50), neutral_room(back))
    if name == "shoes":
        return [shoes()], _cam((.03, .52, .22), (.03, .04, .88), 44), neutral_room(back)
    eye_g = np.array([.1, .52, .5])
    if name == "glass":
        top = .32
        return ([plinth((0, .95)), drinking_glass((0, top, .95), eye=eye_g, light=light)],
                _cam(eye_g, (0, top + .05, .95), 30), neutral_room(back))
    if name == "bottle":
        top = .32
        eye_b = np.array([.05, .5, .62])
        return ([plinth((0, .95)), pill_bottle((-.01, top, .95), 8.0, eye=eye_b, light=light)],
                _cam(eye_b, (.005, top + .02, .95), 26), neutral_room(back))
    raise ValueError(f"unknown object {name!r}")


NAMES = ("coat_stand", "chair", "small_table", "radiator", "shoes", "glass", "bottle")


def object_scene(name, width, height, *, light=LIGHT):
    items, cam, extra = single(name, light=light)
    return render_items(cam, items, width, height, light=light, extra=extra)


INTERIOR_CAMERA = Camera((.12, 1.32, -1.05), (-.08, .72, 1.4), vfov=50)


def interior_items(camera=INTERIOR_CAMERA, back=2.2, *, light=LIGHT):
    table = small_table((.4, 1.3), size=(.46, .62, .38), yaw=-8.0)
    top = table.info["height"]
    eye = camera.eye
    return [
        radiator((.55, 0, back), .9, (1, 0, 0), (0, 0, -1)),
        coat_stand((-.92, 0, 1.9)),
        chair_with_drape((-.32, 0, 1.62), yaw=-16.0),
        table,
        drinking_glass((.32, top, 1.25), eye=eye, light=light),
        pill_bottle((.48, top, 1.21), 14.0, eye=eye, light=light),
        shoes((-.2, 1.02), (.12, .86)),
    ]


def interior_scene(width, height, *, camera=INTERIOR_CAMERA, light=LIGHT, back=2.2):
    return render_items(camera, interior_items(camera, back, light=light), width, height, light=light,
                        extra=neutral_room(back))


# ----------------------------------------------------------------------------- a lamp-lit neutral interior
def floor_lamp(at=(0.0, 0.0), *, height=1.45, shade_r=(.20, .13), shade_h=.26, col=(.2, .2, .2),
               shade_col=(.92, .92, .92), name="floor_lamp"):
    """A standing lamp: a round foot, a pole and an open shade (no top or bottom), so a light at
    info["bulb"] throws a pool down, a little light up, and the shade's shadow round the room.
    Meshes: `name` (foot and pole), `name_shade`."""
    from atelier.checks.objects.geometry import lathe, tube
    x, z = at
    stand = Parts()
    lathe(stand, (x, 0, z), (0, 1, 0), [(0, .14), (.02, .14), (.03, .03)], col, n=32, top=col)
    tube(stand, [(x, .02, z), (x, height - shade_h * .4, z)], .011, col, n=10)
    shade = Parts()
    lathe(shade, (x, height - shade_h, z), (0, 1, 0), [(0, shade_r[0]), (shade_h, shade_r[1])], shade_col, n=40)
    bulb = np.array([x, height - shade_h * .45, z])
    return Item([stand.mesh(name, size=3), shade.mesh(name + "_shade")], info={"bulb": bulb})


LAMP_CAMERA = Camera((.18, 1.3, -1.05), (-.1, .7, 1.4), vfov=56)


def lamp_interior(camera=LAMP_CAMERA, back=2.2, *, accent="drape", palette=None, lamp_at=(.82, 1.5),
                  power=1.3):
    """The interior again, neutral and lit by one standing lamp, with the glass and a bottle drawn
    by value and one red accent part. Returns (items, room meshes, lamps, glow)."""
    from atelier.checks.objects import palette as P
    from atelier.checks.objects.glass import drinking_glass, glass_bottle
    from atelier.checks.objects.lighting import Lamp
    pal = (palette or P.NEUTRAL)
    if accent is not None and pal.accent is None:
        pal = pal.with_accent(P.RED)
    stand = floor_lamp(lamp_at)
    lamp = Lamp(tuple(stand.info["bulb"]), power=power, radius=.05, samples=8)
    table = small_table((.4, 1.3), size=(.46, .62, .38), yaw=-8.0)
    top = table.info["height"]
    items = [
        radiator((.55, 0, back), .9, (1, 0, 0), (0, 0, -1)),
        coat_stand((-.92, 0, 1.9)),
        chair_with_drape((-.32, 0, 1.62), yaw=-16.0),
        table,
        drinking_glass((.30, top, 1.24), style="value", fill=.5),
        glass_bottle((.50, top, 1.30), r=.03, body=.13, shoulder=.04, neck=.065, fill=.35),
        shoes((-.2, 1.02), (.12, .86)),
        stand,
    ]
    items = P.neutralize(items, pal, accent=accent)
    room_meshes = P.neutralize(neutral_room(back), pal, room={"floor": "floor", "wall": "wall"})
    return items, room_meshes, [lamp], {"floor_lamp_shade": .9}


def lamp_interior_scene(width, height, *, camera=LAMP_CAMERA, back=2.2, accent="drape", ambient=.16, key=.08,
                        even=6.0, palette=None):
    """The lamp-lit neutral interior as a Scene: rendered with the lamp, graded neutral outside the
    accent, the accent's hue locked."""
    from atelier.checks.objects import palette as P
    items, room_meshes, lamps, glow = lamp_interior(camera, back, accent=accent, palette=palette)
    scene = render_items(camera, items, width, height, extra=room_meshes, lamps=lamps, ambient=ambient, key=key,
                         glow=glow, even=even)
    P.grade_neutral(scene, keep=(accent,) if accent else ())
    if accent:
        P.lock_hue(scene, accent, hue=float(np.degrees(np.arctan2(46.0, 62.0))), chroma=62.0, keep=.85)
    return scene


def lamp_still_life_scene(width, height, *, even=4.0):
    """A close view of a value-drawn glass and bottle on a plinth, neutral, lit by one lamp to
    the left (no accent)."""
    from atelier.checks.objects import palette as P
    from atelier.checks.objects.glass import drinking_glass, glass_bottle
    from atelier.checks.objects.lighting import Lamp
    top = .32
    items = P.neutralize([plinth((0, .95), size=(.5, .32, .3)),
                          drinking_glass((-.06, top, .93), style="value", fill=.5),
                          glass_bottle((.08, top, .98), r=.03, body=.13, shoulder=.04, neck=.065, fill=.35)])
    room_meshes = P.neutralize(neutral_room(1.6), room={"floor": "floor", "wall": "wall"})
    cam = Camera((.05, .55, .35), (.01, top + .1, .95), vfov=30)
    lamp = Lamp((-.5, .9, .7), power=.5, radius=.05, samples=8)
    scene = render_items(cam, items, width, height, extra=room_meshes, lamps=[lamp], ambient=.22, key=.08, even=even)
    return P.grade_neutral(scene)
