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

## Sails

Big sails carry a print like this: tall, flat shapes that are the lightest value in the day and
the brightest thing left at night. `atelier.checks.sail` draws two rigs so you can check
proportion and seam direction (never trace it):

- **Panelled** (`style="panelled"`), the square sail of Japanese coastal boats: a tall rectangle
  of vertical cloth strips laced edge to edge, bellied a little by the wind. The seams run
  vertically and the strips read as light and shade across the belly.
- **Battened** (`style="battened"`), the lug sail of junks: horizontal battens across a sail that
  is wider at the top than at the foot, each panel sagging slightly between battens.

Turn one side into shade with a second, darker block on a third of the sail. Keep the line block
thin: masts, stays and seams, no outline round the sail.

## Faults seen in the first pull

- Sails printed over the sky, so the hills showed through them.
- Ripple cuts so dense near the viewer that the reflection vanished; keep their coverage near a
  third at the bottom of the picture.
- Light streaks made of evenly spaced, identical dots.
- A reflected shoreline cut from a blurred mask, which turned to gravel.
- The whole pull too clean: every edge carved with the same wobble reads as poster art. Vary the
  cut by block (soft hills, crisp sails, rough quay).
