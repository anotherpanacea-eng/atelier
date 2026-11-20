# atelier

Procedural picture-making in plain numpy, scipy and Pillow. No photographs and no image generation:
every picture is invented and drawn in code, mark by mark.

## Start here: the method

To make a picture, follow **[docs/method/README.md](docs/method/README.md)**, not the kit below.

1. Write a **feeling brief** ([template](docs/method/PACKET-TEMPLATE.md)) and point at a **study
   folder** of real works in the medium, kept outside this repo.
2. Give a painter (a coding model) an **empty folder**. It writes its own paper and stroke code,
   one script per picture. Don't run it inside this repo: with render profiles in reach it
   describes shapes and lets a profile texture them, and the picture comes out flat.
3. Look, then turn each note into a **lesson** in the packet (`python -m atelier.method.packet add`).
   A fresh painter with the full packet usually beats a long steering loop.
4. Judge on a text-free sheet (`python -m atelier.method.sheet`) and check provenance
   (`python -m atelier.method.provenance`).

Why: [docs/method/evidence.md](docs/method/evidence.md).

## The kit (optional)

Everything below is optional parts: utilities to borrow and mediums to study. Use a builder or a
render profile only when the owner asks for that look on purpose. Builders are checks at most,
never traced.

The kit has three layers.

| layer | where | what it does |
|---|---|---|
| builders | `atelier/builders/` | what is in a picture |
| mediums | `atelier/mediums/` | how the marks go down |
| harness | `atelier/harness/` | neutral test scenes, rendered through every medium and checked by md5 |

## Builders

- `heads.py`: `sitter()` builds one imagined head-and-shoulders bust (hair, face planes, eyes, mouth,
  neck, collar) as soft masks, a tone map and landmarks; `hand()` builds a plain hand from capsules.
- `head2.py`: `sitter2()`, the same bust with the face's proportions as parameters (face width, jaw,
  eye tilt and width, lid crease, socket depth, brow ridge, nose bridge). Its defaults reproduce `sitter()`.
- `figure.py`: `figure()` builds one standing clothed figure (blouse and skirt, mid-thigh up) as a lit
  height field, with masks, light, fold and line data. `covered=True` keeps the blouse on both shoulders.
- `scene_kit.py`: the room and scene kit. A `Scene` holds the colour wanted at every place (CIE Lab), an
  id per thing, stroke directions, stroke sizes, firm edges and single marks; `poly`, `ellipse`, `mask`,
  `glow`, `line`, `dab` and `bare_tree` draw into it. `layout_image()` gives its flat picture and
  `render()` draws it in pastel.

## Mediums

- `engine.py`: an oil-paint engine. A `Canvas` with linen grain, wet paint, bristle lanes, pick-up, a
  Kubelka-Munk style film for paint over paint, and impasto lit at render time.
- `photopaint.py`: picture-to-oil. Reads any picture into a painter's study (simplified values, merged
  shapes, a palette of tubes) and paints it with `engine.Canvas` strokes in a painter's order.
- `pastel.py`: soft pastel from a picture (`paint()`), and the `Sheet`, tooth and stick box that
  `scene_kit.render()` and `drytools` use.
- `drytools.py`: nine dry tools (soft pastel, pastel pencil, coloured pencil, charcoal, graphite, conte,
  oil pastel, a scraper, a glim stick) chosen by rule for a scene, then drawn.
- `linework.py`: line and print from a picture: the `pen` hand (contour, hatching, ink wash, red chalk)
  and the `burin` hand (engraved lines, cross-hatching, stipple, plate tone, platemark, leader lines).
- `photogram.py`: cameraless contact prints from flat shapes (`builders/contact_shapes.py`: hands,
  lace, a key, a folded sheet, any mask): penumbra by lift, multiple exposures, paper negative or
  positive, hand-brushed developer and an after-print accent tint. See `docs/photogram.md`.

Every medium is driven by a profile: a dict, a path to a `.json` file (whole-line `//` comments allowed),
or the name of one of the test profiles in `atelier/profiles/` (`pastel_scene`, `pastel_photo`,
`oil_photo`, `pen`, `burin`).

`atelier/objects/` is a placeholder for the object kit (perspective objects in metres, one camera per
room), to be added later.

## Harness

`atelier/harness/scenes.py` holds four neutral test scenes, each a `Scene`:

| scene | what |
|---|---|
| `lamp_room` | a table lamp on a small table in a plain room |
| `bowl_cloth` | a bowl and a pear on a folded cloth |
| `figure_room` | a standing clothed figure in a plain room |
| `head_study` | a clothed head-and-shoulders study on a plain ground |

`part(S, name)` gives a named part's mask, `maps(S)` the colour, tone, ids and directions, and
`outlines(mask)` a mask's outline as polylines, for anyone writing a plate on top of these scenes.

