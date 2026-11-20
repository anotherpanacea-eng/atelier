# Perspective object kit

The object kit composes named meshes in metres with one camera, one
depth buffer, and a shared directional light. The wall, floor, table,
bowl and lamp are reusable factories in `atelier.checks.objects.room`.

```python
from atelier.checks.objects.camera import Camera, render_scene
from atelier.checks.objects.room import wall, floor, table, bowl, lamp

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

Run `python -m atelier.kit.harness.compare_room --out out/object_room` to see
two views plus the wire and pane crops. `build_room()` in
`atelier.checks.object_room` builds the comparison's furniture layout.
Its output can be painted using the existing `pastel_scene` profile.

## Object builders

Each builder returns an `Item` (`atelier.checks.objects.kit`): named meshes, optional pane
meshes, thin painted patches and highlight paths. `render_items(camera, items, W, H,
extra=[floor, wall])` renders them through `render_scene` with one light and depth
buffer, then paints patches and highlights with the same light. No builder emits a dab.

| module | builder | what it makes |
|---|---|---|
| `coat_stand` | `coat_stand(at)` | pole, feet, hooks, a coat hung by its collar: open shell with lining, sleeves, collar, button solids |
| `chair` | `chair(at, yaw)` | legs, seat, leaning posts, top and middle rails, slats; `info["rail"]` |
| `drape` | `drape(e0, e1, onto, down, col)`, `strap(start, col)` | cloth over an edge, two-sided, folds that catch the light; a hanging tie |
| `table` | `small_table(at, size, yaw)` | top, apron and four legs; the top is level at the height |
| `radiator` | `radiator(start, length, along, out)` | chamfered sections, dark gaps, feet, pipe |
| `shoe` | `shoe(at, yaw, tipped=...)` | a court shoe lofted from 15 stations, lined, upright or on its side, with a rim light |
| `glass` | `drinking_glass(at)` | pane walls, thick base, drink, painted rim, rim and side highlight paths |
| `bottle` | `pill_bottle(at, yaw)` | a bottle on its side: flat base, shoulder, neck, fluted cap, wrapped label, pill solids |
| `shirt` | `shirt_on_chair(chair_item)` | a shirt over a chair back: buttoned placket, collar, cuffs, one sleeve inside out (see `docs/garments.md`) |
| `glove` | `glove(at, yaw, turned=.5)` | a glove lying flat, its wrist turned back over the palm |
| `slip` | `slip(at, yaw, strap_break=None)` | a silk slip on a floor with ribbon straps; one strap can break into frayed ends |

Two shared primitives replace single marks. `highlight.HighlightPath` is a curve on a
surface with its normals; its strength comes from the light and eye and is zero on the
shadow side, and it is drawn as one to four tapered streaks with a crisp end and a lost
end, as Scene regions. `label.wrapped_label` is a label as its own mesh on the cylinder,
square-ended and lit like the bottle. Dabs are for texture only, never for a form or a
highlight.

`atelier.checks.object_kit_room` holds the neutral test rooms (each object alone, and
an interior with all of them). `python -m atelier.kit.harness.compare_object_kit --out DIR`
regenerates `docs/object_kit_comparison.png` (flat layout, scene pastel, scene oil).

## Lamps, glass by value, a neutral palette and framing

Everything here is opt-in. With none of it, renders are byte-for-byte what they were.

- **Lamps** (`atelier.checks.objects.lighting`). `Lamp(position, color=(1, 1, 1), power=1.0, radius=.05,
  shadows=True, samples=4, ignore=())` is a round point light. It lights a face by
  `power / (d**2 + radius**2) * max(0, n . l)`, in units of the key light at full strength.
  Shadows are ray tests from each pixel to `samples` fixed points on the lamp, against the
  same opaque triangles as the depth buffer. `ignore` names meshes that throw no shadow
  from this lamp. Pass `render_items(..., lamps=[...], ambient=.32, key=.68, glow={mesh: k},
  even=0)`. `key` scales the directional key light, and `key=0` turns it off. `glow` makes a
  mesh such as a shade light up with its own colour. Highlight paths catch the lamps too.
- **Even walls.** `even=N` (pixels) low-passes the light on each size-0 mesh (walls and floors)
  within its own visible area. With a few shadow samples, a soft penumbra on a large flat
  surface breaks into stepped rings, which read as blotches. `even` melts those rings and
  keeps the slow falloff. The pastel passage fields and the oil profile's texture and mass
  settings were measured on a lamp-lit wall too. Neither changed its low-frequency unevenness,
  so neither was given a knob.
- **Glass by value** (`atelier.checks.objects.glassdraw`). `drinking_glass(..., style="value")` and
  `glass_bottle(at, r, body, shoulder, neck, neck_r, lip, fill, cap=None)` paint the glass after
  the depth pass from the background already there: dark edges, a dark rim and base, a lighter
  middle band that carries the background, a bright streak toward the light (or the brightest
  lamp), a sheen where a shoulder turns the light to the eye, and a crisp liquid line. The
  glass throws no shadow. `style="pane"` stays the default.
- **Neutral palette** (`atelier.checks.objects.palette`). `NEUTRAL` holds true greys from black to white
  (Lab a = b = 0) and an empty accent slot. `neutralize(items, NEUTRAL.with_accent(RED),
  accent="drape", room={"wall": "wall"})` recolours meshes by value onto the greys, and the
  named part onto the accent. `grade_neutral(scene, keep=("drape",))` removes any cast that is
  left. `lock_hue(scene, "drape", hue=None, chroma=None, keep=.9, min_L=None)` keeps the
  accent on its own hue, at no less than `keep` of its chroma (gamut-limited), after shading
  and grading. You can also pass it as `render_items(..., hue_lock={"drape": {}})`.
- **Framing** (`atelier.checks.objects.framing`). `frame_report(camera, items, W, H, margin=.02)` gives
  each item's projected bounds and the sides cut by the margin box. `out_of_frame(...)` lists
  the cut items. `fit_camera(...)` returns the narrowest wider field of view, from the same
  eye and target, that fits them all.

`R.lamp_interior_scene(W, H)` and `R.lamp_still_life_scene(W, H)` in
`atelier.checks.object_kit_room` use all of it. `python -m atelier.kit.harness.compare_object_lamps
--out DIR` regenerates `docs/object_kit_lamps.png` (flat layouts, before and after).

![Default object kit interior and close-ups, then the lamp-lit neutral version](../../../docs/object_kit_lamps.png)

## Bedding

`atelier.checks.objects.bedding.bed(...)` builds a bed, its fitted sheet, one cover and pillows, with
tucked or thrown-back covers, creases and rumples, and hollows, mounds and pillow dents from an
optional capsule-chain `Body` pose. Render it with `atelier.checks.objects.softshade.soft_render` for
smooth cloth under lamps. See [docs/bedding.md](../../../docs/bedding.md).
