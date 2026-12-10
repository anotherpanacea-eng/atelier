# Palette-knife oil, one cold light: how the hand works

Reading for a painter's study folder, with `knife_oil.py`. It describes an oil manner laid almost
entirely with a palette knife: flat planes of paint with hard edges, ridges and lips, broken where
the blade runs dry. It was written for a dark warm interior flooded by one cold light through a big
window (a book-lined room at night, the window onto a huge bright body outside, its light turned
over onto the floorboards). It came from studying an oil-style image the owner admired. Write your
own marks; don't copy code.

## The idea in one line

A knife lays planes, not strokes: each mark is a flat facet of one value with a hard edge, so the
picture is built like a mosaic of tilted cards, and under a raking light the edges and lips of
those cards are what make the paint read as thick.

## The value plan

1. **Brightest, smallest**: the light source itself, a disc of near white laid with short dabs
   turned round a centre, a thin dry halo round it, and its glare as a broken column of ticks on
   what lies below it.
2. **Brightest in the room, on the floor**: the window turned over onto the boards. Each pane is
   a long pale pool, wider and paler toward the eye.
3. **Light, on the walls**: the wall that faces the window, in big pale planes; the window's
   reveal and the wall round the opening catch a little.
4. **Middle**: the body seen through the window, and the half-light round the pools.
5. **Dark, cold**: the room's air and floor in shade, a deep blue-black, laid broad and calm.
6. **Dark, warm**: everything that is warm in daylight (wood, leather, books) stays warm in
   shade: umber, oxblood, ochre, darkened. This is where the picture's warmth lives.

## Moves

- **Set a palette of six mixes before the first mark.** Void, cold shade, warm umber, a middle
  blue, the cold light, its strongest white, plus two or three warm locals. Vary each by value
  only. Random hues per mark turn a two-temperature picture into confetti.
- **Planes, not tracks.** A knife plane is one value across its whole width, streaked only along
  the pull. It ends on a hard straight edge with a slight lip, and its far end breaks into skips
  where the blade ran out. A bristle brush gives soft parallel tracks; that is a different hand.
- **Skips run with the pull.** When the blade is light, paint lands on what stands high: the
  tooth, the ridges of earlier planes. The skips are streaks in the direction of travel. Speckle
  in every direction reads as dust, not as a dry blade.
- **Smear in streaks, never as a film.** A blade drawn through wet paint drags it along; each part
  of the blade reaches back its own distance and picks up its own share. An even pickup over the
  whole plane reads as a translucent strip of tape.
- **Dark first, then dry, then the light, thick.** Block in the darks and middles wet into wet
  (they may smear into each other), let the film dry, then lay the lights over it with a loaded
  blade. Lights laid into wet darks go grey.
- **Warm shade, cold light.** One cold source. Out of its reach, a surface keeps its local colour,
  darkened and warmed. In it, a pale wall goes to the light's colour; warm wood goes cream, not
  blue-white; leather shows a pale cool edge only where it turns to the window.
- **A shadow inside the light is not dark.** The bars a mullion casts across a pool are a clear
  middle blue (the sky's colour), far lighter than the room's shade. Leaving them black cuts the
  pool into stickers.
- **Lay the pool across the boards.** Inside a pool the blade moves crosswise to the boards, in
  short pale planes; the seams are thin dark edge-on knife lines, broken where the light is
  thickest. Long planks laid along the boards read as stripes.
- **Let the pool's edge break.** The blade may run a little past the cast pane, drier there.
  A pool cut out of a mask with a perfect edge reads as a white sticker on the floor. Round the
  pools, a few dry blue planes of reflected light.
- **Cast the window, don't invent a pool.** Each pane's corners are carried out from the wall's
  foot by their height above it (`floor_pool`): the sill lands nearest the wall, the head farthest
  out. The mullions then fall out as bars without being drawn.
- **Rolled forms are several short planes turned round the roll.** A cushion is five to seven
  short planes stepping round its top, each a little lighter as it turns to the light. One plane
  makes a crate.
- **Raking light is the finish, not a pass.** Light the relief at the end (`relief`): faces of
  ridges toward the light brighten, faces away darken, the steepest glint. Keep it gentle; too
  much shine on every edge turns each plane into a curled card.

## Passes

| Pass | What it does | Settings |
| --- | --- | --- |
| `tone_ground` | thin warm umber rubbed over the priming; it warms every skip | `dilution` |
| `underpainting` | dead colour, brushed thin: the dark room, the pale window, wall and pools | `strength` |
| `block_in` | knife, wet into wet, far to near: space, the body outside, walls, floor in shade, rug, shelves and books, window frame, radiator, sofa, table | `load` |
| `dry` | the film dries: it keeps colour and relief, stops picking up | (none) |
| `light` | knife, loaded, over the dried film: the lit body, the limb, the lit wall, the pools and their bars, the lit edges | `load` |
| `accents` | the source and its glare, warm sparks, book glints, edge-on seam lines | `brush` |

`light` is the pass to branch: a new seed relays every lit plane and leaves the room under it as it
was; a lower `load` gives a drier, more broken light.

## Faults seen in the first plates

- Hue jitter on every plane: purple and green confetti in a blue-and-umber picture.
- Knife planes scattered one by one: floating scraps of paper. Fill an area with overlapping
  planes started inside it until it closes.
- An even wet pickup: every plane looked like translucent tape.
- Pools filled with long planks along the boards: a striped white parallelogram. Cross the boards.
- Mullion bars left as the room's dark: the pool fell apart into three stickers.
- A sofa as a block with a lit top edge: a crate. Shape its silhouette (rolled backs, an arm) and
  turn the light round each roll.
- Strong relief shine: every plane's edge glinted and curled.

## Still short of the study work

- Its pools are cream and warm at the core and cooler toward the far end, laid in short thick
  planes with visible lips; ours are right in colour now but flatter in value along their length.
- Its body outside is soft horizontal dabs with small sparkles; ours still lines up in rows.
- Its space is a smooth deep dark with a glow round the source; ours shows the knife's rows.
- Its shelves are mostly lost in shade with a few warm spines; ours show every book.
- Its room has air: a faint blue haze round the window that ours lacks.

## What did better: a painter painting from a motif

A second trial gave a fresh painter only a light brief (one masterpiece, this subject, a knife)
and no hand. It wrote a small ray caster of the room first (a motif: walls, a set-back window
with real panes, the furniture as boxes and rolls), traced every floor and wall point toward the
light through the panes, and only then painted, tier by tier from 200 px slabs to 2 px ticks,
each mark sampling the motif blurred to its own size and stopping at strong edges. Its pools and
bars came out of the geometry, its lost edges out of the blur, its air out of a traced haze. It
read far more like the study than this hand's mask-filled plate did, or than a knife copying a
soft value study mark for mark (that read as a filter over an illustration). Plan the light in
geometry; let the blade be coarse where the motif is calm.

To change one thing in such a plate afterward, see `docs/method/repaint.md`.

![The test plate, its states after each pass, and a detail of the pools](../../docs/knife_oil.jpg)
