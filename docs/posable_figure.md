# Posing a sitter

```python
from dataclasses import replace

from atelier.builders.posable_figure import Identity, build_figure, raised_palm_pose
from atelier.builders.scene_kit import render

sitter = Identity(face_w=.38, jaw=.3, hair="loose", glasses=True)
pose = raised_palm_pose()
pose = replace(pose, right=replace(pose.right, wrist=(82, 185, 30), roll=10))
scene = build_figure(360, 480, sitter, pose, seed=3)
render(scene, "pastel_scene", "sitter.png", seed=7)
```

Reuse the same identity and seed for a second pose. In the 360 × 480 design,
x runs right, y runs down and z increases toward the viewer. Arm names are
anatomical. Arms use tapered projected segments and a depth test at
intersections. Each hand takes its wrist position and angle from the
forearm, with an optional additional roll and yaw. Choose open, relaxed,
point or grip. The head and torso face forward. Read visible named masks
through `scene.parts` and `scene.ids`. Joint and digit positions are in
`scene.figure_landmarks`, including landmarks of occluded parts.

Run `python -m atelier.harness.compare_figure --out out/figure_comparison`
for two rendered poses and matched face and hand details from their layouts.

![Pastel gestures and layout details](posable_figure_comparison.png)
