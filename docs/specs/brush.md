# Loaded brush (oil paint transfer)

Add `atelier/brush/`, a library a painter script can call to lay oil paint with a brush that
carries paint from stroke to stroke, picks up what it drags through, mixes it the way pigments
mix, runs dry and breaks over the canvas tooth. It extends the existing oil canvas in
`atelier/mediums/engine.py`; it does not add a third canvas.

## Goal

Free-hand paintings made with the existing tools read as digital illustration at close crop:
each mark is an even stamped dab, a mark never drags the paint it lands in, the colour of one
mark never depends on the mark before, and the surface has no knife work and no real impasto.
This card gives painters four things:

1. a persistent, loaded brush whose bristles each hold a small reservoir of paint that is
   exchanged with the canvas at every step, in both directions;
2. Kubelka-Munk mixing for wet-into-wet, dirtying and glazes;
3. curved stroke planning from a guide image, coarse to fine, plus drawing helpers (hair locks
   along a flow field; strokes along and across a form);
4. a palette knife and raking-light rendering of the paint height over an irregular linen weave.

## Why extend `engine.Canvas` and not replace it

`engine.Canvas` already owns the per-pixel state a loaded brush needs (`rgb` linear reflectance
of the film, `h` thickness, `wet`, `grain`), the KM film (`km_over`), the reflectance to K/S
map (`_to_KS`, `_from_KS`) and a lit render. Its `stroke()` is a one-shot model: the load is a
per-stroke number, the lanes are rebuilt for every stroke and transfer is one way per lane per
step. Rewriting `stroke()` would change every legacy render. So `atelier/brush/canvas.py`
defines `OilCanvas(engine.Canvas)`: same arrays, so the old methods (`fill`, `refine`, `glaze`,
`relax`, `dry`, `render`) still work on it, plus new methods that take a `Brush` object. The
only change to engine state is a new grain (irregular linen) chosen at construction.
`engine.py` itself is not edited, so the legacy harness stays byte-identical.

## API (`from atelier.brush import ...`)

- `OilCanvas(width, height, *, ground=(r,g,b), weave=5.0, irregular=0.6, seed=1)`.
  `weave` is the mean thread pitch in px; `irregular` (0..1) is how uneven thread spacing,
  thickness and slubs are.
- `Brush(width, *, shape="filbert"|"flat"|"round", bristles=None, stiffness=1.0,
  capacity=1.0, seed=0)`. `brush.load(color, amount=1.0, *, clean=0.7, color2=None, mix2=0.5)`
  dips the brush: `clean` is how well it was wiped first (1 = clean; less keeps some of the
  old dirty paint). `brush.wipe()`; `brush.volume`; `brush.color()` (mean sRGB).
- `canvas.drag(brush, path, *, pressure=1.0, width=None, pickup=0.5, reach=5.0, dry=0.0,
  drag=0.25, splay=0.5, ridge=0.6, thin=0.0, tooth=1.0, taper=(0.15, 0.35), flow=0.5, relief=1.0)`.
  `relief` scales the height laid, not the colour (darks thin, lights thick).
  `reach` (brush widths over which a full load runs down to 1/e) sets the deposit rate. `path` is an (N,2) polyline in px; `pressure`
  and `width` (a fraction of the brush width) may be sequences interpolated along it. Returns
  a small dict (paint laid, paint picked up, length).
- `canvas.knife(path, color, *, width=30, amount=1.0, pressure=0.6, angle=None, tilt=0.5)`: a rigid
  blade that fills the valleys under it and scrapes the tops, leaving flat planes with sharp
  edges, a ridge at both sides and a lip at the end; where it runs out of paint it skips.
- `canvas.glaze_layer(color, density, *, mask=None, soften=2.0, angle=0.0, streak=0.5,
  pool=0.6)`: one transparent film over everything in `mask`, brushed and pooling (layers
  compose: glaze over glaze multiplies). It uses the absorption-only limit of the KM layer, so
  a glaze never lightens.
- `canvas.autopaint(target, *, mask=None, radii=(24, 12, 6, 3), brushes=None, threshold=0.06,
  impasto=0.6, seed=1)` (`brushes`: one `Brush` per radius, or None): Hertzmann curved-stroke planning from an sRGB target, painted with
  loaded brushes coarse to fine; impasto is reserved for the lightest values.
- `canvas.render_raking(*, azimuth=135, elevation=25, relief=1.0, gloss=0.05)`: uint8 sRGB (elevation 1..90).
- Helpers in `atelier/brush/draw.py`: `plan_strokes(target, radius, canvas=None, ...)`
  (Hertzmann), `hair_locks(flow, mask, *, n, length, width, strands=5, clump=0.7, seed)` and
  `form_strokes(guide, mask, *, mode="along"|"across", spacing, length, seed)` where `guide` is
  a normal map (H,W,3; signed, or 0..1 with `encoded=True`) or a shading image (H,W). Each returns a list of `Stroke(path, width,
  pressure)` the painter colours and drags.
- `km.py`: `ks(rgb)`, `rgb(K, S)`, `mix(colors, weights)`, `film(K, S, d, Rg)`,
  `glaze_ks(color, strength)`, `glaze_transmit(K, d)`, the textbook equations, wrapping the engine helpers.

## Design

**Brush state.** A brush has B bristles (by default about 1.3 per pixel of width, at least 8),
each with an offset across the ferrule, a stiffness, a reservoir volume `V` and the reservoir's
pigment as per-channel K and S. A brush keeps this state between strokes. `load()` mixes fresh
paint into what is left by volume (KM: K and S add by volume), after removing `clean` of it.

