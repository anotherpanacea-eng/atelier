# ATL-1 · Two-figure contact builder

Spec against Atelier main d5c9d02. Six independent review lenses informed
the narrowed preset API, signed contact probes and separate harness.

## What to ship

Add an opt-in scene builder in a new module under `atelier/builders/`.
A plate contains two clothed sitters with separate identities, one shared
orthographic view, and one directional key light. Ship
`build_contact_scene(width, height, preset, *, identity_a=None,
identity_b=None, light=(-.55,-.3,.78), shadows=True)`. Require integer
raster dimensions of at least 128, two valid `Identity` values or preset
defaults, and a finite light vector with positive z. Raise `ValueError`
for invalid parameters. The public entry point selects three presets;
their authored joints, contact targets, and presentation are internal.

- **Hand on hand** (`hand_on_hand`) — one palm settles over the other hand, with at least one
  distinctly visible back-hand edge under the top hand.
- **Hand on shoulder** (`hand_on_shoulder`) — a palm sits on the curved shoulder, with the pads
  visible over the near edge and curled tips allowed to disappear behind it.
- **Seated rest** (`seated_rest`) — two seated bodies overlap, leaning together at shoulders
  or upper arms. A shared contact supports the lean, and a visible seat
  edge or bent seated silhouette grounds the bodies.

Begin with half-length compositions so heads, wrists, and shoulders read.
The input is authored joints and a shared contact target per preset.
Reuse `posable_figure.Identity`, the `head2.sitter2` facial masks, and
the articulated-hand ellipsoid and shaft geometry. Keep the historical
builders and `build_figure` paths intact. Do not compose two flattened
figure PNGs. Each figure contributes named surfaces with common depth
before RGB or Lab tone is deposited in the Scene.

## Geometry and shadows

Fit a 480 × 640 design frame uniformly and center it. Use x right,
y down, and +z toward the camera. Map visible scene parts under
`a_<part>` and `b_<part>`, keeping receiver and caster names addressable.
Store contact diagnostics separately from the Scene fields needed by
the renderers. Compare geometric depths per sample, with stable part priority
for coincident depths. Attach each forearm to a wrist at the same center
and radius as the hand and propagate fitted offsets through the elbow.
Reuse the articulated finger chains and analytic geometry directly.
Existing hand and figure entry points return composited tone and
coverage without surface depth.
Author fingertip/pad anchors or a shoulder contact on the same surfaces
used to render. Keep the overlap approximation honest for hair and face.
The first version is a set of composed poses, with no IK or collision solver.

For each authored contact, give the receiver and the caster separately.
Measure signed surface separation along the authored normal with
opposite roots on common transverse coordinates. At the designed pad
the gap should be within two design units. Require multiple transverse
samples in the pad and check adjacent named digits for penetration
beyond two units. Separate tangent, gap, and penetration controls
exercise face contact and the boundaries. Use the same primitives in camera, contact, and light frames.
Near that contact, test
receiver points against the actual opposing surface in the key-light
direction and soften the result slightly, within the visible receiver
mask. Use the existing analytic shaft and ellipsoid ray solutions in
a light-aligned frame for pads, sleeves and forearms. Limit this pass
to the contact neighborhood and opposing parts. A translated silhouette
blur alone cannot establish a contact shadow. Background, unrelated
parts and simply overlapping distant limbs keep their original shading.

## Verification

- Each preset renders a Scene with visible parts from both sitters. Test
  a wrist join locally on each active hand. Inspect the opposing pad or
  shoulder roots and verify both a separated and an intersecting control.
- A crossing probe flips the visible owner when the z order flips and
  keeps the same owner at exact ties when draw order changes. A light
  reversal (flip lateral x while keeping y and z) shifts the shadow
  consistently in a symmetric receiver fixture. At each light direction
  compare shadow-on against shadow-off so diffuse relighting cannot
  satisfy the check. Validate raw ray hits with a sphere-on-plane case
  whose positive intersection is known independently. Inspect one deliberately
  projected-overlap non-contact case.
- Add `python -m atelier.harness.compare_contact --out DIR` using the
  real builder, with matched crops and a shadow/no-shadow diagnostic.
  Keep it separate from the legacy harness case matrix and baselines. Show the three finished
  variants through the existing pastel renderer. Use a private venue
  for any private art references; public fixtures are generic.
- Freeze the old builders, legacy harness and expected reference files.
  Regenerate the 24 plates and four layouts from both branches with
  identical host/runtime and encoder settings. Require exact filenames,
  modes, dimensions, decoded pixels and PNG file bytes. Exclude timing
  and report JSON from image equality. Do not rebaseline old cases.
