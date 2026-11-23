"""Landscape glaze: what to study.

`landscape_glaze/` is a 19th-century landscape oil medium built in November 2026 for a plate in the
manner of the American river-valley painters. It reached a plate that held up at phone size and
kept every story detail, and it lost at close crop, where its foliage read as smear.

It is a filter: `oil.paint()` takes a finished target picture and repaints it. Atelier painters
invent their own pictures, so never run this over a composition to finish it. Read it for how a
period oil is built up in layers, then write your own.

- **Order of operations.** Haze planes, palette, toned ground, thin umber underpainting, body
  strokes from big to small, glazes, surface, varnish. Each step is one function and cites the
  method it comes from.
- **Aerial perspective as flat planes.** `haze_planes` cuts depth into three to five bands and pulls
  each toward the horizon sky colour, warm toward the sun and cool away from it, losing contrast as
  it goes. Painters simplify distance this way.
- **Glazes as Kubelka-Munk layers.** `km.layer_over` lays a thin transparent film over what is there:
  a warm veil everywhere, a deeper brown-black only in the darkest darks. Transparent pigments carry
  low scattering in `km.PALETTE`.
- **A tapered bristle mark.** `brush.render` sweeps a polyline with a blunt start and a pointed lift,
  bristle stripes across the width, dry breakup as the load runs out, and pickup of the wet paint
  beneath. It writes colour, thickness and a direction field for the surface pass.
- **Brush size by distance.** Stroke radius is capped by depth plane, and sky and water strokes are
  forced horizontal.

What did not work, so you need not repeat it:

- Massed foliage. Hertzmann strokes over a blurred target gave smooth, smeary darks; the
  missing piece was drawing (leaf clusters, grass flicks), which no texture pass supplied. Patch
  transfer from master crops did not fix it either.
- The plain-weave canvas is periodic. Another painter's notes found that any periodic weave reads as
  a dot grid; keep grain inside the stroke instead (see the linen_oil note).

Known faults (the code is kept as it was; a review found these):

- `paint()` fails with the defaults when there is no sky mask and no depth past 0.9: the horizon
  colour is a median of nothing, and the NaNs spread everywhere.
- `brush.render` paints by perpendicular distance only, so marks run a little past both ends of each
  segment and blunt the tapered tip.
- The fine pass tests a grid cell's centre against the masks but starts at the worst pixel anywhere in
  the cell, so a stroke can start on masked sky or water.
- `lic()` keeps each pixel's starting direction for every step, so its grain runs straight through a
  curved field instead of following it.
- `km.gamut_lut` caches one table whatever `n` is asked for, and `weave()` needs an `rng` although it
  defaults to none.
- `paint_layer()` is unused; the driver uses `trace_layer()` and `render_group()`.

Needs numpy, scipy, opencv-python and numba. It is reading on the shelf and is never imported.
"""
