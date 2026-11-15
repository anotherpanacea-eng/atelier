"""Neutral test rooms for the object kit: each object alone, and one interior with all of them.

A plain floor and back wall, one light (the object kit's default), metre layouts and cameras.
Used by the object kit's tests and by atelier.harness.compare_object_kit.
"""
import numpy as np

from atelier.objects import room
from atelier.objects.bottle import pill_bottle
from atelier.objects.camera import Camera
from atelier.objects.chair import chair
from atelier.objects.coat_stand import coat_stand
from atelier.objects.drape import drape, strap
from atelier.objects.geometry import Parts, box_corners, color, cuboid
from atelier.objects.glass import drinking_glass
from atelier.objects.kit import LIGHT, Item, render_items
from atelier.objects.radiator import radiator
from atelier.objects.shoe import shoe
from atelier.objects.table import small_table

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
