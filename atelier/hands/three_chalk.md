# Three chalks on toned paper: how the hand works

Reading for a painter's study folder. It describes how red, black and white chalk build a figure
on a mid-toned sheet. Write your own marks; don't copy code.

1. **The paper is the middle value.** Chalk goes down only where a form turns from or toward the
   light. Values near the paper's tone get nothing.
2. **Save the darkest marks for two places.** The *turn*, the band just past the light where a form
   goes into shadow, and *contact*, where one form rests on or hides another. A fold darker than
   its surroundings keeps its dark even on a lit plane. Deep in the shadow, near the far edge,
   reflected light lifts the tone again.
3. **One turn per form.** A face or limb turns once, through a soft terminator, rather than
   splitting into a pale half and a red half.
4. **Lay in, then stroke.** Light broad strokes over half-tones, rubbed inside each form (more on
   large neutral planes, little on flesh so its strokes stay visible). Then small loose groups of
   roughly parallel strokes that swell and lift along a slightly bent path, following the form
   where it turns and one steady direction where it is flat.
5. **Red for flesh, black for structure.** Sanguine models warm forms; black hatching and short
   accents state turns and contacts. Crossing strokes only in the deepest darks.
6. **Lost and found edges.** An edge that meets the light is left to the paper, with at most a
   faint, broken outline here and there. Contours are short broken pulls on the shadow side.
7. **White last, sparingly.** A few strokes and rubbed touches where the surface faces the light;
   on flesh, only the top lights.
8. **Mass the hair.** A few massed tones in long directional strokes, without turn accents.

## Passes

| Pass | What it does | Settings |
| --- | --- | --- |
| `lay_in` | light broad strokes over the half-tones | `pressure` |
| `rub` | rubbed inside each form, more on large planes, little on flesh | `rub` |
| `sanguine` | red strokes modelling warm forms, in small loose groups | `pressure` |
| `black` | turns, contacts and short broken contours on the shadow side | `pressure` |
| `white` | a few strokes and rubbed touches where the surface faces the light, last | `pressure` |

What carries between passes is the paper's tooth: chalk already in it takes less of the next chalk,
and rubbing pushes it deeper so later strokes sit on top. `white` is the pass to branch; it is small
and it changes where the light reads.
