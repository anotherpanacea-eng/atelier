# Glass: what to study

Read this with `glass.py` before painting a window, a glazed door, a bubble or a glass on a table.
`glass.py` lays no marks. It is the arithmetic a painter settles before choosing where the
reflection goes, how strong it is and where it breaks. Read it, then paint the reflection with your
own marks.

## The idea in one line

Glass looks like glass when you can see two things at once: the surface and what lies behind it.
A reflection makes the surface visible. Places where the reflection thins or breaks let the room
through. Small glints sit on the surface and keep it from reading as a hole. Lose the reflection
and the glass vanishes. Spread it evenly and the glass turns into a painted panel.

Chardin's *Soap Bubbles* (two versions, 1733 to 1734, National Gallery of Art and the Met, both
public domain) is the model. The rim is picked out on one side and melts into the stone on the
other, two glints sit inside, and the ledge behind still reads through the film.

## Moves

- **Strength depends on angle, and the angle changes across the pane.** Window glass reflects
  about 4% of light when you look at it head-on, and much more near a grazing angle
  (`reflectance`). A pane turned away from you reflects more on its far side (`pane_cosines`).
  A reflection that is equally strong everywhere is already wrong.
- **Reflected light adds to the room's light.** It never covers the room (`through_glass`). A
  shop window reflects only a few percent, yet the street is often far brighter than the shop, so
  those few percent still win. Bright things behind the viewer (sky, a lit facade) show up strongly.
  Dark things (an awning, a doorway, a dark coat) reflect almost nothing and open a window into
  the room.
- **Let the breaks fall where the light puts them.** `which_reads` gives the ratio of reflected
  light to light let through. Above about 2 the room is a ghost, and below about 0.5 the
  reflection is a faint film. Glass reads as glass where the ratio sits between those, and where
  it crosses from one side to the other. Put dark reflected shapes, or a lit part of the room, where
  you want the reflection to break.
- **Open the gap onto something readable.** A gap shows the glass is thin only if an edge, a hand,
  a shelf line or a horizon sits behind it (`opens_onto`). A gap over a flat dark passage reads as
  a smudge, not as seeing through. In an owner's A/B/C test with one painter's script, a gap over
  the working figure won, a gap of the same size over dark shelving lost to it, and the evenly
  strong reflection lost to both.
- **Check one edge under the film.** Find one place where an edge in the room runs under the
  reflection, and check its four colours with `film` (Metelli's rule). On both sides of the
  reflection's border the edge should keep its direction (the light side stays light) and lose
  contrast. If it reverses, or keeps its full contrast, the reflection reads as paint on top.
- **Glints sit on the surface and are few.** Use two or three small specular touches, all on the
  same plane and in the same light, and keep them in every version. They tell the eye where the
  surface is, so it doesn't read as an opening.
- **Paint the reflection as its own pass of marks.** Keep a strength value per place, scaled from
  `broken_strength` or from `which_reads`, and multiply the opacity of the reflection's marks by it.
  The marks still make the picture; the field only says how hard to press.

## Faults seen in painters' first tries

- An even veil of pale vertical drags over the whole pane: the glass reads, the room doesn't.
- A gap cut out like a stencil, with a hard edge. Let it melt (`broken_strength` wobbles its edge).
- Reflections mixed in sRGB numbers, which come out grey and muddy. Mix light in linear values
  (`to_linear`, `to_srgb`).
- A glint that moves or changes between versions of the same picture.
