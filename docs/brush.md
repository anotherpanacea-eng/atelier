# Loaded brush (`atelier.hands.brush`)

A library for painting oil from your own script: a brush that carries paint from stroke to
stroke, picks up what it drags through and dirties, mixes colours as pigments
(Kubelka-Munk), runs dry and breaks over the canvas tooth; a palette knife; brushed glazes;
curved-stroke auto-painting from a guide image; drawing helpers for hair locks and form
strokes; and raking-light rendering of the paint height over an irregular linen weave.

![Loaded strokes, wet-into-wet, glazes, knife, impasto, hair locks and form strokes, a still life and a close crop](brush.png)

Row 1: flat, filbert and round brushes from a loaded start to a broken, starved end, and a
pressure swell; white dragged down through wet bands (it dirties and carries the colour on),
two double-loaded strokes; brushed glazes over an opaque value underlayer. Row 2: palette
knife pulls (flat planes, sharp edges, skips where the blade runs dry); thick lights on a thin
passage under a low light; hair locks along a flow field and a sphere modelled with strokes
across and along its form, glazed warm on the turn and cool in shadow. Row 3: a procedural
still life auto-painted coarse to fine, and a close crop at 2x.

## Under the brief-packet method

This is a hand: reading for a painter's study folder (`python -m atelier.method.shelf STUDY_DIR brush`).
A painter learns from it how a loaded brush carries, dirties and runs dry, then writes its own
strokes. `OilCanvas.autopaint` paints from a guide image, which traces, so it is off-limits for a
method picture. Use it only for kit work the owner asks for by name.

## Usage

```python
from atelier.hands.brush import OilCanvas, Brush, hair_locks, form_strokes, sample

cv = OilCanvas(900, 650, ground=(0.55, 0.45, 0.35), weave=3.0, irregular=0.6, seed=1)
br = Brush(30, shape="filbert", seed=2).load((0.93, 0.88, 0.78), amount=1.0, clean=0.7)
cv.drag(br, [[40, 60], [200, 90], [380, 70]], pressure=[1.0, 0.8, 0.4], width=1.0, pickup=0.5)
cv.knife([[100, 400], [300, 420]], (0.5, 0.6, 0.55), width=60, pressure=0.6, tilt=0.5)
cv.glaze_layer((0.7, 0.4, 0.15), 0.4, mask=region, angle=0.3)
cv.autopaint(target_srgb, radii=(20, 10, 5, 3), impasto=0.6, seed=1)
img = cv.render_raking(azimuth=135, elevation=25)       # uint8 sRGB
```

`python -m atelier.kit.harness.compare_brush --out docs/brush.png` rebuilds the sheet (about three
minutes; the still life is most of it). `--plates DIR` writes each panel at full size.

## Pieces

- **`Brush(width, shape="flat"|"filbert"|"round", bristles=None, stiffness=1.0,
  capacity=1.0, seed=0)`.** Each bristle has an offset, a stiffness, ragged ends that follow
  the brush outline, and a reservoir (paint volume plus Kubelka-Munk K and S). The state
  persists between strokes. `load(color, amount, clean=0.7, color2=None, mix2=0.5)` wipes off
  `clean` of the old paint and mixes fresh paint in by volume; `wipe()`, `volume`, `color()`.
- **`OilCanvas.drag(brush, path, pressure, width, pickup, reach, dry, drag, splay, ridge, thin,
  tooth, taper, flow)`.** At every step each bristle takes up a share of the wet paint under
  it and lays down a share of its own (both ways, volume conserved). It dirties as it empties.
  Laid paint is a Kubelka-Munk film over what is there, churned with the wet paint it meets.
  Contact depends on pressure, load and the weave: a full brush fills the valleys, a starved
  one only grazes the thread tops. Pressed paint is squeezed to the edges (ridges) and left
  as a lip where the brush lifts. `flow` lets fresh paint level a little afterwards.
  `relief` (0..2) scales how high the paint stands without changing its colour, so darks can
  be kept thin and lights built thick (`knife` and `Stroke` take it too).
- **`OilCanvas.knife(path, color, width, amount, pressure, angle, tilt)`.** A rigid blade fills
  below its level and scrapes above it; `tilt` wedges the film across the pull.
- **`OilCanvas.glaze_layer(color, density, mask, soften, angle, streak, pool)`.** A
  transparent film, brushed (streaks at `angle`) and pooling in the weave and furrows.
- **`OilCanvas.autopaint(target, radii, threshold, impasto, ...)`.** Hertzmann's curved
  strokes, coarse to fine, with one loaded brush per radius. The brush is wiped harder when the
  colour changes a lot. Load, width and pressure vary per stroke. The first layer is lean.
  Relief follows the light: it stays near flat below mid-value and rises into the lights (or
  wherever an optional `highlights` mask is set). Coarse passes stay thin, so only the last
  small strokes on the lights carry body.
- **`OilCanvas.render_raking(azimuth, elevation, relief, gloss, weave_show)`.** It lights the
  height map; the weave shows where paint is thin.
- **`draw.plan_strokes`, `hair_locks`, `form_strokes`, `sample`.** These return `Stroke`
  objects (path, width and pressure profiles, a suggested size, a group). Use `hair_locks(flow,
  mask, roots=...)` for clumped, tapering strands along a flow field. Use `form_strokes(guide,
  mask, mode="along"|"across")` for strokes from a normal map or a shading image. `sample`
  picks a colour from an image along a stroke.
- **`km`.** Mixing (`mix`), the opaque K/S map (`ks`, `rgb`), the film (`film`) and the glaze
  constants (`glaze_ks`).

All of it is numpy and scipy, on the oil engine's canvas, so `fill`, `refine`, `relax`, `dry`
and the rest of `engine.Canvas` still work on an `OilCanvas`.

## Borrowed ideas

IMPaSTo (Baxter, Wendt and Lin 2004): per-step bidirectional transfer, the Kubelka-Munk layer.
Chu et al. (2010): a conservative pickup into a per-bristle store. Hertzmann (1998): curved
strokes of several sizes. libmypaint (ISC): the idea of a persistent smudge colour that mixes
with what is under the brush; no code was taken. Kubelka-Munk, Duncan and Haase-Meyer for the
mixing equations. Mixbox is not used. See `docs/specs/brush.md`.

## Limits

Three-channel KM, not spectral. Bristles are tracked in 2D, without dynamics. Auto-painting a
900 x 650 picture takes about two and a half minutes. Fine layers of small strokes over a wet,
flat area can leave small raised marks.
