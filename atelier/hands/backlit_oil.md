# Oil against the light: how the hand works

Reading for a painter's study folder, with `backlit_oil.py`. It describes an oil manner for scenes
painted into the light: a low sun behind trees, shafts of light through haze, a grove receding into
it, dark birds lifting through the shafts, and a meadow glowing at the near edge. It came from
studying an oil painting by a human painter (a misty birch grove at sunrise, crows in flight,
a backlit meadow). Write your own marks; don't copy code.

## The idea in one line

Light shafts are not painted as light bands. The shade between them is glazed down and the shafts
are scumbled up, both thin, both over a finished block-in, so the grove stays visible through both
and the eye reads the difference as light passing through air.

## The value plan

1. **Brightest, smallest**: the sun's core, a few thick touches of near white, the only pure
   light. A halo round it, scumbled over the leaves and limbs that cross it, so they are eaten at
   the edge.
2. **Brightest after the sun, on the ground**: where a shaft lands on the meadow, a long warm
   peach pool, wider toward the eye. The light is seen most where it hits something.
3. **Light, in the air**: the shafts, only a step or two above the haze, warm cream near the sun
   and more lilac as they fall. Fainter than the pools they make.
4. **Middle**: the haze itself, a warm lilac. Everything in the grove is pulled toward it by
   depth: the far trunks are only a little darker than the haze, the near ones clearly darker.
5. **Dark, near**: the near trunk and its limbs (against the light they show their shade side),
   the near birds, the stalks and seed heads against the glowing meadow.
6. **Warm, low**: the near grass, gold at its far edge where the sun comes through it, darkening
   to umber at the bottom of the picture.

## Moves

- **Few shafts, irregular.** Four to six wedges from one point, of different widths and
  strengths, with wide gaps. A dozen evenly spaced shafts read as a sunburst graphic. Each wedge
  is the light through one gap in the canopy, so it begins below the crown.
- **Glaze the shade, scumble the light.** On the dried block-in, lay a thin transparent violet
  along each gap between the shafts (it darkens and cools the trunks there without hiding them).
  Then drag pale paint thin and dry down each shaft from the sun outward: many pulls start near
  the sun and fewer reach the ground, so the shaft fades with distance by itself.
- **A scumble is a veil with streaks.** A dry brush deposits most on what stands highest and a
  little everywhere it passes. Only-on-ridges reads as white speckle; everywhere-evenly reads as a
  digital overlay. Pale paint thinly over dark reads cooler than over light: the shafts turn
  lilac where they cross dark trunks, warm where they cross the haze.
- **Pools are laid level, long, and fade into the grass.** Horizontal dry drags, longer and
  wider toward the eye, strongest in the middle of each wedge. Where the pool meets the near
  grass, short backlit blades (gold where the light passes through them) overlap its edge; a pool
  that stops on a line reads as a cut-out.
- **The grove stands in rows.** Place far trunks along lines on the ground that run to one
  vanishing point, spaced in depth so they crowd as they recede. Scattered trunks read as a wood;
  rows read as an avenue, which carries the eye into the light.
- **Crowns are masses with holes.** Lay a few broad dark dabs per cluster first, then many small
  leaves that are full at the stem and pointed at the tip, sitting on and above the twigs. Limbs
  wander and lift toward the light; a limb may dip but never droops to the ground.
- **Canvas shows in thin paint.** A glaze lies thicker in the hollows of the weave, so a glazed
  haze carries the threads. Keep the weave to about a third of the tooth, with uneven, wandering
  threads; a strong or regular weave prints a screen through every scumble.
- **Cut in round the near trees.** The light is in the air behind the nearest trunks. The scumble
  and the haze glaze stop at their edges, the way a painter works round a shape.
- **Aerial perspective by mixing, not by fading.** Far trunks, far birds and far canopy are
  painted with the haze already in the mix, opaque. Their size, their value and their contrast all
  fall with depth; their colour moves toward the haze but stops short, so the farthest still read
  as marks.
