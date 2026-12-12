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
two duplicates from a relaunched batch (logged as unused; one of their files was overwritten and
only its hash survives). About 48,000 output and thinking tokens, roughly one to three dollars of
the Google Cloud credits at published Nano Banana rates. Each call took 10 to 35 seconds.

The full-size pictures and generated files are in the project's shared files as
`calvino-enhanced-20261212/opus-enhanced-entries.tar.gz`; this folder keeps the code, logs,
ledgers and 1600-pixel JPEGs. To check, unpack it and run
`python -m atelier.bench.enhanced check opus-e2` (and `opus-e3`).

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
- **Exhibition** (counts on no board): steroids 10, pure code 9, two ties. E2 against pure 6-4,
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
Zoe's block print). Zoe and Moriana drew prompt complaints whoever painted them: see the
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
