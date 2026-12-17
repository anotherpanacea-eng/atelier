# Black pen on white paper, every twig drawn: how the hand works

Reading for a painter's study folder, with `pen_ink.py`. It describes the dense woodland pen
drawing: fine technical pens on white paper, bare trees, banks and a lane, with every limb and
twig put in and all the tone made from line. It suits winter woods, hedgerows, old trees and
lanes, and any scene whose subject is a tangle that still has to read as one place. Write your own
marks; don't copy code.

The lesson comes from a pen-and-ink drawing by **Sarah Woolfenden** of a sunken lane under
arching bare trees. Her drawing is not in this repo; it
was studied for how the hand moves, and nothing here traces or copies it.

## The idea in one line

Ink is opaque and black, so there is no grey pen: every value is how close the lines lie. A drawing
in this manner is far darker than a sketch. In the study work more than a quarter of the sheet
reads dark and only a sixth is near paper, and even the sky behind the trees is a mid grey made of
far twigs. The one bright place (the lane's end) is bright because everything round it is dense.

## The value ladder

1. **Paper**: the far opening, the lit rims of trunks, light lying in patches on the lane.
2. **Open line**: the far thicket of twigs, the lane's pulls in the light, a lit bank.
3. **Close line**: bark on the lit half of a trunk, grass on a bank's face, the lane in shadow.
4. **Crossed to near solid**: a trunk's shadow side, a hollow, under the roots, the bank's foot.
   Even here a little paper shows between the strokes.

## Moves

- **Far to near, and around.** Within every pass, draw the far things before the near ones and let
  every farther line stop at the edge of a nearer form, leaving a hairline of paper. The plan
  knows what stands where, so the far thicket can come in a later pass and still stop there. That gap is what keeps a trunk standing in
  front of the tangle (`Sheet.reserve_bodies`, `Sheet.lay`). A trunk's foot is left open so the
  bank can run up to it.
- **The thicket is curved shoots, mostly rising.** The grey behind the trees is many long, thin,
  slightly bent lines that fan upward from the limbs, thinning toward the light. Straight lines at
  any angle read as spilled sticks.
- **Trees grow on a slow curve.** A trunk rises upright from its foot (its wander eases in), then leans by a set amount from part of
  the way up, wandering on two slow waves. Limbs run straight between knots and kink at them. A
  random walk at every step reads as a noodle (`trunk`, `grow`).
- **An old beech divides.** One trunk splitting low into two limbs of near its own girth is the
  habit that makes these trees read as old; a pillar with thin side branches reads as a pole
  (`trunk(split=...)`).
- **Over the lane the trees lean in.** The row on each bank arches toward the other side, the
  near ones off the top of the sheet, the far ones small, so their crowns make a tunnel whose mouth
  is the opening.
- **Bark is marks along the grain.** Short wavy pulls in the direction of the limb, packed on the
  shadow side, thinning to flecks toward the light, with the lit rim left as paper and an
  occasional broken ring across the form (`bark`). Contours: the shadow edge is one heavier line,
  the lit edge is broken or left out.
- **Shadow is crossed, not filled.** On the near trunks, strokes from the shadow edge reach in
  toward the middle at a slant, at random places, over the bark (`shadow_crossing`). Hollows are a
  tight scribble wound round to solid.
- **Banks are combed.** Long fine blades, one to three from each root point, all leaning down the
  slope and bending at the tip, closer where the bank turns from the light and opening into paler
  patches where grass lies flat (`combed_grass`). Grass grows up in front of the roots so the
  trunks stand in the bank, not on it.
- **A wooded lane never runs straight.** Old lanes follow the ground and the old field edges, so
  they bend, dip and turn out of sight. Let the lane swing round a bend so its far end is hidden
  or half hidden by a bank. A straight wedge to a vanishing point reads as a road plan, not a
  lane.
- **The lane is pulls across it.** Nearly flat lines across the lane, close in the bands of shadow
  the trees throw, open or absent where light lies, getting longer and wider apart toward the
  viewer. A few small flat hooks for stones.

## More subjects in the same manner

The same hand, pushed further from the study work in two later plates (a lane whose light is
round a bend, and a disused railway cutting between brick walls), added these moves.

- **Light you cannot see the source of.** Put the source out of sight (round a bend, beyond a
  bridge) and lay its light only where it would fall: the far bank, the lane's last stretch, the
  high crowns. Near things stay in shade, so their lit sides are a lighter grey, not paper
  (`bark(lit=...)`).
- **Roots grip.** Roots heave out of the bank as thick short forms that spread sideways from the
  foot and then turn downhill, lit on top, with crossing under the edge where they lift off
  (`heaved_roots`). Aimed straight down they read as stilts; aimed across each other, as an X.
- **Grain can spiral.** A twisted trunk's bark marks slant across it, most at its middle
  (`bark(twist=...)`).
- **Brick in pen.** Courses converge into the distance and crowd together there (`depth_fraction`,
  `wall_point`); head joints stagger course by course; tone is single bricks hatched through, more
  toward the foot and the far end (`brick_courses`). Put the wall's near end off the sheet.
- **Ivy hangs.** Curtains from the wall's top, in the wall's plane, ragged at the bottom; leaves
  small, about half filled with the vein left as paper and half outlined (`ivy_leaf`,
  `Sheet.lay` with width 0 and negative widths).
- **Brambles leap and fall.** Each stem jumps up and out, arcs over and comes down, thorned along
  its length with leaves in threes (`bramble`). On a wall top they pour down the face; on open
  ground they arch over the path.
- **Iron rails** are a fine top line and a heavier line under it, broken where growth covers them,
  drawn after the grass so they lie on it.

## Passes

Pen work has an order too, and every pass works on the one sheet. Where things stand (the trees'
lines and girths, the banks, the lane, the light) is the plan, decided before any ink.

| Pass | What it does | Settings |
| --- | --- | --- |
| `outline` | contours of trunks and limbs: the shadow edge whole and heavier, the lit edge broken | `nib` |
| `texture` | bark on every limb wide enough to have two edges, then the banks' grass and the lane's pulls | `nib`, `density` |
| `twigs` | the fine nib: the far thicket, every limb too thin for two contours as one line, sprays at the tips | `nib`, `density` |
| `deepen` | crossing on the near trunks' shadow sides, hollows, grass in front of the roots, the bank's lip and foot | `nib`, `density` |

A technical pen has no pressure: its line is as wide as its nib, so a pass's weight is the nib it
uses and how close it lays its lines. `deepen` can repeat (each round crosses again where it is
darkest); the other three are laid once each.

What carries between passes: ink only adds, and a line laid over dense ink barely shows, so the
deepen pass darkens without erasing the texture under it. `twigs` is the pass to branch: a new
seed draws a different thicket behind the same trees.

![Three plates in this manner: the first lane, round the bend, the cutting](../../docs/pen_ink.jpg)

## Faults seen in the first plates

- **Bark in rows.** Marks placed at the limb's vertices lined up into rows like tank tread. Place
  each mark at a continuous position along the limb.
- **A ladder of shadow.** Crossing strokes laid at a fixed step from the shadow edge made a
  basket weave. Put them at random places with random reach.
- **Pillars.** Trunks of one width from foot to crown, with thin branches off the side, read as
  poles. Split one low, taper, flare the foot, and let the line wander slowly.
- **Glyph grass.** Short fans of three to six strokes made the bank a mat of little arrowheads.
  Long blades combed one way read as grass.
- **A round hole under each trunk.** Reserving a full circle at the trunk's foot left a white
  crescent between trunk and bank. Leave the foot open.
- **Blobs of ivy.** Lumpy shapes placed mid-wall, every leaf filled, read as black bats pasted on
  the brick. Hang it from the top and fill about half the leaves.
- **Hair on the brick.** A diagonal crossing laid over a whole wall for tone hid the courses. Hatch
  brick by brick and keep crossing to the foot.
- **Grass on the wall.** A grass region drawn as a rectangle ran up the wall faces. Clip ground
  marks to the ground they belong to.
- **A lane that runs straight.** Wooded lanes bend; a straight wedge to the vanishing point read
  as a road plan.
- **Too much paper.** The first plate left two thirds of the sheet near white and read as a
  sketch. The thicket behind, the banks and the lane all need their own density.

## Still short of the study work

- Its trunks twist and fork into many big limbs at mid height, and their roots heave out of the
  bank as forms with their own light and shadow; the plate's trunks are still straighter and stand
  on the bank.
- Its sheet is near paper over about a sixth of its area; the plates' over two fifths or more
  (the far distance and the ground carry too little line), though the dark share matches.
- In the cutting, the canopy above reads as scribble rather than crowns meeting, and the brick
  hatching is still more even than a hand's.
- Its lane is a mid grey with bright puddles of light and curves away round a bend; the plate's is
  lighter and runs straight to the opening.
- Its bank is a sculpted mass (rock, root and turf in different marks); the plate's is one combed
  surface with a hard edge along the lane.
- Its far tunnel melts into a grey haze of fine line round the light; the plate's opening is
  cleaner and its edges more distinct.
