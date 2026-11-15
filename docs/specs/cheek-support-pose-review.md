# Cheek support pose spec review

**Verdict: build-ready with fixes incorporated.** Six independent
review lenses found no blocking issue. The main compatibility risk
is treating the historical reference hashes as current-host pixels.

| Lens | Finding | Resolution |
| --- | --- | --- |
| Completeness | A narrow jaw may end above a fixed sample row. Landmark units were ambiguous. | Find the nearest valid face span within a bounded band. Define points as two screen coordinates and name the digit chains. |
| Integration | The identity and depth helpers arrive through open PRs. Visible skin excludes foreground hair. | Stack on #9, reuse the actual hand primitives, find visible face edges, and assign opaque glasses rims to features. |
| Scope | A general standing pose or contact solver would duplicate other work. | Use a bust-specific entry point with two fixed gestures. |
| Compatibility | A harness exit status or updated reference file cannot prove legacy pixel equality. | Compare the exact 28 decoded PNGs against fresh main under the same runtime. Require original builders and references to stay byte-identical. Credit the photo by link. |
| Mechanical validation | A wrist landmark and generic adjacent pixels can miss a detached wrist or a floating palm. | Measure the visible local wrist seam and compare real cheek and jaw depth patches separately. Check scale and centering from landmarks. |
| Adversarial | Very narrow eyes can lose the authored gaze. Broad or tapered faces can move the pad well off a fixed row or depth plane. | Scale gaze to the aperture, match contact depth at the anchors, and verify geometric contact across width/jaw bounds and both hairstyles. |
