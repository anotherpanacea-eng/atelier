# Direct Scene to pen: first slice

Status: reviewed; build-ready after the resolutions in scene-pen-review.md. Base: `32a43fa`.

## Problem and outcome

The pen harness flattens a Scene to PNG and Study infers subject masks, contours and
flow from values. Authored boundaries between equal-valued objects disappear, and
there is no named-part technique control. Add an additive Scene entry point that
uses authored geometry and directions, one local `contour_only` method, and a
reproducible comparison sheet. Keep the existing image entry point and its output.

## Public interface

`atelier.kit.mediums.scene_pen.draw_from_scene(scene, profile, out_path, *, parts,
seed=1, override=None)` writes RGB PNG at `(scene.W, scene.H)` and returns a small
JSON-serializable report with size, seed, selected parts, effective override, and
existing mark counters (hatch strokes planned before suppression) and nonzero
wash/hatch pixels suppressed. Do not add per-stroke visibility tracking. Profile accepts the existing dict/path/bundled-name forms;
only `medium == "pen"` is supported. This slice has no resize or direction argument.

`parts` is a nonempty sequence of distinct names from `scene.parts`. Each name
maps to one integer ID or a nonempty list of IDs. Normally resolve against `ids`.
For source-backed Scenes, `_from_masks` must capture `src_to_scene_ids` (source ID
to the native ID returned by Scene.mask). Resolve source-part masks by intersecting
the source-ID selection with its mapped current native-ID selection. This retains
visibility after subsequent native overpainting. Reject src_ids without this map;
source-mode part names refer to source IDs. Keep legacy harness.part unchanged.
Masks describe visible pixels, not hidden geometry. Selected names must have nonempty visible masks and
may not overlap each other; distinct touching regions are valid. Unknown names,
bad IDs, overlapping aliases and empty/occluded selections raise ValueError with
the affected name. Unselected areas are ground for the pen wash, not outlined.

`override` is either None or exactly `{"part": <selected name>,
"method": "contour_only"}`. Reject extra/missing keys, unknown methods and targets
outside `parts`. The override removes hatch coverage and wash density within that
part's exact visible mask, leaving contour ink, paper and all pixels outside the
mask identical to the direct render without an override at the same seed.
Keep all base stroke planning and RNG consumption unchanged; suppress coverage
at compositing time. Counts must distinguish planned hatch strokes from actual
coverage suppression rather than claim that no hatch paths were planned.

Input validation happens before creating output files. Validate positive integer
dimensions (minimum 32 each), expected array shapes, integer nonnegative ID maps,
and finite Lab/angle data. Require nonnegative integer seeds, normalizing NumPy
integers to builtin int. Validate required renderer blocks, finite numeric profile
values, three-component paper/ink/chalk colors in 0..1 and nonnegative wash absorb,
and positive geometry/spacing divisors consumed here. Do not create a general
profile schema. Save explicitly as PNG regardless of output suffix. Do not mutate
the Scene, supplied profile dict, part list, or override.

## Direct study and renderer seam

Implement a small study adapter in `atelier/kit/mediums/scene_pen.py`. It must not call
Study.__init__, image loading/saving for intermediate source data, Canny, inferred
segmentation, or edge_tangent_flow. It supplies the fields render_pen consumes:
W/H, g, D, F, Fs, span, chains, mag, flow and conf. There is no model or external
service involved.

- Work at the Scene's native resolution. `g = clip(want[..., 0] / 100, 0, 1)` and
  `D = 1-g`: these are authored absolute Lab values, deliberately not the photo
  study's ground-relative value interpretation. F is the union of selected masks;
  Fs and span use the existing wash conventions. No hole filling or morphological
  closing of F is allowed.
- Assign one label per selected name (unioning its IDs) and a common label for all
  unselected pixels. Canonicalize four-neighbor interfaces between unlike labels
  once before adapting to pen_contours `(y,x)` chains. Use interpixel segments
  (half-pixel coordinates), joining through degree-two vertices and splitting at
  junctions; retain both walls of a one-pixel-wide part. Native-pixel link_chains
  alone can merge adjacent walls; per-mask crack tracing can duplicate borders. No
  synthetic canvas frame: only interfaces inside the image are eligible. Exact-once
  refers to the planned interface, before optional pen restatement/stylization.
  Existing edge_fade and lift may omit even long edges near the sheet margin;
  this is documented hand behavior, not absence of authored boundary geometry. Preserve holes in masks; do not promise that a
  one-pixel opening remains visibly clear after smoothing, ink width and wobble.
  Small chains below the pen's scale-dependent minimum may be omitted. Boundary
  confidence is authored (constant 1), independent of value contrast.
- Use authored `hatch` radians as flow, falling back to `form` only when hatch is
  absent. Reduce angles modulo pi before float32 conversion/doubling. Confidence is 1 within selected parts and 0 elsewhere. Existing profile
  `follow` and habit still blend with authored flow. This is a direct source for
  the existing hand, not a guarantee that every stroke follows the field exactly.
