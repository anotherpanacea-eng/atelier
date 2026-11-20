# Photogram (cameraless contact print)

Add a photogram medium, `atelier/kit/mediums/photogram.py`, and a builder for flat
contact shapes, `atelier/checks/contact_shapes.py`. A photogram is made with
no camera: objects lie on (or hover just above) a sheet of photographic paper,
a light above exposes the sheet, and the paper is developed. Everything is
seen straight down, in millimetres.

## Goal

The medium must make honest contact-print physics look like a print, not like
vector art. Earlier experiments got small hard objects and lace right, but
hands and bodies printed as flat even cut-outs, and the fringe left by a moved
object read as a digital bevel or a drop shadow. This card fixes both.

## API

Builder (`contact_shapes.py`), all lengths in mm, y down:

- `Plate(width_mm, height_mm, ppm=6.0)`: the sheet grid.
- `ContactShape`: one object as three fields over a bounding box of the plate:
  `cover` (0..1), `transmittance` (0 opaque .. 1 clear, where covered) and
  `lift` (height of the shadow-casting edge above the paper, mm), plus named
  part masks, a `pivot` and `tremor` (how much a living object shivers during
  an exposure). `full(field)` returns a plate-sized array; `part(name)` a
  plate-sized mask.
- `hand(plate, wrist, angle=0, *, side="right", palm="down", spread=0.3,
  curl=0.0, thumb=0.3, length=1.0, forearm=110, arm_rise=8, press=0.75,
  name="hand", tent=0.0, thumb_lift=0.0)`. `tent` (mm, palm down) raises the wrist with
  only the fingertip pads on the paper; heights grow linearly back from the pads and the
  pivot moves to the pads. `thumb_lift` (mm) raises the thumb tip. `curl` is a scalar or a dict per finger
  (`index, middle, ring, little`). Parts: `palm`, `thumb`, each finger, each
  phalanx (`index.proximal`, `.middle`, `.distal`; `thumb.metacarpal`,
  `.proximal`, `.distal`), `wrist`, `forearm`. Also returns `joints`.
- `lace_strip(plate, start, end, width, *, wave=4, seed=0)`,
  `key(plate, center, angle, *, length=78)`,
  `folded_sheet(plate, center, size, angle, *, fold=((x0, y0), (x1, y1)), transmittance=0.55,
  torn="bottom")` (fold line given by two edge points as sheet fractions),
  `from_mask(plate, mask, transmittance=0, lift=0.3)` for arbitrary 2D masks.

Medium (`photogram.py`):

- `Exposure(shapes, amount=1.0)`: one exposure with the shapes present.
- `expose(plate, exposures, *, source=0.08, scatter=0.03, seed=0)` returns
  relative exposure `E` (exposures add).
- `print_photogram(plate, exposures, *, mode="negative", seed=0, paper=None,
  developer=None, dust=1.0, exposure=1.0)` returns a `Print` with `rgb`
  (uint8), `density`, `E` and the shapes' parts. `mode="positive"` contact-prints
  the paper negative, through its own paper base, onto a second sheet.
- `accent(print, part_or_mask, color, strength=0.7, seed=0)`: an after-print
  transparent dye confined to a named part (`"<shape name>.<part>"`) or a mask.

## Design

Exposure. Each shape's attenuation `cover * (1 - T)` is blurred per pixel by a
penumbra whose width is `lift * source` (source diameter over height). Contact
is a razor edge; a lifted forearm fades out. Shapes in one exposure multiply;
exposures add. A shape with `tremor` is averaged over a few small rotations
about its pivot, so edge softness grows with distance from the pivot (a hand
shivers most at the fingertips). A double exposure of a moved hand therefore
leaves a fringe that varies in width along the hand and is fuzzy, not an
offset band of constant width.

Light scatter. Light creeps under a lifted edge: an inward fog whose reach
grows with lift and whose strength saturates with it, so the palm hollow,
curled fingers and the forearm grey slightly inside the white silhouette,
while pressed pads stay clean. Flesh is slightly translucent where it is thin
(edges, webs). A weak emulsion halation adds glow around large exposed areas.

Print. Paper has a characteristic curve with a soft toe and firm shoulder.
Texture comes from the materials: fibre formation (cloudy sensitivity and base
tone), drawn paper fibres, a hand-brushed developer (bristle streaks along the
brush, overlapping laps, ragged dry-brush margins, a darker pooled rim where
the wet area stops, a faint warm stain), uneven lamp falloff, dust specks and
lint hairs lying on the paper during exposure, and a few developer splashes.
Developer unevenness shows most in the mid-tones, which is where fringes sit.

Positive mode. The negative's transmission (including its fibre texture, which
prints strongly through the base) is blurred by the paper thickness and printed
on a second sheet with its own developer and dust.

Accent. The dye is multiplied over the print inside an inset of the mask, with
a ragged soft edge, pooling at the boundary, brush streaks and less pickup in
dark areas.

## Out of scope

Colour photographic paper, chemigrams, solarisation, cyanotype chemistry,
perspective objects, 3D rendering of hands. Shapes are flat with height maps.

## Acceptance

- Exposures add; contact gives a sharper edge than lift; penumbra width
  scales with lift.
- Paper-negative prints opaque shapes light; positive mode reverses it.
- Opaque shapes are not flat: the standard deviation inside a large opaque
  hand is above a floor, and so is the fringe tone along a moved hand.
- Hand builder: five digits; four separated fingertips when spread; thumb on
  the correct side for each `side`/`palm` combination; curl shortens the
  projected finger and raises its lift; parts are inside the silhouette.
- Tented hand: edge lift at the pads is a fraction of that at the thumb tip and
  wrist, and the printed edge is measurably steeper at the pads.
- Accent changes pixels only inside the named part.
- Determinism for equal seeds. The legacy harness still reproduces all cases.
- `python -m atelier.kit.harness.compare_photogram` writes `docs/photogram.png`,
  a sheet with five plates and no text: a tented hand in one exposure (sharp
  pads, soft thumb and wrist), two hands (one moved between two
  exposures), a lace strip, a key, and a folded translucent sheet.
