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
edges within 2 px of an edge in the result, after warping the result back onto the design, with
the design's back edges scored under the same transform.

The score depends on the resolution of the file measured, so both are given. The originals are
the 2K files the model returned (not in the repo; their size and sha256 are in `check.json`). The
committed copies in `results/` are reduced JPEGs (about 0.6x) that anyone can re-measure.

| run | file | type edges within 2 px | same edges shifted 6 px | back edges within 2 / 6 px |
|---|---|---|---|---|
| small-hours, design | original 1752x2336 | 99.9% | 41.5% | 36% / 94% |
| | copy 1050x1400 | 99.9% | 40.9% | 37% / 89% |
| small-hours, design + depth | original 1752x2336 | 100% | 42.2% | 49% / 61% |
| | copy 1050x1400 | 100% | 42.1% | 47% / 56% |
| field-guide, design | original 1817x2272 | 98.4% | 41.7% | 98% / 100% |
| | copy 1120x1400 | 84.5% | 34.9% | 75% / 100% |
| field-guide, design + map | original 1817x2272 | 91.5% | 39.5% | 94% / 100% |
| | copy 1120x1400 | 88.7% | 34.5% | 86% / 100% |

An earlier version of this page blamed the drop from 98.4% to 84.5% on a re-run after review; a
second review found the cause: the first run measured the 2K originals and the re-run measured
the reduced copies. Small type loses edges when the file is shrunk.

All eight registered on the whole design: the generated cloth and paper behind the type matched
the flat design too weakly to register on alone. The back-edge scores are the check on that. In
the book, back edges (border, debossed clouds) land within 6 px everywhere, so the type did not
move as a whole. In the shadow box they score lower for real reasons: the model replaced the thin
navy border with a mat and frame (the top border scores zero), and each paper layer on its spacer
sits a few px from the flat design's edge, into its shadow. At 2 px that reads as a miss.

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
  (An earlier note said the book runs drew the vane's shaft through N and S; the detail crop shows
  the break around S kept, so that note is withdrawn.)
- The depth or layer map made no visible difference here; naming the layers in the prompt did the
  work. It may matter for designs whose stacking is not obvious from colour.
- The look leans toward polished product photography. Good for a mockup; for a picture, ask for a
  less perfect light and a worn surface.

## Reproduce

`check` needs only `design.png`, `layers.json` and the front layer's PNG, which are kept here
(`small-hours/layer-4.png`, `field-guide/layer-3.png`), so the committed copies re-measure
without a render:

    pip install .[handoff]
    python -m atelier.handoff.layers check docs/handoff/pilot-2026-12-11/field-guide \
        docs/handoff/pilot-2026-12-11/results/field-guide-nb3-design.jpg --out /tmp/fg

To render the layers again, render into a scratch folder, not this one:

    python -m atelier.handoff.layers render docs/handoff/pilot-2026-12-11/small-hours/index.html \
        --out /tmp/small-hours

The render is pixel-identical on the machine that made it (checked again 2026-12-15: same
`design.png`, `depth.png` and `layers.json`); across machines, font rasterising may differ
slightly. The generations themselves are not reproducible.
