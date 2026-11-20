"""Lamp-lit bedroom corners for the bedding builder: a bed against a wall, a bedside table and a
low lamp on it. Used by atelier.kit.harness.compare_bedding and the bedding tests.

World metres as in the object kit. The bed's head is against the back wall at z = BACK, its foot
toward the eye; bed-local +x (its left, seen from the foot) is world -x.
"""
import numpy as np

from atelier.checks.objects import room
from atelier.checks.objects.bedding import Body, bed
from atelier.checks.objects.camera import Camera
from atelier.checks.objects.geometry import Parts, lathe, tube
from atelier.checks.objects.kit import Item
from atelier.checks.objects.lighting import Lamp
from atelier.checks.objects.softshade import soft_render
from atelier.checks.objects.table import small_table

BACK = 2.3
WALL = (.62, .58, .53)
FLOOR = (.36, .29, .24)
LINEN = {"sheet": (.9, .88, .84), "pillow": (.91, .89, .85), "cover": (.5, .55, .63), "lining": (.86, .84, .8),
         "frame": (.33, .26, .21)}


def bedside_lamp(at=(0.0, 0.0, 0.0), *, shade_r=(.15, .1), shade_h=.2, height=.42, col=(.25, .22, .2),
                 shade_col=(.93, .9, .84), name="bedside_lamp"):
    """A small lamp standing at `at` (its foot): a turned base, a stem and an open shade.
    info["bulb"] is where to put its Lamp. Meshes: name, name_shade."""
    x, y, z = at
    base = Parts()
    lathe(base, (x, y, z), (0, 1, 0), [(0, .07), (.025, .065), (.05, .03), (.09, .02)], col, n=28, top=col)
    tube(base, [(x, y + .08, z), (x, y + height - shade_h * .5, z)], .008, col, n=8)
    shade = Parts()
    lathe(shade, (x, y + height - shade_h, z), (0, 1, 0), [(0, shade_r[0]), (shade_h, shade_r[1])], shade_col, n=36)
    return Item([base.mesh(name, size=3), shade.mesh(name + "_shade")],
                info={"bulb": np.array([x, y + height - shade_h * .55, z])})


def bedroom(*, side=1, bed_kw=None, lamp_power=.55, fill=.07):
    """(items, room meshes, lamps, glow) for a bed against the back wall with a bedside table
    and lamp on one side (side = +1 puts them at world +x)."""
    bed_kw = {"colors": LINEN, **(bed_kw or {})}
    width = bed_kw.get("width", 1.5)
    item = bed((0.0, 0.0, BACK), 180.0, **bed_kw)
    tx = side * (width / 2 + .32)
    table = small_table((tx, BACK - .28), size=(.44, .52, .4), top_col=(.36, .27, .21), name="bedside_table")
    lamp_item = bedside_lamp((tx + side * .02, .52, BACK - .25))
    bulb = tuple(lamp_item.info["bulb"])
    lamps = [Lamp(bulb, color=(1.0, .86, .68), power=lamp_power, radius=.07, samples=8,
                  ignore=("bedside_lamp_shade",))]
    if fill:
        lamps.append(Lamp((0.0, 2.2, -1.5), color=(.8, .86, 1.0), power=fill * 9, shadows=False))
    room_meshes = [room.floor(size=9), room.wall(z=BACK + .06, width=9)]
    room_meshes[0].color[:] = FLOOR
    room_meshes[1].color[:] = WALL
    return [item, table, lamp_item], room_meshes, lamps, {"bedside_lamp_shade": .9}


def render(camera, items, room_meshes, lamps, glow, width, height, *, ambient=.1):
    return soft_render(camera, items, width, height, extra=room_meshes, lamps=lamps, ambient=ambient, key=0,
                       glow=glow, even=4.0, soften=3.0)


# ----------------------------------------------------------------------------- the demo pictures
def impression_scene(width, height, *, res=.016, seed=4):
    """Covers tucked tight; a covered sleeper on one half, the hollow of a second body pressed into
    the made cover on the other."""
    kw = dict(cover="blanket", tuck=(True, True), top=.52, on_cover=True, res=res, seed=seed,
              sleepers=[Body(x=-.37, pose="side", curl=.35, facing=-1, head_z=.25)],
              hollows=[Body(x=.36, head_z=.27, yaw=-3)])
    items, room_meshes, lamps, glow = bedroom(side=-1, bed_kw=kw, lamp_power=.75)
    cam = Camera((-.85, 1.2, .05), (.0, .5, 1.5), vfov=46)
    return render(cam, items, room_meshes, lamps, glow, width, height)


def half_made_scene(width, height, *, res=.016, seed=7):
    """One half made, its pillow plump; the other half used: the duvet thrown back, a hollow in the
    bottom sheet, rumples and a dented pillow."""
    kw = dict(cover="duvet", tuck=(False, False), turn=(1.15, 0.0), diagonal=0.0, use=(1.0, 0.0), res=res,
              seed=seed, hollows=[Body(x=-.36, pose="side", curl=.3, facing=1, head_z=.26)])
    items, room_meshes, lamps, glow = bedroom(side=1, bed_kw=kw)
    cam = Camera((.35, 1.75, -.55), (-.05, .48, 1.35), vfov=46)
    return render(cam, items, room_meshes, lamps, glow, width, height)


def pillow_scene(width, height, *, res=.012, seed=3):
    """A close view of a pillow with a head-shaped dent and creases running out from it."""
    kw = dict(cover="duvet", tuck=(False, False), turn=(0.0, .7), use=(0.0, .6), res=res, seed=seed,
              pillow_res=.007, hollows=[Body(x=.37, head_z=.24, yaw=4)])
    items, room_meshes, lamps, glow = bedroom(side=-1, bed_kw=kw, lamp_power=.4)
    cam = Camera((-.02, 1.12, 1.28), (-.38, .64, 2.06), vfov=36)
    return render(cam, items, room_meshes, lamps, glow, width, height)


SCENES = {"impression": impression_scene, "half_made": half_made_scene, "pillow": pillow_scene}
