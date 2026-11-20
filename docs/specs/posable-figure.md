# Reusable figure identity and pose

Add `atelier.checks.posable_figure` as a new builder based on the
articulated hands branch. Keep every original builder unchanged.
Use a clothed torso height field and authored joint paths for two arms.
Reuse `head2.sitter2` and `articulated_hand.build_hand`.

## Interface

`Identity(face_w=.365, jaw=.26, eye_w=.078, eye_tilt=.08, bridge=.07,
hair="pinned", glasses=False)` maps directly to sitter2 controls. Require
finite values, positive face and eye width, jaw in [0,1], pinned or loose
hair and boolean glasses. Reject malformed fields before raster allocation.

`Arm(shoulder, elbow, wrist, hand="relaxed", yaw=0, roll=0)` stores points
in the 360×480 design. x and y are image coordinates, z is depth in the
same units and increases toward the viewer. Cap coordinate magnitudes
at 10,000 design units, reject zero projected segment length, and allow
meaningful off-canvas clipping. Hand accepts "open", "relaxed", "point"
or "grip". Yaw is in [-45,45] degrees, roll is an additional clockwise
angle. `FigurePose(right,left)` takes anatomical arms. The default
front-facing body puts the right shoulder at screen left. Provide
`raised_palm_pose()` and `pointing_pose()` as two examples.

`build_figure(width,height,identity,pose,*,seed=3)` accepts dimensions
of at least 32, a nonnegative integer seed and validated identity/pose.
Fit the design uniformly with s=min(W/360,H/480) and centered offsets.
Return a region-only Scene with body, neck, face, hair, facial features,
separate arms and hands and a background. Named IDs remain native and
nid is at least the largest ID. Expose numeric screen data in
`figure_landmarks`: right/left shoulder, elbow, wrist and the digit
landmarks, plus eyes, nose, mouth and chin, with pixel x/y. Joint triples
keep scaled z; digits include the scaled wrist z offset. No callable or mutation of the provided inputs.

## Composition

Narrow each rounded arm toward the wrist. A greater depth wins and an
exact tie keeps the first surface submitted. Use interpolated depth plus
roundness on arms, and a wrist-aligned plane plus fixed forward offset for
hands. This is 2.5D visibility. Use the actual hand coverage and tone and a
.5 coverage threshold for its visible ID. Set anatomical side explicitly,
forearm=0, hand scale from the forearm tip radius divided by the model
wrist radius (.202), and rotation in degrees from
atan2(wrist_y-elbow_y,wrist_x-elbow_x) plus 90 and the roll adjustment.
Judge connected raster joins at reference size on unobstructed wrists.

Limit head2 to visible head parts. Its torso is not the figure's body.
Use head tone once and separate visible face/hair/neck IDs. Keep rear
hair behind the torso and document the face, neck and hair depths. Make eyes,
lids, brows, lip lines and opaque glasses rims addressable as features
where not hidden by hair. Do not assign the transparent lens as an
opaque feature. Subpixel features may fail the hard mask cutoff.

## Proof

Run `python -m atelier.kit.harness.compare_figure --out DIR` for the same
identity in two poses, matched face and hand crops and a pen or pastel
preview via an existing renderer. Track `docs/posable_figure_comparison.png`.
Verify exact face identity on unobstructed layout pixels and a changed
face mask with an altered identity in the same pose. Trace real hand
calls and check numeric anchors, the visible wrist connection and
distal fingers. Use altered elbow/wrist positions to prove visible arm
changes. At the same XY crossing verify opposite depth order flips the
winner and exact ties are deterministic. Compare the original 24 legacy
plates and four layouts against the same-environment base pixels and
leave the legacy sources and expected hashes intact.
