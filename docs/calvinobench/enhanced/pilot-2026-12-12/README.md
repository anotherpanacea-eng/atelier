# Enhanced pilot, 2026-12-12

One painter, Opus 5.5 working in a Claude Code cloud thread, painted the five cities every pure
entrant struggled with (Zoe, Hypatia, Trude, Procopia, Moriana) twice: once as **E2 underpaint**
and once as **E3 finish**. The generator was Nano Banana 3 (`gemini-nano-banana-3`) through the
Gemini API, 2K at 16:9, called by [gen.py](gen.py), which logs every call.

| Entry | Class | What the code did | Check |
|---|---|---|---|
| [opus-e2](entries/opus-e2/) | E2 | Read the generated base and repainted it: stamped carved blocks where Zoe's roofs fell, oil strokes sampled under each mark with glazes into Hypatia's depths, five screens cut from Trude's colours, flat square pulls for Procopia, and for Moriana a verso painted from scratch behind a generated recto, lit by a computed backlight. | 5/5 pass |
| [opus-e3](entries/opus-e3/) | E3 | Laid out each city in flat code shapes, then asked the generator to finish it in the medium, keeping the layout. | 5/5 pass |

Thirteen generator calls in all: five bases, one replacement recto for Moriana (the first base
was a photo of a sheet held to a window, a double exposure the brief forbids), five finishes, and
two duplicates from a relaunched batch (logged as unused; the relaunch overwrote both their
files, so only their hashes survive, and gen.py now refuses to overwrite). About 48,000 output and thinking tokens, roughly one to three dollars of
the Google Cloud credits at published Nano Banana rates. Each call took 10 to 35 seconds.

This folder keeps the code, logs, ledgers and 1600-pixel JPEGs. The full-size pictures and the
generated files are not committed, so the folders here fail `check` as they stand (`log
mismatch`); the owner's tarballs of the full entries hold them. [check-results.json](check-results.json)
is the check of the full entries (all 18 pass, with the library versions used), and every
committed `.py` file is byte-identical to the code that was checked. To recount any vote file,
`python -m atelier.bench.enhanced tally VOTES KEY [--by-city]`.

## Sheets

- [enhanced-e2-vs-e3.jpg](enhanced-e2-vs-e3.jpg): the enhanced board, E2 against E3.
- [exhibition.jpg](exhibition.jpg): both enhanced pictures beside the two best pure painters'
  pictures for each city (Neon High, using its revised Procopia, and Fable 5.2). Exhibition only.

The owner judged on a blind pairwise page instead (25 pairs: the five E2-against-E3 pairs plus
each enhanced picture against Neon's and Fable's pure picture of the same city), picture quality
only. Votes: [votes-owner.json](votes-owner.json); key: [judging-page-key.json](judging-page-key.json)
(walls to picture ids, picture ids to painter and city).

## Owner's blind result

- **Enhanced board, E2 against E3:** E2 won all four decided pairs (Hypatia, Trude, Procopia,
  Moriana); Zoe was a tie ("both bad").
- **Exhibition** (counts on no board): steroids 10, pure code 9, one tie. E2 against pure 6-4,
  E3 against pure 4-5.

| City | Steroids | Pure | Note |
|---|---|---|---|
| Zoe | 0 | 3 | E3 against Fable a tie: "Needs a new prompt, this is boring" |
| Hypatia | 2 | 2 | E2 beat both pure pictures; E3 lost to both |
| Trude | 0 | 4 | Neon and Fable beat both enhanced pictures |
| Procopia | 4 | 0 | E2 and E3 beat both pure pictures |
| Moriana | 4 | 0 | E3's wins carried notes: "Seems like a prompt failure", "Prompt problem" |

