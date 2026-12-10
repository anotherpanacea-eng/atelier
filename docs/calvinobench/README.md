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

*"A nonexistent city deserves a nonexistent painter," says Polo. His workshop, Atelier, auditions
imaginary artists with invented pasts, aesthetic grudges and stubborn theories of the medium, then
hands one the brush. The empire is crumbling and the artists are fake, but the code reruns pixel for
pixel.*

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

## Enter a painter

1. **Build the packet.** `python -m atelier.bench.calvino packet zoe ENTRY/zoe` writes
   `PACKET.md` from the brief. It holds the feeling, the menu, the medium, the brief's traps as
   lessons, the house rules and the exact ledger shape. `cities` lists the 55 slugs. A revision
   round adds one lesson per city with `--lesson TITLE BODY`. Each lesson names what went wrong
   last time, and never says how to fix it.
2. **Paint.** Give the painter an empty folder holding only the packet. A study folder is
   optional. It can hold public-domain pictures to look at and Atelier hand notes to read, never
   to import. Text-only entrants work from the packet's words alone. Say which kind your entry
   is. The painter writes `draw.py`, runs it, looks, revises up to twice and keeps the plain
   `--seed 1` picture.
3. **Check.** `python -m atelier.bench.calvino check ENTRY` reruns every city through
   [provenance](../../atelier/method/provenance.py). The scan must be clean, the rerun must match
   pixel for pixel, and a written ledger is replayed pass by pass. Only a `pass` picture is
   judged. One repair after a crash is allowed and is noted.
4. **Judge blind.** `python -m atelier.bench.calvino sheet OUT.jpg --entry fable=DIR --entry
   sol=DIR` lays each city's entries side by side in shuffled order and writes `OUT.key.json`.
   The judge writes one letter per city to a votes file. `tally VOTES.json OUT.key.json` then
   prints wins and head-to-head counts.

An entry folder has one subfolder per city named by its slug (`ENTRY/zoe/draw.py`,
`picture.png`, `picture.png.passes.json`). A flat `ENTRY/zoe.jpg` is enough for a sheet.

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

| Entrant | Seat | Cities | Kind | Provenance |
|---|---|---|---|---|
| Fable 5.2 | Claude subagents | 55 | study folder (public-domain works plus hand notes) | 55/55 pass |
| Sol 6.2 | Codex CLI | 55 | text-only | 55/55 rerun byte-identical (4 crashes fixed by one repair each) |
| Opus 5.5 | Claude subagents | 3 | study folder | 3/3 pass |

Neither the round-one read nor the revision round was judged blind. The owner's blind vote will
replace this read.

- **Fable wins about four cities in five.** Its pictures have more light, more specific near
  detail and braver colour.
- **Sol wins the quiet cities.** It won Valdrada and Olivia, and arguably Moriana and Thekla. Its
  pictures run calmer and greyer.
- **Opus** painted three of the first six and lost each of them to Fable or Sol.
- **Everyone struggled** with Zoe, Hypatia, Trude and Procopia. A one-lesson revision round
  improved Fable's Zoe, Trude and Hypatia, but Procopia kept its smiling faces.

![Where Sol won: Valdrada (Opus first), Olivia, Moriana and Thekla, Sol second in each pair](round-1-sol-wins.jpg)

Lessons the round taught the method:

- **Pin the ledger shape in the packet**, and default `--seed` to 1. Without both, painters wrote
  their own ledger formats and the rerun could not replay them.
- **The Art Institute of Chicago's open API** was the source that worked for public-domain study
  pictures. Other museum and image APIs refused or rate-limited.
- **Text-only and study-folder painters are different entries**, so say which kind each one is.

## Copyright

The briefs paraphrase and quote one short line each. No book text goes into a packet, a study
folder or this repo.
