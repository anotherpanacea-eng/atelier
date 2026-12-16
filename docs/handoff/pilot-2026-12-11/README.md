# Design handoff pilot, 2026-12-11

Two original designs, each made in HTML/CSS and SVG as named depth layers, then handed to Nano
Banana 3 to become a physical object in light. Route: [design handoff](../../routes/design-handoff.md).
Prompts, settings and cost: [PROMPTS.md](PROMPTS.md). Pictures in `results/` were finished by Nano
Banana 3 (Google, via ElevenLabs) from designs by Claude; they carry Google's SynthID watermark.

| design | object | layers (back to front) |
|---|---|---|
| [small-hours](small-hours/index.html) | cut-paper shadow box, straight on | paper, moon, far hills, near roofs, type |
| [field-guide](field-guide/index.html) | cloth hardcover on a table, three-quarter view | cloth, blind deboss, foil ornament, foil type |

Each design was run twice: with the design alone (the prompt names the layers in words) and with
the design plus its depth or layer map.

## Stages

![small-hours stages](results/stages-small-hours.jpg)

![field-guide stages](results/stages-field-guide.jpg)

## Did the type survive?

`python -m atelier.handoff.layers check` ([check.json](results/check.json)): share of the type's
edges within 2 px of an edge in the result, after warping the result back onto the design. Each
back layer's visible outline is scored under the same transform, at 2 and 6 px, so type that moved
as a whole against the layers behind it would show there.

The score depends on the resolution of the file measured. The originals are the 2K files the model
returned (not in the repo; size and sha256 in `check.json`); the copies in `results/` are reduced
JPEGs that anyone can re-measure.

| run | file | type within 2 px | type shifted 6 px | back layers within 6 px |
|---|---|---|---|---|
| small-hours, design | original 1752x2336 | 99.9% | 41.5% | paper border 99%, moon 97%, hills 95%, roofs 75% |
| | copy 1050x1400 | 99.9% | 40.9% | paper border 91%, moon 96%, hills 94%, roofs 74% |
| small-hours, design + depth | original | 100% | 42.2% | paper border 27% (unverified), moon 96%, hills 87%, roofs 93% |
| | copy | 100% | 42.1% | paper border 17% (unverified), moon 96%, hills 88%, roofs 92% |
| field-guide, design | original 1817x2272 | 98.4% | 41.7% | deboss 89%, ornament 100% |
| | copy 1120x1400 | 84.5% | 34.9% | deboss 85%, ornament 100% |
| field-guide, design + map | original | 91.5% | 39.5% | deboss 84%, ornament 100% |
| | copy | 88.7% | 34.5% | deboss 72%, ornament 100% |

Small type loses edges when the file is shrunk, so measure the file the model returned. All eight
registered on the whole design (the generated paper and cloth matched the flat design too weakly to
register on alone); the back-layer scores are what show the type stayed in place over the layers
behind it. At 2 px the cut-paper layers score lower than at 6 px (roofs 45%, deboss 56%): each layer
on its spacer, and each groove, sits a few px off the flat design's edge, into its shadow. In the
second shadow box the model swapped the thin navy border for a wooden frame, so the paper layer's
border is gone and the check lists it as unverified; the moon, hills and roofs still place the type.

Overlays of the originals (design type outline in red, back edges in cyan, over the warped
result) are in `results/*-overlay.jpg`.
Detail crops at 2x, design above and result below:

![small-hours detail](results/detail-small-hours.jpg)

![field-guide detail](results/detail-field-guide.jpg)

## Verdict

- Layout and type came through almost to the pixel, small letterspaced capitals included, even
  when the camera moved to a three-quarter view. The faces, weights and tracking are the design's.
- The image model added what code is weakest at: paper fibre and cut edges, layered shadows, cloth
  weave, deboss read by raking light, foil that catches light on some strokes and not others.
- It made small unasked changes: the two shadow-box runs gained a navy mat and a wooden frame.
- The depth or layer map made no visible difference here; naming the layers in the prompt did the
  work. It may matter for designs whose stacking is not obvious from colour.
- The look leans toward polished product photography. Good for a mockup; for a picture, ask for a
  less perfect light and a worn surface.

## Reproduce

`check` needs `design.png`, `layers.json` and the layer PNGs, which are kept here, so the
committed copies re-measure without a render:

    pip install .[handoff]
    python -m atelier.handoff.layers check docs/handoff/pilot-2026-12-11/field-guide \
        docs/handoff/pilot-2026-12-11/results/field-guide-nb3-design.jpg --out /tmp/fg

To render the layers again, render into a scratch folder, not this one:

    python -m atelier.handoff.layers render docs/handoff/pilot-2026-12-11/small-hours/index.html \
        --out /tmp/small-hours

The render is pixel-identical on the machine that made it (checked again 2026-12-15: same
`design.png`, `depth.png` and `layers.json`); across machines, font rasterising may differ
slightly. The generations themselves are not reproducible.
