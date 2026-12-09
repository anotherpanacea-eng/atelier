# Oil pastel on rough paper: how the hand works

Reading for a painter's study folder, with `oil_pastel.py`. It describes a grainy oil-pastel or
crayon manner on toned paper: broad side-of-the-stick lay-ins, then short hatching at one shared
slant over everything, then hard-pressed small shapes and fine light lines last. Every mark breaks
into flecks at its edge where the stick only touched the peaks of the paper. It suits dusk and blue
hour, crowded towns seen from above, big clouds, and festivals: many small bright things against a
dark mass. It came from studying a code-painted kite festival over a hill town (three tall panels
that line up into one wide picture, made by a coding model in JavaScript). Write your own marks;
don't copy code.

## The idea in one line

The paper's tooth decides where colour lands. A firm stroke is solid in its middle and flecks at
its edge; a second colour over a packed first one breaks up and lets it show. Everything else
(warm flecks scattered over a cold town, sky that shimmers between two blues) follows from that.

## The value plan

1. **Brightest**: the cloud's lit side, cream and pale peach, the largest light shape. Reserve it:
   keep sky colour out of it from the first pass.
2. **Bright and small**: lit windows (yellow-orange dashes), kites, light lines (strings, rails).
3. **Middle**: the sky, in bands of dusk colour (deep blue, salmon, gold, cyan), and the sea.
4. **Dark**: the town, a dusk blue-navy mass made of many roofs and walls.
5. **The near foreground**: darkest and largest, with warm accents (bamboo, timber) to frame it.

## Palette

Choose the sticks before the first mark: five or six for the whole sheet, for example a deep
dusk blue, a navy, a peach, a pale cream, a teal and one warm yellow for lit things. Every other
colour is those sticks layered or hatched over one another under the light of the hour, so the
town, sky and kites share one air. Kites and lanterns stay inside the family; colour range
narrows with distance until the far town is one blue with lit flecks. One or two accents go to
full strength, placed on purpose. Wide per-object colour reads random and loud, more colourful
and less striking.

## Moves

- **Lay in with the side of the stick.** Long, broad, light-pressure strokes: sky bands, the sea in
  level strokes, the town's dark mass along the slope. Leave the cloud's shape bare.
- **Hatch in groups at one slant.** Three to eight short parallel strokes side by side, running
  down to the left at about 60 degrees, each zone in its own colours (sky colours a little lighter
  and darker than the band under them; blues and a few warm peach strokes over the town). Single
  strokes scattered at random read as rain. The shared slant across sky, cloud and town is what
  makes three panels feel like one picture.
- **The cloud wraps.** Short curved strokes that follow each lobe's rim, lit cream toward the low
  sun, peach in the turn, rose and dusk blue on the shaded side and underneath. Light each lobe and
  the whole tower, so the cloud reads as one mass and not a stack of balls. Its base sits flat on
  the haze over the sea.
- **Roofs are planes, windows are dashes.** Each house is a dark wall of a few down-strokes and a
  roof plane of short level strokes above it, lit light blue, pink or red on the lit side, blue-grey
  in shade. One to three yellow dashes per lit wall. Crowded and small far off, few and large near.
- **Press hard for the small bright things, last.** Kites are two-tone diamonds (the shaded half a
  step darker), filled with tiny level strokes, with a wavy tail. Many tiny and few large.
- **Light lines go on last.** Strings, rails and wires are thin pale strokes over everything.
  Keep them few: a fan of crossing strings reads as scribble.

## Panels

A triptych here is **one sheet planned and painted whole, then cut**. The plan places every shape
across the full width; passes paint the whole sheet; the cuts come last. So the sky bands, the
hatching slant, the horizon and any string or slope run straight across the cuts. Give each panel
its own anchor (the town's slope in one, the kites in the middle, the cloud in the third) so each
holds up on its own, and let at least one big shape cross a cut so the eye walks between them.

## Passes

| Pass | What it does | Settings |
| --- | --- | --- |
| `lay_in` | side of the stick: sky bands (cloud reserved), the sea, the cloud's mass, the dark town | `pressure` |
| `hatch` | grouped short strokes at one slant, each zone in its own colours | `density`, `angle` |
| `top` | hard pressure: roofs, walls, windows, kites, the near scaffold | `pressure` |
| `strings` | thin light lines last: kite strings | `weight` |

What carries between passes is `fill`: a heavy lay-in takes less of the hatching, so the hatching
flecks over it and both colours show.

## Faults seen in the first plates

- A packed-tooth penalty set too high: nothing laid after the lay-in would stick, so the cloud and
  kites came out as faint noise. Later layers must still cover where pressed hard.
- Painting the town's mass with a mask that included the reserved cloud: the cloud went navy.
- Long single hatching strokes: rain. Short grouped ones read as pastel.
- Every kite string tied to one point: a fan that read as a broken umbrella.
- Cloud lobes placed in a column: a stack of balls. Spread them wide at the base.

## Still short of the study work

- The study work's town has structure and depth: a viaduct, stairs climbing the hill, lit rooms of
  different sizes, streets that lead the eye. Ours is an even field of roofs.
- Its sky has large shapes (a dark cloud deck with lit edges, a light streak behind a kite), and
  the kites stream along a curve through it. Ours is level bands with kites in a cluster.
- Its foreground is a built thing (a rooftop scaffold with a cloth and a reel) seen in perspective.
  Ours is a flat rail.

![The test triptych, and the sheet after each pass](../../docs/oil_pastel.jpg)
