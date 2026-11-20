# Anatomical hands

`atelier.checks.anatomical_hand` builds a hand from blended anatomical
masses (rounded-box phalanges necked at the joints, a palm of thenar,
hypothenar and pad row around a hollow, a thumb rooted in the thenar
mound, a wrist box easing into the forearm) and draws it by sphere
tracing. See `docs/specs/hand-rework.md` for the design.

![Demo sheet](hand_rework.png)

Rows: the six gestures; three ages of one relaxed hand, then the open
hand from the palm and the cup and pinch from the side; legacy and
anatomical hands at plate size, cropped from the two figure poses (each
legacy crop is followed by its anatomical counterpart).

## Under the brief-packet method

The anatomical hands live in `atelier/checks/`. Render one to check a proportion or how a hand turns, grips or rests, then let the
painter draw it its own way. Never trace one, and never hand it to a painter as the picture.
Rendering through `atelier.kit.mediums.trois_crayons` or another kit medium is for kit work the
owner asks for by name.

## Use in a builder

```python
from atelier.checks import anatomical_hand as ah, plate_anatomy, posable_figure

style = ah.HandStyle(age="old", seed=2, gestures=(("left", "cup"),))
scene = plate_anatomy.build_plate_figure(1200, 1600, posable_figure.Identity(),
                                         posable_figure.pointing_pose(), hands=style)
scene.mark_hints["joints"]   # float mask: creases, folds and nail rims
```

`cheek_support.build_cheek_pose(..., hands=ah.HandStyle())` uses the same
hand and adds `support="hover"` (no contact; a detached, soft shadow) to
`"touch"` (pads on the skin, a slight dent, a shadow meeting the
fingertips) and `"rest"` (the jaw on the curled index, a deep dent, the
head tilted onto a near-vertical forearm). `gaze_target=(x, y)` turns the
eyes toward a design-space point and lowers the upper lid for a lowered
gaze. Without `hands`, both builders draw their original hands.

## Standalone

```python
skeleton = ah.pose_hand(ah.proportions(age="young", seed=1),
                        ah.gesture("relaxed", cascade=.8, working="index", working_curl=.0))
shape = ah.HandShape(skeleton, forearm=(0, 1.7, -.1))
placement = ah.frame_placement(origin, along=(0, -1, 0), palm=(0, 0, 1), scale=80)
render = ah.render_hand(x, y, shape, placement, light)
```

`render.labels` indexes `ah.LABELS` (forearm, palm, digits, nail);
`render.marks` holds the mark hints (joints, hollow, gaps, contact).
`ah.cast_shadow` and `ah.surface_response` give a pressed surface its
shadow and its dent.

A receiving hand for hand-on-hand contact is `gesture("cup")`: the palm
arches, the masses rise around a deeper hollow and the fingers curl from
the knuckles.

## Demo

    py -3.12 -m atelier.kit.harness.compare_hand_rework --out docs/hand_rework.png
