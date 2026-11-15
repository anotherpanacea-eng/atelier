# Perspective object kit

The object kit composes named meshes in metres with one camera, one
depth buffer, and a shared directional light. The wall, floor, table,
bowl and lamp are reusable factories in `atelier.objects.room`.

```python
from atelier.objects.camera import Camera, render_scene
from atelier.objects.room import wall, floor, table, bowl, lamp

camera = Camera((1.92, 1.55, -3.72), (0, .88, .51), vfov=36)
objects = [floor(), wall(width=14), table(height=.78),
           bowl(y=.78), lamp(y=.78)]
scene = render_scene(camera, objects, 440, 360)
```

`scene.parts` maps names to native IDs, and `scene.projection.depth`
records camera-axis metres. The depth and pane arrays are snapshots of
the object render. Derive a live part mask from `scene.ids`.
`wire(points, radius=...)` makes capped cylindrical segments that clip
against opaque geometry. A bent join may show a small seam.
`Pane` provides one layer of color transmission over the opaque result.

Run `python -m atelier.harness.compare_room --out out/object_room` to see
two views plus the wire and pane crops. `build_room()` in
`atelier.builders.object_room` builds the comparison's furniture layout.
Its output can be painted using the existing `pastel_scene` profile.
