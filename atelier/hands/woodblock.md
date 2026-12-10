# Woodblock: what to study

Read this with `woodblock.py` for a picture in the manner of a Japanese colour woodblock print
(mokuhanga), and with `water.md` for any harbour or night scene. `woodblock.py` is one press a
painter wrote; read it for the moves, then write your own.

## The idea in one line

The blocks are the drawing and the inks are the light. Carve the picture once as a few flat
shapes, then make morning, evening and night by pulling the same blocks with different inks and
different wipes. Yoshida Hiroshi pulled his *Sailing Boats* (1926) six ways like this; the
*Morning* and *Night* variants differ in ink, not in a single cut.

## Moves

- **Few blocks, each with one job.** Sky, far hills, near hills, the village, sails, hulls, a line
  block for masts and rigging, the water, a reflection block and a ripple block. A shape belongs
  to one block; don't model a form inside a block.
- **Bokashi does the atmosphere.** One graded wipe on the sky (`bokashi`), another on the water,
  lighter toward the horizon. Far hills print lighter at their foot, where the haze sits.
- **Carve around what stands in front** (`reserve`). The sky and hill blocks are cut away around
  the sails and hulls, so the sails print on bare paper and stay opaque.
- **The press shows, quietly.** Knife edges that wander (`carve`), a little wood grain, baren
  mottle, a few goma speckles, ink pooling at block edges, a pixel of misregistration
  (`impress`). Each stays small; louder texture reads as a filter laid over a vector drawing.
- **Water ink is transparent.** Each block multiplies what is under it. Light things are left as
  paper or inked pale; you don't paint white over dark. (A light streak on night water is a gap
  carved in the dark water block, then inked warm.)
- **Reflections are their own block, cut into slivers** (`mirror`), with a ripple block that
  breaks them. By day the ripples let pale water through a dark reflection; at night the same cuts
  fill with dark water across a light one.
- **Change only the inks for a new hour.** Keep every mask fixed. Then any two pulls differ only
  where their inks differ, and you can test one change at a time.

`python -m atelier.kit.harness.compare_woodblock` pulls one small harbour three ways from the same
blocks: day, the day pull dimmed (what not to do), and night with only the inks changed.

![Day, dimmed day, night: same blocks, different inks](../../docs/woodblock.jpg)

## Passes

Carving is the plan: the blocks' shapes are decided once and stay fixed. The passes are the pulls,
one per block in print order, each inked and wiped on the same sheet.

| Pass | What it does | Settings |
| --- | --- | --- |
| `sky` | the sky block with its bokashi wipe | `ink`, `wipe` |
| `far_hills`, `near_hills`, `village` | one pull each, far to near | `ink`, `wipe` |
| `sails`, `hulls` | on paper left bare by the blocks behind them | `ink` |
| `water`, `reflection`, `ripple` | the water's own wipe, then the reflection slivers and the ripples that break them | `ink`, `wipe` |
| `line` | the key block last: masts, rigging, edges | `ink`, `pressure` |

What carries between passes: each ink multiplies over the pulls under it, so a light thing stays
light only where the paper was left. A new hour is a branch of the inks with the carving kept,
which is how the day and night pulls in `compare_woodblock` differ.

## Sails

The boat in Yoshida's *Sailing Boats* is a Seto Inland Sea trading junk with three battened lug
sails. `atelier.checks.sail` draws its rig from proportions measured on the print, so you can
check a sail's shape before cutting it (never trace it):

- **A short, upright luff** laced near a mast that stands just aft of it and runs on above.
- **A head that climbs aft to a high peak**, about two fifths of the foot above the throat.
- **A leech that flares out** from the peak to the clew, so the foot is the widest part: a tall,
  leaning quadrilateral, not a rectangle and not a triangle.
- **Battens that fan**, near the yard's slope at the top and flat at the foot, their ends just
  past the leech.
- **Three very different sizes**: a small sail forward, the main, and a tall sail aft whose peak is
  the highest point of the picture. `junk(bow, length)` places them on a hull with a high
  upturned prow and a square stern.

In the prints the sails carry their own bokashi: in *Morning* a hot orange at the peak fades to
grey at the foot; in *Night* the same sails are a pale green, lighter than the misty sky.

## Calm water, the way these prints draw it

- **One large reflection per thing.** On calm water the sails and hull reflect as big shapes whose
  edges ripple (`mirror(..., calm=True)`), not as many small slivers.
- **Draw the reflection's edge.** A thin key-block line follows each reflection's wavy border
  (`contour`). Long thin wavy lines run out sideways near the waterline.
- **Break it with a few wide bands.** One or two horizontal bands of plain water split the
  reflection into stacked pieces; that is enough.
- **Mast reflections are wavy pale lines** between the dark sail reflections by day.
- **Mist is speckle.** The night sky is a grainy bokashi with heavy goma; a second boat far off is
  a flat ghost of the first in a lighter ink, and a row of tiny warm shore lights with short
  vertical streaks finds the horizon behind the sails.

## Faults seen in the first pull

- Sails printed over the sky, so the hills showed through them.
- Ripple cuts so dense near the viewer that the reflection vanished; keep their coverage near a
  third at the bottom of the picture.
- Light streaks made of evenly spaced, identical dots.
- Sails invented without looking at the source: a square sail and a top-heavy lug sail stood in
  for the junk rig. Measure the source's shapes before drawing a check from it.
- A reflected shoreline cut from a blurred mask, which turned to gravel.
- The whole pull too clean: every edge carved with the same wobble reads as poster art. Vary the
  cut by block (soft hills, crisp sails, rough quay).
