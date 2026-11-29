---
name: atelier-ab-study
description: Test one visual idea (from an art lesson, a painting, an owner's hunch) as a controlled A/B in Atelier: one painter script renders every arm, only the tested element changes, and a pixel check proves it.
---

# Atelier A/B study

Use this when the question is "does this one thing make the picture read better?": a reflection
that fades over part of a window, a rim lost into its background, a highlight placed or left out,
one edge hard or soft. The answer only means something if nothing else changes between the
plates. The painting itself follows the packet method (`atelier-plate` skill,
`docs/method/README.md`); this skill adds the experiment.

## 1. Name the variable and the arms

Write the idea as one sentence about what the viewer should see, then name the arms:

- **A, control:** the element as most painters would do it (for example, a reflection equally
  strong across the whole pane).
- **B, the lesson:** the same element changed the way the lesson says (the reflection nearly
  vanishes over one part of the pane).
- **C, placebo:** the same size of change as B, placed where it should not help (the reflection
  fades over an empty part of the pane). Without C, a B that wins may only have uncovered the
  subject. Add C from the first round; it costs one more render.

Put C's change over something just as legible as what B uncovers (a clear edge, a horizon, a
shelf line), only less important. A change over a dark, featureless passage tests nothing: the
viewer cannot tell what it uncovered, so C loses for a reason that has nothing to do with the
idea. Match B and C on the area of the change (for example, strength under 0.15 over about a tenth of
the region), not on the count of changed pixels: the same fade over a dark passage changes far
fewer pixels than over a lit one. Keep the arms to one variable. If you want to test two things, run two studies.

## 2. Add the experiment to the packet

Write the packet as usual (feeling brief, study folder, empty folder, size, rules). Put works
that show the lesson in the study folder beside works in the medium, and say in the packet what
to look at in them. Then add a section like this, filled in for your variable:

> Make ONE picture as ONE script `draw.py` that renders every arm:
> `draw.py --arm A` writes `A.png`, `--arm B` writes `B.png`, `--arm C` writes `C.png`.
> Everything else must be identical between the arms: the camera, the scene, the element's own
> content, and every random number. Paint the element as its own pass of marks, with its own
> random generator, whose opacity is multiplied by a strength value; let `--arm` change only that
> strength value. Draw every random number for every mark of that pass in every arm, even where
> its strength is near zero, so the random stream never diverges. Pixels outside the element's
> region must match exactly between arms; check this yourself and say so in NOTES.md.

The strength field is the one place a computed amount is allowed into the picture, and it only
multiplies mark opacity. Say so in the rules, so it does not read as permission to compute the
picture.

## 3. Check the arms before judging

Render every arm from the same script, then compare each arm with the control on the lossless
files:

    python -m atelier.method.abdiff A.png B.png --box LEFT,TOP,RIGHT,BOTTOM --map diff-AB.png
    python -m atelier.method.abdiff A.png C.png --box LEFT,TOP,RIGHT,BOTTOM --map diff-AC.png

The box is the region allowed to change (the pane, the bubble, the shadow). "contained" means
not one pixel changed outside it. "leaked" means the random stream diverged or another pass
reads the varied one: send it back as one narrow fix and stop. When a later round adds an arm,
keep last round's A as `A-r1.png` and check the new A against it with no box: it must be
"identical".

Provenance reruns a script with no arguments, so check each arm through a two-line wrapper next
to `draw.py` (`draw_A.py`: `import sys; sys.argv = ["draw.py", "--arm", "A"]`, then
`import runpy; runpy.run_path("draw.py", run_name="__main__")`) and run
`python -m atelier.method.provenance draw_A.py --output A.png`. Read the script first.

## 4. Judge

Make one sheet with every arm in one row so each crop window cuts every plate:
`python -m atelier.method.sheet sheet.jpg --row A.png B.png C.png --crops 3`. Shuffle the arms and
keep the key in a separate file if the owner wants to judge blind. Judge the question you wrote in
step 1, at full size and in the crops, before reading the painter's notes. Report what B does that
both A and C fail to do; if C does it too, the lesson was not what made the difference.

## Rules

- All the packet method's rules hold: the painter writes its own code in an empty folder,
  imports nothing from atelier, loads no image, uses no image generation.
- The arms are one script and one seed. Never paint arms in separate sessions and call it an A/B.
- Keep packets, study images and plates off GitHub; this skill and the tools are the only shared
  part.
