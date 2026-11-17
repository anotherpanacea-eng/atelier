# Anatomical hands

Stacks on the plate-anatomy branch. Replaces tube-and-sphere digits with a
hand built from anatomical masses, as an opt-in for the plate figure and
cheek-support builders.

## Goal

The current hands read as tubes with round caps: no joints, creases or
pads; a thumb that leaves the palm's side like a fifth finger; a palm
modelled as a disc; evenly spaced fingers with parallel bends; and a wrist
that is a sphere stuck on a cylinder, which leaves a notch. Contact does
not change the surface being touched. Fix the construction rather than
the shading.

## API (`atelier/builders/anatomical_hand.py`)

- `Proportions` and `proportions(age=, seed=, build=)`: finger lengths,
  phalanx ratios (about 1 : 0.65 : 0.5), palm size, knuckle arc, lean
  toward the middle finger and per-finger splay jitter, with small seeded
  variation. Age presets `young`, `adult`, `old` set girth, joint knobs,
  fat, tendons, veins, nail plates and slack folds.
- `Gesture` and `gesture(name, **changes)`: spread, curl, a cascade factor
  (each finger curls more than the one before it), a working finger with
  its own curl, thumb opposition and curl, palm cup, pinch and wrist.
  Named presets: `open`, `relaxed`, `point`, `grip`, `cup`, `pinch`.
- `pose_hand(props, gesture)` returns the local skeleton.
- `HandShape(skeleton, forearm=)`: the hand as a signed distance
  field of blended primitives.
- `Placement`, `frame_placement(origin, along, palm, scale, side=)`.
- `render_hand(x, y, shape, placement, light, contact=, press=)`:
  orthographic sphere tracing; returns depth, tone, labels (`forearm`,
  `palm`, `digits`, `nail`), digit index, normals, flow and mark hints.
- `cast_shadow`, `surface_response`, `dent`: the pressed surface's side.
- `HandStyle(age=, seed=, build=, gestures=)`: the opt-in passed to
  builders.

Builders: `build_plate_figure(..., hands=HandStyle())` and
`build_cheek_pose(..., hands=HandStyle(), gaze_target=None)`; the latter
adds `support="hover"`. Both export `scene.mark_hints`, a dict of float
masks `joints`, `hollow`, `gaps`, `contact` at raster size. With
`hands=None` both builders are unchanged.

## Design

- **Phalanges.** A swept rounded box with a superelliptic section: higher
  exponent (flatter) on the dorsal side, fuller palmar pad, about 15%
  necking toward each joint. Joints add a necked ellipsoid and a dorsal
  condyle knob. Fingertips are spatulate: an asymmetric ellipsoid bulging
  on the pad side and flat under the nail.
- **Nails.** A plate on every distal dorsum, drawn only where the surface
  normal faces the viewer, with a darker cuticle rim and a pale free edge.
- **Palm.** A metacarpal plate arched on the back; metacarpal heads on an
  arc carry the knuckle row; faint tendons fan toward them. On the palm
  side the thenar (about a third of the palm), hypothenar, pad row and heel
  surround a carved hollow. Webs join neighbouring finger roots.
- **Thumb.** Rooted inside the thenar mound near the wrist; its frame is
  rolled about 80° (more with opposition), so it shows its side and nail
  when the fingers show their pads. Pinch closes the thumb pad on the
  index pad by a small deterministic search.
- **Wrist.** One swept primitive whose profile eases (smoothstep between
  knots, no kinks) from a flattened wrist box into a rounder forearm,
  blended into the palm with a wide smooth union: no seam, no notch.
- **Blending.** Each digit blends into the palm; digits do not blend into
  each other, so the gaps stay open. All primitives have continuous
  fields so normals carry no false creases.
- **Contact.** With a contact surface the hand is clipped against it
  (flattened pads) and a contact mask is measured on the surface. The
  surface sinks under the mask and bunches into a rim, raked by the light;
  the hand casts a shadow offset and softened by its height above the
  surface, so a hovering hand's shadow lands apart and soft and a touching
  hand's shadow meets the fingertips.
- **Marks.** Creases (palmar side of each joint), dorsal folds, nail rims,
  ambient occlusion in the hollow and finger gaps, and contact are exported
  for the mediums. Wiring them into a medium is out of scope here.

## Out of scope

Mesh rigs or downloads; medium changes (mark hints are only exported);
the contact-figures builder (a receiving `cup` hand is available to it).

## Acceptance

- Legacy harness: all 24 cases reproduce. Existing tests pass; legacy
  output of both builders is unchanged when `hands` is omitted.
- Tests cover validation, deterministic proportions and their seeded
  variation, cascade, thumb roll, pinch closure, nail facing, wrist
  continuity, contact masks and the builder opt-ins.
- `python -m atelier.harness.compare_hand_rework` writes a face-free demo
  sheet. Judged by eye at full size against tube fingers, a fifth-finger
  thumb and a wrist notch.
