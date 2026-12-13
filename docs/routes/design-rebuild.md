# Route: design rebuild (image-model design, code print file)

The reverse of the [design-handoff route](design-handoff.md). An image model (Nano Banana 3 in
the pilot) invents a flat design: the drawing, the composition, often the lettering. A coding
model turns it into a print file: a fixed set of spot inks, one vector layer per ink, and type
that is either reset in real fonts or traced from the generated letters.

Use it when the picture is the part you cannot write in code (a character, a carved woodblock
scene) and the job ends at a screen printer, a sticker cutter or an embroidery digitiser, which
all need flat colour and clean edges rather than a JPEG with texture and a mockup around it.

## Which tool does what

| Job | Code | Image model |
|---|---|---|
| Exact words, letterforms, spacing | yes | usually right at 2K, but not guaranteed |
| Layout, alignment, sizes in units | yes | approximate |
| Flat shapes, badges, rules, separations | yes | yes, with drift |
| A drawn character, an illustration, a carved or inked hand | weak | yes |
| Material and light (thread, ink in canvas, paper, desk) | no | yes |

So write each prompt for the tool's strength. For an image model that designs, ask for a
named print idiom with a fixed ink count ("three flat inks on a navy shirt, 1950s linocut,
slight misregistration, no gradients, no glow"), quote every word of lettering line by line, and
say "no other text". Expect it to add a mockup (a shirt, a sticker on card) when the word "shirt"
or "sticker" is in the prompt; the rebuild strips that.

## Steps

1. **Generate one take** of the design with the ink count named. Spend credits only within the
   scope the owner set ([image-api-workflow](../../skills/image-api-workflow/SKILL.md)).
2. **Crop to the design.** If the model put it on a garment or a card, mask the mockup out to a
   flat ground first (an ellipse or box mask is enough for a badge).
3. **Separate.** `python -m atelier.rebuild.separate design.jpg K OUT` finds K inks (ground
   included, largest area first), smooths the label map and traces each ink with potrace.
   Pick K as the inks you asked for plus the ground; one extra ink catches a shade the model
   added (grey hatching, a darker outline). Look at `inks.json` and the stacked `art.svg`.
4. **Decide the type.** Two ways, and the pilot needed both:
   - *Reset in code* when the lettering is a plain face you can match (condensed sans,
     slab capitals): knock the lettering out with `--knock x0,y0,x1,y1` and set it again on top
     of `art.svg`, fitted to the same block. Use `--keep` for inks that must survive inside the
     box (a die-cut border, a shadow).
   - *Trace it* when the generated lettering has a hand you cannot match with an open font
     (brush scripts, wood type with spurs): leave the box out and let potrace carry the letters
     as one more ink. Check the spelling at 2x first.
5. **Compare at 1:1.** Put the generated design and the rebuild side by side on detail crops
   (type, the finest hatching). The rebuild should lose texture and keep every shape.

## Pilot, 2026-12-13

Three designs by Nano Banana 3 at 2K through the ElevenLabs connector (one take each, 153
credits each), rebuilt here; four code designs finished by Nano Banana 3 through the Gemini API
in the other direction ([design-handoff](design-handoff.md)).

- **Separation holds the drawing.** A linocut illustration separated into 5 inks reads the same
  at full size; a badge flattened off a shirt mockup became 5 inks, and the drawn jeans dropped
  to the shirt colour as a printer would plan it.
- **Reset type is not always better.** A condensed-sans block reset cleanly. A two-line sticker
  whose second line was a generated brush script lost its life when reset in an open script
  font; the traced version kept the generated hand and was the better print file.
- **The other direction kept the type.** Code-made lettering passed through Nano Banana 3 with
  98.7 to 100% of type edges within 2 px for an embroidered patch, a sticker where the model drew
  the character around fixed type, and a marked-up typed page (the 6 px shifted comparison was 16
  to 76%; read high values with the crops, since thread and cloth have edges everywhere). A tote
  bag scene scored 58% against 33% because the scene changed the scale; the crops read clean.
- **Asked-for material does not always arrive.** Asked to make a page look typed and pencilled,
  the model kept the digital fonts and only added paper and a desk.
