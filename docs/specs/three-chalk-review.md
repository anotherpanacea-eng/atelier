# Three-chalk spec self-review

| Concern | Resolution |
| --- | --- |
| The existing test asserts one swatch per tool. A wet-red swatch would break it. | The wet swatch is used only when `accent` is given. The default render still writes exactly the three swatches, so the test's swatch check holds unchanged. |
| The existing ablation test needs identical remaining calls when a role is omitted. Stumping between passes reads the sheet, so the pixels differ. | The test compares mark calls, not pixels, and planning draws all random numbers before the omit check. Stumping changes only pixels. Keep both rules. |
| Ground equality under ablation needs no marks on the ground. | Contours sit just inside the region, and every mark passes `ids`, `firm` and its region, so firm edges stop marks crossing. Stumping is masked per region. |
| "Normal buffer" is not a Scene field. | Derive normals from the depth that the figure and camera builders already attach. Fall back to value when it is absent. Say so in the docs. |
| Percentile normalisation makes value depend on the drawn area. | That is intended: a drawing is keyed to its subject. Document it. Still, the ground stays out of the statistics. |
| Uniform dashes read as a filter (an earlier failure). | Use patch-level angle and length jitter, staggered ends, tapered pressure, slight curvature and a size-driven scale. Check at 1:1. |
| Cost at 1200 × 1600. | Expect around 10⁴–10⁵ small marks. Measure it and keep a full plate under a couple of minutes on this machine's CPU. |
| The still-life scene needs a builder, and builders are out of bounds. | Compose it from existing object-kit calls inside the comparison script. Do not add a builder. |
| (Revision) Depth-jump detection fires on every silhouette rim, which is the fence the review complained about. | Require the far pixel's own surface to continue smoothly behind it, and spread contact only onto the far region. Checked with a diagnostic field render. |
| (Revision) `mark_hints` is defined by another branch and its key names are not settled. | Accept a generous set of names in two groups, ignore the rest, and accept bool, float or `(mask, weight)` entries. Validate only recognised entries. |
| (Revision) Dropping every lit edge can lose a pale form into the paper. | Lit planes slightly above the paper's value take white, which separates the form without a line. |
