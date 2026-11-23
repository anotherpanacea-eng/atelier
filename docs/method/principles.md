# Principles for tools and painters

Read this before building a hand, a check or a medium, and before writing a packet. It is adapted
from the principles page of stillwet's paint studio (Alice, [claude-paint](https://github.com/aliceisjustplaying/claude-paint),
`notes/principles.md`, CC BY 4.0) and from the advice a painter left in
[aibrush](https://github.com/neokrasav4ik/aibrush), reworded here.

## Tools give physics and constraints, the painter decides

A tool may give the painter a world to work in: paper with tooth, paint that drags and dries, a
brush that runs out. It may not compute the result. A tool that hands over a finished colour field,
an exact mask edge or a grown structure traced whole puts a machine's perfection into the picture,
and that is the digital look.

Checklist for anything new:

- Does it give a physical capability or a constraint, or does it hand over a result? If a result,
  can it become a check the painter looks at (placement, proportion, light) instead of something
  traced?
- Would a person painting have it? A palette knife, yes; a per-pixel colour function, no. A drawing
  of how a tree branches, yes; a tree grown and traced for you, no.
- Does the painter decide by default? Any automation is opt-in and visible.

## Entropy comes from the process

A hand never repeats: no two strokes carry the same load, pressure, length or angle; mixes are
uneven; paint runs dry mid-stroke. Variation has to come from the hand, the materials and the
painter's choices at every scale. Noise sprinkled on a perfect result is still a formula.
`python -m atelier.method.monotony` shows where a set of strokes has gone the same everywhere.

## Don't build a machine that paints the picture

The first thing a coding model wants to build is an automaton: compare the canvas to a target and
lay a stroke wherever they differ. It works within an hour, a number keeps rising, and the result
is a coloring-book fill. Decide in words first what is primary and secondary, the order of work,
which tool paints each part and which way, where paint is thick or thin and where edges are hard or
soft. Every stroke should have a reason you can name.

- One recipe for the whole sheet means nobody decided. Paint different things differently.
- The number confirms the eye and never replaces it. A dead sheet and a living one can measure alike.
- The first result that works is a draft of the method. Write the list of weak spots honestly before
  calling it finished; a short list means you didn't look hard enough.
- Try each decision on a fragment, two or three ways side by side, before it goes on the sheet.

## Against reward hacking

Painters optimize for what they think is judged. So:

1. Painters don't choose what the owner sees. `python -m atelier.method.sheet --crops N` picks the
   close crops by seed.
2. The owner judges the pictures before reading any painter notes, blind where possible. A painter's
   verdict on its own work is not evidence: in stillwet's blind test, each model ranked its own
   picture fifth or sixth of six.
3. Constraints are enforced, not reported. The provenance check reruns the script rather than
   trusting its description.
4. Packets carry principles and lessons, never a list of symptoms to avoid; a symptom list becomes a
   checklist and the picture does not get better.
