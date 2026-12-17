# Medium-true passes

Status: built (packet, method docs, `atelier.method.passes`, `provenance --ledger`, Passes
sections in the hand notes, the toned-ink plate converted, and painter branches).
A throwaway prototype (outside the repo) checked the mechanics on a small toned-ink study; see
"Prototype" below.

## The question

Image editors and generators offer layers: separate sheets stacked, each with an opacity, a blend
mode and a mask, freely reordered and hidden. A painter in code could be offered the same. That
would be a mistake here. A layer stack invites strokes made for compositing: a sky on one sheet, a
tree on another, a multiply mode to put them together. That composite is the filter-like look the
method was written to avoid, and no medium works that way.

What layers stand for is worth having, though: changing one part of a picture without disturbing
the rest. Real media already have a version of that, and it is the order of work. An oil painter
lays a tone ground, a dead-colour underpainting, lets it dry, then glazes and scumbles over it. An
urban sketcher puts white gel down for the sky, draws in black over it, then lays snow in white
last. An etcher bites, rebites and burnishes the same copper. Each step is real, happens on one
surface, and depends on what is already there.

This spec makes those steps first-class in the painter's own script: **passes**, each a named step
of the medium, in the medium's order, each with its own seed and settings, so the owner can say
"redo only the glazes" or "keep this underpainting and show me three different top passes", and
every version replays exactly.

## What a pass is

- **A real step of the medium.** Its name comes from the medium's own vocabulary (table below):
  `tone_ground`, `underpainting`, `glaze`, `scumble`; `gel_sky`, `ink`, `gel_snow`; `etch`,
  `rebite`, `burnish`; `lay_in`, `fixative`, `top`. A pass the medium has no name for is a sign
  that it is a compositing layer in disguise, unless the painter has declared an invented medium
  that names it (see "Invented media" below).
- **Done on one surface.** Every pass receives the same surface (the painter's own paper or canvas
  state: deposits, wetness, tooth, height) and changes it. How a pass lands depends on what earlier
  passes left: a fineliner beads on dried gel, a glaze tints only through to the underpainting's
  light, a scumble catches only the ridges, fixative lowers the tooth a later pastel layer can grip.
  That interaction is the medium's physics, written by the painter, and it is what a layer stack
  throws away.
- **Seeded on its own.** Each pass draws from its own random generator. A new seed or setting for a
  later pass never moves an earlier pass's marks. A change to an earlier pass reaches later passes
  only through the surface (the snow lands on a different drawing), never through a shifted
  random stream.
- **Recorded.** After each pass the script writes a ledger entry: name, seed, settings and a digest
  of the surface. Any state of the picture (after the underpainting, after the second glaze) can
  be replayed exactly.

## What a pass is not

These are the features of a layer stack that passes leave out on purpose:

- **No blend modes and no opacity slider.** How much a glaze darkens is the glaze's own physics
  (film thickness, transparency) and is set by its parameters, the way a painter thins paint.
- **No free reordering.** Order is a decision the medium makes physical: snow laid over ink covers
  it, ink drawn over gel skips on it. Swapping two passes is allowed only by writing the new order
  into the script, and the picture changes accordingly.
- **No hide and no solo.** A pass can be looked at only as a state, the surface after it, the way
  an etcher pulls a proof. There is no view of one pass alone on a transparent sheet.
- **No separate sheets composited at the end.** Drawing each pass into its own image and blending
  them in a final step is a layer stack, whatever the passes are called. (The first toned-ink plate
  did exactly this: three coverage masks and one shared generator, so a new sky would have moved
  every later mark.)
- **No adjustment passes.** A pass makes marks or changes the material (dries it, fixes it,
  burnishes it). Curves, levels or a colour grade applied to the result are a filter.

## The plan and the passes

Some decisions belong to no pass: where the tree stands and how it forks, where the horizon sits,
which windows are lit. A painter decides these before marking anything, and several passes use
them (the ink draws the limbs, the snow sits on their level tops). They go in the **plan**, built
first from its own seed. The plan is never drawn. Branching a top pass keeps the plan; asking for a
new composition means a new plan seed, and every pass then follows it.

This is the "decide before you automate" principle given a place in the script: the plan holds the
decisions, the passes hold the hand.

## The painter's script

The painter still writes everything in an empty folder and imports nothing from atelier. The
convention is small enough to write from the packet's description in a few dozen lines:

