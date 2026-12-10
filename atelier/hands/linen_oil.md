# Linen oil: what to study

Leave this hand off the shelf for a painter making the same kind of picture it was written for (a
rainy city at night): a fresh painter given it borrows its code, and the trial stops being fresh.
Shelve the others by name instead (`python -m atelier.method.shelf STUDY_DIR engine pastel ...`).

`linen_oil.py` is an oil medium a coding painter wrote for itself in an empty folder, from a feeling
brief and a study folder of oil sketches. Over three rounds the owner's notes turned it
from a filter-like surface into one the owner rated highly. Read it for these moves; then write
your own.

- **Grain lives inside the stroke.** The first round laid a periodic canvas weave under everything
  and a weave overlay on top, and it read as a halftone dot grid. The fix: an irregular primed
  ground with no period, and paint grain sampled in each stroke's own coordinates (along and across
  the brush), so breakup turns with the hand and changes with pressure and depletion.
- **Loaded paint buries the tooth.** A coverage buffer tracks how much paint a place holds. Thick
  paint hides the ground; only a thin, dry scumble lets the tooth show. Nothing global is stamped on
  the finished picture except a gentle raking light over the real paint relief.
- **Five tools, each with a job.** A flat hog for masses, a palette knife used sparingly for the
  brightest lights, a wet drag that pulls paint into the paint below it, a soft filbert for curved
  forms, and a rigger or scratch only as punctuation.
- **Reflections are broken drags.** Two to four ragged vertical pulls per light, cooling as they come
  forward, then a few large, varied horizontal wipes across them. Rows of identical knife bars read
  as stacked rectangles.
- **Small figures are a handful of loaded dabs.** A coat mass that is fullest at the shoulders, a
  soft head set into it, two short tapering legs into a wet contact shadow, one sliver of rim light.
  Figure construction (rectangles, separate limbs, rim bars) made stiff boxes.

## Known faults

The code is kept as the painter wrote it. A review found these faults; avoid them in your own:

- `render()` draws from the same random generator as the brushes, so previewing a canvas changes the
  strokes laid after it. Give finishing passes their own generator.
- Taper is applied twice: the widest taper widens the stroke's normal, then the local taper scales
  it again, so tapers above 1 paint far wider than asked (flat hog, knife and filbert).
- The filbert's end fades grow with stroke length while its working patch is padded by width only,
  so long strokes can end in a hard cut at the patch edge.
- The wet drag pulls paint that has dried, and keeps a third of its strength over dry ground.
- The filbert clamps relief over its whole working patch, flattening impasto it never touched.
- Scratching cuts relief to zero but leaves coverage full, so later dry strokes treat the groove as
  still painted.

## Passes

The painter wrote this medium as one long sequence of tool calls. Its five tools split into
passes in the order the painting used them:

| Pass | What it does | Settings |
| --- | --- | --- |
| `ground` | the irregular primed ground, no period | `tone` |
| `masses` | the flat hog: big shapes, loaded, burying the tooth | `load` |
| `drag` | the wet drag pulling paint into the paint below, reflections as broken pulls | `strength` |
| `forms` | the soft filbert for curved forms and small figures | `load` |
| `knife` | the palette knife, sparingly, for the brightest lights | `load` |
| `rigger` | rigger and scratch as punctuation, last | `width` |

What carries between passes is the coverage buffer and the wetness: loaded paint hides the ground,
and the drag should only move paint that is still wet (see the known fault above). The first known
fault, `render()` sharing a generator with the brushes, is the fault the pass convention rules out:
every pass and every preview gets its own generator.
