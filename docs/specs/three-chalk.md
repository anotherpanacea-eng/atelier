# Three-chalk medium (red, black and white chalk on toned paper)

Candidate spec stacked on the full-plate figure branch (#21). The first
`atelier.mediums.trois_crayons` lays broad, mottled chalk over whole forms.
Rebuild it as the medium is made: toned paper as the middle value, hatching
and stumped half-tones for shadow, white only on lit planes, and red for
flesh with black reserved for darks and accents.

## Goal

A region-only Scene drawn on a toned sheet with exactly three chalk
colours, convincing at 1:1 crop on a 1200 × 1600 plate. Tone comes from
how much chalk sits on bare paper, not from choosing a stick colour for
each value. Earlier attempts failed in two known ways: nearest-stick
matching floods the mid-values red, and hatching alone at ~2 mm spacing
cannot separate fingers. This design uses a continuous stumped
half-tone to carry small forms, with fine hatching on top.

## API

`render(scene, out_path=None, *, seed=1, omit=(), accent=None)` keeps its
signature and return value `(stats, rgb)`.

- `omit` still suppresses named roles after all mark planning, so the
  remaining calls are identical to the full plate.
- New `accent`: `None` or a part name, or a sequence of part names, in
  `scene.parts`. The accent region is drawn in sanguine pushed to a
  stronger red. Unknown names raise `ValueError`.
- `stats` keeps `size`, `seed` and `marks_by_role`, and adds
  `marks_by_kind` (lay-in, hatch, cross, contour, accent) and
  `accent_parts`.
- Scene buffers (`ids`, `want`, `form`, `hatch`, `press`, `size`,
  `firm`) are checked for shape, type and finiteness before drawing.
- The three swatches in `SWATCHES` are the only pigments at the writer.
  The accent adds one more fixed swatch, `WET_SANGUINE`, used only by
  sanguine marks inside the accent region (red chalk dipped in water
  gives a deeper red). It is written by the same conte tool.

## Design

All marks go through `ToolSheet.mark` with fixed swatches (sanguine via
`conte`, dark via `charcoal`, white via `pastel_pencil`), so the paper's
tooth decides where light pressure catches. Stumping uses region-masked
blending on the same sheet.

1. **Value plan.** Smooth `want` lightness, then normalise it with
   robust percentiles of the drawn area. Paper takes the upper middle.
   Below it, darkness `d` drives chalk. Above a high percentile, light
   `l` drives white.
2. **Normals.** Derive a screen normal from the Scene's depth
   (`figure_depth`, or the camera `projection.depth`) when present. A
   least-squares fit of value against the normal estimates the light
   direction. White needs both a high value and a light-facing normal.
   Edge loss uses the outward normal at silhouettes. Without depth, the
   medium falls back to value alone.
3. **Roles.** Warmth (Lab a, b) splits flesh from neutrals. Warm
   half-tones and shadows take sanguine; neutral half-tones take light
   black. Black takes the shadow core and the deepest darks on every
   material.
4. **Stumping.** A broad, low-pressure lay-in in the half-tones and
   shadows is rubbed with a stump inside each region (no smudge crosses
   a region edge). This continuous tone carries forms too small for
   hatching.
5. **Hatching.** Patches of 3–9 parallel strokes. Their direction is
   the Scene's `hatch` angle, pulled partly toward one hand diagonal,
   with the stroke length set by the Scene's `size` buffer. Strokes are
   tapered, staggered and slightly curved. Spacing is about 2.4–4 px at
   plate size. A second, crossing layer appears only where `d` is in
   the deepest band.
6. **Contours.** Short broken pulls along region boundaries, weighted
   by occlusion (depth jump) and darkness. On the light side the edge
   fades into the paper. Black accents sit where a contour meets a
   deep shadow.
7. **White.** Short hatching and small rubbed touches where `l > 0`.
8. **Paper.** Mid-values get no chalk. The ground (part `ground` or ID
   0) stays bare paper in figure scenes.
9. **Accent.** In accent parts, sanguine replaces black outside the
   deepest band, uses `WET_SANGUINE`, and is pressed and stumped harder.

## Out of scope

Builders and the figure geometry (owned by #21), new paper types or
laid lines, colour pigments beyond the three chalks and the wet red,
erasure and lifting, and animation or SVG output.

## Acceptance

- `py -3.12 -m atelier.harness.run` reports all 24 cases reproduce.
- Tests: fixed swatches per role at the writer, omit ablation leaves the
  other calls identical and the ground untouched, determinism by seed,
  paper shows inside forms (a large share of figure pixels within a
  small distance of the paper colour), white confined to the light
  region, cross-hatching only in the deepest band, and the accent part
  is redder than the same part without it. Mark widths at plate size
  are under 2 px for hatching.
- `python -m atelier.harness.compare_three_chalk --out DIR` renders the
  #21 figure (pointing pose) and a lamp-lit still life with a glass and
  a draped cloth at 1200 × 1600, and writes `docs/three-chalk.png`: the
  old and new renders of the same hand crops at 1:1, plus still-life
  crops. No faces and no text inside the image.
- Judged by eye at 1:1: hatching follows form, paper shows, fingers
  read, edges are lost on the light side, and white sits only on lit
  planes.

## Revision after visual review

An outside read of the hatched version found: dark hatching fencing
the wrist and hem; flesh that looked like smooth digital shading with a
thin red outline and almost no strokes; ruled, mechanical darks; and a
flat red cloth with stray blotches where it met the paper. The revision:

- **No lit-side contour.** A boundary is drawn only where its outward
  normal turns away from the light, or where the form is deep in shadow.
  Lit planes a little above the paper's value take white instead, so a
  form with no lit-side line still separates from the sheet.
- **Darks at turns and contact.** `turn` is the band just past the
  terminator (from the depth normals), or a place darker than its own
  surroundings (folds that exist only in value). `contact` is the far
  side of a depth discontinuity, fading with distance, strongest for a
  small jump (a form resting on another), zero past `CONTACT_REACH`, plus
  concave creases judged within each region. A silhouette's rim, where
  depth falls away inside one form, is not an occluder. Black hatching
  is weighted toward these places, and reflected light opens the far
  side of a shadow. Contact is laid as tone on the far form, not as a
  line round the near one; black contour accents mark only deep turns.
- **Chalk strokes, not shading.** Flesh and the accent are modelled by
  `_strokes`: small loose groups of roughly parallel strokes, each three
  overlapping pulls along a bent path whose pressure swells and lifts by
  its own amounts, modulated by a low-frequency pressure field. Flesh
  is rubbed only lightly. Ruled hatching gets more angle, spacing,
  length and pressure jitter.
- **Modelled accent.** An accent region's value is stretched to its own
  range; red density follows it, crests stay open and take white, and
  every lay-in stroke is kept (weighted by tone, not thinned), so a
  light tone is even rather than blotched.
- **`mark_hints`.** An optional Scene attribute: a dict of masks (bool
  or float weights, or `(mask, weight)` pairs) of the plate's shape.
  Names in `HINT_DARK` (contact, occlusion, weight, crease, fold, turn,
  ...) add to the contact field; names in `HINT_LOST` (lost, light, lit,
  ...) suppress contours and emphasis. Other names are ignored; a
  recognised entry of the wrong shape, non-finite, or a non-dict
  attribute raises `ValueError`. Without the attribute nothing changes.

## Revision 2: tone from strokes, massed hair, hinted creases

- **Flesh is toned, not split.** Flesh is measured against its own
  region's light after a wide blur inside the region (capped by the
  region's size), so a step in the Scene's value becomes a graded turn
  instead of a lit half and a red half. The red strokes thicken
  continuously with that tone, the rubbed lay-in under them is light,
  and only the top lights stay bare and take white.
- **Strokes follow the form.** On flesh, strokes run along the lines of
  equal tone where the tone turns (along a limb, round a cheek), and in
  the Scene's hatch direction where it is flat. A light tone is fewer,
  lighter strokes, still in small parallel groups.
- **Massed parts.** Any part whose name contains `hair` is drawn as a
  few massed tones: its value is blurred within the part, it takes no
  turn accents, and it is laid in long directional strokes.
- **Hinted creases.** `HINT_DARK` entries (for example `crease` at the
  finger joints) now get their own short, pressed strokes, sanguine on
  flesh and black elsewhere, whatever the value underneath. A hint dict
  with no recognised name leaves the plate exactly as without one.
- **Soft edges.** White and lay-in tone fade over a few pixels toward a
  region's edge, so a lit form meets a sleeve or the paper without a
  ruled line.
- **Stable strokes.** Every random number for every possible stroke is
  drawn before the tone is read, so a change of tone in one place leaves
  the strokes elsewhere unchanged.
- **Folds keep their darks.** A place darker than its own surroundings
  within its region (judged on the value before the tone is chosen) is
  drawn with strokes along the fold, even on a lit plane, and takes no
  white. The fold pass always runs, so a fold appearing moves no other
  stroke. A form's rim, darker only because it turns away at the
  silhouette, is not a fold.
- **Lit outer edges are lost.** Near an edge against the paper that
  faces the light, no black tone, hatching or accent gathers, whatever
  value the Scene gives the rim, and no dark mark is centred near enough
  to reach it; contact and occlusion shadow are kept. A dark form's
  contour is drawn only on its shadow side. Massed hair keeps its tone.
- **Lit flesh stays bare.** The rubbed lay-in carries the half-tones;
  red strokes begin only where the form has clearly turned, so a lit
  plane is not peppered with isolated, hair-like strokes.

## Revision 3: one turn per form, tapered folds, lost-and-found edges

- **One soft terminator.** Flesh tone is spread over a band across each
  form, and the red strokes follow it continuously from the first light
  half-tone, with no threshold, so a face or limb turns once instead of
  splitting into a pale half and a red half. The lay-in under the strokes
  is lighter, and white on flesh is kept to the lightest part of the turn.
- **Reflected light.** Deep in the shadow side, near the form's far edge,
  the tone lightens again.
- **Tapered folds.** Fold strokes vary in length, are laid as several
  pulls whose pressure eases in and out at both ends, and some break.
  `_strokes` takes `pulls` and `breaks` for this; the default three pulls
  are unchanged.
- **Lost and found.** An outer edge facing the light is not ruled, but it
  is not erased either: a faint, intermittent outline follows it here and
  there, so the form keeps its shape. Only silhouettes against the paper
  that turn toward the light take it; a `lost` hint fades it, and erases
  it at full strength.
- **Minimum presence.** With a light direction, the sides of flesh forms
  that turn from the light (between fingers, the shadow edge of a hand's
  back) keep a few modelling strokes however light the Scene makes them.
  A region counts as flesh by its own warmth, and the side is read from
  its own outline, so thin forms and neighbouring cloth are not confused.
  A Scene whose shading clips to one flat value over a form gives the
  medium nothing else to draw there.
- **Calm planes.** On a large neutral plane (a sweater, a skirt) more of
  the tone goes into a rubbed lay-in and less into hatching, so it reads
  as a massed tone instead of a speckle.
