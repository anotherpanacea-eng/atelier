# Opaque gouache with a flat brush: how the hand works

Reading for a painter's study folder, with `flat_gouache.py`. It describes a matte, opaque
gouache manner laid with a flat brush: every pull streaked along its length, planes cut in clean,
sky and ground left as visible dabs with dry, comb-like ends, and a pale scumble dragged over dry
paint for fog, haze or dust. It suits sunlit towns, coasts, fog, and any scene of flat planes in
strong light. It came from studying a code-painted hillside town under a rolling fog bank (made by
a coding model in JavaScript). Write your own marks; don't copy code.

## The idea in one line

Every mark is a visible pull of one flat brush, and the picture is made of planes: a wall is three
or four vertical pulls of one colour, a window is two or three level pulls of navy, the sky is
fifty wide dabs. Nothing is blended; value and colour change only from one pull to the next.

## The value plan

1. **Brightest**: the fog bank or cloud, cream and near white, the largest light mass.
2. **Light**: sunlit facades in pastels (straw, salmon, mint, powder blue, white), all close in
   value so the colour does the work.
3. **Middle**: the sky, a clear mid blue, darker at the top; the road, a grey with lavender and
   ochre mixed in.
4. **Dark, small**: windows (navy, not black), doors, the shadow side of a vehicle, a hedge.
   Darks are many and small; the only big dark is a hedge or a vehicle near the eye.
5. **Cast shadows**: a cool lavender-grey, hard-edged, laid in one or two pulls.

## Palette

Set the palette before the first pull, as a painter squeezes out tubes: five or six mixes for the
whole picture, for example a sky blue, a cream white, a warm straw, a warm red, a sage and a navy.
Every other colour on the sheet is a blend of those (warm red and cream make salmon), pulled toward the light of the hour (cream on
a fog morning), so all things share one air. Neighbouring houses differ mostly in value and
warmth, rarely in hue; colour range narrows with distance until the far rows are nearly one tint
of the fog. One or two accents (a red roof, a blue car) go to full strength, placed on purpose.
A painter who picks each house's colour on its own, from a wide range, gets a picture that reads
random and loud, more colourful and less striking.

## Moves

- **The brush has bristles.** Each bristle carries its own share of paint, a little lighter or
  darker than the mix, and neighbouring bristles are alike, so a pull shows soft parallel bands
  along its length. Too much difference between bristles reads as a barcode; none reads as a flat
  digital fill.
- **Cut planes in clean, leave open things ragged.** A wall, a window, a door or a car body is
  painted with a loaded brush, so its ends are square and its edges true. Sky, fog, ground and road
  are painted with a drier brush whose bristles run out at different lengths, so each dab ends in
  a comb. Ragged ends on a building read as a mess; square ends on the sky read as tiles.
- **The sky is wide level dabs.** Each a little tilted, overlapping in loose rows, three or four
  blues stepped from deep at the top to pale near the horizon. Wide enough that the sky is fifty
  marks, not five hundred.
- **Fog is a scumble.** Pale paint (cream, a pale grey-blue for the shadowed folds, a little straw)
  dragged dry over the dried block-in. Big sweeps that start level at the top of the bank and curve
  down and over, like a wave about to break, set its form; long pulls downward let it pour into the
  town. The dry brush catches only on the ridges of the paint under it, so far houses show through
  in streaks: that is how the fog reads as translucent without any opacity setting.
- **Keep the fog's colours few.** Independent noise on each channel of a pale colour tints it green
  or pink. Vary pale paint by value only.
- **Houses are designed, then painted.** A facade gets one hue, a shaded side plane a step darker,
  one to three navy windows with a white frame, a garage door of level pulls with a few panel
  lines, a dark door, a red or white trim at the roofline, sometimes an arched parapet. Rows stack
  up the hill, each hiding the lower part of the row behind, with gaps of the hill's ochre between.
- **The road runs toward the eye.** Pulls aimed at a vanishing point, kept within about 30 degrees
  of level, grey mixed with lavender and a little ochre. A pale kerb line and a lighter pavement
  wedge carry the perspective.
- **Figures are few crisp planes.** Shirt, trousers, head, hair: one loaded pull each, with a lit
  and a shaded plane where the form turns. The lit side of a shirt is nearly white against the
  mid-grey road; that contrast, and the hard edges, make them read at a glance.
- **Edges are true at every size.** Draw each pull at a few times the picture's size and average
  down. A stroke without that has stair-stepped edges and the plate reads as pixel art.

## Passes

Gouache dries in minutes, so the order of work is the order of what is painted over what. Each
pass works on the one sheet (colour and the film's ridge height) left by the passes before it.

| Pass | What it does | Settings |
| --- | --- | --- |
| `wash` | thin, loose warm tone over the hill; it shows between houses as dry grass | `dilution` |
| `block_in` | opaque flats far to near: sky dabs, then the far rows of houses | `load` |
| `scumble` | dry pale drags over the dried block-in: the fog bank, its pours into the town | `load`, `reach` |
| `overpaint` | opaque again near the eye: the nearer rows over the fog's lower drags, the road, a hedge | `load` |
| `details` | windows, doors, garage lines, trims, poles: small loaded pulls, hidden behind nearer rows | `brush` |
| `accents` | figures and vehicles with their cast shadows, last, crisp and fully loaded | `brush` |

`scumble` and `overpaint` are the pair to branch. A new scumble seed reshapes the fog and leaves
every house below it where it was; a lower scumble `load` lets more of the town show through.
`block_in` and `overpaint` can repeat for a deeper scene (far, middle, near).

## Faults seen in the first plates

- Bristle colours that differ too much, and on every channel: sky and walls came out as barcodes.
- Fog painted as vertical pulls only: it read as a cliff, or as tall grass where the pulls'
  ragged heads met the sky. Start the sweeps level and curve them; meet the sky with short level
  pulls along the bank's top.
- Window details painted on far rows after the near rows were in: windows floated on the wrong
  houses. A detail on one row must stop at every nearer row's silhouette.
- Road pulls aimed straight at a close vanishing point: a starburst. Keep them near level.
- Houses filled with a dry brush: every wall ended in a comb and the town looked shredded.

## Still short of the study work

- The study work's houses are architecture: bay windows, recessed entries, mullioned windows,
  stepped parapets. Ours are boxes with a window or two.
- Its fog has a few large, legible sweeps with a darker grey fold inside each; ours is many
  similar pulls.
- Its figures are posed (a rider mid-pedal, a load on the back) with lit and shaded planes; ours
  stand.
- It shows a fine weave of paper or canvas in the light paint; ours shows only the bristles.

![The test plate, and the sheet after each pass](../../docs/flat_gouache.jpg)
