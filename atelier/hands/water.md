# Water: what to study

Read this with `water.py` before painting a harbour, a canal, a lake or a wet street, and above all
before making a night version of a day picture. `water.py` lays no marks. It is the arithmetic a
painter settles first: how strongly the water reflects, whether a reflection reads light or dark,
and where a light's streak falls. Read it, then paint the water with your own marks.

## The idea in one line

Water tells you the time of day through its reflections. The sky decides the water's value, and a
reflected thing reads lighter or darker than the water according to whether the thing is lighter
or darker than the sky it hides. By day a sail is darker than the sky, so its reflection is a dark
shape broken by pale ripples. At night the same sail, lit from the shore, is lighter than the sky,
and the same reflection turns light, broken by dark ripples. The drawing barely changes; which
part reads as light flips.

Yoshida Hiroshi's *Sailing Boats* (1926), a woodblock design printed in six variants from the same
blocks with different inks, is the model; *Morning* and *Night* show the flip under the hulls. The
Shizuoka City Museum of Art shows the pair side by side.

## Moves

- **Night is a re-inking, not a dimmer.** Multiplying a whole day picture by one dark colour keeps
  every light-dark order (`signed_contrast` doesn't change under a multiply), so the reflections
  keep their day polarity and the water reads as dim daylight. Decide the new order first: the sky
  and the open water go dark, and what is lit (a sail, a hull near a lamp, a lit window) goes
  lighter than the sky behind it.
- **Check the polarity at one reflection.** `reflection_reads(thing, sky, body, refl)` is
  positive when the reflection should read lighter than the water. Its sign is the sign of
  `thing - sky`; the water's own colour and the reflectance only change how strong it is.
- **Far water is a mirror, near water is a window.** `reflectance(row_cosines(...))` rises from
  about 2% looking straight down to nearly everything at the horizon. Let the reflections near the
  horizon be strong and clean, and let the foreground show more of the water's own colour.
- **Keep the drawing, flip the ripples' job.** The same ripple cuts that let pale water through a
  dark reflection by day become dark breaks across a light reflection at night. Carve or draw the
  ripples once and decide per version which side of them is light.
- **Lights make tall, narrow streaks.** A distant light on rippled water glitters wherever a wave
  can tilt its image into place (`glitter_slopes`, `streak_extent`). Seen at a low angle the waves
  are foreshortened, so the streak runs far down toward you and stays narrow, and rougher water
  makes it longer. Break it into short horizontal dashes that follow the ripples; a string of
  identical dots reads as beads.
- **Shore lights give the far shore back.** At night a few small warm lights and their streaks
  find a shoreline the dark has swallowed. Keep them few, small and uneven, with no glow halos.

## Evidence from a controlled study

One harbour, drawn once as carved woodblock masks and pulled five ways with different inks. A
stays day. B multiplies A by one night colour. C adds a few window lights on the far shore to B.
D re-inks only the water of C: dark water carved around the sail reflections, the same ripple cuts
now dark, and broken warm streaks under the lights. Above the shoreline C and D are identical to
the pixel; below it B and C are identical to the pixel.

![Lower halves only: A day, B uniform darkening; C B plus shore lights, D water re-inked](../../docs/water_day_night.jpg)

With the top halves covered, B reads as dusk or an underexposed photograph, and its reflections
go dark on dark and nearly disappear. C's lights above the water don't change that. D reads as
night from the water alone. Squinting, the eye goes to the sails in A and B and splits between
the sails and their reflection in D. The study was a value study; its hand was flat and
poster-clean, so don't take its marks as the model.

## Faults to avoid

- A night version made by darkening or tinting the day picture.
- Reflections exactly as dark as the water at night, so they disappear instead of flipping.
- Glowing windows with halos, airbrushed light pools, round puddles of light under each lamp.
- Light streaks made of evenly spaced, identical dots.
- Mixing light in sRGB numbers (use `to_linear` and `to_srgb`).
