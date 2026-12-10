# Packet: <working title, kept private>

Use this in place of a bare brief. It is for a fresh painter who never saw earlier rounds.

---

Look through the study folder first for how the hand moves: how the medium catches the paper, how
few marks a passage can take. Don't copy anything. Choose 3 to 5 tools, or invent your own. It must
feel human-drawn, nothing digital, nothing like an SVG. Make one picture at <W>x<H> (plus a
<W>x<H> wide), drawn in code only. Write your own paper and stroke model from scratch, in this
empty folder. Do not install or import a painting kit.

## The feeling

<A loose paragraph: the mood, a small story, who someone is and what they want. End with: don't
illustrate this; let it set the mood.>

## Lessons

<Each owner note becomes one numbered lesson: a bold title, what to want, and why. Add them with
`python -m atelier.method.packet add PACKET.md "Title" "What and why"`.>

## Rules

No legible text, letters or numbers. <No faces, if that is the house rule.> Nothing copied or
traced. No image generation. Never load an image into the picture. <If a person is added from a
figure guide: the guide file is the only image read, for staging and form only, never pasted; see
scenes.md.>
Draw each shape as its own shape: don't make one by mirroring or rotating another's coordinates.
Paint marks, not a computed picture: don't encode an image in masks, amounts or proportions.
Judge a new mixture or mark as a small trial laid on the paper it will go on, beside the marks
already there.
<The last three rules are adapted from stillwet's painting brief (Alice,
[claude-paint](https://github.com/aliceisjustplaying/claude-paint) and https://stillwet.art,
CC BY 4.0, https://creativecommons.org/licenses/by/4.0/; changes made).>

Work in the medium's own passes, in its order, on one surface: decide where things go in a plan
first, then lay each pass (for example a gel sky, the ink, the snow) as its own function with its
own random generator, seeded from the picture seed and the pass's name. Take `--seed NAME=N`,
`--set NAME.key=value` and `--through NAME`, and write a ledger beside the picture (each pass's
name, seed, settings and a short hash of the surface after it). Never draw a pass on its own sheet
and blend it in. <Say whether invented media are allowed: if so, the painter writes MEDIUM.md
first, naming the material, how it goes down and its passes; you may limit them to named passes.>
<The convention and the tools that read it: docs/specs/medium-passes.md.>

Run one command per call: no `;` or `&&` chains. Some painter sandboxes refuse a chained command
and end the turn.

## Between rounds (only when the painter steers itself)

<Use this section in place of owner notes when the painter revises its own plate.>

Before running any tool, put your plate beside the study paintings and reread the feeling above.
Write in CRITIQUE.md what your picture feels like, what the feeling asks for, and the one thing
that most separates the two. Then look closer: `look` value, squint and edges views of the plate,
`sheet --crops 3` close crops with your plate and the study paintings in one `--row`, plate first (crops are
cut from the first row only, so each window then sets your marks beside theirs), and, if you log
strokes, `monotony`. The tools describe; they never say what to do, and their numbers are not
targets. Add the two or three mark faults they helped you see, then revise for the feeling gap
first and the mark faults second. Change only what you named.