`atelier/harness/run.py` renders every scene through six mediums (scene pastel, dry tools, oil from the
layout, pastel from the layout, pen, burin) at 480 x 640 and compares an md5 of each result's pixels
with `atelier/harness/expected.json`.

`docs/harness_contact.jpg` shows the 24 results, one scene per row, with the scene's flat layout first.

## Running

Install into Python 3.12 from a local clone (editable, so edits take effect at once):

    py -3.12 -m pip install -e <path to this clone>

or, without installing, put the clone on `PYTHONPATH`.

    py -3.12 -m atelier.harness.run                    # all 24 cases, about 7 minutes; exit 1 if any changed
    py -3.12 -m atelier.harness.run --only lamp_room   # one scene (any case-name substring)
    py -3.12 -m atelier.harness.run --update           # accept the current pictures as expected
    py -3.12 -m atelier.harness.run --sheet sheet.jpg  # also write a contact sheet

PNGs go to `harness_out/` (ignored by git; `--out DIR` to change). Run one heavy render at a time.

`expected.json` was made on Windows, which stays byte-exact against it. Other platforms can differ
by tiny float differences, so they may keep their own baselines: on macOS or Linux the harness reads
`atelier/harness/expected.darwin.json` or `expected.linux.json` when that file exists, and falls back
to `expected.json` otherwise. `--update` there writes the platform's own file, never `expected.json`.

The picture-reading mediums also have command lines:

    py -3.12 -m atelier.mediums.photopaint SRC.png oil_photo OUT.png [W H] [--seed N]
    py -3.12 -m atelier.mediums.pastel SRC.png pastel_photo OUT.png [seed]
    py -3.12 -m atelier.mediums.linework SRC.png pen OUT.png [WxH] [seed]

Reproducibility: every random choice comes from a seeded `numpy` generator, so a case reproduces its
md5 on the same numpy / scipy / Pillow versions. A different library version may move pixels; rerun
with `--update` after checking the contact sheet.

## Direct Scene to pen

The additive Scene entry point uses named visible parts and their authored hatch directions. The
image-to-pen entry point remains available for image interpretation. For example:

```python
from atelier.harness.scenes import head_study
from atelier.mediums.scene_pen import draw_from_scene

scene = head_study(480, 640)
report = draw_from_scene(
    scene, "pen", "head-pen.png",
    parts=("torso", "collar", "neck", "hair", "face", "features"),
    override={"part": "torso", "method": "contour_only"},
    seed=1,
)
```

Select the names to draw from `scene.parts`; unselected parts become ground. A name can cover a
single ID or several IDs, with no contour between IDs belonging to the same selected name.
Selected names must be visible and must not overlap. A shared boundary is planned once, even when
the two parts have identical values. `contour_only` removes wash and hatch within one selected
part while retaining contour ink; outside that visible mask the direct result is unchanged.
Reported hatch strokes count planned paths before suppression; `suppressed_pixels` reports the
nonzero wash and hatch coverage removed.

This first slice accepts pen profiles only and renders at the Scene's native size (at least 32 pixels
per dimension). It reads Lab lightness directly, uses `hatch` (or `form` if `hatch` is absent), and
does not reinterpret `firm`, `press` or stroke-size classes. Scenes with explicit `dabs` are rejected;
those marks need a later adapter that respects visibility. Imported Scenes with `src_ids` also need
the `src_to_scene_ids` mapping now captured by the harness importer, so later overpainting hides
old source parts correctly. Their part names continue to refer to source IDs.

Profile geometry scales with width from the 800-pixel reference. Small sampling/filter constants
and procedural wash distances retain native-pixel behavior. Mask holes and boundaries are preserved
in planning; ink width, contour smoothing, restatement, edge fade and lift can alter their visible
appearance. A one-pixel opening is not a guaranteed blank gap in the final drawing.

Generate the comparison and its reproducibility metadata:

```sh
python -m atelier.harness.compare_pen --out out/scene_pen --seed 1
python -m unittest discover -s tests
```

![Layout, inferred pen, direct pen and a named-region override, with matching crops](docs/scene_pen_comparison.png)

The two regions in this fixture share Lab L=25, but have different authored hatch directions. The
image-derived pen infers relative tone and shapes; direct pen uses absolute Lab tone and selected
part boundaries. Consequently this comparison demonstrates both structural and tonal differences.
The final column applies `contour_only` to the right part. The command writes four source PNGs,
the labeled sheet, and `comparison.json` with versions, seed, part selection, reports and crop boxes.
See the [spec](docs/specs/scene-pen.md) and [independent spec review](docs/specs/scene-pen-review.md).

## Adding builders

Keep the existing plates reproducible. New builders, including improved hand alternatives, belong
in new files under `atelier/builders/`; preserve the original builders and their regression
expectations. The shared hand builder remains unchanged by the Scene-to-pen slice.

