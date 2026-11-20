# Garment props

Cloth props for the perspective object kit (`atelier/checks/objects`): a shirt over a chair back, a
glove half inside out and a slip lying on a floor. Each builder returns an `Item`
(`atelier.checks.objects.kit`), uses fixed seeds and emits no dabs. Nothing else in the kit changes.

```python
from atelier.checks.objects.chair import chair
from atelier.checks.objects.shirt import shirt_on_chair
from atelier.checks.objects.glove import glove
from atelier.checks.objects.slip import slip
from atelier.checks.objects.kit import render_items

seat = chair((0, 0, .9), -20.0, back_h=1.0)
shirt = shirt_on_chair(seat, inside_out_sleeve="left")
mitt = glove((.5, 0, .6), 20.0, turned=.6)
silk = slip((-.4, 0, .5), -15.0, strap_break=.45, gap=.012)
scene = render_items(camera, [seat, shirt, mitt, silk], 600, 600, extra=room)
```

## Under the brief-packet method

These are reference props in `atelier/checks/objects/`. Render one to check how cloth falls,
folds or takes a body's weight, then let the painter draw it its own way. Never trace one.
Painting the Scene through a kit medium is for kit work the owner asks for by name.

## Named parts

Every garment's meshes are named `<name>_<part>` (`atelier.checks.objects.cloth.PartNames`):

| part | shirt | glove | slip |
|---|---|---|---|
| `_body` | front, back, sleeves | back of the hand, palm, fingers, thumb | the slip |
| `_lining` | every reverse face | every reverse face | every reverse face |
| `_collar` | band and leaf | | |
| `_cuff` | the cuff's right face | the wrist's right face | |
| `_button` | placket, collar band, cuff | the wrist button | |
| `_strap` | | | both straps and any loose threads |

No name is a prefix of another, so the palette tools, which match by prefix, can pick out one
part: `neutralize(items, NEUTRAL.with_accent(RED), accent="shirt_collar")`, then
`grade_neutral(scene, keep=("shirt_collar",))` and `lock_hue(scene, "shirt_collar")`, or
`render_items(..., hue_lock={"slip_strap": {}})`. A medium can likewise treat
`scene.ids == scene.parts["shirt_lining"]` as its own surface.

**Inside out.** Each cloth panel has two faces a fraction of a millimetre apart, the right face
in its part and the reverse face in `_lining` (`atelier.checks.objects.cloth.cloth`). Turning a section
inside out swaps which face points out, so whatever shows of an inverted section is `_lining`:
the inside-out sleeve, the glove's turned-back wrist, the slip's lifted hem and the inside of
every opening.

## Builders

- `shirt_on_chair(chair_item, *, col, lining, button_col, inside_out_sleeve="left", buttons=6,
  length=.74, width=.52, step=.006, seed=0, name="shirt")`. Built for `atelier.checks.objects.chair.chair`:
  it reads the chair's `rail`, `seat` and `back_dir` info. The shirt is empty and hangs by gravity:
  the yoke lies over the top rail, tented by the post tips; past the rail's ends the shoulders slide
  off and drop, and front and back fall together into a flat double layer beside each post; the
  front rests against the leaning back and turns onto the seat; the back hangs free behind. The
  sleeves hang plumb from the dropped shoulders, flattened, with their two layers almost touching.
  Every button is done: a raised placket with buttons that sink into it, a collar band with its own
  button, a turned-down collar leaf with two points, and cuffs with a button.
  `inside_out_sleeve` (`"left"`, `"right"` as seen from the chair's front, or `None`) turns one
  sleeve: it hangs shorter and bunched, its reverse face out. Two features read as a reversal even
  in greys: the seam allowance stands along the face toward the room, with a darker raw edge and a
  stitch line beside it, and the cuff, folded back over the end, shows its right side and button.
  info: `buttons`, `collar` (the neck ring), `cuffs`.
- `glove(at, yaw, *, turned=.5, col, lining, button_col, hand="left", button=True, step=.003,
  seed=0, name="glove")`. Lies flat on the floor, fingers toward +x before yaw. `turned` in [0, 1] is
  how much of the wrist is turned back over the palm: the fold is a rounded roll and the turned layer
  bunches; at 1 its hem reaches the knuckles. Fingers have joint creases and rounded tips. The wrist
  button only shows while the fold has not passed it. info: `turned`, `fold`, `edge`, `outline`.
- `slip(at, yaw, *, col, lining, strap_col=None, strap_break=None, gap=.012, fray=6, broken_side=1,
  step=.005, seed=0, name="slip")`. Lies on the floor in soft ridges with narrow crests; the crests
  carry sheen as highlight paths named `<name>_body_sheen<k>`. Two ribbon straps lie in loops.
  `strap_break` (a fraction along the strap) breaks one strap: two pieces `gap` metres apart, each
  end narrowing raggedly and shedding `fray` loose threads. info: `straps`, `break`, `sheen`.

`step` is the cloth's quad size in metres. The renderer shades each triangle flat, so close crops
want a small step; it costs time (the shirt at `step=.005` is about 170,000 triangles).

## Demo

`py -3.12 -m atelier.kit.harness.compare_garments --out DIR` writes `garments.png` (a copy lives in
`docs/`) and each panel on its own. Rows, left to right:

1. the shirt over the chair; its collar and buttons close up; the inside-out sleeve close up;
2. the glove with its wrist turned back; the turned wrist close up; the same glove right side out;
3. the slip with one strap broken; the two frayed ends close up; the shirt in neutral greys with its
   collar as the one colour accent and its inside-out parts in a grey of their own.

The demo lights each scene with one lamp (`key=0`), which is much faster than the key light's
shadow test on meshes this fine.

![Garment props: shirt, glove and slip, with close crops](garments.png)
