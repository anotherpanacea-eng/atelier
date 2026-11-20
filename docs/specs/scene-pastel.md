# Direct Scene input for the picture-to-pastel hand

The photo-pastel hand groups a color image into passages, then assigns one
lattice orientation per passage. Give the same palette and stroke sequence an
opt-in source of authored region labels and form. This is distinct from the
existing scene-pastel and dry-tool engines.

Add `atelier.kit.mediums.scene_pastel.paint_from_scene(scene, profile, out_path, *,
parts, seed=1, keep=False)`. Output RGB PNG at native Scene dimensions.
Write PNG explicitly and accept string/path-like destinations. Use a
picture-to-pastel-compatible profile (bundled `pastel_photo` or compatible
JSON/dict). Reject `pastel_scene` and invalid inputs before writing.
Validate the same named part, shape, overlap, source provenance, seed and
dabs constraints as Scene oil. Normalize accepted integer seeds to Python int.
The caller's Scene and profile remain unchanged. Resolve parts against visible pixels. Named
groups become one label per selected name in call order. Within the complement,
each native ID present (including 0) forms its own label in sorted ID order.
A native ID shared with a selected source region still retains its unselected
pixels as a separate group. Remap all labels densely from zero. All source pixels, including unselected
ground, participate in the unchanged profile color interpretation. Direct stats keep the existing fields,
with `source="scene"`, `parts` and `direction_by.authored` counting all
compact labels. `keep=True` retains the existing diagnostic arrays, with
dense authored labels, their areas, lattice angles and adjacency.
Keep the image path and its stats intact, including the existing keep=True
diagnostics.

Use Scene.want converted to floating sRGB with the profile's existing
palette and color interpretation. Derive passage means, area and bounds from
the authored labels. Use the axial circular mean of each passage's form
angles for its lattice. Normalize angle samples modulo pi before computing
the doubled-angle unit vectors. If the resultant length per sample is below
1e-6, use the first row-major pixel's angle. Canonicalize to [-pi/2, pi/2).
At each layer stroke's rounded seed pixel read its authored form, keeping
the profile's angle jitter and geometry. Unfold each local axis to the
representative closest to its lattice axis before applying jitter. The stroke
footprint is direction-sensitive, so 180 degree aliases must not flip its
pressure or curvature. Keep the current sampled centerline
reach and overrun. It can miss narrow gaps or paint across borders with
stroke width or curvature. The existing photo detail dabs retain their
source-inferred directions. This adapter consumes labels, form and color.
Native hatch, size, pressure and firm-edge controls stay with scene pastel.
Reject Scenes that already contain explicit dabs until the visibility path is
ready. Unlike image pastel, this adapter does not segment photos or infer
passage directions.

The comparison includes two adjacent identical-color areas, different
authored angles, and a visible opening. Render the flat layout, photo pastel
and direct Scene pastel with the same seed and profile. Choose multiples of
four for both dimensions, and use size-in-pixels as the photo area to avoid
its normal round-to-four resize. Add a separate odd-size direct test.
Inspect the seam and crop. Check that direct labels preserve both known
adjacent regions without splitting grouped IDs, with per-stroke angle
evidence from the real Sheet writer. With zero layer angle jitter, observe
distinct writer angles within a single label as well as across labels.
Passing a visibility mask establishes label geometry, while the sheet
establishes the visual effect. Check stable axes around 0/pi and a
degenerate float32 mean. Verify input failures write no PNG, including
fully occluded source imports, overlapping selections, nonfinite form and
an incompatible profile. Compare the four existing photo-pastel outputs
against the same-environment baseline. No change to legacy hashes or builders.
