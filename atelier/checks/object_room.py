"""A reusable tabletop layout in metres, viewed through one camera."""

from atelier.checks.objects.camera import Camera, render_scene
from atelier.checks.objects import room


CAMERA = Camera((1.92,1.55,-3.72), (0,.88,.51), vfov=36)
SECOND_CAMERA = Camera((-1.89,2.12,-3.54), (0,.87,.54), vfov=37)


def room_meshes(*, with_wire=True):
    """Return the opaque layout independent of camera viewpoint."""
    height = .78
    meshes = [room.floor(size=14), room.wall(width=14), room.table(height=height),
              room.bowl(y=height), room.lamp(y=height)]
    if with_wire:
        meshes.append(room.wire([(-1.55,1.022,.92),(.76,1.022,.92)]))
    return meshes


def build_room(width, height, *, camera=CAMERA, wire=True, glass=False):
    """Build a region-only Scene. Projection attributes are render snapshots."""
    return render_scene(camera, room_meshes(with_wire=wire), width, height,
                        pane=room.glass_pane() if glass else None)
