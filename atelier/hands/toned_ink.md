# Black ink and white gel pen on blue paper: how the hand works

Reading for a painter's study folder, with `toned_ink.py`. It describes the urban sketcher's
two-ink manner on mid-toned blue paper: a black fineliner for structure and shadow, a white gel pen
(or gouache with a fine brush) for sky, snow and light. It suits winter streets, night and snow,
and any scene that wants cold light. Write your own marks; don't copy code.

## The idea in one line

The paper is the middle value and the two pens push away from it: black goes down for every plane
that turns from the light, white for every plane that faces it or the sky. A plate that leaves most
of the sheet bare reads washed out; in the study works ink covers more than a quarter of the
sheet and white about a seventh, and bare blue is what is left between them.

## The value ladder

1. **White, close** (sky ticks packed tight, snow caps, lit ground): the brightest.
2. **White, open** (ticks with the blue between, a lit trunk's hatching): light.
3. **Bare paper**: lit facades in the distance, cast shadows on snow, haze.
4. **Black, open** (one direction of hatching, window ticks): half-shadow.
5. **Black, crossed to near solid**: the plane in deepest shadow, a dark tower, a door, the trunk's
   turn. Keep one or two of these big enough to anchor the sheet.

## Moves

- **The sky is white hatching.** Short vertical ticks in loose rows, with the blue between them,
  massed in a ragged blob behind the subject and thinning to bare paper well before the sheet's
  edge. It is laid around what stands in front, so a lit facade in front of it stays paper.
- **Two passes of white.** The sky goes down first and sits behind the ink; snow goes down last,
  over the black, so a branch keeps its black underside and wears white on top.
- **Snow sits on what is level.** Thickest on level edges (cornices, sills, bench slats, fence
  rails, low limbs), thinner on slopes, gone on uprights. Lumpy along its length. A twig thinner
  than the snow it would carry stays black.
- **Buildings by plane.** The plane away from the light takes close vertical hatching, crossed
  low or where it is deepest; the lit plane stays near paper with windows as small black ticks,
  dashes and dots in rough rows (never a ruled grid). One white line along the lit edge of a tower
  makes it turn.
- **The tree carries the darkest marks.** The trunk's shadow side is diagonal hatching that follows
  the form and crosses at the turn; its lit side is white diagonal hatching with blue left
  between; a heavy black contour on the shadow side only. Limbs are crooked, kinked at knots and
  then straight, forking into many short twigs, black with white tops.
- **Ground snow is short slanted hatching in bands.** Up close the study works lay lit snow as
  groups of short parallel white strokes, slanted about 30 to 45 degrees, packed nearly solid
  where the snow is brightest and following the swell of each drift, with loose flat pulls and
  hooked scribbles only far off and at the edges. Cast shadows are left bare blue with a firm
  edge, a few short black ticks at their foot. A row of small white puffs is a hedge or shrubs
  under snow. `lying_strokes` models the far, loose kind and `slant_groups` the near kind; the
  first plate used flat pulls everywhere and the near ground came out thin and windswept.
- **Group the near strokes, and let the groups break the rows.** Each group is four to a dozen
  strokes at one slant, packed tighter where the drift faces the light; the groups sit at
  scattered heights so they never line up into courses of brick.
- **Shadows keep a firm edge.** A soft-edged shadow mask reads as airbrush. Cut it hard and run a
  few short black ticks along the line where it meets lit snow.
- **The drawing stops before the sheet does.** Margins of bare paper, ragged, widest where nothing
  happens.
- **Wobble everything a little.** Every line is a hand's pull: a slow drift sideways, no ruler,
  both ends where they were meant to be.

## Passes

The two whites are separate passes with the ink between them, so the order is the medium's own.
Each pass works on the one sheet of blue paper; where things stand (the towers, the houses, which
windows are lit, how the tree forks, where the shadows fall) is the plan, decided before any pass.

| Pass | What it does | Settings |
| --- | --- | --- |
| `gel_sky` | white ticks for the sky, laid first and around what will stand in front | `pressure` |
| `ink` | the fineliner: structure, shadow planes, windows, the trunk's dark side, ticks at shadow edges | `pressure` |
| `gel_light` | white laid last, over the ink: snow on what is level, lit sides, the lit window, ground snow | `pressure` |

What carries between passes: the pen takes a little less where it crosses dried gel, and gel laid
over ink covers it. `gel_light` is the pass to branch. A new seed for it lays different snow on the
same drawing, and `python -m atelier.method.passes check` confirms the sky and ink stay identical.
In the converted second plate the ground snow crossed the lamp post: the snow pass should leave
uprights alone, which is a lesson for that pass, not for the drawing.

![The second plate in passes: gel sky, then ink, then the last white](../../docs/toned_ink_passes.jpg)

## Faults seen in the first plates

- Marks a pixel wide at cover size: the picture read as an engraving or a print. The nib in this
  manner is about 1/220 of the sheet's width.
- Too much bare paper: the value ladder only had three rungs, so nothing anchored the sheet. Keep
  a dark mass (a shadowed tower, the trunk) and hatch the lit facades lightly too.
- White caps drawn as wide as the branch, so thin limbs turned into white noodles. Tuck the cap's
  lower edge under the top of the line, and skip twigs.
- Branches made of many small random turns curl into loops. Let them run straight between kinks.
- Zigzag scribble for the ground snow reads as a pattern fill. Long flat pulls read as snow far
  off but as wind near the viewer; near snow wants dense short slanted hatching.
- A full crosshatch grid laid over a facade reads as a window screen. Shade lower floors with one
  diagonal direction that climbs unevenly.
- Every window the same size in a ruled grid reads as an architect's elevation; the study works
  draw distant windows as ticks and dots and only near ones as panes.
- A gel pen modelled as grainy (skipping at every pixel) reads as salt; it skips only a little
  and in patches.
- A ruled kerb line with a long, even snow cap across the whole width reads as a stripe. Break
  long caps.

![Second plate: the same street after the lessons above](../../docs/toned_ink.jpg)