## Direct Scene to oil

Use the painter's existing oil profile with Scene data and named visible parts:

```python
from atelier.harness.scenes import head_study
from atelier.mediums.scene_oil import paint_from_scene

report = paint_from_scene(
    head_study(240, 320), "oil_photo", "portrait.png",
    parts=("torso", "collar", "neck", "hair", "face", "features"),
    focus=("features",), study_path="study.png",
)
```

The selected parts supply brush directions. The optional focus boosts edge
retention and finishing priority. The rest of the image uses inferred brush
directions, and paint can cross region edges. The output follows the native
Scene dimensions and accepts region-only Scenes. Explicit dabs await a
visibility-aware adapter.

Run `python -m atelier.harness.compare_oil --out out/scene_oil` to compare
image-derived oil with authored directions, with and without feature priority.
The [comparison](docs/scene_oil_comparison.png) shows stronger focus maps at
the eyes and mouth and a subtler effect in the final marks. The [spec](docs/specs/scene-oil.md)
describes the priority, scaling and visibility rules.

## Authored passages in photo pastel

`atelier.mediums.scene_pastel.paint_from_scene` uses the photo-pastel palette
and stroke passes with authored visible regions. Call it with a region-only
Scene, the `pastel_photo` profile, an output path, and selected names such as
`parts=("face", "features")` on a head study. Each named group keeps its own
stroke lattice. Individual layer strokes follow the local form field.
The photo-pastel detail pass still reads the color image for accents, and
pigment can cross the sampled centerline boundary.

Run `python -m atelier.harness.compare_pastel --out out/scene_pastel` to
reproduce the [comparison](docs/scene_pastel_comparison.png). Both pastels
use the same palette and seed. The Scene version can change stroke
direction at the center seam even though both passages share a color.
See the [spec](docs/specs/scene-pastel.md) for grouping and angle semantics.

## Neutral sticks in pastel

The pastel box has no grey sticks by default: its weakest sticks have chroma 6 (`stick_min_chroma`),
so a grey scene drawn in scene pastel comes out tinted, teal or brown by value. Set
`"neutral_sticks": true` in a pastel profile's `colour` block to add one grey stick (Lab a = b = 0)
at each value of `stick_L`, or of `neutral_L` if given (a list of values in 0..100). Every stroke
still takes the nearest stick, so a grey target gets a grey stick and a coloured one (a red accent)
keeps its coloured stick. The grey sticks go after the coloured ones; with the setting off or absent
the box, and every render, is exactly as before.

    P = pastel.load_profile("pastel_scene")
    P["colour"]["neutral_sticks"] = True
    scene_kit.render(scene, P, "out.png", seed=1, paper=(0.5, 0.5, 0.5))

The card is separate: the default coral card still shows in the tooth, so for a fully grey sheet
also pass a grey `paper`. The setting adds the same sticks to the picture-to-pastel boxes
(`pastel.paint`, `scene_pastel`), but their colour models give a grey thing the key's colour, so
there the grey sticks are taken only where the wanted colour is itself near grey.

Run `python -m atelier.harness.compare_pastel_neutral --out out/pastel_neutral` to reproduce the
[comparison](docs/pastel_neutral_sticks.png): the object-kit room with every colour set to grey but
the coat (one red), drawn with the default box, with grey sticks, and with grey sticks on a grey card.

## Authored forms in burin

`atelier.mediums.scene_burin.draw_from_scene(scene, out_path, parts=...)`
uses Atelier's bundled burin profile with selected visible Scene regions.
It plans the outside rim and shared inner interfaces separately and uses
the Scene hatch field for modeling. Small mask gaps can still be crossed
by a sampled mark. The plate margins can clip an entire subject.

Run `python -m atelier.harness.compare_burin --out out/scene_burin` for a
[side-by-side comparison](docs/scene_burin_comparison.png) with image
tracing. The Scene version cuts a seam between two equal-tone regions and
uses distinct hatch directions on either side. See the
[spec](docs/specs/scene-burin.md) for the exact mask and profile contract.

## Comparing renders

A verification run writes `run.json` with the exact raster hashes, case
outcomes, and Python, NumPy, SciPy and Pillow versions used. A baseline with
unknown reference runtime has a null reference runtime in this report.
`--update` records the current runtime alongside each explicitly accepted hash.
The existing hashes predate this metadata.

An unmatched filter, missing verification baseline, or invalid selected
baseline hash exits with status 2 before creating output. A completed render
with changes exits with status 1 and still writes its images and report.

Compare two PNGs at the same resolution, with the same crop in both columns:

    python -m atelier.harness.compare baseline.png candidate.png --crop 128 240 200 180 --out out/comparison.png

Without a crop, the comparison uses the center half of each image. The
changed-pixel count measures decoded RGB bytes at full resolution.
