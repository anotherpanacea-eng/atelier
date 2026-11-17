# Self-review of the garments spec

| Lens | Finding | Resolution |
| --- | --- | --- |
| Naming | A plain `name` mesh for the right side would be a prefix of every other part, so `lock_hue(scene, "shirt")` could never pick the body alone. | Every mesh carries a suffix (`_body`, `_lining`, ...); none is a prefix of another. A test checks this. |
| Inside out | "Different surface part" could mean a colour flag. A flag would not survive the palette tools, which work by mesh name. | The reverse face is always the `_lining` mesh; turning a section swaps faces, so the part follows the geometry. |
| Info keys | `Item.__add__` merges `info` dicts, so a garment's keys can overwrite a chair's (`rail`, `seat`). | Garments use keys no other builder uses (`buttons`, `collar`, `cuffs`, `fold`, `edge`, `straps`, `break`, `sheen`); `outline` is the framing hook and is deliberately world points. |
| Cost | Fine meshes make the per-triangle depth loop and the key light's shadow loop slow. | Keep panels to a few thousand quads; the demo uses one lamp with the key light off, whose shadow test is culled. Tests render small. |
| Flat shading | Facets will show on wide curves at close crop. | Quads of a few millimetres where curvature is high; accept faint facets on the widest folds and say so. |
| Fit | The shirt only fits chairs like the kit's chair. | Derive the back plane from the chair's own rail and seat points and say in the docs that it expects that chair. |
| Testability of "reads as fabric" | Not testable by assertion. | The demo sheet includes full-size close crops, inspected by eye before the work is called done. |
