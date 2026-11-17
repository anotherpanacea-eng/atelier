# Three-chalk medium

`atelier.mediums.trois_crayons.render` draws a region-only Scene in red,
black and white chalk on a toned sheet, the way the medium is made: the
paper is the middle value, and chalk is added only where the form turns
from or toward the light.

```python
from atelier.builders.plate_anatomy import build_plate_figure
from atelier.builders.posable_figure import Identity, pointing_pose
from atelier.mediums.trois_crayons import render

figure = build_plate_figure(1200, 1600, Identity(), pointing_pose())
stats, rgb = render(figure, "figure-chalk.png", seed=11)
```

## How a plate is drawn

1. **Value.** Each region is keyed to its own lightest light, with the
   modelling stretched, as a draughtsman exaggerates it. Local colour
   only lowers the scale. Values near the paper's tone get no chalk.
2. **Lay-in and stump.** Light broad strokes over the half-tones and
   shadows: sanguine on flesh and warm colour, black on neutrals. They
   are rubbed inside each region, broadly on large planes and finely on
   small forms. The rubbed tone carries forms too small for hatching,
   such as fingers.
3. **Hatching.** Patches of parallel strokes that nearly tile the plane,
   about 2–4 px apart at plate size. They follow the Scene's `hatch`
   direction, pulled partly toward one hand's diagonal. The Scene's
   `size` sets their spacing. Red hatching goes over the warm
   half-tones and black over the shadow cores. A second, crossing layer
   is added only in the deepest darks.
4. **Contours.** Short broken pulls along region edges. An edge is
   found where it turns away from the light or covers a farther form,
   and lost into the paper on the light side. Black accents mark the
   deepest occlusions.
5. **White.** Hatching and a few rubbed touches, only where the value
   is high and the surface faces the light.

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
  water, and is laid and hatched more heavily. Black hatching stays only
  in its deepest folds.
- The `ground` part (or ID 0) stays bare paper.

Scene buffers are validated before drawing. Wrong shapes, non-finite
values in `want`, `form`, `hatch`, `press` or `size`, or a non-boolean
`firm` raise `ValueError`, and no file is written.

## Comparison

```sh
py -3.12 -m atelier.harness.compare_three_chalk --out out/three_chalk --docs docs
```

![Before and after crops](three-chalk.png)

Top row: the full-plate pointing figure in the first three-chalk recipe
(pointing hand, wrist, resting hand) at 1:1. Second row: the same Scene,
crops and seed in this medium. Bottom row: a glass and a draped cloth on
a block under one lamp, with the cloth as the red accent, also at 1:1.
The full 1200 × 1600 plates are written to `--out`.
