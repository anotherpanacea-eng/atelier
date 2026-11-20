# Full-plate figure studies

The study fixes the sitter, pose anchors, framing, key light, and seed.
The revised builder gives the palm and forearm a shared depth surface
at the wrist, articulates the digits and thumb in depth, and gives the
cheek, lid, and throat separate hatch directions. It returns an ordinary
region-only Scene.

```python
from atelier.checks.plate_anatomy import build_plate_figure
from atelier.checks.posable_figure import Identity, pointing_pose
from atelier.kit.mediums.trois_crayons import render

figure = build_plate_figure(1200, 1600, Identity(), pointing_pose())
render(figure, "figure-chalk.png", seed=11)
```

The three-chalk recipe writes only dark, sanguine, and white dry marks.
Sanguine models the flesh, the toned sheet supplies the middle light,
and white is reserved for the lit planes. Use `omit=("white",)` to
compare the same mark plan without the white pass. The ink comparison
uses the same Scene tone and hatch directions, with a light pass to
carry the half-tones. `ink_scene(figure)` merges the native
IDs into one silhouette. `ink_scene(figure, split=True)` lets the
pen trace boundaries among hair, face and hands, torso, and arms.
Both builders group the sleeve and forearm together for this view.

## Compare at plate size

Each primary original is 1200 × 1600. The matched detail strips use the
original pixels for the face and gaze, pointing thumb and knuckles,
wrist, resting hand, and raised palm. The A/B order is fixed across
the plates and strips.

| Medium | Originals | Matched details |
| --- | --- | --- |
| Trois crayons | [A](plate_anatomy/pointing-chalk-A.png) · [B](plate_anatomy/pointing-chalk-B.png) · [native-size pair](plate_anatomy/chalk-pair.png) | [Chalk details](plate_anatomy/chalk-details.png) |
| Ink | [A](plate_anatomy/pointing-ink-A.png) · [B](plate_anatomy/pointing-ink-B.png) | [Ink details](plate_anatomy/ink-details.png) · [Neckline contours](plate_anatomy/ink-partitions.png) |

![A and B pointing studies in three chalks](plate_anatomy/chalk-preview.png)

```sh
python -m atelier.kit.harness.compare_plate_anatomy --out out/plate-anatomy
```

Keep the A/B key printed to stderr separate from the images. To
repeat a particular assignment, pass its control label with
`--control-label`.

The chalk roles draw on the ordering of red contours, dark accents,
and white highlights described for Lely's hand studies and the
exposed paper and luminous flesh in Watteau's figure study.
[Studies of Hands](https://www.metmuseum.org/art/collection/search/355537) ·
[Seated Woman](https://www.metmuseum.org/art/collection/search/459192)
