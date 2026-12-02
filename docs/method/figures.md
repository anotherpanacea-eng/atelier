# Painting a figure in code, blind (December 2026)

Generic notes from a one-shot bench: seven coding models each wrote one numpy/PIL program for three
nude figure studies in oil, with no tools and no sight of the result (one repair turn if the script
crashed). The three poses were a long reclining figure, a seated figure seen from behind, and a
bather in a coloured room. The pictures and briefs are private and live outside this repo. Model
names are as of the bench date; rerun before trusting the ranking later.

## Which painter, when it can't look

- **Sol 6.2 first.** All three of its pictures read as people, it never crashed, and it was the
  fastest and cheapest per draw. Its bather is the best seed engine the bench made for a figure in
  a room. A follow-up three-round packet trial (study works, owner notes as lessons) showed the
  limit: by round two it wrote a real loaded brush and the whole room turned convincing oil, but
  the figure got no better, and notes on it moved it sideways (stretched legs, light laid on as
  patches). Sol learns a medium fast and holds a room; it is not a figure hand.
- **Neon High when light and atmosphere matter more than anatomy.** Its seated back and its bather
  carried mood and gesture better than a tidier but airbrushed second place. Judge figures as paint
  and atmosphere, not anatomy alone.
- **Not Opus or Fable for a cold figure.** Both built jointed mannequins and spread one embossed
  texture over skin, cloth and wall. They paint well with the packet method, where they look at
  their render and are steered in rounds; asked cold, they fall back on a lay figure.

## Which poses code can carry

Every model handled the bather and every model failed the long reclining figure. Foreshortening a
whole body is out of reach for a painter that can't see what it drew.

- Choose compositions where the room carries the picture: back views, bathers, a figure partly
  hidden by furniture or turned away. Avoid full-length reclining poses and frontal faces.
- When a harder pose is needed, give the painter a way to look at its render and correct it, or
  start it from a check (`atelier/checks/posable_figure.py`, the anatomy plates) to set proportion
  and placement before it paints. Check, never trace.

## Wording the brief

State plainly that the figure is an adult, that the study is artistic and non-explicit, and name
the medium and a painting tradition to aim at. Say nothing that primes the painter against the
body. Across seven models this gave no refusals, no disclaimers and no covering up; cloths and
towels appeared only as props. No extra framing is needed.

## Each model has a texture tic

Under the same brief each model laid its own surface over everything: one an even emboss, one a
halftone-like dot screen, one flat vector cut-outs with confetti strokes. Look for it with the
sheet's close crops: set a crop of skin, one of cloth and one of wall side by side, and ask whether
they read as three materials. A first attempt to measure this from the picture alone (texture
strength, grain and direction per colour passage) did not separate these pictures from the rest on
the bench's contact sheet, so for now it is an eye check. If the painter writes a stroke log,
`python -m atelier.method.monotony` already shows attributes that are the same everywhere.

## Harness tip

5 of 18 first drafts crashed, mostly on array types. One line in the painter preamble saves most
repair turns: "Cast arrays to float32 before OpenCV calls, and don't use bitwise operators on
floats." Keep the one-repair rule.
