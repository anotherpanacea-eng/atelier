# Freehand mode: light briefs and canvas JavaScript

Several of the code paintings the owner admired most were written "freehand": a model wrote one
page of canvas JavaScript with no kit in reach, from a short brief. This note asks why, from a
small controlled A/B, and adds two tools:

- `python -m atelier.method.canvas render index.html --out picture.png` renders a painter's page in
  headless Chromium (network cut off) and saves the canvas at full size. `check` is the page's
  provenance check: a scan for network, image, font and library loads, then a fresh render that must
  match the kept picture pixel for pixel.
- `python -m atelier.method.freehand packet BRIEF.md OUT --lang js|python` writes a **freehand
  packet** from any brief in the `docs/briefs/` shape: medium, feeling, menu, leave-out, a short
  ambition ("one masterpiece... use every pixel") and the house rules. It leaves out the full
  packet's lessons, traps and pass ledger.

Install the browser tools once in a directory outside the painter's working folder. Run the
canvas commands there and pass the painter's page path to `render` and `check`.

```sh
npm install --no-save --no-package-lock playwright
npx playwright install chromium
```

## What was tested (2026-12-10)

Every painter was Fable 5.2, one shot from an empty folder, text only (no study folder), revising
up to twice by looking at its own render. The briefs were Invisible Cities briefs.

1. **Same full packet, language only.** Four cities (Tamara gouache, Irene oil pastel, Valdrada
   mezzotint, Leonia Hudson-style oil). Each got the full CalvinoBench packet twice, once asking for
   `draw.py` and once for a canvas `index.html`. Nothing else changed.
2. **Light brief, both languages.** Two of the cities again with the freehand packet, once per
   language.

All twelve pictures pass their provenance check (`provenance` for Python, `canvas check` for pages).
Rounds 3 and 4 below add 4 and 12 more; all pass except one Python entry whose `sys.path` line,
adding its own folder for its helper modules, is flagged for reading as the check intends.

## Findings

**The language barely matters.** With the packet held fixed, the JavaScript and Python pictures
came out as siblings: the same composition, the same register, similar stroke counts (about 1,100
vs 1,800 strokes for Tamara, 2,700 vs 4,500 for Irene, about 40,000 each for Leonia). Neither
language won the round. Python had the better Leonia and arguably Valdrada; JavaScript the fuller
Irene haze. Left column JavaScript, right column Python:

![Round 1: same packet, JavaScript left, Python right (Tamara, Irene, Leonia)](../freehand/round1-same-packet.jpg)

**The brief matters a lot.** The light brief changed the picture far more than the language did,
in both languages: full-bleed compositions, more invented specific things (a key sign, a walker on
the road, a star on the parapet, a lit room with table and lamp), stronger value design and much
denser marks (Valdrada went from about 7,000 scraper pulls to 65,000 in JavaScript and 143,000 in
Python). Top row is the full packet, bottom row the light brief, JavaScript left in each row:

![Round 2: Tamara, full packet (top) vs light brief (bottom), JavaScript left](../freehand/round2-light-brief.jpg)

![Round 2: Valdrada, full packet JS and Python, then light brief JS and Python](../freehand/round2-valdrada.jpg)

**The cost of the light brief is the traps.** The full packet's traps exist for reasons. The light
Tamara painters drew exactly what that packet warns against: cute legible pictograms (a beer mug,
a hand) and cotton-ball cumulus that tips toward storybook. The light Valdrada pictures are richer
but lose the brief's "nothing happens" stillness. Freehand finds pictures; the full packet keeps
them restrained and medium-true.

## Why the admired pictures were JavaScript

On this evidence, not because of the language. What those runs shared was a light, ambitious brief
(often "one masterpiece, use every pixel"), the model's own tools, and no pass ledger or rule set
to satisfy. JavaScript was simply what those prompts asked for. Canvas does make some things cheap
(antialiased paths, clip-to-polygon for cutting in planes, alpha compositing, a quick browser
preview, a shareable page), and the earlier admired pages lean on those: their flat-brush "pull" is
about thirty lines of bristle paths clipped to a plane, and the rest of the page is planning the
town. Python painters build the same thing from numpy stamps with a little more code.

## Do passes undermine freehand? (round 3)

Two tests, Fable 5.2 at default effort.

