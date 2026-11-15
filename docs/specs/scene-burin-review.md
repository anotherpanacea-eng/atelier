# Independent spec review

Six review lenses found that the existing non-trace renderer is a good
entry point for a Scene-derived plate. The spec is build-ready after these
changes.

| Lens | Resolution |
| --- | --- |
| Completeness | Restrict guarantees for thin holes to the mask and rim. Allow plate-only geometry at extreme aspect ratios. |
| Integration | Use the reviewed bundled profile rather than accepting a custom zero-pitch profile. Keep the inset bypass exclusive to direct Scene calls. |
| Scope | Filter outer and internal interfaces before linking them. Keep image tracing and automatic annotation on the existing image path. |
| Project commitments | Resolve the bundled file by package path. A bare profile name can resolve to a same-named file in the caller's directory. |
| Mechanical validation | The existing fixture yields two closed outline loops, a seam, and real hatch paths in both parts. Inspect the first two active layers and test small-width inset and wide-plate cases. |
| Adversarial | Plate-only means zero subject contours and hatch. Frame rules can remain, and the reported ruling count is an estimate. |

Compare all four traced image cases and one non-trace image with inset zero
against their respective old pixels.
