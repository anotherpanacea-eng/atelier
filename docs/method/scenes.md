# Painting scenes in code, and putting a person in one (December 2026)

Generic notes from a one-shot bench of landscapes and interiors, matched to the figure bench in
[figures.md](figures.md): four coding models each wrote one numpy/PIL program per brief, blind, with
one repair turn on a crash. The briefs were a river valley after the Hudson River School, a sky after
rain after Constable's sketches, a near-empty grey room after Hammershøi, and a crowded lamp-lit
room after Vuillard. The pictures and briefs are private and live outside this repo. Model names
are as of the bench date; rerun before trusting the ranking later.

## Which painter, for a scene

These readings come from four briefs, one draw each, and hold for those briefs. Treat them as a
starting choice for a new brief.

- **Fable 5.2 or Opus 5.5 for landscapes and interiors.** The order from the figure bench reverses.
  Fable composed best: its empty grey room recedes through two doorways with window light on the
  boards, and its valley is full of story. Opus made the freest weather: a wind-torn sky with a
  shower dragging across the land. Both make more appealing pictures than the OpenAI seats when no
  person is in them.
- **Sol 6.2** is tasteful and consistent, with the best valley colour, but its paint is thin and soft
  up close, and a floor can turn into an airbrushed blur.
- **Astra 6.2** is clean and illustrative: flat fills and tidy, symmetrical rooms. Its flatness can
  suit a very quiet room.
- **The person was every seat's weakest part** in the one brief that had one. In the lamp-lit room the best-looking cold draw was
  the one that left the room empty. Asked cold, Fable gave its sitter a cartoon face and Opus made
  her a small blur.

## Naming a tradition isn't enough for colour

Every seat painted the Hudson River valley in clear daylight blue and fresh green. None used the
amber glaze, warm haze and deep umber foregrounds of the painters named. If a palette matters, write
it into the brief in a sentence, or measure study works with `atelier.method.manner` first.

## A person in a scene: stage the figure from a generated reference

When a picture needs a person, don't ask the painter to invent the body. Owner's rule:

1. **Paint the scene first, empty.** The brief says the room or landscape is empty, for example
   "whoever sat here has just stepped out".
2. **Generate a strict figure reference for that scene.** Use an image model to add the person to
   the painter's own render: plainly lit, anatomically correct, in the pose and place wanted, with
   light from the scene's own source. Ask for several options and choose one. The reference is
   for staging and form only, so ask for plain, correct drawing, not style.
3. **Cut the figure out.** Image models tend to reframe and repaint the whole scene, so the
   reference can't be laid over the painting. Crop the figure, remove the background, and keep it
   as an RGBA file. Then choose a placement box on the painting's canvas.
4. **Give the painter its own program back with the guide.** The painter adds the person last, in
   its own strokes and palette, reading the guide in code for staging and form only: its alpha for
   the silhouette and placement, its values for the light and dark pattern, its gradients for which
   way the forms turn. Colour comes from the painter's own palette for the scene, never sampled
   from the guide. It must not paste, warp or filter the guide's pixels into the picture. The guide
   is the only file the script may read.
5. **Review provenance by hand.** `python -m atelier.method.provenance` reports the guide load and
   returns `flagged`, and it does not run the pixel-for-pixel rerun on flagged code. That verdict is
   expected here, so read the script instead: check that the one image read is the guide file, that
   the guide's arrays only decide where and how marks go (inside the silhouette or not, how dark,
   which direction), and that no guide array, or anything resampled from it, is written to the
   canvas. Then rerun the script yourself in a fresh folder holding only the guide and compare the
   output.

In this one test (two painters, one room), the staged figure was the best figure either had painted
in code. Fable's sitter read as a person, with a bowed profile and hands at her work, in the room's
own marks. Opus got the pose and proportions right but sat her on a dark cut-out shadow under its
usual emboss. Both gained pose and proportion from the guide. Neither lost its surface habit, so check the figure at close crop
against the rest of the picture.

This is an exception to the "never load an image" rule in the [method](README.md), limited to the
figure guide. Generated images still never enter a plate as pixels.

## Harness notes

- One painter answered without a code block: it wrote its program inside imitation tool calls
  (save the file, run it, read back crops) although it had no tools. A fresh draw worked. Treat
  "no code" as a reason to redraw, not as a refusal.
- One long first reply arrived cut off, starting mid-statement. The one repair turn fixed it.