- Scale study-space profile geometry by `W / 800`: line width/smooth/wobble;
  hatch width/length/gap/wobble/spacing (including per-layer overrides);
  per-layer min_len and ground reach, inserting their defaults 6 and 30 before
  scaling; wash reach/rim_width. Avoid double-scaling paper/chalk settings already scaled
  inside render_pen. Retain existing small pixel filters, minimum sample counts,
  and wash procedural noise/streak/bloom distances in native pixels; document
  that this slice is not an exactly scale-invariant recreation of photo pen.
- Add an optional keyword-only `contour_only` mask to render_pen, default None.
  Zero wash density and hatch coverage at the compositing boundary for that mask;
  preserve the existing image path's operations and RNG order when None.

This entry point handles selected region geometry, tone and hatch flow only.
Scenes with nonempty `dabs` are rejected with an actionable message; explicit
marks require a later visibility-aware adapter. The native `firm`, `press` and
`size` fields are not translated into pen controls in this slice. These limits
must appear beside the public example, not only in this spec.

## Comparison deliverable

Add `python -m atelier.kit.harness.compare_pen --out DIR` (argparse; no baseline
mutation). It builds a deterministic neutral fixture containing two adjacent
equal-value (neutral Lab L=25) named regions with different authored hatch angles
and an opening inside one region. Use 0 and 90 degree authored angles and verify
nonzero hatch coverage and differing effective hatch angles in both interiors. All parts have visible area. The default selected regions
exclude the ground; override one part with contour_only.

Write four PNGs (layout, image-derived pen, direct pen, direct pen with override),
and `comparison.png` with four clearly labeled columns and a second row of the
same fixed crop from each, spanning both interiors, the shared border and the hole. State the fixture, dimensions, seed, override and
Python/numpy/scipy/Pillow versions in `comparison.json`. Same profile and seed
across pen columns; authored absolute vs inferred relative tone is an intentional
additional difference and must be stated in README/caption. Include a generated
comparison PNG in docs and link it from README with the reproduction command.
Default fixture 480 x 360, seed 1. Provide `--seed` and `--out` only; unknown flags
fail. Output paths are caller-chosen local artifacts. Do not alter expected.json
or the six-medium regression matrix.

## Acceptance and review

Use stdlib unittest with current numpy/scipy/Pillow; no new runtime dependency.
Tests must verify behavior, not just that fields exist:

1. Equal-tone adjacent parts produce the authored shared boundary; an unselected
   ID boundary is absent. A hole remains outside F and has contour evidence.
2. Authored flow reaches the hatch field; source-ID and ordinary-ID scenes both
   resolve named parts correctly. Touching parts work, overlapping aliases fail.
3. Override output differs inside the named mask and is pixel-identical outside;
   underlying hatch/wash coverage is zero there while contours remain. Same-seed
   rerenders reproduce; caller arrays and profile dict remain unchanged.
4. Invalid part/method/profile-medium/shape/NaN/empty selection and dabs fail before
   a PNG is written. Check supported non-square dimensions at two resolutions.
5. The existing image-to-pen render matches a pre-change render in this same
   environment, using all 24 existing harness cases after the owner reinforced
   exact regression requirements. Keep old builders untouched. Do not update historical hashes
   merely to match this machine; they already differ here for image pen.
6. Run the comparison command end to end, inspect full images and crop, and verify
   four labeled columns correspond to the actual outputs and metadata. Visual
   inspection judges usefulness; deterministic checks establish locality/topology
   at the data boundary, not artistic quality. Compare panel/crop raster rectangles
   mechanically against the four originals, not just metadata presence.
7. Render a same-seed reference with wash.absorb=[0,0,0] and hatch.ink=0 (these
   affect compositing only). Inside override must match that paper+contour result;
   outside matches normal. Verify wash and hatch each contribute separately and
   planned counters match. Count suppressed nonzero pixels.
8. Check shared-interface multiplicity before stylization, multi-ID name unioning,
   no synthetic frame and no unselected-unselected boundary. Capture the actual
   theta passed to streamlines to prove authored flow routing modulo pi in a region
   interior, including hatch-absent form fallback. Test imported source regions
   partially and fully occluded by later native paint. Test a long one-pixel strip
   between two selected parts before ink smoothing; no planned wall is collapsed.
9. Patch image loading, Study, Canny and inferred flow to fail during a direct render.
   Verify the adapter bypasses them. Inspect scaled renderer-bound profile geometry
   including defaults and nested overrides, in addition to output dimensions.

Independent spec review precedes build. Resolve findings, build, run focused
tests and the image-path comparison, independently review the exact candidate
commit (Claude), resolve findings and reverify before opening a PR. No merge or
publication beyond the requested PR.

## Deferred

Other media, object/camera kit, drytools fixes, global harness changes, vector
export, generic method registries, profile schemas, performance infrastructure,
automatic quality scores, and a new UI.
