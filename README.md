# atelier

Procedural picture-making in plain numpy, scipy and Pillow. No models, no photographs: every picture is
built from imagination as arrays and then drawn, mark by mark, in a simulated medium.

The package has three layers.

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

The picture-reading mediums also have command lines:

    py -3.12 -m atelier.mediums.photopaint SRC.png oil_photo OUT.png [W H] [--seed N]
    py -3.12 -m atelier.mediums.pastel SRC.png pastel_photo OUT.png [seed]
    py -3.12 -m atelier.mediums.linework SRC.png pen OUT.png [WxH] [seed]

Reproducibility: every random choice comes from a seeded `numpy` generator, so a case reproduces its
md5 on the same numpy / scipy / Pillow versions. A different library version may move pixels; rerun
with `--update` after checking the contact sheet.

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