- **Birds by depth.** Size falls faster than linearly with depth (wingspan about `(1 - depth)^1.8`),
  so a flock is three or four near birds, a dozen middle ones and many small ones. A near crow is a
  loaded silhouette seen from below: broad wings, five splayed primaries with gaps between, a short
  fanned tail. The light comes through the tips of the primaries, so they are a little paler than
  the body. Its trailing edge breaks into short feathers running back off the wing, and a thin
  warm line along the leading edge catches the sun. A far crow is two short pulls meeting at a
  point, a flick, angled by its wingbeat.
- **Vary the wingbeat.** Wings up shorten and sweep forward; wings down shorten the other way; a
  banking bird has one wing shorter. One pose for every bird reads as stamps.
- **The meadow glows at its far edge.** A band of light gold where the grass meets the lit ground,
  then darker and redder toward the bottom. Stalks are thin dark lines; seed heads are round dark
  dabs with a rim of light on the sun side. Dark against the glow is what makes it glow.
- **Limbs against the light are dark.** Only the trunk's near side shows bark; the limbs read as
  dark lines thinning outward, with a little pale bark dragged along their upper sides.

## Passes

Oil dries slowly. The order of work is the order of what is painted over what. Each pass works on
one canvas: colour, the film's ridge height and its wetness.

| Pass | What it does | Settings |
| --- | --- | --- |
| `tone_ground` | thin warm imprimatura rubbed over the priming | `dilution` |
| `underpainting` | dead colour: the value plan in broad warm-violet strokes | `strength` |
| `block_in` | opaque, wet into wet, far to near: sky and haze, far grove, meadow, near grass and its glow, near trunks, limbs, crown | `load` |
| `dry` | the film dries: it keeps colour and relief, stops picking up | (none) |
| `glaze` | transparent violet along each shadow wedge, amber over the near grass, dim corners | `strength` |
| `scumble` | the light: dry pale drags down each shaft, pools where they land, the halo | `load` |
| `accents` | opaque, last: the sun's core, crows by depth, stalks and seed heads, sparks, motes | `brush` |

`glaze` and `scumble` are the pair to branch. A new scumble seed redraws the light and leaves the
grove under it as it was; a lower scumble `load` gives thinner, more broken shafts. A new plan
seed moves the shafts themselves (they are decisions, not marks).

## Faults seen in the first plates

- Scumble that deposited wherever the film stood high: after a dense block-in the film stands
  high everywhere, so the shafts went solid white. Keep ridge height from saturating, and let a
  dry stroke deposit in proportion to the ridge, with a floor.
- Twelve shafts at even spacing, glazed a strong violet: a sunburst poster. Few shafts, a warm
  light lilac glaze, and the contrast between shaft and gap only a step or two.
- The haze glaze laid over the near trunk: the trunk sank into the distance.
- Crows drawn side-on as an "m" with long blade-like fingers: hawks or glyphs. Seen from below,
  with broad wings and short splayed primaries, they read as crows.
- A cast shadow of the near trunk laid straight down when the sun was above the trunk: a dark
  block in the grass. A trunk's shadow toward the eye only works when the sun is off to one side.
- Seed heads laid as three level pulls: they read as bulrushes. A round dab with a lit rim reads
  as a seed head.
- A near trunk standing on the lit ground with no foot: a pole stuck in. A flare in its own bark
  colour and a thin, cool, dry contact shadow seat it. Flares drawn as two rigid struts on a
  slab read as a stand.
- A weave at half the tooth: every scumble printed a fine checker, like a screen.
- The scumble cut in round the big limbs but crossed the thin ones: the twigs vanished in the
  light and each big limb ended in a square stub, as if sawn off. Cut in round every limb out to
  the twigs, at its own tapering width, and give a round brush round ends.

## Still short of the study work

After a second round (ground pools, rows, crown, feathered crows, weave, backlit blades):

- Its avenue is the strongest line in the picture, dark trunks marching into the light; ours
  has rows, but glaze and scumble wash them nearly flat.
- Its near tree is one massive trunk with bark that turns round the form; ours is a pale tube,
  and its big limbs still read as pipes.
- Its pools have soft, diffuse sides; ours keep the wedge's hard edge all the way down.
- Its crows vary pose and angle widely, some seen side-on; ours are all seen from below.

![The test plate, and the canvas after each pass](../../docs/backlit_oil.jpg)
