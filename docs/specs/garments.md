# Garment props for the object kit

Add cloth props with real garment features to the perspective object kit. They are opt-in
builders in new files under `atelier/objects`. No existing builder, medium or harness
expectation changes, and the 24 legacy harness cases stay byte-identical.

## Goal

Three props that read as fabric at close crop, not only at thumbnail size:

1. **A shirt over a chair back.** Hung over the top rail by its yoke, front toward the
   room, every button done, a buttoned collar, two cuffs, and one sleeve inside out.
   The front rests against the leaning back and its hem turns onto the seat.
2. **A glove, half inside out.** Lying flat on a surface, fingers right side out, the
   wrist turned back on itself over the palm so its inner face shows.
3. **A slip on a floor.** A thin silk slip lying in soft folds, with two thin straps.
   One strap can be broken, leaving a small gap between two frayed ends.

Each garment has named parts so a medium or the palette tools can treat one part on its
own (one colour accent on a collar, a cuff, a button or a strap), and inside-out sections
are their own part so a medium can tone them differently from the right side.

## API

New modules:

- `atelier/objects/cloth.py`: shared helpers.
  - `cloth(outer, inner, grid, *, thickness=.001, closed=False, inside_out=False,
    cols=None, back_cols=None)`: a two-faced sheet from a grid of points `(rows, cols, 3)`.
    The grid's own orientation (cross of its column and row derivatives) is the right
    side. The right face goes to the `outer` Parts and the reverse face, `thickness` behind
    it along the vertex normals, goes to `inner`. `inside_out=True` swaps the two, so the
    reverse face is the one turned outward. `closed=True` wraps the columns (a tube).
  - `grid_normals(grid, closed=False)`: unit vertex normals of a grid.
  - `button(parts, centre, normal, *, r=.0055, col, holes=4, sink=.0008)`: a sewing button
    whose base sits `sink` below the cloth surface, a rim, a dished face and thread holes.
  - `PartNames(name)`: the mesh names `name_body`, `name_lining`, `name_collar`,
    `name_cuff`, `name_button`, `name_strap`. No name is a prefix of another, so the
    palette tools (which match by prefix) can pick a single part.
- `atelier/objects/shirt.py`: `shirt_on_chair(chair_item, *, col, lining, button_col,
  inside_out_sleeve="left", buttons=6, length=.74, width=.52, seed=0, name="shirt")`.
  Reads the chair's `info["rail"]`, `info["seat"]` and `info["back_dir"]`. Meshes:
  body, lining, collar, cuff, button. `inside_out_sleeve` is `"left"`, `"right"` or
  `None` (seen from the chair's front). info: `buttons` (centres), `collar`, `cuffs`.
- `atelier/objects/glove.py`: `glove(at, yaw, *, turned=.5, col, lining, button_col,
  hand="left", button=True, seed=0, name="glove")`. Lies on the floor (`y = at[1]`,
  default 0). `turned` in [0, 1] is how much of the wrist is turned back over the palm:
  0 is right side out, 1 turns the whole wrist back as far as the knuckles. Meshes:
  body, lining, cuff, button (when `button`). info: `turned`, `fold` (the fold line),
  `edge` (the turned-back cuff edge), `outline`.
- `atelier/objects/slip.py`: `slip(at, yaw, *, col, lining, strap_col=None,
  strap_break=None, gap=.012, fray=6, seed=0, name="slip")`. Lies on the floor.
  `strap_break` is None (both straps whole) or a fraction in (0, 1) along the broken
  strap where it parted; `gap` (metres) separates the two ends. `fray` is the number of
  loose threads at each broken end. Meshes: body, lining, strap. info: `straps` (centre
  lines), `break` (the two end points, when broken), `sheen` (the fold crests used for
  highlight paths).

Every builder returns an `Item`, uses fixed seeds only and emits no dabs.

## Design

- **Two faces, two parts.** A garment panel is a grid. Its right face and its reverse
  face are separate meshes (`_body`/`_collar`/`_cuff`/`_strap` and `_lining`), 0.6 to
  1.5 mm apart along vertex normals, so the edges stay thin. Turning a section inside out
  swaps which face points out; the geometry decides what shows.
- **Fine meshes.** The renderer shades each triangle flat. Garments use quads of a few
  millimetres where they curve so folds shade smoothly at close crop.
- **Folds.** Hanging cloth gets ridges that grow with distance from the support and lean
  a little as they fall; cloth resting on a surface bulges only away from it. Hems are
  uneven. Sleeves and the turned wrist bunch in rings. The slip lies in soft ridges with
  narrow crests that carry sheen (`highlight.HighlightPath`), as silk does.
- **Garment features.** The shirt has a raised placket with buttons that sink into it, a
  collar band and leaf with two points, and cuffs with a button. The inside-out sleeve
  shows its seam allowance (raw edge and stitch line) and a cuff folded back right side
  out with its button, so the reversal reads by shape and value, not hue alone. The glove has finger
  tubes with joint creases, a thumb, a palm, a wrist slit with an optional button and a
  turned-back wrist whose fold is rounded. The slip has a bodice edge, a hem, and
  ribbon straps a few millimetres wide; a broken strap ends in fine thread strands.
- **Contact.** The shirt is empty: it follows the chair's leaning back with clearance,
  wraps the top rail, and turns onto the seat; past the rail's ends its shoulders drop and
  front and back fall together into a flat flap beside each post, and the flattened
  sleeves hang plumb, clear of the chair's sides. The glove and slip rest on the floor; anything below it
  is hidden by the floor mesh.

## Out of scope

Cloth simulation, collisions in general (each prop fits the support it is made for),
weave texture, prints, and smooth (interpolated) shading. Any velvet surface or other
scene the props are placed in belongs to the caller.

## Acceptance

- Tests (`tests/test_garments.py`): determinism; every named part is present and none
  is a prefix of another; the shirt sits above the seat and in front of / behind the
  chair back without crossing its rail or slats, its buttons sit on the front;
  the inside-out sleeve shows the lining part and the other sleeve shows the body; the
  glove and slip rest on the floor; `turned=0` shows no lining outside the wrist opening
  and `turned=.5` shows a band of it; `strap_break` makes two strap pieces with a gap of
  about `gap`; the palette tools can lock one part's hue without touching the others.
- `py -3.12 -m atelier.harness.compare_garments --out DIR` writes `docs/garments.png`:
  the three props in a neutral room, close crops of the buttons and collar, the
  inside-out sleeve, the glove's turned wrist and the broken strap, and one accent
  version (one part in colour, the rest neutral).
- `docs/garments.md` documents usage.
- `py -3.12 -m atelier.harness.run` still says "all 24 cases reproduce".
