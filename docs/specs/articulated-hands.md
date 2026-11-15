# Articulated hand builder

The shared hand builder in `atelier/builders/heads.py` uses two nearly uniform
capsules per finger, one fixed thumb segment and flat tones. Add a procedural
alternative for studies and future figures. The first deliverable is a hand
builder plus a comparison plate of four gestures.

## Interface

`atelier.builders.articulated_hand.build_hand(width, height, x, y, scale, *,
pose="open", side="right", angle=0, yaw=0, forearm=0.8,
light=(-0.45, -0.55, 1.0))` returns a dictionary:

- `coverage`: H by W float32 visible silhouette coverage in [0, 1].
- `tone`: H by W float32 visible diffuse shading in [0, 1], zero without
  coverage. Use coverage separately when compositing.
- `joints`: wrist and five named digit chains (thumb, index, middle, ring,
  little). The wrist is (x, y, 0). Each digit is four projected (x, y, z)
  triples in pixels: base, first joint, second joint, tip. The thumb chain
  uses CMC, MCP, IP, tip. Points may lie outside the frame or behind a surface.

The wrist anchor is (x, y), scale is pixels per local unit (palm approximately
one unit wide), angle is clockwise degrees in screen space, side mirrors the model
about its wrist before yaw and roll, and yaw is a rotation about the model's
vertical axis before roll (degrees, -45 to 45). The right hand at zero angles
faces palm forward, thumb at screen right. Positive yaw takes +x away from the
viewer. +z points toward the viewer, and the light is in screen coordinates
(x right, y down, z forward). Validate positive integer resolution, finite
real coordinates and angles, positive scale, valid pose and side, forearm length
from 0 to 10 local units, and a finite nonzero 3-component light (normalize before shading without
overflow or underflow). Reject unrepresentable projections before raster indexing. A hand fully outside
the frame returns empty image fields with its projected joints. No RNG.

For example, render the left pointing hand on a 320 × 268 canvas:

```python
from atelier.builders.articulated_hand import build_hand

hand = build_hand(320, 268, 163, 178, 75, pose="point", side="left", yaw=-15)
```

## Construction

Use one local 3D wrist/palm and shared proportions across presets. Construct
the four fingers from three tapered, rounded phalanges on joint chains, with
separate lengths, radii and base positions per digit. Give the thumb a lower
lateral base, an independently posed metacarpal and two phalanges. Provide
open, relaxed, point and grip poses with separate splay and bend directions
per digit. Use preset joint rotations or constrained 3D direction vectors
so art direction can vary the articulation while segment lengths stay fixed.
Positive flexion curls the fingers toward the palm-facing camera in the model
frame. A broad palm and thenar mass connect the thumb, wrist and fingers.
At zero forearm length the wrist still attaches to the palm; otherwise add a
tapered forearm extension on the wrist axis.

Orthographically project rounded volumes with tapered per-segment thickness.
Resolve crossings by visible front-surface depth per sample, using the winning
surface's normal for tone. Supersample coverage for smoother outlines, limiting
the working raster to the clipped projected hand bounds. Blend only covered
samples for tone. Depth establishes screen-space occlusion. The poses illustrate
gestures and do not solve contact, grip force or arbitrary collisions. No
learned model, reference asset, new dependency, or existing figure integration.

## Comparison and acceptance

Run `python -m atelier.harness.compare_hands --out out/hands` to create a labeled
PNG, with one row per pose and original/new columns. The originals use the
closest available curl/spread control, whose limits are part of the baseline.
Use the old forearm root at local (0, .95) as the wrist proxy, and align
before any roll. Match nominal palm widths (old .86 local units, new nominal
width stated in the builder), nominal exposed forearm length from the wrist,
angle, panel dimensions, background and tone-to-palette transfer. Composite
legacy fractional masks back to front over the common background. Frame all
parts without cropping. Use the new left hand at yaw 15° across rows and label each legacy
curl/spread pair. The point row uses a global-curl proxy because the old API
cannot extend the index independently. Yaw causes some apparent width change. Track the generated plate as
`docs/hand_comparison.png` and document the render and
`python -m unittest discover -s tests` commands. Inspect at normal size and full resolution for silhouette continuity, distinct gesture, opposing thumb and meaningful
overlap. The relaxed pose should show staggered, partly bent digits, and the
grip should show a curled cluster with the thumb in front.

Focused checks must cover determinism, mirror geometry/coverage with matched
light, roll/yaw, invariant digit segment lengths, finger trajectory separation
between the pointing index and curled fingers, foreground depth selection
when two shapes overlap (choose a case where center and surface depth order
differ, including oblique geometry, and reverse submission order). Check finite/zero-background fields and
partial/complete clipping, comparing the partial output against an integer-offset
crop of a larger render. Compare labeled cells with independent calls to
both builders using known pose settings and the documented palette. Visual comparison decides whether the gestures read.

Make an additions-only diff. Existing renderers, builders, harness code,
fixtures and hash expectations are protected. The new builder and comparison are opt-in. Target current main
independently of the Scene-to-pen PR. Run the legacy harness at the same
dependency versions and compare decoded pixels for all 24 renders and the four
layouts to an unchanged main baseline. Verify the package import path from
each checkout, and verify the exact set of 28 PNG names and sizes. Keep expected.json untouched, including
pre-existing historical hash mismatches. Record independent spec findings and
resolutions before implementation. Obtain separate implementation review of
the candidate commit before opening the PR.
