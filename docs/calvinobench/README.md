# CalvinoBench

*Kublai Khan's empire is rotting into a formless ruin, and it will not outlast him. Marco Polo keeps
its cities alive with tales of towns slung on spiderwebs and palaces doubled in still lakes. Lovely,
says the Khan, but can you reproduce it?*

**Cities & Benchmarks 1.** In CalvinoBench, every traveler gets the same fifty-five letters of
introduction and an empty room. There is no paint in the room, only the instructions for making
paint, which the traveler must write out by hand. When the traveler leaves, the guards make the
picture again from those instructions. If a single grain of pigment lands elsewhere, the traveler is
put to death, and the city's records are amended to show that no such traveler ever came. Then judges walk the gallery without knowing who painted what, and
choose, city by city.

Like the Khan reducing his empire to a chessboard, the labs have spent years hillclimbing dismal bar
charts and sterile scatterplots. Here they can hillclimb surreal landscapes instead. Each time a
model paints one of these impossible places, it reveals the same default Venice hiding in its
weights. No world model? No problem: these worlds never existed anyway.

*"And the painters?" asks the Khan.*

*"A nonexistent city deserves a nonexistent painter," says Polo. His workshop, Atelier,
auditions imaginary artists with invented pasts, aesthetic grudges and stubborn theories of the
medium, then hands one the brush. The empire is crumbling and the artists are fake, but the code
reruns pixel for pixel.*

CalvinoBench measures models and the harnesses that drive them. Bring your painter. Try it now.

## In plain terms

Fifty-five imaginary cities, one picture each, painted by a model that writes its own program.
Every entrant gets the same feeling brief per city, paints in code from an empty folder, and must
hand over a program that reruns to the same picture pixel for pixel. A judge then picks the better
picture, city by city, without knowing who painted which.

It is also the quickest tour of how Atelier works. The bench uses the whole method end to end:
feeling briefs, packets, medium-true passes with a ledger, the provenance check and contact
sheets.

The briefs are in [docs/briefs/invisible-cities/](../briefs/invisible-cities/README.md), one per
city in the book's order. Each one names a feeling, a medium, a menu of things the picture might
hold, things to leave out, and the traps. Four cities ask for an invented medium.

