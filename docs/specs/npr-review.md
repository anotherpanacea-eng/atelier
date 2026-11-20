# Spec review: npr

Self-review of `npr.md` before building. Verdict: build-ready after the changes below, which are
folded into the spec or the build.

| Lens | Finding | Resolution |
| --- | --- | --- |
| Integration | Main's scenes are 2.5D rasters (depth, tone, ids), not meshes. A true 3D export is not available. | Use the depth buffer as a grid mesh, cut at depth jumps. Suggestive contours on a height field are view-dependent in the same way as on a mesh, so Freestyle can still find them. |
| Integration | Some builders keep depth only internally; flat regions (hair, garments, ground) have none. | `scene_depth` fills missing regions by inflation and lays the background as a flat far plane. |
| Scope | A Blender dependency would break CI and the "plain numpy" promise. | Subprocess only, found by env var or known path; `None` when absent; tests skip; buffer-line fallback. |
| Performance | PatchMatch over a megapixel in numpy can be slow. | Vectorised whole-image propagation and search, gathers per patch offset (no big patch tensors), fewer random radii at fine levels, optional sparse cost offsets. Target: a 900 x 1200 plate in a few minutes on one core. |
| Quality | Plain voting washes out exemplar texture; synthesis can collapse onto a few source patches. | Uniformity penalty on overused patches; enough EM iterations at the finest level for the field to settle; output by voting from a coherent field. |
| Quality | An exemplar drawing has hatching in one dominant direction, so all output strokes could run one way. | Orientation guide (structure tensor in the exemplar, principal curvature in the target), weighted only where hatching is wanted. |
| Quality | Target tone in its own units cannot be matched to the exemplar's guide. | Map target darkness onto the exemplar's tone quantiles (paper level, darkest chalk, heightening). |
| Privacy | Real exemplar images must not reach the repository. | Only a procedural exemplar is in code, tests and the demo; real ones are passed in by the caller. |
| Adversarial | The demo must have no face and no text; a synthetic exemplar must not contain glyph-like marks. | Hand and still life only; exemplar marks are straight or gently curved hatching, smudges and one contour, no closed small loops. Checked by eye at full size. |
| Adversarial | A "copies marks" test could pass by copying one pixel everywhere. | Also require output variance close to the exemplar's in drawn areas and a spread of source coordinates. |
