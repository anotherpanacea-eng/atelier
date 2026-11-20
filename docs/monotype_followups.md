# Monotype follow-ups

Six fixes and options for `atelier.kit.mediums.scene_monotype`, found by printing test plates. The
spec is [specs/monotype-followups.md](specs/monotype-followups.md). The medium itself is described
in [monotype.md](monotype.md).

```python
from atelier.kit.mediums.scene_monotype import render_monotype

rgb = render_monotype(scene, "monotype", seed=1, accent=("drape", (176, 34, 30)), accent_mode="tint")
rgb = render_monotype(scene, "monotype", seed=1, skin_parts=("hand", "arm"))
rgb = render_monotype(scene, "monotype", seed=1, ghost=True)
rgb = render_monotype(scene, "monotype", seed=1, second_wipe=(scene_at_second_position, "door", .5))
rgb = render_monotype(scene, "monotype", seed=1, openings="window")
```

## What changed

1. **Tint after printing.** `accent_mode="tint"` prints the plate exactly as without an accent,
   then brushes the colour over the printed part. The tint covers most of the black under it
   (`tint_cover=.78`) and lets the print's modelling show through. Its edge is a smooth contour
   that strays about a pixel either side of the part (`tint_wander`), pigment gathers a little
   at the edge, the loading is uneven, and paper grain shows in it. With `mirror=True` it
   follows the reversed part. The default, `"poupee"`, is the second ink laid in the plate as
   before.
2. **Scratches.** The stick never scratches across the accent part, and it leaves small lights
   alone (marks that extend less than `scratch_min_len=18` px at the 580 px reference width; a
   rim or a curve is long however thin). A scratch is drawn only along its clear runs, each
   tapered at its ends. Runs between marks shorter than `scratch_min_len` are dropped; the
   accent part only splits a scratch, so it changes nothing away from the part. Scratches are still
   chosen in the same order from the same random stream, so nothing else on the plate moves.
   The mark filter and the length limit are for the monotype's stick only. The mezzotint's
   burnisher point is meant to polish short fine lights (a rim, ripples), so it only keeps off
   the accent.
3. **Finger whorls only on skin.** `skin_parts` takes a part prefix or prefixes. Finger lifts on
   those parts carry whorl ridges. Elsewhere a lift is a plain soft oval of the same average
   strength, with its rim of pushed ink. With nothing tagged, no lift has ridges.
4. **Ghost and second wipe.** `ghost=True` prints the second pull from the plate: the film the
   first pull left (`ghost_left=.4` of it), so it is lighter and splits more in the middle values.
   What the ghost picks up follows the deposit left in each place, with a threshold: a film thinner
   than half of `ghost_floor` (default .26 of a full charge) drops out entirely, films near the floor
   print only in scattered grains, and heavier deposits print
   broken and grainy in the paper's tooth (`ghost_break`, default .6; 0 prints them smooth). So the
   second pull shows what the first one took away, not a paler copy of it.
   `second_wipe=(other_scene, part, strength)` wipes the plate again toward the part's lights in
   a second Scene where it has moved. The second wipe stays inside the part's pixels at that
   second position, lifts `strength` of the ink still between the plate and that light, and
   uses its own random generator. The rest of the print is unchanged.
5. **Velvet mezzotint ground.** The rocker's tooth pitch now grows with the square root of the
   size (`rocker_scale=.5`), so a large plate keeps a fine grain. The rocked texture is mostly a
   dense random field of soft pits, with a trace of the rocker's direction, instead of seven
   interfering passes, so it has no weave. The paper's grain no longer leaves light specks: under
   the press the paper is driven into the burr (`velvet=.9`). The rocker amplitude is .26 (was .32).
6. **Bright openings.** Light above paper white (`white=100` L\*, an emitter or a blown-out window
   or corridor) and any parts named in `openings` no longer set the tone scale. When such light
   holds the top of the range, the scale is taken from the rest of the plate. That top lands at
   `open_top=.92`, and the opening rolls off from there toward bare paper, keeping a gradation.
   Without such light the tone map is unchanged, bit for bit. `stats["opening"]` says whether it
   applied.

## Default prints that change

- **Monotype**: pixels near finger lifts (no whorls unless tagged), and near scratches that
  crossed an accent part or small marks or were shorter than 18 px (cut). Scenes with light above
  L\* 100 get the new tone scale. On the two lamp scenes at 580 x 435, about 3.5 % and 3.2 % of
  pixels change, all at finger spots and dropped scratches (most of their scratches were ticks a
  few pixels long). Neither scene has light above paper white.
- **Mezzotint**: every print changes (the ground model, item 5). The plan is the same.
- With an accent in either mode, scratches inside the accent part are cut back (only near it).

`docs/monotype_comparison.png` is regenerated with these defaults.

## Comparison sheet

`py -3.12 -m atelier.kit.harness.compare_monotype_followups --out out/monotype_followups` writes
the sheet into `--out`; [monotype_followups.png](monotype_followups.png) here is a copy. It has
no text. Rows, top to bottom, each before then after:

1. The draped cloth enlarged six times: a la poupee, then the tint brushed on after printing.
2. A row of small bright marks on the floor, enlarged: the stick scratching them, then leaving them.
3. Small lights on a dark table and the fingertips of a hand, enlarged: whorls on every finger
   lift, then only on the hand.
4. The lamp still life: the first pull, then the ghost pull.
5. The standing lamp, enlarged: wiped once, then wiped again at a second position (caught moving).
6. The lamp interior's mezzotint at 1600 x 1200, cropped 1:1: the full ground before and after,
   then the half-tones before and after.
7. The lamp interior with a window brighter than paper: the window setting the scale (the room
   goes to mud), then the room setting it with the window rolled off.

![Before and after for each follow-up](monotype_followups.png)

## Limits

- Openings are found only by lightness above paper white, or by name. A window drawn at, say,
  L\* 95 in a dark room still sets the scale unless it is named in `openings`.
- The second wipe needs the caller to build the second Scene (the part at its second position).
- The tint is one flat colour with a brushed edge. There is no stencil cut or plate registration.
