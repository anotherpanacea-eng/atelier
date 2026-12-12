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

The keys are held back until the owner has voted.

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
