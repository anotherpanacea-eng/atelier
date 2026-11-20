# A sitter resting their cheek in one hand

Port the contact cues from the Atelier study after Lange's *Migrant Mother*
into an opt-in, named Scene. Provide lightly touching and supported
versions of one seated bust, with the same identity, framing, light and
authored side glance. Use one anatomical right hand at screen left.

## Builder contract

Implement `atelier.checks.cheek_support.build_cheek_pose(width, height,
identity, *, support="rest", seed=3)`. Accept integer dimensions at least
64, a nonnegative integer seed, `support="touch"` or `"rest"`, and a
`posable_figure.Identity`. Use its existing type and range checks, then
limit this pose to face width .29–.45 and jaw taper .12–.45, inclusive.
The contact uses preset hand proportions tailored to this range. Reject
invalid inputs before allocating shape arrays. Hair may be pinned or loose.
Preserve the glasses control. Reuse `posable_figure.Identity` and
its validator, `head2.sitter2` and the articulated hand's analytic
depth primitives. Stack on the open posable figure PR #9, which
supplies the shared identity. The entry point makes a bust Scene
with two fixed gestures. Add files only.

Fit a 360 × 492 design uniformly and center it on the target. `head2`
provides facial proportions, nose and eye tone, hair and mouth. Apply
a modest head turn and a fixed off-axis gaze. Reduce the gaze offset
for very narrow eyes so the iris can remain inside the aperture. In the supported pose,
lower and roll the head about the lower jaw toward the palm, fading into
the fixed shoulders. Use a local, upward/inward cheek displacement and
a small shadow at the contact. Preserve the gaze parameters across poses,
with the gaze rotating in the image along with the head.

Use the projected left edge of the visible face below the eyes and at
the lower jaw to locate the finger and palm placement. Scan outwards
from each nominal design-space row if a row has no face span, choosing
the nearest valid row in a bounded band and the left edge of its widest
contiguous face span. Exclude opaque foreground hair. Use a fixed design
raster for the anchor scan so it is independent of output scale. Blend
the two template offsets through the fingers and palm. Match the
depth correction to the nearby sampled cheek and jaw surfaces;
translate both wrist and elbow by the same lower offset so changes in
facial proportions do not change the supporting forearm's angle. Use separate authored joint chains for the curled
digits and Atelier's existing tapered shaft and ellipsoid primitives
for the hands and forearm. The touch preset places pressure mainly at
the fingertips with an oblique forearm. The rest preset brings the
palm under the jaw and the forearm near vertical. In both, hand and
forearm join through the same wrist center and radius. The elbow is
below the visible sheet at the aspect of the design.

Compare projected face and hand depths per pixel so the thumb can tuck
under the jaw and a nearer pad wins where the two shapes overlap. Use
the 2.5D depth model for illustration. Apparent pressure is authored
with local deformation and shadow. It is a visual effect with no
physical load measurement.

Return a dab-free `Scene` with ground, jacket, neck, face, hair, visible
facial features, right forearm and right hand as named native IDs.
Populate Lab tone and form/hatch directions. Hair in front of the face
owns that region, and visible glasses rims belong to facial features.
Expose `scene.cheek_landmarks` with `cheek`, `jaw`, `wrist`, `elbow`
and `digits`. Each point is a two-coordinate `(x, y)` tuple in screen
pixels. `digits` maps thumb, index, middle, ring and little to ordered
four-point chains from root to tip. Contact anchors are projected
face-edge points. Digit and arm points describe the authored geometry
even if occluded or outside the sheet.

## Acceptance

- At reference size, both poses have a continuous visible wrist join.
  The same identity, seed and mode have deterministic pixels and landmarks.
  At twice the dimensions the landmarks scale uniformly. On a different
  aspect ratio, the same design fit adds the centered offset.
- Check the default identity and face width/jaw bounds with both hair
  modes. The `rest` head is lower and leaned, with a fingertip-to-cheek
  seam and a larger palm-to-jaw near-contact patch than in `touch`.
  Check comparable per-pixel depths and a visible arm/hand seam near
  the wrist. The forearm is nearer vertical in `rest`. Inspect the
  illustrated sense of weight on the plate.
- Provide `python -m atelier.kit.harness.compare_cheek_pose --out DIR`,
  with a committed side-by-side of the actual builder's two modes and
  identically framed cheek, wrist and forearm crops. Inspect the normal
  pastel render at least once. Explain the opt-in API and the pose's range.
  Credit the Lange reference with a link. The sheet contains generated
  art from the builder.
- At the candidate head, run the original harness and compare all 24
  legacy plates and 4 layouts against a fresh main render made on the
  same host/runtime. Require the exact same PNG filenames, modes,
  dimensions and decoded pixel bytes. Keep original builders, harness
  inputs and reference hashes. Never use `--update`. The stored-reference
  exit status can differ from the outcome of the fresh-main comparison.