- `PASSES`: an ordered list of `(name, function)`. Each function takes the surface, the plan, its own
  generator and its own keyword settings.
- **Seeds.** One picture seed (default 7, or as the script likes). Each pass's seed defaults to a
  value derived from the picture seed and the pass's name (for example
  `SeedSequence([picture_seed, crc32(name)])`), so adding, removing or renaming a pass leaves every
  other pass's seed where it was. The plan and the paper are seeded the same way.
- **Flags.** `--seed N` sets the picture seed; `--seed NAME=N` sets one pass's seed (or `plan`,
  `paper`); `--set NAME.key=value` sets one pass's setting; `--through NAME` stops after that pass
  and saves that state; `--out PATH`.
- **Settings follow the medium.** A pass's settings are quantities its medium has: dilution,
  pressure, nib, load for a real one; whatever its `MEDIUM.md` names for an invented one.
- **Ledger.** Beside each output, `PATH.passes.json`: the picture seed, then for the plan, the paper
  and each pass in order, its name, kind, seed, settings and a digest (a short hash of the surface
  arrays, rounded so float noise does not change it).

A script that does not follow the convention still works with the rest of the method. The pass
tools below simply have nothing to read.

## Pass vocabularies

Each hand's note gains a short **Passes** section: the medium's steps in their usual order, what
each does to the surface, and which can repeat. A first set, from the hands already shelved:

| Medium | Passes, in order | What carries between passes |
| --- | --- | --- |
| Oil (`linen_oil`, `landscape_glaze`, `engine`) | `ground`, `masses`, `drag`, `forms`, `knife`, `rigger` in `linen_oil`; the glazing order below for the others | wetness, film thickness and height; a glaze needs a dry film under it |
| Toned ink (`toned_ink`) | `gel_sky`, `ink`, `gel_light` | gel under ink makes the pen skip; gel over ink covers it |
| Three chalks (`three_chalk`) | `lay_in`, `rub`, `sanguine`, `black`, `white` | tooth filled by earlier chalk; rubbing pushes it into the paper |
| Watercolour (no hand yet; `water.md` is about painting water, in any medium) | `wash` (repeatable), `dry`, `glaze`, `lift`, `body_colour` | wetness (wet-in-wet versus a dry edge), staining pigment that will not lift |
| Woodblock (`woodblock`, relief-printing) | `carve` (the plan), then one pull per block in print order | transparent inks multiply over earlier pulls; registration |
| Flat-brush gouache (`flat_gouache`) | `wash`, `block_in` (repeatable, far to near), `scumble`, `overpaint`, `details`, `accents` | colour and ridge height of the film; a dry scumble catches only on ridges, a loaded pull covers |
| Oil pastel (`oil_pastel`) | `lay_in`, `hatch` (repeatable), `top`, then light lines (`strings`, `wires`) | tooth packed by earlier layers: a stroke over heavy pastel breaks into flecks and lets it show |
| Pen and ink (`pen_ink`) | `outline`, `texture`, `twigs`, `deepen` (repeatable) | ink only adds; a line over dense ink barely shows, so deepening never erases the texture under it |
| Backlit oil (`backlit_oil`) | `tone_ground`, `underpainting`, `block_in` (far to near, wet into wet), `dry`, `glaze`, `scumble`, `accents` | wetness and ridge height; a glaze needs a dry film and only tints, a dry scumble deposits most on ridges and turns cool over dark |
| Intaglio (`intaglio`) | `etch`, `rebite`, `burnish`, then `pull` | bitten lines; burnish clears exactly its area |

The table is a starting point for each hand's note. A painter may invent a pass the table lacks if
the medium has it (a palette-knife scrape, a stopping-out varnish), and names it as the medium
would.

## Invented media

Medium-true is the default, and the finishing passes of a picture meant to read as one medium stay
true to it. There are good reasons not to make it a wall:

- **Impossible media are code's own art.** Ink that runs uphill toward the light, a pastel whose
  dust settles only on edges facing the sky, a glaze that thickens with depth in the scene: no
  hand could do these, and only a script can. Some of the most interesting pictures here may come
  from them.
- **Painters' hands come from abusing their medium.** Turner scratched watercolour with a
  thumbnail; Degas steamed pastel into paste and worked it with a brush. A rule that only allows
  the textbook steps would have stopped both.
- **Our model of a medium is crude.** The settings a hand exposes are a few numbers standing for a
  material far richer. Locking painters to them bakes our simplifications into every picture.
