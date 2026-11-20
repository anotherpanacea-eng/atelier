# Direct Scene to burin

Add `atelier.kit.mediums.scene_burin.draw_from_scene(scene, out_path, *,
parts, seed=1)`. This path cuts an engraved plate from authored visible forms.
Use the existing burin hand, its engraved ground, ink, frame and mark
modulation. The image entry point retains its traced-image behavior.

Resolve the bundled burin profile by absolute package path so that the
working directory cannot override it. Custom profiles remain available through the
image entry point. This removes custom profile validation from this slice. Require
a region-only Scene, at least 32 pixels per dimension, named parts, finite
Scene arrays and a nonnegative integer seed, with the same visibility and
error rules as direct pen. Support path-like PNG destinations and leave the
caller Scene and profile untouched. Return size, seed, selected names and
mark counts (the existing ruled-line count is an estimate). Automatic leaders, chalk, and traced anatomical priors depend
on image tracing and are outside this entry point.

Reuse the named-label and absolute Lab tone study from direct pen. Visible
selected masks define the subject and retain holes in the hatch mask. The
existing streamline sampler can step across a pixel-wide exclusion, and
engraved widths can cross a mask boundary.
Use hatch angles (form fallback) with each burin layer's configured habit,
follow, layer turn and cross direction. A modeled stroke can cross a
selected-to-selected interface as the field turns between directions. Use `Dabs = D` for the ruled ground. Plan the
outside engraving and internal lines separately: outline only the union
against unselected pixels (including hole rims), and pass unique
selected-to-selected interfaces as inner chains. Filter the interface
pairs before linking both graphs. No frame from canvas edge.
Use the existing non-trace renderer with authored outlines and no image
inference. Keep its fixed native-pixel small filters and samples. Scale
the explicitly reference-sized study fields (hatch spacing/min_len, contour
smooth/inset and ruling halo, inserting hatch min_len default 5) by width/800 without rescaling fields the
renderer already scales. Truncate contour inset after scaling and bypass
erosion only for the authored renderer when that value is zero. Legacy
non-trace image profiles retain their prior erosion behavior.

The existing engraving artist can taper, omit, or merge very small marks.
The bounds, masks and planned contours are authoritative, while the output
is a rendered plate with material and mark behavior. A frame or margin can
clip marks, even an entire selected part at a very wide aspect ratio. A
plate-only result is valid under those bounds. It has no subject contours
or modeling. Existing plate and frame rules may remain.

Add `python -m atelier.kit.harness.compare_burin --out DIR` and a tracked
`docs/scene_burin_comparison.png`. Show a side-by-side comparison of inferred image burin and authored Scene
burin of two adjoining equal-tone regions, with a hole and different
hatch angles, using fixed settings at the same size and a matched crop.
Test planned outer vs inside geometry and real modeled line directions,
ensure the plate remains a burin plate and supports valid no-suffix PNG,
and check that all four image burin cases match their base pixels. Require
modeled marks in both interiors of the fixed fixture and observe different
angles in the actual streamlines for the active layers. Test a wide aspect
ratio and a width whose scaled inset truncates to zero.