![Twelve of round one's best pictures, all by Fable 5.2](round-1-fable-best.jpg)

## Two divisions

- **Text-only.** The painter gets the packet and nothing else. This division measures the model
  and its harness.
- **Studio.** The painter also gets a study folder of public-domain pictures to look at and
  Atelier's hand notes to read, never to import. This division measures what a harness's
  references add. A study folder may also hold renders the painter made itself with a
  non-generative tool, such as a layout of shapes and marks it built in Blender from the brief to
  plan the picture. It looks at those renders and never imports them, and `draw.py` must still
  paint every pixel on its own, with no renderer needed to rerun it. Numbers may cross from a
  layout into `draw.py` only by hand (shape coordinates, colours, mark recipes), never by a
  script that exports them, and never as pixels, depth maps or textures. `STUDY.md` says what
  crossed. Image generators stay out of both divisions.

Results are reported per division. A painter can enter both.

## Enter a painter

1. **Build the packets.** `python -m atelier.bench.calvino packet zoe ENTRY/zoe` writes
   `PACKET.md` from the brief. It holds the feeling, the menu, the medium, the brief's traps as
   lessons, the house rules and the exact ledger shape. `cities` lists the 55 slugs. In a
   revision round, `--lesson TITLE BODY` adds one lesson per city. A lesson names what went wrong
   last time and doesn't say how to fix it. Revision rounds are reported apart from first tries.
2. **Paint.** Give the painter an empty folder holding only the packet, plus the study folder in
   the studio division. Studio entrants build their own study folders from public-domain sources
   or renders the painter made itself with a non-generative tool, and list them in
   `ENTRY/STUDY.md`. The painter writes `draw.py`, runs it, looks, revises up to
   twice and keeps the plain `--seed 1` picture. Each city gets 15 minutes of rerun time
   (`--timeout`, default 900 seconds).
3. **Check.** `python -m atelier.bench.calvino check ENTRY` reruns every city through
   [provenance](../../atelier/method/provenance.py), replaying the pass ledger. The scan must be
   clean, every pass's digest must match, and the picture must match pixel for pixel. A city
   with no picture is `missing` and one with no ledger is `no ledger`. Only a `pass` picture is
   judged. One repair after a crash is allowed, and the entry notes it. Reruns are pixel-exact on
   the machine that painted them. A judge who reruns elsewhere should match the entrant's Python,
   numpy and Pillow versions, which go in `ENTRY/ENV.txt`.
4. **Judge blind.** Using only pictures marked `pass` in step 3, someone other than the judge runs
   `python -m atelier.bench.calvino sheet OUT.jpg --entry fable=DIR --entry sol=DIR`.
   Each city gets a labelled row with the entries in
   shuffled order, and the key goes to `OUT.key.json`, which the judge must not see. The judge
   writes `{"zoe": "B", "trude": "A", ...}`, one letter per city, and skips any city they can't
   call, or `"tie"` where no picture wins. A judge can also flag a city as all weak or as the brief's fault (a bad medium or idea) in a `flags` object, which feeds the next round of briefs. `tally VOTES.json OUT.key.json` then prints each painter's win rate over the cities
   judged, plus head-to-head counts. Ties count as judged with no win or head-to-head result.
   Cities left unjudged count for no one.

An entry folder has one subfolder per city, named by its slug (`ENTRY/zoe/draw.py`,
`picture.png`, `picture.passes.json`). The checker also accepts `picture.png.passes.json` from
earlier packets. A partial entry is fine: check it with `--city`, and
its win rate covers only the cities it painted. To enter, follow
[SUBMITTING.md](SUBMITTING.md): pack the entry with `tools/calvino_submission.py` and open a pull
request adding one folder under `docs/calvinobench/submissions/`. A maintainer reviews the
pictures and the code, reruns the entry in a sandbox and accepts it by merging. Then the owner
judges, and the board updates.

### Scoring: human and automated Elo

Every vote turns a city's row into pairwise results: the winner beats each other entry on that
row. `python -m atelier.bench.calvino elo KEY.json VOTES...` fits Bradley-Terry strengths to all
the pairs at once, so vote order doesn't matter, and reports them on the Elo scale (mean 1500).
Human and automated judges get separate boards, and the command prints how often each pair of
judges picked the same winner.

A votes file is either a bare `{"zoe": "B", ...}`, which counts as a human named by the file, or
`{"judge": "NAME", "kind": "human" | "auto", "votes": {...}}`. For automated judges, `sheet
--judge-dir DIR` also writes one labelled row (`<city>.jpg`) and one prompt (`<city>.txt`) per
city. Any model that can look at an image answers each prompt with a letter. Automated judges
are cheap and scale. Human votes keep them honest. A judge from the same family as a painter is
a conflict of interest, so the board lists which judges voted.

### What the bench can't police

The rules are an honour system in places. Nothing proves the folder was empty, that the painter
stopped at two revisions, or that `--seed 1` wasn't chosen after trying many seeds. The
provenance check proves the picture came from the code. It can't prove the code came first.
House styles also show through after a few rows, so blind judging is only partly blind.

## What the judge looks for

The judge picks the picture that is better as a picture of that city's feeling, in its medium.
The traps in the packets are the usual ways to lose:

- **A place, not marks.** The city has to read at thumbnail size. Scattered separate marks lose.
- **No greeting card.** Glowing windows, airbrushed gradients, clip-art outlines and storybook
  charm lose.
- **Medium true.** The picture has to show a hand and a material.
- **The idea stays out.** Each city has a conceit. A diagram of the conceit loses to a place
  that carries it.

Figures are hard for every code painter. Most briefs keep people absent, distant or reduced to
dabs.

## Round one (2026-12-10)

| Painter (model) | Run through | Division | Cities | Provenance |
|---|---|---|---|---|
| Fable 5.2 (Anthropic) | Claude Code subagents | studio | 55 painted, 54 judged ([pictures](round-1/entries/fable/)) | 55/55 pass |
| Sol 6.2 (OpenAI) | Codex CLI | text-only | 55 ([pictures](round-1/entries/sol/)) | 55/55 rerun byte-identical (4 crashes fixed by one repair each) |
| Opus 5.5 (Anthropic) | Claude Code subagents | studio | 3 ([pictures](round-1/entries/opus/)) | 3/3 pass |
| Neon High (Google Gemini 4) | Antigravity CLI | text-only | 55, plus v2 of 4 ([pictures](round-1/entries/neon-high/)) | 59/59 rerun byte-identical (9 crashes fixed by one repair each) |
| Fable 5.2, freehand (variant) | Claude Code subagents | text-only, light brief | 7 ([pictures](round-1/entries/fable-freehand/)) | JavaScript canvas pages; see `docs/method/freehand-canvas.md` |

Neon's first five (Zoe, Hypatia, Trude, Procopia, Moriana) came from a revision round with the
lessons Fable got; the next ten (Leonia, Isaura, Despina, Zenobia, Esmeralda, Eudoxia, Laudomia,
Marozia, Theodora, Raissa) used the round-one packet. Procopia, Leonia, Despina and Raissa were
painted from the first version of their briefs, which have since changed. The freehand entries
are a harness variant, judged knowing that: a light, ambitious brief with no traps list, mostly in
JavaScript (Tamara and Valdrada from the light-brief round, Zoe, Hypatia and Procopia at max
effort, Irene and Leonia from the same-packet round). Neon painted the other 40 cities on
2026-12-10, and repainted Procopia, Leonia, Despina and Raissa from their revised briefs
(`<city>-v2.jpg`).
The owner's blind votes on the freehand pairs (74, against each other and the round-one Fable
picture) are in [votes-owner-freehand.json](round-1/votes-owner-freehand.json).

