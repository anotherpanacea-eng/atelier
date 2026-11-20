# Direct Scene to oil

The image path builds its study from luminance, estimates edge flow and
allocates finishing strokes by inferred contrast. An optional Scene input
will let the builder pass authored form directions and name a passage that
deserves priority. This slice adds oil support. Photo-pastel and burin are
separate slices because their rendering stages and inputs differ.

## Contract

Add `atelier.kit.mediums.scene_oil.paint_from_scene(scene, profile, out_path, *,
parts, focus=(), seed=1, study_path=None, trace_dir=None)`. The output is
an RGB PNG at the native Scene dimensions. The oil profile uses the same
dict, path or name conventions as `photopaint.paint_from_image`. Reuse the
oil supersample setting, but map Scene fields to it without cropping.
Return the existing oil statistics including its measured coordinate `focus`,
plus `parts`, `focus_parts` and `focus_pixels` (count at native size), with
`source="scene"`. Require a nonnegative integer seed (excluding bool,
normalized to Python int), at least 32 pixels in each dimension, finite real
Lab and form arrays, and the same named visible part, source provenance and
overlap validation as direct pen. Hatch is not used by oil. Invalid Scene
and focus inputs fail before writing output. A nonempty focus is a sequence
of distinct selected names. An empty focus means authored form only. Reject nonempty
dabs until there is a visibility-aware path for explicit marks.

Extract shared Scene region resolution from Scene-to-pen PR #1 without
altering its validation or pixels. Keep image-path oil imports and CLI
behavior. Use the RGB conversion of `Scene.want` as the in-memory source.
No temporary source PNG or image-loader call is required. Preserve the
existing palette, value simplification and lights interpretation. The
specified foreground is a direction and priority input, not a hard brush
fence. Oil can puddle, pick up and cross a shape edge. Oil does not trace
contours from region IDs. Authored direction and focus can affect paint
placement and study tone.

## Handoff to the painter

- The form field is axial radians. Normalize modulo pi before translation.
  Map selection masks as nearest neighbor with the same coordinates as the
  RGB canvas. For each selected pixel use its authored form field, and
  keep the existing inferred field outside. Sample labels and angles at
  the same nearest native pixel, so angle interpolation cannot borrow
  direction from an adjacent object. Apply authored flow in `Painter.field` after existing field options.
- Keep inferred importance for existing tenebrism, background and color
  interpretation. Use a separate importance floor of 1 in the focus union
  for evaluated edge retention, finish boost, and stroke planning. Give
  focus a finish floor of 1 after the existing finish estimate. Pool the
  paint-size mask to the actual reduced study size by assigning each occupied
  pixel center to a reduced bin, so even a small feature gets a study pixel.
  Reinstate exact paint-size priority after upsampling. Only the selected
  feature receives a floor, with indirect effects allowed outside it. A
  constant-color diagnostic must remain constant in the inferred study
  up to rounding. This uses the configured budget and can change strokes
  elsewhere. There is no promise of exact locality or a detail stroke when
  a feature is smaller than the available brush or lacks color contrast.
- Share oil render and output plumbing between the entry points without
  changing legacy arguments, calculations or RNG consumption. The
  diagnostics keep the existing study, finish, importance and stage images.
  Direct output accepts string and Path inputs and writes PNG explicitly.
  Direct study_path must end in .png; its parent is created for diagnostics.
  Keep legacy filename and format behavior.

## Proof

Add `python -m atelier.kit.harness.compare_oil --out DIR` with a fixed seed,
procedural portrait or small object, subtle named feature, and reviewed
comparison in docs with fixed crops and study maps.
Hold Scene, profile, dimensions and seed constant across focused and
unfocused direct renders, showing matched crops and the finish/importance
maps. Include the image-derived render for direction and detail comparison.
Check that exact paint-size focal pixels reach importance and finish 1 in
the float data read by Painter. Observe actual stroke planning with a
selected interior seed and a mapped authored direction. Exercise early
thin feature retention separately at genuinely reduced study dimensions
with odd native dimensions, visible source parts,
supersample alignment, and preservation of the caller's Scene/profile.
Record the visual outcome rather than equating priority with likeness.
Verify same-environment decoded RGB equality for the full legacy matrix
and the representative direct pen comparison against the base. Verify one
legacy masked image case with study/trace output, since shared plumbing
is exercised there. The image comparison uses an 8-bit layout PNG while
the direct inputs use float RGB; the direct pair isolates the effect of
focal priority. Review the exact candidate before opening a PR against the Scene-to-pen branch while
that dependency is open.