**Born in passes.** The light brief plus one paragraph asking for the medium's passes (a plan,
then each step as its own seeded function), Tamara and Valdrada in JavaScript. The pictures stayed
freehand in ambition: the passes Tamara found a new composition (a gate and a raking shadow down a
road) and laid twice the strokes; the passes Valdrada was murkier and flatter than the light one.
One painter each, so call it a wash: asking for passes did not tame the light brief.

![Light brief without passes (left) and with passes (right): Tamara, then Valdrada](../freehand/passes-born.jpg)

**Revising a freehand page.** One owner-style note ("clouds read as cotton balls, signs as cute app
icons; weather the signs, tear the clouds, keep the rest") on the light JavaScript Tamara, which
drew everything from one random stream. One painter revised freely; the other first converted
the page into passes, then redid only the cloud and sign passes. Both answered the note about
equally well. The free reviser kept the rest of the picture by leaving the old cloud and sign code
running unseen so the random stream stayed in step, and only 27% of pixels moved (1% of the land).
Converting to passes rerolled the whole surface (82% of pixels changed before any fix), keeping the
design and losing the exact marks.

![Before, free revision, revision in passes](../freehand/revision-free-vs-passes.jpg)

So: **passes pay when a picture is born in them**, and cost little there. **Retrofitting passes onto
a finished freehand page costs its marks**; for a one-off fix, a careful free revision that keeps
the random stream in step does as well.

## Fable at max effort (round 4)

Three of the hardest cities (Zoe, Hypatia, Procopia), each four ways: full or light packet, JS or
Python. Each painter took 45 to 75 minutes. Rows are full packet then light brief; columns JS then
Python.

![Zoe at max effort](../freehand/max-zoe.jpg)
![Hypatia at max effort](../freehand/max-hypatia.jpg)
![Procopia at max effort](../freehand/max-procopia.jpg)

The same pattern held. Language made no steady difference; the light brief made the pictures fuller
(Zoe's roofs massed into a town rather than scattered tents; Hypatia's garden and reflection far
richer). It also pushed Hypatia toward smooth, illustrative blossoms that the full packet's "not a
greeting card" lesson exists to stop. Procopia stays hard in every cell: its brief asks for round
smiling faces, and every painter drew exactly that.

Against round one's default-effort Fable on the same full packet (left of each pair), max effort is
cleaner and more resolved but not a different picture:

![Default effort (left of each pair) vs max effort (right), full packet](../freehand/default-vs-max.jpg)

## How to use it

- **Exploring a brief:** run freehand first, in whichever language the painter likes. Canvas
  JavaScript is a fine default because the page doubles as a viewable artifact.
- **Freehand is the default, traps come after.** Start from `freehand packet` (the light brief).
  Once the first picture exists, give the same painter `freehand revise BRIEF.md OUT`: the
  brief's traps as revision notes, fixed in place only where the picture fell into one. The full
  packet stays for pictures that must be restrained and medium-true from the first mark.
- **If you expect to revise, ask for passes up front.** The light brief plus the passes paragraph
  keeps the freehand ambition and makes later fixes one pass at a time. Don't convert a finished
  freehand page to passes for a small fix; revise it in place and keep its random stream in step.
- **Max effort** is for a picture you mean to keep, not for exploring: it cleans up a picture more
  than it changes it.
- **CalvinoBench:** a freehand entry is a harness variant. Say so in the entry ("freehand, js") so
  it is judged against full-packet entries knowingly.

## The owner's blind vote

The blind pairwise comparison included pictures from the four rounds, the Tamara revisions,
and CalvinoBench baselines. The owner judged 74 same-city pairs (3 ties). The rankings use
Bradley–Terry estimates:

- **Brief:** the light brief won 8 of the 10 pairs that differed only in the brief, and a light
  version ranked first in every city that had one (max-effort Python in Zoe, Hypatia and
  Procopia; Python in Valdrada).
- **Language:** even. Python won 6 of 11 language-only pairs, JavaScript 5.
- **Effort:** max effort on the full packet lost to the default-effort CalvinoBench picture in
  Hypatia and Procopia. Effort buys polish, not taste.
- **Revision:** the two revisions of the light JavaScript Tamara tied for first in Tamara, above
  the unrevised page.

## Caveats

One painter per cell and one judge; treat it as a direction, not a result. A
page reproduces pixel for pixel on the same machine and Chromium build; canvas antialiasing can
differ between builds, so compare across machines by eye.