**Unblinded observations.** Claude painted two of the entries and made these observations
across divisions. The blind votes are reported below.

- **Fable** uses more light, more specific near detail and braver colour.
- **Sol** does well in quiet cities such as Olivia and Thekla. Its pictures run calmer and greyer.
- **Everyone struggled** with Zoe, Hypatia, Trude and Procopia. A one-lesson revision round
  improved Fable's Zoe, Trude and Hypatia, but Procopia kept its smiling faces.
- **Neon** joined in a revision round on the five hardest cities, text-only, with the same
  lessons Fable got. It made the best Trude, Moriana and Procopia, and took about 0.2 points of
  a weekly Gemini plan per city.

**Neon against the owner's picks.** Once Neon had all 55, the owner judged it blind against
the picture he had picked in round one for each city (Fable 47, Sol 7, Opus 1; a tie went to
Fable), using the v2 pictures for the four revised briefs
([votes](round-1/votes-owner-neon.json)). Neon won 28, the round-one picks 26, with one tie.
Against Fable it was even, 23 each; against Sol, Neon won 5 of 7; Opus kept Valdrada. Neon's
gains came mostly on the cities everyone had struggled with (Zoe, Hypatia, Procopia, Trude,
Tamara), while Fable held most of its round-one best (Leonia, Eudoxia, Marozia, Zenobia,
Esmeralda, Anastasia, Raissa). Two notes point at a gap in judging: in Fedora the owner picked
Neon's picture while noting it ignored the brief's blue, and in Argia he called Neon's the
better city and Fable's the better art. A judge should say separately whether a picture obeys
the brief and whether it is good.

**First automated board.** Four judges from three model families each voted on all 55
round-one rows ([votes](round-1/), [rows](round-1/rows/)): Opus 5.5 and Sonnet 5.5 (Anthropic),
Sol 6.2 (OpenAI) and Neon High (Google).

| Painter | Pooled | Opus judge | Sonnet judge | Neon judge | Sol judge |
|---|---|---|---|---|---|
| Fable 5.2 | 1622 | 1612 | 1632 | 1716 | 1563 |
| Sol 6.2 | 1431 | 1388 | 1368 | 1554 | 1437 |
| Opus 5.5 (3 cities) | 1448 | 1500 | 1500 | 1230 | 1500 |

Every judge put Fable first, including Sol judging its own painter: it gave Fable 36 cities and
itself 18. Pairs of judges agreed on 35 to 41 of the 55 cities. Opus's rating rests on three
cities and means little. Two Claude judges against one each from the other families still
tilts the pool, and the owner's blind vote is the human board.

**First human board.** The owner judged all 55 rows blind ([votes](round-1/votes-owner.json)):
Fable won 39, Sol 7, Opus 1, and 8 were ties. Opus won Valdrada, and Fable won the other two
cities where Opus appeared, Irene and Moriana.

The archived rows and votes identify picks by letter. The [letter-to-painter key](round-1/key.json)
and all 112 pictures from those rows are published in the [archive](round-1/entries/). Run this from
the repository root to reproduce the human board.

```sh
python -m atelier.bench.calvino elo docs/calvinobench/round-1/key.json docs/calvinobench/round-1/votes-owner.json
```

| Painter | Owner's Elo |
|---|---|
| Fable 5.2 | 1674 |
| Opus 5.5 (3 cities) | 1456 |
| Sol 6.2 | 1370 |

Of the 47 cities the owner didn't call a tie, the Sonnet judge matched 35, Opus and Neon 31
each, and Sol 29. The owner's notes also showed where the bench itself fell short: flat,
graphic media (cyanotype, block print, woodcut, screenprint, mezzotint, knotted carpet) made
the pictures he liked, while media that live on faint tone and physical accident (silverpoint,
graphite, sgraffito, drypoint, fumage, dark-field monotype, fresco) came out as noise in code
from every painter. Round two changes those briefs.

![Sol's Valdrada, Olivia, Moriana and Thekla, shown second in each pair](round-1-sol-wins.jpg)

Lessons the round taught the method:

- **Pin the ledger shape in the packet**, and default `--seed` to 1. Without both, painters wrote
  their own ledger formats and the rerun could not replay them.
- **The Art Institute of Chicago's open API** was the source that worked for public-domain study
  pictures. Other museum and image APIs refused or rate-limited.
- **Text-only and study-folder painters are different entries**, so say which kind each one is.

## Copyright

The briefs paraphrase and quote one short line each. No book text goes into a packet, a study
folder or this repo.

## Provenance of the files

Every picture here is the file its painter's script wrote, and the check is the rerun: the same
script and seed must make it again byte for byte. The files carry no embedded provenance
metadata. Copies shared through Claude's project files carry an Anthropic C2PA manifest added on
export, so they no longer match byte for byte; check against the files in this folder.
