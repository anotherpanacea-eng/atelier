# Bedding: beds, covers and pillows with body impressions

`atelier.checks.objects.bedding.bed` builds a bed for the object kit: a frame and headboard, a mattress
in its fitted sheet, one cover (a duvet or a thin blanket) and pillows. Covers can be tucked tight
or hang loose, and either half can be thrown back. A simple body pose, which is never drawn,
presses hollows into the mattress and the covers, raises the cover over a sleeper, and dents the
pillow under its head.

```python
from atelier.checks.objects.bedding import Body, Crease, Pillow, bed
from atelier.checks.objects.camera import Camera
from atelier.checks.objects.lighting import Lamp
from atelier.checks.objects.room import floor, wall
from atelier.checks.objects.softshade import soft_render

item = bed((0, 0, 2.3), 180,                      # head against a wall at z = 2.3, foot toward the eye
           cover="duvet", tuck=(False, False),
           turn=(.9, 0), diagonal=.75,            # the left half thrown back toward the foot
           use=(1, 0),                            # rumples on the left half only
           hollows=[Body(x=-.36, pose="side", curl=.3)])
lamp = Lamp((1.05, .83, 2.05), color=(1, .86, .68), power=.42, samples=8)
scene = soft_render(Camera((.35, 1.75, -.55), (-.05, .48, 1.35), vfov=46), [item], 640, 480,
                    extra=[floor(), wall(z=2.36)], lamps=[lamp], ambient=.07, key=0)
```

The Scene paints in any Scene medium, for example
`atelier.kit.mediums.scene_pastel.paint_from_scene(scene, "pastel_photo", path, parts=[...])` or
`atelier.kit.mediums.scene_oil.paint_from_scene(scene, "oil_photo", path, parts=[...])`.

## Under the brief-packet method

These are reference props in `atelier/checks/objects/`. Render one to check how cloth falls,
folds or takes a body's weight, then let the painter draw it its own way. Never trace one.
Painting the Scene through a kit medium is for kit work the owner asks for by name.

## Coordinates

Bed-local metres: x across (left negative, seen from the foot), z from the head end (0) to the
foot (`length`), y up from the floor. `at` and `yaw` place the bed like the other builders; with
yaw 180 the bed's +x is world -x. `item.info["local_to_world"]` maps bed points into the world.

## Parameters

| parameter | meaning |
|---|---|
| `width, length, height, mattress, edge` | bed size, mattress top height, mattress thickness, edge radius |
| `headboard`, `frame` | headboard height above the mattress (0 for none); draw the base and legs |
| `cover`, `drop`, `top` | `"duvet"` (thick) or `"blanket"` (thin); how far a loose cover hangs; z of its head edge |
| `tuck=(left, right)`, `tuck_foot` | tucked covers hug the mattress and stop under it; loose ones hang in folds that open toward the hem, fuller at the corners |
| `turn=(left, right)`, `diagonal` | how far each half is thrown back (metres at its outer side); 0 folds straight across, 1 folds the corner back from the middle of the head edge. The fold has a rolled edge and the flap shows the lining |
| `use=(left, right)` | 0 to 1: wrinkles and rumples in the bottom sheet and the cover on that half |
| `sleepers` | `Body` poses under the cover: the cover is laid over the body and falls off it in folds, the mattress sinks under it |
| `head` | draw each sleeper's head as a plain ovoid (no features) on the pillow |
| `hollows` | bodies that have gone: the mattress keeps the hollow and the cover sinks into it. The hollow is two bowls, a shoulder and a deeper hip, each with a faint lip, joined by a shallow flat-bottomed plane, with a faint trough for the legs. Taut, straight folds run from each bowl's outer rim toward the nearer side of the bed (where the weight pinned the cloth); short, slack buckles lie along the plane and beside the legs (where it hung loose) |
| `on_cover` | the hollows were pressed into the made cover itself: sharper, with creases pulled out of the rim |
| `creases` | extra `Crease(p, q, width, height, fade, bend)` on the cover (negative height: a valley) |
| `pillows` | a list of `Pillow(x, z, size, loft, yaw, dent, plump, creases)`, or `None` for one per half |
| `colors` | override `frame`, `sheet`, `cover`, `lining`, `pillow`, `hair` |
| `res`, `pillow_res`, `seed`, `name` | grid step for the cloth, for pillows; the seed; the mesh-name prefix |

`Body(x, head_z, pose="back"|"side", curl, facing, yaw, height, build)` is a chain of flat
capsules: head, torso, waist, pelvis, thighs, shins and feet. `curl` draws the knees up on the
side. A body whose head lies on a pillow dents it, more deeply for a sleeper; a pillow given its own
`dent=(dx, dz, depth, radius)` keeps it. A dent sinks the top, raises a soft rim and starts
creases toward the corners and edges.

## Soft shading

The renderer lights each triangle by its own normal, which shows facets on cloth at a close
crop. The cloth meshes carry per-vertex normals, and `soft_render` (in `atelier.checks.objects.softshade`)
re-lights their pixels with normals interpolated across each triangle, using the same ambient,
key light, lamps, colours and cast shadows. `soften` (pixels) blurs each lamp's shadow edge on the
cloth a little. Ids, depth and form are left as rendered, and so is every other part. A plain
`render_items` call still works, with faceted cloth.

Light bedding with lamps and `key=0`: the key light's shadow test costs triangles times pixels,
and a bed has tens of thousands of triangles. With one shadow-casting lamp (any number of
`shadows=False` fill lamps), `soft_render` reads the lamp's visibility back from the first render
instead of testing it again. An 800 x 600 bedroom takes three to six minutes on one CPU.

## Demo

`py -3.12 -m atelier.kit.harness.compare_bedding --out out/bedding` renders three bedrooms from
`atelier.checks.object_bedroom` and writes `docs/bedding.jpg`: an impression pressed into
tight covers beside a covered sleeper; one half made and the other used; a close view of a dented
pillow. Rows: the Scene's colours, scene pastel, scene oil, then close crops.

![Bedding demo](bedding.jpg)
