# Independent spec review

Six separate reviewer contexts examined completeness, dependency/integration,
scope/overlap, project commitments, mechanical validation, and adversarial cases.
Reviewers inspected the existing renderer and source builders, with targeted
probes for ID visibility, narrow contours and malformed profiles.

Initial verdict: **NEEDS-REWORK** because source-backed visibility was not sound.
Final disposition after the resolutions below: **BUILD-READY**. No unresolved
P1/P2 finding remains. Artistic quality remains a visual review, not a numeric gate.

| Lens | Findings and resolution |
| --- | --- |
| Completeness | Define one label per name, union multiple IDs, and omit a synthetic canvas frame. Fix the fixture at Lab L=25 so hatches are exercised. Specify scaling of explicit fields and renderer defaults. |
| Dependency | P1: src_ids can remain stale after native overpainting. Capture source-to-native IDs on import and intersect with current native IDs; reject source maps lacking provenance. Use interpixel contour segments rather than treating the existing pixel-chain helper as sufficient. |
| Scope | Keep the existing image path and harness matrix. Reuse renderer stroke counters; distinguish planned hatch strokes and suppressed coverage instead of adding stroke visibility tracking. |
| Project commitments | Validate finite colors/absorb and geometry on the new path, normalize integer seeds for JSON, save explicit PNG. Preserve caller data and exact override locality at final composition. |
| Mechanical validation | Compare the override with a same-seed paper-plus-contour reference. Inspect actual hatch fields and planned interfaces. Verify panel and crop pixels, geometry scaling, and inference bypass. |
| Adversarial | Preserve both interfaces of a one-pixel strip and split junctions; document edge-fade/lift and smoothing limits. Normalize axial angles before float32 conversion; reject invalid spacing/smoothing divisors. |

These are bounded clarifications and one corrected integration assumption; they
do not add new methods, other media or general infrastructure. The implementation
review must inspect the resulting code and run the hostile cases, independently
of this design review.
