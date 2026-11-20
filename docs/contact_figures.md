# Two-figure contact studies

```python
from atelier.checks.contact_figures import build_contact_scene
from atelier.checks.posable_figure import Identity
from atelier.kit.scene_kit import layout_image

scene = build_contact_scene(480, 640, "hand_on_shoulder",
                            identity_b=Identity(hair="pinned", jaw=.22))
layout_image(scene).save("hand_on_shoulder-check.png")
```

This is a check. Under the brief-packet method, look at the flat layout and the contact
diagnostics to see where two bodies meet and which way the contact shadow falls, then let the
painter draw the touch its own way. Never trace it. Rendering the Scene through a kit profile
(`atelier.kit.scene_kit.render(scene, "pastel_scene", ...)`) is for kit work the owner asks for
by name.

Use `hand_on_hand`, `hand_on_shoulder` or `seated_rest`. Each preset has
two authored figures, adjustable identities, and one fixed orthographic
frame. Set `light` to a finite three-vector with positive z. In design
coordinates x runs right, y down and positive z comes toward the viewer.
The builder fits the 480 × 640 design uniformly to integer dimensions
of at least 128 pixels.

The hands and sleeves use depth-tested analytic surfaces. A named
contact pairs two surfaces. Where they meet, solid geometry casts
light-direction shadows on the visible receiver. The heads use
illustrative depths. Set `shadows=False` to see the same pose and
lighting with the contact shadows disabled.

Find named visible regions in `scene.parts`. The optional diagnostics
in `scene.contact` give the caster and receiver names, contact position
and wrist positions/radii in pixels, signed opposing-pad gaps in design
units, and the shadow mask at output size.

`python -m atelier.kit.harness.compare_contact --out out/contact` writes
the three layouts and pastel renders, plus the matched comparison.

![Three pastel contact studies with matched shadow details](two_figure_contact.png)
