# Bedding: a bed, its covers and pillows, with body impressions

Add `atelier.objects.bedding`, an object-kit builder for a made or used bed, and
`atelier.objects.softshade`, an opt-in pass that shades cloth with interpolated normals.
Nothing existing changes: no builder, medium, renderer or harness expectation is edited,
and the 24 legacy cases still reproduce byte for byte.

## Goal

A bed that reads as soft cloth at a close crop under one low lamp, in every Scene medium.
The builder has to serve three kinds of picture:

- an impression left in made, tightly tucked covers, next to a covered sleeper;
- a bed with one half made and the other half used (covers turned back, the bottom sheet
  hollowed and rumpled, the pillow dented);
- a close view of a pillow with a head-shaped dent and creases running out from it.

## API

All lengths are metres. Bed-local axes: x across (left is negative), z from the head end
(z=0, at the headboard) to the foot (z=length), y up from the floor.

```python
from atelier.objects.bedding import Body, Pillow, bed
from atelier.objects.softshade import soft_render

sleeper = Body(x=.36, pose="side", curl=.4)       # a capsule chain, nothing drawn
hollow = Body(x=-.36, pose="back")
item = bed(at=(0, 0, 1.2), yaw=0, width=1.5, length=2.0,
           tuck=(True, True), turn=(0.0, .55), use=(0.0, .8),
           sleepers=[sleeper], hollows=[hollow], pillows=None, seed=4)
scene = soft_render(camera, [item, ...], W, H, extra=room, lamps=[lamp], ambient=.12, key=0)
```

- `Body(x=0, head_z=.28, pose="back"|"side", curl=0, yaw=0, height=1.72, build=1.0)`
  is a simple pose: a chain of flat capsules (head, torso, waist, pelvis, thighs, shins, feet)
  in bed-local x, z, each with a half-width, a top height and how far it sinks the mattress. `curl` in [0, 1] bends hips
  and knees (on its side only). `Body.capsules()` returns them; `Body.head()` the head centre and radii.
- `Pillow(x, z=.24, size=(.66, .44), loft=.15, yaw=0, dent=None, plump=1.0, creases=7)`.
  `dent=(dx, dz, depth, radius)` presses a head-shaped hollow; `None` leaves it plump.
  The builder presses a pillow automatically under any body's head.
