# Independent pen SVG spec review

| Lens | Finding | Resolution |
| --- | --- | --- |
| Completeness | Define stroke eligibility, empty groups and known geometry limits. | Specify nonzero ink and width, clipping and retained contour loops. |
| Integration | Image entry point can also write a study and read a profile file. | Protect all inputs/outputs from SVG aliasing. Append a keyword-only option and retain the existing renderer path otherwise. |
| Scope | The equal-tone diagnostic already includes the opening and angular contrast. | Reuse it and draw the preview with Pillow from emitted SVG geometry. |
| Validation | The export cannot be its own geometry oracle. | Compare against independently observed raster-layer calls in a no-SVG render. Test clips against hand-computed fixtures. |
| Compatibility | Shared image dispatch serves pen and burin. | Freeze builders and references, and verify both media against same-environment fresh main. |
| Adversarial | Outside-to-outside segments, coincident or tangent paths, and hardlinks could defeat naive clipping/validation. | Clip segments geometrically, keep discontinuities, remove degenerate runs and check existing file identity. |
