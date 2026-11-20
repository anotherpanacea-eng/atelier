# Full-plate figure studies

The study fixes the sitter, pose anchors, framing, key light, and seed.
The revised builder gives the palm and forearm a shared depth surface
at the wrist, articulates the digits and thumb in depth, and gives the
cheek, lid, and throat separate hatch directions. It returns an ordinary
region-only Scene.

The hand is built from a palm slab, a knuckle row that closes the gaps
between the finger roots, thenar and hypothenar eminences and a heel.
The thumb chain starts at the carpometacarpal joint inside the thenar
mass, with a web to the index, so it grows out of the palm instead of
leaving its side like another finger. Short webs join neighbouring
proximal phalanges. A hand laid on the body (`grip`) is seen from the
back, with the digits together and following the surface. Skin that sits
below its neighbourhood is darkened by a local depth comparison, which
states finger roots, overlaps and the thumb web as structural accents.
The face adds the planes a draughtsman states under a key light from
the upper left: eye sockets, the shadow side and underside of the nose,
the hollow under the lower lip, the hairline and the shadow under the
chin, with softer brows.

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

## Under the brief-packet method

The full-plate figure and its hands and face planes live in `atelier/checks/`. Render one to check a proportion or how light falls across the face and hands, then let the
painter draw it its own way. Never trace one, and never hand it to a painter as the picture.
Rendering through `atelier.kit.mediums.trois_crayons` or another kit medium is for kit work the
owner asks for by name.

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
