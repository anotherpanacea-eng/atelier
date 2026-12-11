# Etched plates: what to study

Read this with `intaglio.py` before making an etching-like picture, or before revising a picture you
have already made. `intaglio.py` lays no lines. It is the arithmetic of tone made from lines, and a
ledger that keeps every version of one plate reproducible.

## The idea in one line

An etcher goes back into the same copper. A **state** is the plate after it has changed; an
**impression** is one pull from it. Revisions come in two kinds that do different work: **new
architecture** (a bridge, a stair) changes where you can go, and a **rebite** (denser or deeper
lines on a passage already there) changes what you notice without moving a wall. Ink and wiping
change the tone again from one impression to the next.

Piranesi's *The Drawbridge* (Carceri, first state 1749 to 1750, second state 1761, both public
domain) is the model. In the second state a new bridge rises from the lowest stairs and crosses the
middle of the room, and the whole plate is bitten deeper.

## Moves

- **Tone is line density.** One layer of lines covers its width over its spacing (`coverage`).
  Crossing layers multiply the light that gets through (`combine`). One layer past about half
  coverage merges into a smear, so deep passages take more layers at an open spacing
  (`spacing_for`). The paper still shows between lines in Piranesi's darkest arches.
- **A rebite only adds.** To darken a passage, add crossing layers over the lines that are there
  (`rebite_spacing` gives their spacing). Do not redraw the passage.
- **New architecture is burnished in.** Clear exactly the area the new form covers, where nothing
  nearer stands in front of it, then etch the form there (`Plate.burnish`, then `Plate.etch`).
- **Revise in passes, each with its own seed.** Keep the first state as one pass and every revision
  as its own pass with its own random generator (`Plate`). Then any state can be pulled again, and
  two states differ only where the plate was worked. Check that with
  `atelier.method.probe changed_region`: outside the revision, zero pixels should differ.
- **Pull every state the same way.** Use one paper, ink and wipe film (`pull`), so that a
  difference between states is the plate's, not the printing's. Vary the wipe only as its own test.
- **Ask readers before you trust the revision.** `python -m atelier.method.probe` asks blind
  readers to point to the far wall and trace a route. In the December 2026 study the room's far wall
  stayed easy to find in every state, so a bridge or a darker arch could not change it. Only a route
  question showed a difference. Calibrate the first state before revising: if every reader already
  gets an answer right, or every reader gets it wrong, the question cannot detect a change.

## Passes

`Plate` is this medium's ledger. `Plate.state(n)` replays the first `n` plate passes. Etching and
rebites use recorded seeds, burnishing uses a mask, and `pull` prints the resulting state.

| Pass | What it does | Settings |
| --- | --- | --- |
| `etch` | bite a set of lines into bare or bitten copper | `spacing`, `width`, `layers` |
| `rebite` | add crossing lines to a passage already bitten, to darken it only | `spacing`, `layers` |
| `burnish` | scrape an exact area back to bare copper so new work can go there | (the area, from the plan) |
| `pull` | one impression: paper, ink and the wipe's film of plate tone | `film` |

What carries between passes is the bitten line: a rebite only adds to it, a burnish clears it. A
new seed for a late `etch` redraws only that passage; a heavier `film` is a darker impression of the
same state, so vary it only as its own test.

## What readers did with a test plate (December 2026)

A fixed-camera vaulted interior with a far wall seen through a great arch, a lowest stair, a
landing and a pit between the landing and the far floor. States: rebite the great arch (A), add a
walkway across the opening (B), both (AB), a placebo rebite on a small niche arch (C), and a placebo
walkway of the same size high on a solid wall (D). Thirty-six model readers (Opus, Sonnet and Haiku),
one picture each, over two rounds:

- **The darker arch changed nothing a reader reported.** No change in far-wall answers, first looks
  or routes.
- **The walkway changed the route, not the far wall.** Without it, 23 of 24 readers walked straight
  to the lit far doorway, across a pit they did not read as a drop. With it, 4 of 12 crossed the new
  walkway (all four were Haiku), 3 stopped at the landing, and 5 still went for the door. The placebo walkway changed no
  routes.
- **A lit doorway pulls a route.** Readers aim for the brightest opening, especially one with a
  figure in it. A drop between two floors at the same height in the picture reads as one floor, even
  with a rail and a face on the far terrace. To make a gap read, show what falls into it or what
  lies below it.
- **Thin or legless walkways read as beams.** The stronger readers took the new walkway for a beam
  "rising into the air". Show where it lands and how it is held up.

## Faults seen in first tries

- Tread lines lost in the hatching of the same direction, so a stair reads as a ramp. Hatch risers
  dark and treads light.
- A rebite so dense it turns the passage into a flat black band. Keep it as crossing lines.
- New work drawn over old hatching without burnishing, so both read through each other.
