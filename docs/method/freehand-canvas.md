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

## What was tested (2026-12-10)

Every painter was Fable 5.2, one shot from an empty folder, text only (no study folder), revising
up to twice by looking at its own render. The briefs were Invisible Cities briefs.

1. **Same full packet, language only.** Four cities (Tamara gouache, Irene oil pastel, Valdrada
   mezzotint, Leonia Hudson-style oil). Each got the full CalvinoBench packet twice, once asking for
   `draw.py` and once for a canvas `index.html`. Nothing else changed.
2. **Light brief, both languages.** Two of the cities again with the freehand packet, once per
   language.

All twelve pictures pass their provenance check (`provenance` for Python, `canvas check` for pages).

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

## How to use it

- **Exploring a brief:** run freehand first, in whichever language the painter likes. Canvas
  JavaScript is a fine default because the page doubles as a viewable artifact.
- **Then tighten:** carry the picture you like into the full packet, or add the traps as lessons
  one at a time when a freehand picture falls into one.
- **CalvinoBench:** a freehand entry is a harness variant. Say so in the entry ("freehand, js") so
  it is judged against full-packet entries knowingly.

## Caveats

One painter per cell and the read above is not blind; treat it as a direction, not a result. A
page reproduces pixel for pixel on the same machine and Chromium build; canvas antialiasing can
differ between builds, so compare across machines by eye.
