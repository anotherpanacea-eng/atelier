# Route: design handoff (code design, image-model finish)

For a picture made by two models with two jobs. A coding model makes a precise flat design in
HTML/CSS and SVG: layout, type, shapes and colour, split into named depth layers. An image model
(Nano Banana 3 in the pilot) turns that design into a physical object in a scene: depth, material
and light. The coding model owns every letter and every position; the image model owns what the
design is made of and how light falls on it.

This is not a plate. The [plate route](plate.md) makes every mark in code; here the final pixels
come from an image model, and the picture says so (see Labelling). It is also the reverse of the
[reference-image route](reference-image.md), where a generated image is something the owner looks
at before a code painter starts.

## Steps

1. **Design.** Write one `index.html` with a `<div id="page">` at the design's size and one
   `<section class="layer" data-layer="NAME" data-depth="N">` per layer, each covering the page.
   List them back to front; depth 0 is the back, and the ground belongs in it (leave `html`,
   `body` and `#page` transparent). Put each material in its own layer (paper, foil, cut card,
   ink), since the layer is what you will name in the prompt. Fonts and pictures load from the
   page's folder and the shared [docs/handoff/fonts](../handoff/fonts/OFL.txt) folder (licences
   there); add another folder with `--allow DIR`. The render refuses the network and any other
   file, and fails with a list if the page asked for one or a font did not load, so a design in a
   substitute typeface never reaches the paid model.
2. **Render the layers.**
   `python -m atelier.handoff.layers render index.html --out DIR` checks the layer contract and writes `design.png`, one
   transparent PNG per layer, a grey `depth.png` (back dark, front light) and a `layers.jpg` sheet.
   Look at the design here, before any credits are spent: the image model copies flaws faithfully.
3. **Write the handoff prompt.** Say the design is final; name the object and the scene; name each
   layer back to front with its material; give one light; quote every line of type; end with
   "change only material, depth and light". Read the model's own prompting guide first (the ElevenLabs connector serves one per model).
   Spend credits only within the scope the owner set ([image-api-workflow](../../skills/image-api-workflow/SKILL.md)).
4. **Generate.** One take per arm while trying a new design. Set the aspect ratio to the design's,
   or to the scene's when the camera moves. A map (`depth.png`) is optional: in the pilot it made
   no visible difference when the prompt already named the layers.
5. **Check.** `python -m atelier.handoff.layers check DIR result.jpg --out PREFIX` warps the result
   back onto the design with one perspective transform and reports the share of the front layer's
   edges (usually the type) that land within 2 px of an edge in the result (edge agreement after
   registration), beside the same edges shifted 6 px for comparison. It registers on what lies
   behind the type when that holds; otherwise on the whole design, with a warning. Either way it
   scores each back layer's visible outline under the same transform, so a type layer moved as a
   whole fails on one side, and it lists any back layer the result barely shows (a blind deboss
   in flat light, a dropped layer) as unverified. It refuses a transform resting on too few matches (another design, an
   unrelated picture), and records the measured file's size and sha256: measure the file the model
   returned, since a reduced copy scores lower. It also writes an overlay with the design's type
   outline in red and back-layer outlines in cyan. Needs `pip install .[handoff]`. Then look at detail crops at 2x: the number says where the type is, the crops say whether
   it is still the same type.

## Labelling

Every published picture from this route names both models and the image model's version, for
example "design and type by Claude (HTML/SVG); material and light by Nano Banana 3". Nano Banana
output carries Google's SynthID watermark; keep it. Keep the design page beside the result so
anyone can see which part was drawn and which was generated.

## Pilot, 2026-12-11

Two designs, two arms each, Nano Banana 3 at 2K, 1,068 ElevenLabs credits. Files, prompts and
measurements: [docs/handoff/pilot-2026-12-11](../handoff/pilot-2026-12-11/README.md).

- **Layout and type survived.** After one perspective transform, 91.5 to 100% of the type's edges
  sit within 2 px of an edge in the 2K results (the 6 px shifted comparison gives 39 to 42%), and
  the back layers' outlines (84 to 97% within 6 px) show the type did not move against them; including the three-quarter view of
  the book, where the model had to put the whole cover in perspective. At 2x the glyphs are the
  same faces with the same tracking; small type (24 px letterspaced capitals) held.
- **Material and light are the model's real contribution**: paper fibre, cut edges, shadows
  between layers, cloth weave, deboss grooves and foil that catches light on some strokes.
- **Where it drifted.** It added things the
  prompt did not ask for: a wooden frame in one shadow-box run, a navy mat in the other. The depth
  map did not visibly help either design.
- **Risk to watch.** The finish tends toward clean product photography. That suits a mockup; for a
  picture the owner wants to love, name an imperfect light and a worn material in the prompt.
