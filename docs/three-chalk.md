# Three-chalk medium

`atelier.kit.mediums.trois_crayons.render` draws a region-only Scene in red,
black and white chalk on a toned sheet, the way the medium is made: the
paper is the middle value, and chalk is added only where the form turns
from or toward the light.

```python
from atelier.checks.plate_anatomy import build_plate_figure
from atelier.checks.posable_figure import Identity, pointing_pose
from atelier.kit.mediums.trois_crayons import render

figure = build_plate_figure(1200, 1600, Identity(), pointing_pose())
stats, rgb = render(figure, "figure-chalk.png", seed=11)
```

## Under the brief-packet method

This renderer draws a builder's Scene, so it lives in the kit and is opt-in: use it when the owner
asks for this look by name. What it knows about the medium is also written up as reading in
`atelier/hands/three_chalk.md`, which `python -m atelier.method.shelf STUDY_DIR three_chalk`
puts in a painter's study folder.

## How a plate is drawn

1. **Value.** Each region is keyed to its own lightest light, with the
   modelling stretched, as a draughtsman exaggerates it. Local colour
   only lowers the scale. Values near the paper's tone get no chalk.
2. **Where the darks go.** The darkest marks are saved for two places:
   the *turn* of a form, the band just past the light where it turns
   into shadow (or a place darker than its own surroundings, such as a
   fold), and *contact*, where a form rests on or hides another. Contact
   comes from depth discontinuities in the Scene's depth: the farther
   side of the jump is shadowed, strongly for a small jump and not at
   all for a form far in front (`CONTACT_REACH`). The far side of a
   shadow is opened by reflected light.
3. **Lay-in and stump.** Light broad strokes over the half-tones and
   shadows: sanguine on flesh and warm colour, black on neutrals,
   rubbed inside each region. Large neutral planes are stumped more;
   flesh and the accent only a little, so their strokes stay visible.
4. **Strokes and hatching.** Flesh and the accent are modelled with
   small loose groups of roughly parallel chalk strokes. Each stroke
   swells and lifts in pressure along a slightly bent path. Black
   hatching follows the Scene's `hatch` direction, pulled partly toward
   one hand's diagonal, and is weighted toward turns and contact. Short
   black strokes mark the turns and contacts themselves; crossing
   strokes appear only in the deepest of them.
5. **Contours.** Short broken pulls, only where an edge turns away from
   the light or the form is deep in shadow. An edge that meets the light
   is left to the paper. Black accents mark the deepest turns.
6. **White.** Strokes and a few rubbed touches where the value is high
   and the surface faces the light, and on lit planes a little above the
   paper's tone, so a form without a lit-side line still separates from
   the sheet. Flesh takes white only on its top lights.

The light-facing test uses screen normals derived from the Scene's
depth: `figure_depth` from the figure builders, or the camera
`projection.depth` from the object kit. A least-squares fit of value
against the normal gives the light's direction. A Scene without depth
falls back to value alone. Every mark goes through `ToolSheet.mark`
with one fixed swatch per role (`SWATCHES`), so the paper's tooth
decides how much chalk a light stroke leaves.

## Options

- `omit=("white",)` (or `"sanguine"`, `"dark"`) leaves out a chalk after
  every mark is planned. The other marks are identical to the full plate.
- `accent="cloth"` (a part name, or a sequence of them) pushes that part
  to a stronger red. Its sanguine uses `WET_SANGUINE`, red chalk dipped in
  water. The part is modelled by its own light: its value is stretched to
  its own range, red strokes gather in its shadows, and its crests stay
  open and take white. Black stays at its turns and contacts.
- `scene.mark_hints` (optional): a dict of masks of the plate's shape,
  each bool, float weights in 0..1, or a `(mask, weight)` pair. Names in
  `HINT_DARK` (`contact`, `occlusion`, `weight`, `pressure`, `crease`,
  `fold`, `turn`, `core`, `shadow`, `accent`, `dark`, `emphasis`) add to
  the contact field and draw the darkest marks there. Names in
  `HINT_LOST` (`lost`, `lost_edge`, `light`, `lit`, `highlight`, `soft`)
  lose contours and emphasis. Other names are ignored, and a Scene
  without the attribute renders exactly as before. A recognised entry of
  the wrong shape or with non-finite values raises `ValueError`.
- The `ground` part (or ID 0) stays bare paper.

Scene buffers are validated before drawing. Wrong shapes, non-finite
values in `want`, `form`, `hatch`, `press` or `size`, or a non-boolean
`firm` raise `ValueError`, and no file is written.

## Round two: tone from strokes, massed hair, hinted creases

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

## Round three: one turn per form, tapered folds, lost-and-found edges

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

## Comparison

```sh
py -3.12 -m atelier.kit.harness.compare_three_chalk --out out/three_chalk --docs docs
```

![Before and after crops](three-chalk.png)

Top row: the full-plate pointing figure in the earlier, ruled-hatching
recipe (pointing hand, wrist, resting hand) at 1:1. Second row: the same Scene,
crops and seed in this medium. Bottom row: a glass and a draped cloth on
a block under one lamp, with the cloth as the red accent, also at 1:1.
The full 1200 × 1600 plates are written to `--out`.