- **Wide sweeps help the owner's eye.** Choosing a good start from a spread of very different
  passes is easier when the spread is wide.
- **Some decisions cut across passes.** Composition and the value plan belong to the plan, and a
  painter thinking about them should not be held to one medium's grammar.

So a painter may **declare an invented medium**. The declaration is a short `MEDIUM.md` in the
working folder, written before any pass is painted: what the material is, how it deposits, what it
does to the surface, how it meets what is already there, and the names of its passes in their
order. After that it is held to the same discipline as a real one:

- Passes still run on one surface, each with its own seed, settings and ledger entry.
- Its physics are written down and followed. A pass whose behaviour the declaration does not
  describe is a compositing layer, whatever it is called.
- Still excluded: blend modes, opacity sliders, separate sheets combined at the end, and
  adjustments to the finished picture. An invented medium is a material with rules, and those
  features have none.
- The ledger records the declaration (its name and a digest of `MEDIUM.md`), so a branch shows
  which medium it was painted in, and a change to the rules counts as a change upstream of every
  pass.
- Real media stay the default, and a packet says whether invented media are allowed. Once
  allowed, any pass may use one, from the ground to the last touch (owner ruling 2026-12-09); a
  packet may narrow that to named passes. Mixed pictures are described as a mixed-media work would
  be: a real ground under invented finishing passes is a picture in the invented medium, and the
  ledger shows which medium each pass used.

`provenance` and `check` treat an invented medium like any other. The owner's eye decides whether
it works.

## Method tools

One new module, `atelier/method/passes.py`, which reads ledgers and runs the painter's script
with flags. Like `look` and `sheet`, it never draws into a picture.

- `python -m atelier.method.passes states draw.py --out DIR`: runs the script once per pass with
  `--through`, writes each state and a text-free strip (via `sheet`). This is the proof sequence:
  the toned ground alone, then with the underpainting, and so on.
- `python -m atelier.method.passes branch draw.py --vary glaze --seeds 3 4 5 --out DIR`: keeps the
  plan and every other pass as recorded and runs the script once per seed for the named pass.
  `--set strength=0.4,0.7` (or `glaze.strength=...`) varies a setting the same way. Writes the outputs, their ledgers
  and a contact sheet whose crops are chosen by seed, so the owner judges branches blind and the
  painter does not pick the windows.