- `bed(...)` returns an `Item` with meshes `bed_frame`, `bed_mattress` (fitted bottom sheet
  over the mattress), `bed_cover` (one cover layer, duvet or blanket), `bed_cover_hem`,
  `bed_pillow_<k>` (with seam piping), and, when a sleeper shows its head, `bed_head_<k>`
  (a plain ovoid seen from behind: no features). Parameters:
  - `width, length, height` (mattress top), `mattress` (thickness), `headboard` (height
    above the mattress, 0 for none), `frame=True`.
  - `cover="duvet"` (thick, puffy edge) or `"blanket"` (thin); `drop` (how far an untucked
    cover hangs); `top=.42` (z of the cover's head edge when made).
  - `tuck=(left, right)`: tucked covers hug the mattress side and vanish under it; untucked
    covers hang loose with folds that open toward the hem and corners that droop.
  - `turn=(left, right)`: how far each half of the cover is thrown back toward the foot
    (metres, at its outer side); `diagonal` in [0, 1] runs from a fold straight across the half
    to one that turns the corner back from the middle of the head edge. The fold has a rolled edge, and the
    turned flap shows the cover's lining.
  - `use=(left, right)` in [0, 1]: rumples in the bottom sheet and the cover on that half.
  - `sleepers`: bodies under the cover (the cover mounds over them and falls in folds
    beside them; the mattress sinks under them). `head=True` draws the sleeper's head.
  - `hollows`: bodies that have gone (the mattress keeps a hollow; the cover sinks into
    it unless turned back). `on_cover=True` on a hollow presses the cover itself (someone
    lay on top of the made bed), with creases radiating from the hollow.
  - `creases`: extra `Crease(p, q, width, height)` ridges (negative height = a valley) on
    the cover, in bed-local x, z.
  - `pillows`: a list of `Pillow`, or `None` for one per half.
  - `colors`: dict overriding `frame`, `sheet`, `cover`, `lining`, `pillow`, `hair`.
  - `res` (grid step, default .016), `pillow_res` (finer, for close views), `seed`, and `name="bed"`, the prefix of every mesh name
    (so two beds can share a Scene).
  - `info`: `"top"` (mattress top height), `"pillows"` (centres), `"bodies"`, `"outline"`.
- `soft_render(camera, items, W, H, **render_items_kwargs)` renders as `render_items` does,
  then re-shades every mesh that carries `vertex_normals` with normals interpolated across
  each face, using the same ambient, key light, lamps, cast shadows and colours. Pixels under a pane, other parts
  and the Scene's ids, depth and form are untouched. `hue_lock` is applied after re-shading.

## Design

- **Surfaces as functions.** The mattress top, the cover and each pillow are evaluated as
  functions on a regular parameter grid. Features add together: body hollows (a shoulder
  bowl and a deeper hip bowl joined by a shallow plane, with taut folds from the pinned
  rims and slack buckles along the plane), sleeper mounds (a wider drape bump, so the cover
  tents between legs and falls off the body), crease ridges (a ridge with soft flanking
  valleys, tapered along its length), and rumples (a seeded sum of short, windowed
  fold waves in random directions, weighted by `use` across x). Everything is seeded
  and deterministic; no rng without a seed.
- **Wrapping the edge.** Cover points beyond the mattress top are mapped by their offset
  from the inner rounded rectangle: over a quarter round of the mattress edge, then down.
  At the corners the offset is radial, so an untucked corner falls as a cone that droops a
  little lower than the sides. Tucked covers stop at the mattress underside with no flare.
- **Turning back.** The cover is folded across the curve `z = top + turn(x)`. Each point's
  signed distance is taken along the curve's normal in the cover's own (x, z) coordinates, so a
  slanting fold reflects obliquely: points past the fold lie as before, a strip of length pi*r
  rolls over a half circle, and the rest is reflected on top, offset by the roll's diameter.
  Turn amounts blend across the centre, so one half can be turned and the other made.
- **Fields on a raster.** The mattress-top, cover and flap fields are computed once on a 1 cm
  raster and sampled with cubic splines, so the fold can evaluate the cover anywhere. A sleeper's
  cover is a parabolic grey dilation of the body's height field (the cloth falls off the body and
  bridges between limbs), blended in only where it lifts the cloth.
- **Pillows.** Two surfaces (top and a flatter, resting bottom) over a pinched planform
  that meet at a seam, with a thin piping tube. A dent sinks the top, raises a rim beside
  it, and starts creases toward the corners and edges.
- **Stroke directions.** Each cloth quad's tangent (the Scene's form angle, which the painted
  mediums follow) runs down the fall where the cloth hangs, along the folds (the level direction)
  where it slopes, and across the bed where it lies flat, so strokes wrap a dent and run down a
  hanging fold.
- **Soft shading.** The renderer lights each triangle by its own normal, so cloth at a
  close crop shows facets. Bedding meshes carry per-vertex normals (`mesh.vertex_normals`,
  an attribute the renderer ignores). `soft_render` finds which of those triangles each
  pixel shows (a second depth pass over those triangles only), interpolates the vertex
  normals barycentrically and recomputes the light with the kit's own lamp code and
  shadows. Lamps are the intended light: key-light shadows cost triangles times pixels, so
  bedding scenes should use `key=0`. Budget: an 800x600 bedroom with one lamp renders in
  a few minutes. Body features are masked to the mattress top; a turn shorter than the
  roll shrinks the roll, so a zero turn is exactly the made cover.

## Out of scope

Cloth simulation, collisions between pillows, a visible figure, quilting stitch patterns,
printed patterns, and a top sheet turned down over the cover.

## Acceptance

- `py -3.12 -m atelier.harness.run` reports all 24 cases reproducing, before and after.
- Tests: determinism; tucked covers end at the mattress underside and untucked ones hang
  to the drop; a hollow lowers the mattress under the body and not away from it; a sleeper
  raises the cover; turning back exposes the bottom sheet at the head of that half only;
  a dented pillow is lower at the dent than a plump one; `soft_render` leaves non-cloth
  pixels and ids unchanged and makes cloth shading smoother (smaller second differences)
  than `render_items`; a render with no bedding through `soft_render` equals `render_items`.
- `py -3.12 -m atelier.harness.compare_bedding --out DIR` writes `docs/bedding.jpg`: the
  three kinds of picture in flat layout, scene pastel and scene oil, plus close crops,
  with no text in the image. `docs/bedding.md` documents usage.