**One step.** The path is resampled every 0.6 px; the bristle tips trail the handle by a
first-order lag (`drag`). Under pressure the bristles spread (`splay`) and part into a few
clumps that wander slowly. Each bristle touches one pixel. Contact is
`c = clip(k*(p*stiffness + load_term) + tooth - threshold - dry)` where `tooth` is the linen
height left uncovered by paint: a full brush reaches the valleys, a starved one only the tops,
so the drag breaks over the weave as the load falls. Transfer per bristle and step, after
IMPaSTo (Baxter et al. 2004, Algorithm 1) and the bidirectional pickup of Chu et al. (2010):

- pickup `u = pickup * c * wet_volume_under * (1 - V/Vmax)`: canvas to brush;
- deposit `d = deposit * c * V * pressure`: brush to canvas;
- a share of the picked-up paint is ploughed: carried in front of the bristle, pushed outward
  to the edges of the mark (ridges) and dropped where the brush lifts (a lip).

Volume is conserved: what leaves the canvas enters the brush or the plough and vice versa. The
brush's K and S take the picked-up paint by volume, so a brush dirties as it empties. The film
at the pixel becomes a KM layer of thickness `d` whose K and S are the brush paint churned with
the wet paint already there (by wet volume), over the old reflectance. So wet-into-wet blends,
a thin dark over light is a glaze and a thin light over dark is a scumble.

**Knife.** The blade is a row of rigid samples at a held angle. Its level falls with pressure;
below the level the valleys are filled from the blade's load, above it wet paint is scraped
into the blade. The height under the blade is flattened to the level; the displaced excess
goes to the two side edges and the end. No bristle streaks.

**Glaze.** `glaze_ks` gives a transparent pigment (K from the colour, small S), and the film
is applied with `km_over`. Two glazes multiply; glazing never lightens.

**Planning.** Hertzmann (1998): for each radius R from large to small, blur the target by
`0.5R`, walk a grid of step R, and where the area error between canvas and blurred target is
above a threshold start a stroke at the worst pixel. The stroke follows the normal to the
luminance gradient, flipping to keep turning less than 90 degrees, low-pass filtered by a
curvature factor, until it is long enough and the colour stops matching. Strokes are painted in
random order. Each stroke varies in load, width and pressure; the brush is reloaded per stroke
without a full wipe, so colour drifts as a painter's would.

**Drawing helpers.** `hair_locks` seeds locks inside a mask, integrates a spine along the flow
field (RK2) with slow curl noise, and splits each lock into strands whose lateral offsets
narrow toward the tip (clumping) while their widths taper. `form_strokes` takes the across-form
direction from a normal map's (nx, ny) or a shading image's gradient; `along` follows its
perpendicular (the isophotes), `across` follows it.

**Weave.** Threads at random spacing (gamma-distributed gaps), each with its own thickness and
slubs, wandering slowly; warp over weft alternates per cell. No regular screen.

**Render.** The engine's lit render with a light at low elevation; thin passages keep the
weave visible because the grain relief fades with paint thickness.

## Prior art and licences

| Work | What we took | Licence / status |
| --- | --- | --- |
| Baxter, Wendt, Lin, IMPaSTo (NPAR 2004) | per-step bidirectional transfer, KM layer equations, paint volume pushed by the brush | method from the paper; our code |
| Chu, Baxter, Wei, Govindaraju, Detail-preserving paint modeling for 3D brushes (NPAR 2010) | conservative bidirectional pickup into a per-bristle store, so the brush keeps the colour it picked up | method; our code |
| Hertzmann, Painterly rendering with curved brush strokes of multiple sizes (SIGGRAPH 1998) | coarse-to-fine radii, grid error test, curved strokes along the gradient normal, curvature filter | method; our code |
| libmypaint (ISC) | idea of a persistent smudge state that mixes with what is sampled under the brush and decays with a length constant | idea only; no code copied |
| Kubelka & Munk (1931), Duncan (1940), Haase & Meyer (1992) | two-constant theory, mixing K and S by concentration, three-channel shortcut | textbook equations |
| Curtis et al., Computer-generated watercolor (1997) | glazes as composed KM layers | method |
| In-house numba stroke rasteriser (same owner) | the blunt-start, pointed-tail taper profile and the transparent-glaze K = -ln(R)/2 normalisation, ported to numpy | own code |

Mixbox (Sochorová & Jamriška 2021) is not used. Wetbrush (Chen et al. 2015, 3D fluid) and data
driven RealBrush (Lu et al. 2013) were considered and are out of scope.

## Out of scope

Spectral (more than three channel) KM, 3D bristle dynamics, drying chemistry, fat over lean,
numba or GPU kernels, cracking, varnish yellowing.

## Acceptance

- Paint volume is conserved by a drag (canvas + brush before equals after, to 1e-6 relative
  with `flow=0` and 1e-5 with the default levelling, float32 heights) on a wet canvas, as long
  as the stroke stays on the canvas (paint pushed over the edge is gone).
- Same seed, same pixels; different seed, different pixels.
- A loaded drag lays more paint in its first quarter than its last; with `dry` high the last
  quarter covers less of the canvas than the first and its coverage follows the weave tops.
- A brush loaded white dragged through wet red comes out pinker (it has dirtied), and the next
  stroke shows it.
- KM: mixing a colour with itself returns it; yellow and blue mix to a green (G largest); a
  glaze never lightens any channel and two glazes darken more than one.
- Knife leaves a flatter height (lower local variance) than a brush under the blade and ridges
  at its sides.
- Legacy harness: all 24 cases reproduce.
- `python -m atelier.harness.compare_brush` writes `docs/brush.png`: stroke swatches (loaded
  start to broken end, pressure, flat/filbert/round), wet-into-wet, glazes, knife, impasto under
  raking light, hair locks and form strokes on plain shapes, and a small still life with folded
  woven cloth auto-painted from a procedural target. No figures, faces or text.