- `python -m atelier.method.passes check draw.py`: runs the script twice with the same flags and
  once more for each pass with a new seed for that pass alone, and reports facts: whether the two
  identical runs agree, whether each pass's seed changes that pass, whether every digest before it
  is unchanged, and the first entry whose digest differs. A failure here means a pass shares a generator with another, or a pass
  reads something it should not. It also warns when a pass exposes a setting its medium does not
  name (the hand note's Passes section for a real medium, `MEDIUM.md` for an invented one), so a
  free-floating number gets read by a person (owner ruling 2026-12-09).
- `provenance` learns to read a ledger. Given `--ledger PATH.passes.json`, it reruns the script with
  the recorded seeds and settings and, on a mismatch, names the first pass whose digest differs.
  Its scan and its pixel-for-pixel rule are unchanged, and a kept branch is checked like any plate.

Replaying a kept underpainting reruns it from scratch every time. That is cheap for ink and chalk
and slow for a large oil canvas. A saved surface state would be faster, but loading one is loading
pixels into the picture, which the rules forbid; a cache is out of scope until provenance can prove
a loaded state equals a from-scratch replay.

## How the owner uses it

- **"Redo only the glazes."** The painter (or a thread) runs `branch` on the glaze pass with a few
  seeds or settings; the owner picks from the sheet; the chosen seed goes into the script's
  defaults and the ledger. Nothing below the glaze moves.
- **"Keep this underpainting, try three top passes."** The same, or a painter rewrites the top
  pass's function three ways in three copies of the script. `check` confirms every digest up to the
  underpainting matches the kept one.
- **A second painter on a kept underpainting.** A fresh painter gets the packet, the script and the
  instruction to change only the named passes. The ledger shows whether anything upstream moved.
  This is how a workshop worked (one hand lays in, another finishes) and gives a way to compare
  two models' glazing over identical ground.
- **"Same picture, new colour."** The palette is a plan decision: five or six named mixes and the
  light of the hour, which every pass reads. For a palette-only redo, keep the picture and pass
  seeds, every random draw (a colour pick that consumed a number still consumes it), stroke paths,
  masks and coverage fixed. Fixed seeds alone do not fix geometry: a pass that uses colour or value
  to place marks or decide coverage must reuse its original decisions for the redo. Tried
  2026-12-10 on two one-shot JavaScript paintings: edge maps against the originals correlated 0.98
  and 0.96, where a fresh run of the same brief scored 0.07. A fresh run re-rolls everything, so
  a note about colour alone must go to the script, never back to an empty folder.
- **Notes scoped to a pass.** An owner note can name a pass ("the snow is too even"). The lesson
  still goes in the packet as what to want and why; the pass name tells the next painter where it
  applies.

## Packet and docs changes

- `PACKET-TEMPLATE.md` rules gain one paragraph: work in the medium's own passes, in its order, on
  one surface; give each pass its own generator, seeded from the picture seed and its name; keep
  decisions in a plan built before any pass; write the ledger; never draw a pass on its own sheet
  and blend it in.
- `docs/method/README.md` gains a short "Passes" section pointing here and to the tools.
- `principles.md` gains a line under "Tools give physics and constraints": passes are physics
  (what a step does to the surface), never a compositing operator.
- Each hand note gains its Passes section. `toned_ink.md` describes its manner as three passes
  already ("Two passes of white"); its plate script is the first to convert. `intaglio.py`'s
  `Plate` ledger (PR #48) is the same idea for one medium and becomes the reference example.

## Prototype

A throwaway study (a winter tree in black fineliner and white gel on blue paper, about 200 lines,
outside the repo) followed the script convention above with three passes, `gel_sky`, `ink`,
`gel_snow`, over a plan and a paper. What it showed:

- New seeds for `gel_snow` changed only the snow: the paper, sky and ink digests stayed identical
  across branches.
- A new `gel_sky` seed kept the ink's marks where they were but changed the ink pass's digest,
  because the pen beads on gel and the gel had moved. That is the intended behaviour: an earlier
  change reaches later passes through the surface.
- A heavier ink setting changed the ink and snow digests and left paper and sky identical.
- The whole picture ran in under a second, so replaying from scratch costs nothing for ink.

## Prior art

- Hertzmann's painterly rendering (SIGGRAPH 1998) paints coarse-to-fine passes of curved strokes,
  each layer refining only where the one below is still wrong; `engine.refine` follows it.
- Curtis et al., "Computer-Generated Watercolor" (SIGGRAPH 1997) simulates each glaze as its own
  wash and combines them by Kubelka-Munk optics, which is a medium-true pass model.
- Baxter et al.'s IMPaSTo, already cited in `engine.py`, keeps wet paint that later strokes move.
- Tan et al., "Decomposing Time-Lapse Paintings into Layers" (SIGGRAPH 2015) and Chen et al.,
  "Inverse Painting" (SIGGRAPH Asia 2024) recover the order a painting was made in from video or a
  finished image; both find real painters working background to foreground in passes.
- Layer-aware editing of generated images (for example Agent Banana, arXiv 2602.09084, with
  Photoshop-style isolation and masks) shows where generators are going; it is the layer model this
  spec declines.

## Tests

- `check` on a small fixture script with two passes: a shared generator between passes fails;
  separate generators pass; the report names the first pass whose digest differs; a setting the
  medium does not name is warned about.
- `branch` varies only the named pass: every earlier digest matches the base ledger.
- `states` writes one state per pass, and the last state equals the full run pixel for pixel.
- `provenance --ledger` reproduces a branch from its ledger and names the first differing pass on a
  planted mismatch.

## Increments

1. This spec, the packet paragraph (including how a packet allows or forbids invented media), the
   README section and the principles line.
2. `atelier/method/passes.py` (`states`, `branch`, `check`) and `provenance --ledger`, with tests.
3. Passes sections in the hand notes, starting with `toned_ink` and `intaglio`, and a converted
   toned-ink plate as the worked example.
4. Painter branches (owner approved 2026-12-09): `branch --painter DIR` takes another painter's
   copy of the script, checks that every ledger digest up to the varied pass matches the kept
   underpainting, and sets each painter's top pass side by side on one blind sheet. The sheet's
   order is shuffled by the crop seed and the key (which image is whose) goes to `KEY.json`, never
   to the printed report, so the owner judges first. Check each painter's kept picture with
   `provenance` against that painter's own script.
