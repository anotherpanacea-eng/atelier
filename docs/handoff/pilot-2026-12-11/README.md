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
edges within 2 px of an edge in the result, after warping the result back onto the design.

| run | type edges within 2 px | same edges shifted 6 px |
|---|---|---|
| small-hours, design | 99.9% | 40.9% |
| small-hours, design + depth | 100% | 42.1% |
| field-guide, design | 84.5% | 34.9% |
| field-guide, design + map | 88.7% | 34.5% |

Re-run 2026-12-12 after review (OpenCV 5.1). All four registered on the whole design: the
generated cloth and paper behind the type matched the flat design too weakly to register on
alone, so these numbers can't rule out type that moved as a whole; the overlays can. The first
run gave 98.4% and 91.5% for the field guide.

Overlays (design type outline in red over the warped result) are in `results/*-overlay.jpg`.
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

    python -m atelier.handoff.layers render docs/handoff/pilot-2026-12-11/small-hours/index.html \
        --out docs/handoff/pilot-2026-12-11/small-hours
    python -m atelier.handoff.layers check docs/handoff/pilot-2026-12-11/small-hours \
        RESULT.jpg --out /tmp/small-hours

The render is pixel-identical on the machine that made it; across machines, font rasterising may
differ slightly. The generations themselves are not reproducible.
