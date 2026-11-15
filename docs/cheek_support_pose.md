# Resting the cheek in one hand

```python
from atelier.builders.cheek_support import build_cheek_pose
from atelier.builders.posable_figure import Identity
from atelier.builders.scene_kit import render

sitter = Identity(hair="loose", face_w=.37, jaw=.28)
scene = build_cheek_pose(360, 492, sitter, support="rest", seed=3)
render(scene, "pastel_scene", "cheek_support.png", seed=7)
```

Choose `support="touch"` for a light fingertip touch, or `"rest"` to
lean the head into the palm. Both modes use the right hand and share
an authored side glance. The resting pose compresses the lower cheek,
lets the thumb pass behind the jaw, and lines the forearm up under the
wrist. A jacket sleeve covers the forearm to a cuff below the wrist.
Depth is a projected illustration. The elbow sits below the crop.

Use a face width from .29 to .45 and jaw taper from .12 to .45.
The builder fits its portrait frame uniformly to integer dimensions of
at least 64 pixels. It registers the fingers and palm against the visible
face. The native part names include `face`, `features`, `neck`, `hair`,
`right_hand` and `right_forearm`. Use `scene.cheek_landmarks` for the
cheek, jaw, wrist, elbow and root-to-tip digit points in screen pixels.

Run `python -m atelier.harness.compare_cheek_pose --out out/cheek_support`
for the matched layouts, pastel plates and comparison sheet.

The contact study drew on Dorothea Lange's [*Migrant Mother* (Library of
Congress)](https://www.loc.gov/resource/ppmsca.12883/).

![Light touch and head resting in the hand, with matched crops](cheek_support_comparison.png)
