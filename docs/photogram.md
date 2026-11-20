# Photogram (cameraless contact print)

`atelier/kit/mediums/photogram.py` makes contact prints: objects lie on photographic paper, a lamp
exposes it, and the paper is developed by hand. `atelier/checks/contact_shapes.py` builds the
flat objects. Everything is in millimetres, seen straight down.

![Two hands, one moved between exposures; a lace strip; a key (positive); a folded translucent sheet](photogram.png)

Top: one exposure of a hand standing on its fingertip pads, its thumb and wrist raised
(`tent=22, thumb_lift=16`). The pads that touch the paper print razor sharp; the edges soften
back along each finger, and the lifted thumb, wrist and forearm fade, so the single print shows
where the hand touched down. Middle left: two hands palm down. The right hand was turned and opened between two exposures, with
the lamp briefly on while it moved, and the still hand was hand-tinted afterwards. Middle right: a
lace strip. Bottom left: a key, printed as a positive from its paper negative. Bottom right: a sheet
of tracing paper with one corner folded over and a torn lower edge.

## Usage

```python
from atelier.checks.contact_shapes import Plate, hand, key
from atelier.kit.mediums.photogram import Exposure, accent, print_photogram

P = Plate(400, 300, ppm=4.5)                       # paper size in mm, pixels per mm
still = hand(P, (104, 262), 9, side="left", palm="down", spread=.4, name="still")
before = hand(P, (306, 266), -12, side="right", name="before")
after = hand(P, (309, 264), -22, side="right", spread=.6, curl=.2, name="after")
prt = print_photogram(P, [Exposure([still, before], .56), Exposure([still, after], .40)], seed=11)
rgb = accent(prt, "still", color=(198, 120, 96), strength=.32)   # or "still.ring", or a mask
```

`print_photogram(..., mode="positive")` prints the paper negative through its own paper base onto
a second sheet, so objects come out dark on a light ground (not mirrored).
`python -m atelier.kit.harness.compare_photogram --out docs/photogram.png` rebuilds the sheet above
(about two minutes); `--plates DIR` also writes each plate at full size.

## Shapes

A `ContactShape` holds, over a box of the plate: `cover` (0..1), `transmittance` (0 opaque..1
clear), `lift` (height of the shadow-casting edge, mm) and `gap` (height of the underside, mm),
plus named `parts`, a `pivot` and a `tremor`.

- `hand(plate, wrist, angle, side=, palm=, spread=, curl=, thumb=, thumb_curl=, length=,
  forearm=, arm_rise=, press=, tent=, thumb_lift=)`: five digits with three phalanges per finger and a thumb with
  its metacarpal, joint swellings, thenar and hypothenar masses, wrist and forearm. The thumb sits
  on the correct side for left or right, palm up or down. `curl` is a number or a dict per finger:
  palm down, curled fingers keep their tips on the paper and the knuckles rise; palm up, they rise
  off it. Parts: `palm`, `thumb`, `index` ... `little`, each phalanx (`index.distal`,
  `thumb.metacarpal`), `wrist`, `forearm`. `joints` holds each digit's chain as (x, y, height).
  `tent` (mm, palm down) holds the wrist that high with only the fingertip pads down, pressed
  flat; every part's height grows with its distance back from the pads, and the hand then sways
  about its pads. `thumb_lift` (mm) raises the thumb tip, rising from its base.
- `lace_strip`, `key`, `folded_sheet` (with `torn=` edge), and `from_mask` for any 2D mask.

## What makes it look printed

- **Penumbra by lift.** The penumbra width is `lift * source` per pixel. Pressed edges are
  sharp; the forearm leaving the paper fades out; a tented hand goes from razor pads to soft wrist. Contact
  pressure varies along a hand's outline, so its softness wanders.
- **Tremor.** Living things are averaged over a short random walk of small turns about the wrist,
  so blur grows toward the fingertips. A moved hand leaves a ghost whose width and softness vary
  along it, which does not read as a bevel or a drop shadow.
- **Scatter and creep.** Emulsion halation and paper scatter at two scales put a faint glow into
  the edges of white shapes, more on narrow fingers than on the palm. Light creeps under lifted
  parts. Thin flesh passes a trace of light.
- **Paper and developer.** Fibre formation, a characteristic curve with toe and shoulder, a
  hand-brushed developer (wavy bristle streaks in patches, laps, a pooled rim, a thinning streaky
  margin with a few stray bristle drags, a warm stain), developer splashes, dust grains and lint.
  Developer unevenness shows in the mid-tones and hides in full blacks, as on real paper.
- **Accent.** A transparent dye inside an inset of a part or mask: soft ragged edge, pooling,
  uneven passes, less pickup on dark areas.

## Limits

- A shape is rasterized only over the plate. Where it runs off the edge, its blur and tremor
  extend the nearest edge values, which is close for things that leave the sheet roughly square
  to the edge (a forearm) but not exact for a shape leaving at a steep diagonal.
- After-print dye is invisible on dense black, as on a real print: tint light areas.