So the steroids helped most where code painters had failed (Procopia's crowd, Moriana's two
faces) and not at all on the flat graphic media code already does well (Trude's screenprint,
Zoe's block print). **Confound:** every enhanced picture is 16:9, but the briefs set Hypatia and
Moriana at 1600x2560 and Procopia at 2048x2048, and the pure pictures follow them. Steroids went
10-2 in those three cities and 0-7 with one tie in the two where the formats matched, so the
format may explain much of the split, and in those three cities the format also told the judge
which division a picture came from. Zoe and Moriana drew prompt complaints whoever painted them: see the
proposals below.

## Proposed rewrites: Zoe and Moriana

Both briefs ask for a picture of their conceit, and every painter, pure or enhanced, delivered
one: Zoe as an even field of identical roofs, Moriana as a sheet with a ghost behind it. These
proposals keep each city's feeling and move the conceit into a place.

**Zoe (brief).** Eye level in one street at dusk: the same pyramid-roofed house repeated down
both sides, every doorway open, and through each one something different and incompatible lit
from inside (a forge's glow, bathhouse steam, ledgers and gold, a bed, an oracle's smoke, a
throne). The façades are identical; only what's inside differs, and nothing outside says which is
which. Medium: etching with aquatint, so the repeated fronts can be one bitten plate and the
doorways the only warm tone. Leave out signs and any façade that differs.

*Generator prompt (for an E2 base or E3 finish):* "An etching with aquatint, warm sepia ink on
cream paper, plate mark visible. Eye level in a long street at dusk: identical small houses with
pyramid roofs repeat down both sides into the distance, every door open. Through each doorway a
different lit interior: a forge glowing, steam from a bath, a table of gold and ledgers, an
unmade bed, smoke from an oracle's brazier, a carved chair like a throne. The façades are exactly
alike; nothing outside tells which is which. No signs, no text."

**Moriana (brief).** A theatre flat seen from the wings: the city is a painted backdrop standing
on a stage, seen at an angle so both faces show at its edge. The audience side is alabaster,
coral and glass, catching the footlights; the back, toward us, is raw battens, nailed planks,
rusting sheet, sacking and a rope tied off to a cleat. One thin edge where the two faces meet,
and no depth behind either. Medium: oil, warm stage light on the front, work light on the back.

*Generator prompt:* "An oil painting of a tall theatre backdrop standing on a dark stage, seen
obliquely from the wings so its thin edge runs down the middle of the picture. On the left, the
painted audience side catches warm footlights: a splendid city of translucent alabaster gates,
coral columns, glass villas like aquariums with silver fish-shapes inside. On the right, its back
faces us under a bare work light: raw timber battens, nailed planks, rusting corrugated sheet,
sacking, sooty pipes, a rope tied off to a cleat. Visible brushwork. No people, no text."

These go to the briefs' owner before round two; no new generations until the owner says so.

## Round two: the rewritten Zoe and Moriana

The owner approved the rewrites and asked for both classes again. Four generator calls, each
launched once: two bases for E2 and two finishes for E3 (prompts in
[round-2/prompts](round-2/prompts/)). All four entries pass `enhanced check`. Code, logs, ledgers
and 1600-pixel JPEGs are in [round-2/entries](round-2/entries/); the full files are in the
project's shared files as `calvino-enhanced-20261212/opus-enhanced-r2-entries.tar.gz`.

- **Zoe E2**: the code re-etches the generated street: three bites of parallel hatching at
  different angles, density from the base's tone, then an aquatint grain and a warm wipe that
  only reaches the lit doorways.
- **Zoe E3**: the code lays out a one-point street of identical pyramid-roofed fronts with
  coloured open doors; the generator finished it as a toned etching and filled each door with a
  different room.
- **Moriana E2**: an oil repaint over a generated backstage view: umber imprimatura, a block-in
  on a jittered grid, finer strokes where the base has detail, a dark scumble over the wings and
  warm impasto on the lights.
- **Moriana E3**: the code lays the front face (arches, coral columns) on the left and the back
  (battens, rust sheet, sacking, rope, work light) on the right; the generator finished it in oil.

[round2-vs-round1.jpg](round-2/round2-vs-round1.jpg) puts both rounds side by side. Round two is
on a picture-only blind page (18 pairs: round two against itself, against round one and against
the pure Neon and Fable pictures); [key](round-2/judging-page-key.json),
[owner's votes](round-2/votes-owner.json).

**Owner's blind result: round two won 15 of the 16 pairs against other pictures, no ties** (the other two pairs set round two's E2 against its E3).

| Pairing | Result |
|---|---|
| Round two vs pure code (Neon, Fable) | 8-0 |
| Round two vs round one | 7-1 (the one loss: Moriana round-two E3 lost to round-one E2) |
| Round-two E2 vs round-two E3 | E2 2-0 (with round one, E2 beats E3 in 6 of 6 decided pairs) |

Round-two E2 won all five of its pairs in both cities. The format confound above applies to
Moriana's four pairs against pure code (portrait pure pictures, 16:9 enhanced ones). The owner's read: his preference was
"pretty strongly for the new media." Medium and composition still changed together here, so the
control above is what would separate them.

**Medium or composition?** Both changed at once, so this round can't separate them. The
painter's guess before judging: most of the gain is the composition. Round one's Zoe was a field of icons and
Moriana a diagram of a sheet; round two gives each a place to stand (a street at eye level, a
stage seen from the wings) with near and far, one light and small specifics, which is what lesson
4 ("a view, not a diagram") asked for. The media were picked to suit those views. A cheap control
would be one city in the new composition with the old medium (Zoe street as a block print) and
the old composition in the new medium (Zoe roof field as an etching): four calls.


## Control: medium or view?

Round two changed the view and the medium together. The owner approved a four-call control
that swaps them: each city's new view in its old medium, and its old view in its new medium.
All four are E2 (the class that won both rounds), all pass `enhanced check`; entries in
[control/entries](control/entries/), prompts in [control/prompts](control/prompts/), and
[control-2x2.jpg](control/control-2x2.jpg) shows each city's four cells.

| City | Old view, old medium | New view, old medium | Old view, new medium | New view, new medium |
|---|---|---|---|---|
| Zoe | round 1: roof field, block print | street, two-block print | roof field, etching | round 2: street, etching |
| Moriana | round 1: sheet, pale gouache | stage from the wings, pale gouache | city with rust behind, oil | round 2: stage from the wings, oil |

Code for the new cells: a two-block print renderer (indigo and madder blocks cut from the base),
the round-two etching renderer with a tone stretch for this plate, a flat gouache renderer, and
the round-two oil renderer unchanged. One caveat: the "old view" Moriana base came back as a
frontal city with shacks in front rather than a sheet seen through, so that cell is only roughly
the old view.

Blind page: all six pairs within each city (12), picture only; pairs that change only the view or
only the medium get their own boards. [Key](control/judging-page-key.json),
[owner's votes](control/votes-owner.json).

**Owner's blind result (12 pairs, no ties): the two cities split.**

| City | Change the view only | Change the medium only | Top picture |
|---|---|---|---|
| Zoe | new view won 2-0 | 1-1 (block print beat etching on the street; etching beat block print on the field) | new view, old medium: the street as a two-block print, 3-0 |
| Moriana | old view won 2-0 | oil won 2-0 | old view, new medium: the frontal city in oil, 3-0 |

So Zoe's gain came from the view (the street), and its best medium is the old block print.
Moriana's came from the medium (oil); the stage seen from the wings lost to the frontal view in
both media. Caveat on Moriana: its "old view" oil base drifted to a frontal city with shacks in
front rather than a sheet seen through, so what won is that frontal-city view, which is close to
neither brief. n = 1 judge, one picture per cell.

## First observations (unblinded, by the painter)

- **Each class inherits a different half of the picture.** E2 keeps the generator's composition
  and the code's marks; E3 keeps the code's composition and the generator's surface. In E3 the
  generator obeyed "keep the layout" closely, so a crude layout stayed crude (Trude's empty
  street, Moriana's literal glass jars). In E2 the generator's taste (a photographic Hypatia, a
  wallpaper Zoe) came through the marks.
- **The generator alone fell into the briefs' traps.** Its Zoe base was the even wallpaper the
  brief warns against, its Hypatia leaned toward a greeting card, its first Procopia kept a few
  profiles, and its first Moriana was a double exposure. Code over the base can undo some of
  that (Procopia's flat brush is wider than any feature) but not all.
- **E2 is where a code painter's hand still shows.** Trude's screens and Hypatia's glazes read as
  medium-true; Zoe's stamping lost the generator's density.
