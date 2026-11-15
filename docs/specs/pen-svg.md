# Pen centerlines for SVG and plotters

Add the keyword-only `svg_path=None` to `scene_pen.draw_from_scene` and
`linework.draw_from_image`. Keep the PNG, return shape, pre-existing
positional calls, CLI, renderer dispatch without SVG and RNG consumption.
Leave the legacy harness settings, expected hashes and builders untouched.

Only the pen medium can write SVG. Reject direct Scene's `contour_only`
override with SVG because that override erases raster coverage after the
strokes. Reject an SVG path that resolves to the PNG, optional study
image, source image or a file-backed profile, including existing symlink
and hardlink aliases, before writing outputs. Write the SVG after the
ordinary PNG. Each output is a separate write.

Capture hatch and contour paths when they reach their actual raster
Layer stroke writers, after mark selection, wobble, pressure and
restatements. Capture positive integer ink strokes and exclude hatch
geometry when the whole hatch pass has nonpositive ink. A segment is
eligible if both endpoint samples have positive width. Split when
pressure is zero or the pen leaves the page. Clip line segments to the
viewBox; paths use the raster planner's x-right, y-down pixel coordinate
units in [0,W] × [0,H], including page edges. Suppress tangent-only,
isolated and no-movement runs. Round to six decimals and drop consecutive
duplicate coordinates. Use one M followed by L coordinates per path.
Keep genuine contour loops by retaining their final drawn segment.

Emit named Hatch and Contour groups, including empty groups. Use a
fixed reference stroke width of 1 px. The SVG shows the pen's plotted
centerlines before compositing. Wash, paper, tooth, raster erasure and
chalk stay in the PNG. A plotter supplies the physical page and nib.

Reuse the equal-tone pen fixture with its opening and authored angles.
Export both PNGs and SVGs via the real entry points and build a
side-by-side comparison from the emitted SVGs. Track a Scene SVG and the
comparison in docs. Document both public calls. Verify source paths via
a separate capture-disabled render that copies actual stroke arguments
and compare eligible interior geometry to parsed SVG. Independently
test clipping, pressure gaps, empty passes, chalk exclusion, protected
outputs, and decoded PNG pixel parity for both entry points. Run all
four legacy pen and burin cases against same-environment fresh main,
or verify them as part of the combined legacy gate. Keep reference
hashes intact.
