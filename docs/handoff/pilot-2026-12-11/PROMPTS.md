# Pilot prompts and ledger (2026-12-11)

Model: Google Nano Banana 3 (`gemini-nano-banana-3`) through the ElevenLabs creative connector.
Settings for all four: resolution 2K, thinking high, background opaque, one take each.
Reference images: the design (`design.png`), plus the depth or layer map (`depth.png`) in the
second arm of each design. Cost: 1,068 ElevenLabs credits in all (229 for each design-only run,
305 for each run with a map); the connector priced the four at about 19 US cents.

| run | inputs | aspect | output |
|---|---|---|---|
| small-hours, design | design | 3:4 | 1752 x 2336 |
| small-hours, design + depth | design, depth map | 3:4 | 1752 x 2336 |
| field-guide, design | design | 4:5 | 1817 x 2272 |
| field-guide, design + map | design, layer map | 4:5 | 1817 x 2272 |

The connector listed the field-guide map run's references with the map first and the design
second, the reverse of the order the prompt names them. It made no visible difference.

## small-hours, design only

> The attached image is a finished flat poster design. Its layout, every letter, the typefaces,
> sizes, spacing and colours are final.
>
> Make this exact design into a real physical object: a cut-paper shadow box, photographed
> straight on so the box fills the frame and every element sits where it sits in the design. The
> box has five stacked layers, back to front: (1) the cream paper with its thin navy border, (2)
> the orange moon, (3) the grey-blue hills, (4) the navy rooftops with their small lit windows, (5)
> the type. Each layer is cut from a different matte paper and mounted on spacers a few
> millimetres in front of the one behind it. A small warm lamp lights the box from the upper left,
> so each layer casts a soft, narrow shadow onto the layer behind it and paper edges catch a thin
> line of light. The moon paper shows a faint fibre. The window shapes are cut through the rooftop
> layer and glow warm from a light behind. The type is cut from thin navy card (title and italic
> line) and cream card (the bottom rule and the three bottom lines) and floats in front, casting
> thin shadows.
>
> Keep every word and letterform exactly as in the design, same font, size and position: "Small
> Hours", "music for clocks, tides & lamps", "FRIDAY 14 FEBRUARY", "9 PM", "THE GLASS HOUSE".
> Change only material, depth and light. Do not change the input aspect ratio.

The depth arm opened with "Using the attached references: Reference 1 is a finished flat poster
design ... Reference 2 is a depth map of the same design, pixel for pixel: darker grey is farther
back, lighter grey is nearer. It marks five stacked layers ...", said "Stack the layers exactly as
the depth map says", and added "Do not draw the depth map itself; use it only for stacking."

## field-guide, design only

> The attached image is the finished front-cover design of a book. Its layout, every letter, the
> typefaces, sizes, letterspacing and colours are final.
>
> Make it a real cloth-bound hardcover and photograph it. The cover is deep green book cloth with
> a visible fine weave. It has three treatments: the cloud and rain pattern and the double border
> are blind-debossed (pressed into the cloth, no ink, the same green, visible only as shallow
> grooves); the weather-vane ornament and all the type are stamped in gold foil, pressed slightly
> into the cloth. The book lies on a pale oak table, seen from a three-quarter angle above, the
> whole book in frame with a little of its spine and page edges showing. Soft morning light comes
> from a window at the left, low enough that the debossed grooves show by their shadowed edges and
> the foil catches a bright highlight along some strokes while others stay darker gold.
>
> Keep every word and letterform exactly as in the design, same font, size, spacing and position
> on the cover: "A FIELD GUIDE", "to the", "Weather", "kept by the Rooftop Observers", "VOLUME II
> · WINDS & RAIN", and the letters N, E, S, W around the vane. Only the cover's perspective
> changes; the design on it does not.

The map arm described reference 2 as "a layer map of the same cover, pixel for pixel. Darkest is
the bare book cloth; the next grey is the blind-debossed pattern and double border; the lighter
grey is the gold-foil weather-vane ornament; the lightest is the gold-foil type", and said "Use
the layer map to decide each treatment".
