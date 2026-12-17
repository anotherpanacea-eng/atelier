# The method: a brief packet, a study folder, an empty folder

This is how to make a picture with atelier. Start here, not with the builders or render profiles.

## What worked, in one paragraph

A painter (a coding model) gets three things: a **feeling brief**, a **study folder** of real
works in the target medium, and an **empty folder**. It studies the folder for how the hand moves,
chooses or invents its own dry tools, and writes its own paper and stroke code from scratch, one
script per picture. The owner looks at the result and says what is wrong in plain words. Each note
becomes a **lesson** appended to the brief, so the brief turns into a **packet**. A fresh painter
handed the packet in one shot lands near the picture that took many rounds to reach.

The evidence is in [evidence.md](evidence.md).

Lessons to add to a packet: [lessons.md](lessons.md).

For landscapes and interiors, and for adding a person to one, see [scenes.md](scenes.md).

To revise a finished picture and learn what the revision changed (an etcher's states), see
[revising one plate](plate-states.md).

For woodcut plates, see [relief printing with tone blocks](relief-printing.md) for assigning blocks,
comparing pulls, and proofing color.

## The steps

1. **Write the feeling brief.** Describe a mood or a small story, and say outright that nothing in
   it should be drawn literally. Add the size (for example 1600x2560 for a cover, plus a wide) and
   the hard rules (no text, no faces if that is the house rule, nothing traced, no image
   generation, never load an image into the picture). Use [PACKET-TEMPLATE.md](PACKET-TEMPLATE.md).
   A person in a scene is the one exception: a generated figure guide, read for staging and form
   and never pasted, as [scenes.md](scenes.md) describes.
2. **Point at a study folder.** Ten to sixty works in the medium you want, kept outside this repo.
   The painter reads them for touch (how a stick catches the paper, how few marks a sky takes)
   and copies nothing.
3. **Give the painter an empty folder.** Do not run the painter inside this repo. With the kit in
   reach, a capable model will describe shapes and let a render profile texture them, and the
   picture comes out flat and filter-like. In an empty folder it has to draw.
4. **One shot, then look.** Make a contact sheet with
   `python -m atelier.method.sheet OUT.jpg --row a.png b.png --crops 3` and
   judge at cover size and at the close crops it chose, before reading any painter notes.
5. **Turn each owner note into a lesson.** Add it to the packet with
   `python -m atelier.method.packet add PACKET.md "Title" "What to do, and why"`. Phrase the lesson as
   what to want and why, not as a fix to one picture. Offer brainstorms as a menu, never as a spec.
6. **Prefer a fresh painter with the full packet** over a long steering loop on one painter. If a
   round only needs one narrow fix (a gate, a wall), do that one fix and stop.
7. **Check provenance** with `python -m atelier.method.provenance draw.py --output cover.png`: a
   static scan for image loads, network calls and kit imports, then, only if the scan is clean, a
   rerun in a fresh folder that must reproduce the output pixel for pixel. The scan is a reading
   aid, not a sandbox, and the rerun has the checker's own access: read the script first.

## Looking and measuring

The painter uses these on its own output after each campaign; the owner uses them when judging.
They read pictures and never draw into one, so the painter's script still imports nothing.

- `python -m atelier.method.look PLATE --mode value|squint|edges|mirror|grid --out VIEW.png`:
  grays, a squint, hard edges orange and soft ones blue (colour edges count; the threshold follows
  the picture's own range of lightness), a mirror, a grid.
  `--survey DIR` writes full-detail tiles (a whole view hides beads and stray marks);
  `--compare BEFORE` sets the last version beside this one.
- `python -m atelier.method.manner PLATE.png --against STUDY1.jpg STUDY2.jpg`: measures the plate
  and the study works with one ruler (palette, tone inside a patch, colour and warmth, hard and soft
  edges, mark direction) and prints them side by side, each number with its range across the
  picture's quarters. The numbers describe and are never targets. Measure the study works before
  painting.
- `python -m atelier.method.monotony strokes.jsonl`: if the painter's script writes a stroke log
  (one JSON object per stroke, at least `points`), shows which attributes are the same everywhere,
  the share of bent strokes (`bent`: path at least 5% longer than its chord, or a closed loop), and whether stroke places look like a grid. These are facts, not
  faults.
- `python -m atelier.method.sheet OUT.jpg --row a.png b.png --crops 3`: the text-free sheet plus
  close crops whose windows the script chooses.
- `python -m atelier.method.probe pack|page|score`: blind readers point to the far wall and trace a
  route on one version each, scored against the painter's labels, so a revision's effect on seeing
  and on going can be told apart. See [plate-states.md](plate-states.md).

Why these tools exist, and the rules for adding more: [principles.md](principles.md).

## Passes: redo one step of the medium

A painter's script that follows the pass convention ([spec](../specs/medium-passes.md)) lays the
picture as a plan plus the medium's own steps, each with its own seed, and writes a ledger. Then:

- `python -m atelier.method.passes states draw.py --out DIR`: the picture after each pass, and a
  strip of them, like proofs of a plate.
- `python -m atelier.method.passes branch draw.py --vary glaze --seeds 3 4 5 --out DIR` (or
  `--set strength=0.4,0.7`): the same picture with only that pass redone, on a blind sheet with
  crops chosen by seed. The report says whether everything before the pass stayed identical.
  `--painter OTHER/` adds another painter's copy of the script with its own version of the pass:
  each must match the kept underpainting up to that pass, the sheet is shuffled, and who painted
  which is written to `KEY.json` for after judging.
- `python -m atelier.method.passes check draw.py`: whether the same flags give the same ledger,
  whether each pass's seed changes that pass and nothing before it, and a warning for any pass
  setting the medium's note (`MEDIUM.md` beside the script, or `--medium`) does not name.
- `python -m atelier.method.provenance draw.py --output k.png --ledger k.passes.json`: replays a
  kept branch from its ledger and names the first pass whose digest differs on a mismatch.

## Running a coding model as the painter

- Name the model explicitly every time, including when resuming a session. A resume without the
  model flag can silently fall back to a different model; confirm the model from the session log.
- Give the study folder read access and the empty folder write access, nothing else.
- Keep the owner's private context (titles, names, manuscript text) in the packet on the owner's
  machine, never in this repo.

## Where the rest of the repo fits

- **Hands** (`atelier/hands/`): mark models to read. Put them in the study folder with
  `python -m atelier.method.shelf STUDY_DIR [names]`. They arrive as `.py.txt` reading, so the
  painter learns how paint drags or a stick catches the tooth and still writes its own code.
- **Checks** (`atelier/checks/`): builders for heads, hands, figures, contact, rooms and objects.
  Render one to check a proportion, a light direction or where things stand. Never trace one and
  never hand it to the painter as the picture.
- **Kit** (`atelier/kit/`): the Scene/region pipeline, render profiles and the md5 harness. Use it
  only when the owner asks for that look by name. Don't shelve it.

A painter's script imports none of these; `provenance` flags any `atelier` import.
