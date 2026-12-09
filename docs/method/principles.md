# Principles for tools and painters

Read this before building a hand, a check or a medium, and before writing a packet. It is adapted
from the principles page of stillwet's paint studio (Alice, [claude-paint](https://github.com/aliceisjustplaying/claude-paint),
`notes/principles.md`, CC BY 4.0, changes made). The section on deciding before automating is
written fresh from an idea in [aibrush](https://github.com/neokrasav4ik/aibrush); none of its text
is used.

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
- Is it a step of a medium (what a pass does to the surface it lands on), or a compositing
  operator (a blend mode, an opacity, a sheet laid over another)? Passes are physics; compositing
  is the digital look. See [medium passes](../specs/medium-passes.md).

## Entropy comes from the process

A hand never repeats: no two strokes carry the same load, pressure, length or angle; mixes are
uneven; paint runs dry mid-stroke. Variation has to come from the hand, the materials and the
painter's choices at every scale. Noise sprinkled on a perfect result is still a formula.
`python -m atelier.method.monotony` shows where a set of strokes has gone the same everywhere. That
is a fact to look at in the picture: a passage laid in one width and direction can be right.

## Decide before you automate

A loop that measures the gap between canvas and goal and paints wherever the gap is largest is easy
to write and pleasant to watch improve. Its pictures look filled in, because no one chose anything.
Before code lays a stroke, the painter should already know which parts lead and which follow, which
tool and direction each part gets, where paint sits thick and where edges stay sharp, and should be
able to say why for any stroke.

- Different subjects get different handling. One rule applied everywhere is a sign of no decision.
- Measurements check what the eye saw. Two pictures can score the same while only one is alive.
- A first version that runs is a sketch of the method. List its weak places plainly before stopping.
- Test a choice on a small patch, in two or three versions side by side, before using it at scale.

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
