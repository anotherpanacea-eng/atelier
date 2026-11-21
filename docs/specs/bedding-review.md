# Self-review of the bedding spec

| Lens | Finding | Resolution |
| --- | --- | --- |
| Scope | A `"front"` pose adds a third capsule layout with no use case behind it. | Dropped; `"back"` and `"side"` (with `curl`) cover the pictures. |
| Integration | Two beds in one Scene would share mesh names, and `Item.info` merges by key. | `bed(..., name="bed")` prefixes every mesh; normals ride on the meshes, not in `info`. |
| Integration | Pixels behind a pane carry the pane's tint, which `soft_render` cannot recover. | Pixels under a pane keep the renderer's colour. |
| Cost | The renderer's key-light shadow test is triangles times pixels; a fine cloth grid makes it very slow. | Spec says bedding scenes use lamps with `key=0`; `soft_render` still honours a key light if given. State a budget: a 640x480 bed scene with one lamp renders in about a minute. |
| Faithfulness | Smooth normals over a faceted surface can disagree with the facet near a terminator, so a shadow ray may clip the cloth's own facets. | Accepted: it only happens where the light is grazing and already near zero. |
| Adversarial | A turn shorter than the roll's half circle leaves no room for the roll. | The roll radius shrinks with the turn, so a zero turn is the made cover exactly. |
| Adversarial | Hollows and sleepers outside the mattress would dent the floor-side drop. | Body features are masked to the mattress top. |
| Privacy | Use cases must stay generic. | The spec describes them as impressions, made versus used halves and a dented pillow. |
| Proof | "Smoother" needs a measure. | Mean absolute second difference of L* on cloth pixels, smooth below faceted. |
