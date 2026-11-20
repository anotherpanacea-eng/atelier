# Monotype follow-ups

Test plates printed with `scene_monotype` showed six faults that a parameter change cannot fix.
This slice fixes them in the medium itself and adds three options. It builds on the monotype
medium (draft PR #19) and changes only `atelier/kit/mediums/scene_monotype.py`, its docs and tests.

## Goal

1. **Tint after printing.** An accent can be laid on the dry print by hand (a brushed tint over
   the printed part), not only a la poupee in the plate.
2. **Scratches.** The stick never scratches across the accent part, or across small compact
   lights (a cluster of small marks such as prints or dabs). It keeps to long, thin lights.
3. **Finger whorls only on skin.** Whorl ridges print only on parts the caller tags as skin.
   With nothing tagged there are no whorls. The finger lifts themselves stay.
4. **Ghost and second wipe.** A ghost print (a second, lighter pull from the same plate) and a
   second wipe of a moving object at a second position, blended in at partial pressure.
5. **Velvet mezzotint ground.** At 1600 px the full rocked ground prints as deep, even velvet,
   with the pitted grain only in the half-tones. No salt-and-pepper specks in the full ground.
6. **Bright openings.** A bright opening (a window, a lit corridor) no longer sets the tone scale
   for the whole plate. The rest keeps its mid-tones.

## API

`render_monotype(scene, preset="monotype", seed=1, paper=PAPER, ink=INK, accent=None, *,
accent_mode="poupee", skin_parts=(), openings=(), second_wipe=None, ghost=False, stats=None,
**overrides)`

- `accent_mode`: `"poupee"` (default, unchanged) or `"tint"`. With `"tint"` the plate is wiped
  and printed exactly as without an accent, then the colour is brushed over the printed part. It
  covers most of the black (`tint_cover`, default .78) and lets the print's modelling show
  through. Its edge is a smooth contour that wanders about a pixel either side of the part
  (`tint_wander`), and pigment gathers slightly at the edge. Paper grain shows through it. It
  uses its own random generator. With `mirror=True` it follows the reversed part on the sheet.
- `skin_parts`: a part prefix or a sequence of prefixes. Finger lifts that land on those parts
  carry whorl ridges; anywhere else a lift is a plain soft oval with its rim.
- `openings`: a part prefix or prefixes of bright openings that must not set the tone scale.
- `second_wipe`: `(other_scene, part_prefix, strength)`. `other_scene` is the same Scene with the
  moving object at its second position, at the same size. After the plan, the plate is wiped
  again toward the second position's lights, inside that part's pixels in `other_scene`, by
  `strength` (0..1) of the remaining difference. A wrong size, a missing part or a strength
  outside 0..1 raises ValueError before any work. Only ink is removed. The wipe uses the
  process's broad tool (rag for monotype, scraper for mezzotint) along the second Scene's form.
- `ghost=True` prints the ghost: the film left on the plate after the first pull
  (`ghost_left`, default .4 of it), pressed again. It is lighter overall and breaks up more in
  the middle values (reticulation and blot are raised by half). The share it picks up is a
  nonlinear threshold on the deposit left in each place (its own seeded generator): below
  `ghost_floor` (.26 of a full charge) the threshold, jittered by the tooth, is mostly unmet, and below
  half the floor nothing prints at all; above it the ink comes up in soft grains
  set by a tooth noise, `ghost_break` (.6) controlling how broken they are.

New `Preset` fields: `tint_cover=.78`, `tint_wander=1.0` (px at reference width), `ghost_left=.4`, `ghost_floor=.26`, `ghost_break=.6`,
`scratch_min_len=18.0` (px at reference width), `white=100.0`, `open_top=.92`,
`rocker_scale=1.0` and `velvet=0.0`. The mezzotint preset sets `rocker_scale=.5`, `velvet=.9`
and `rocker=.26` (item 5).

## Design

- **Scratches.** Seeds and paths are chosen exactly as before, so the random stream is unchanged.
  The thin lights are labelled into components. A component shorter than `scratch_min_len`
  (its extent along its main axis, from its second moments) is a small mark. An aspect-ratio
  test was tried and dropped: it marked glass rims and curved highlights, which are thin but
  round. The small marks and the accent part, each dilated by the scratch's width and burr, are
  no-scratch masks. A scratch is first split at the marks, and runs shorter than
  `scratch_min_len` are dropped (this does not depend on the accent). The accent then splits the
  remaining runs with no length test, so pixels away from the accent are the same with or
  without it. Every clear run is lifted, tapered at its ends. A path entirely inside a mask lifts
  nothing. (Review found that keeping only the longest run, or length-testing fragments cut by
  the accent, changed pixels far from the part.) The mark filter and length limit apply to the monotype's stick; the mezzotint's
  burnished lines (short, fine lights such as rims and ripples are their job) keep off the
  accent part only.
- **Whorls.** The ridge term is blended toward its mean off skin (1 on tagged parts), so a plain
  lift has the same average strength. The random draws for the whorl core still happen, so only
  finger spots change.
- **Second wipe.** A soft mask of the part at the second position limits every lift. The target
  inside it is `ink - strength * max(ink - want2, 0)`, where `want2` comes from the second Scene's
  lightness through the same tone mapping. Swathes are seeded from that deficit only.
- **Ghost.** The planned film is scaled by `ghost_left` and by a keep mask before the press. The
  mask is a smoothstep of the slightly blurred deposit (as a fraction of a full charge) above
  `ghost_floor`, jittered by a tooth noise (grains about 1 px at reference width over a 3 px
  mottle), times a grain factor, then softened by about half a pixel. Accent ink takes the same
  mask; the bevel's ink is only scaled.
- **Velvet.** The rocker texture becomes resolution-aware. Its pitch grows only with the square
  root of the size ratio (`rocker_scale`), so the grain is finer relative to a large plate. With
  `velvet` it is mostly a band-passed random field of pits about a tooth apart, with a fifth of
  the old directional passes left in, softly saturated rather than clipped: no weave or moire.
  Its amplitude still follows the half-tone bell. The paper's valleys stop refusing ink (the
  damp paper is driven into the burr), and the grain's swing fades where the burr holds a full
  charge, so the full ground has no light specks.
- **Openings.** Light is out of range when it is above paper white (`white`, L\* 100: an emitter,
  or a window or corridor blown out by its own light), or when it lies on a part named in
  `openings`. If out-of-range light holds the top of the range, the upper anchor is taken from
  the `hi_pct` percentile of the rest of the plate instead, which lands at `open_top` of the
  scale. The out-of-range light rolls off from there to 1 along an exponential shoulder (its
  slope matches the linear part when it can; its rate is capped so the opening keeps a visible
  gradation). The opening prints near paper and the room keeps its range. Without out-of-range
  light, or when it does not set the top, `t` is unchanged bit for bit. The same map is used
  for the second wipe's Scene.

  *Revised after measuring.* A first design fired when a high percentile of the plate landed low
  on the scale. It could not tell a dark room with a window from the lamp-lit interior, a
  nocturne whose lamp shade is meant to dominate: both have their 95th percentile near .45 to .55
  of the scale. Region tests (bright, compact, isolated) fail the same way, since a glowing shade
  is also a bright, compact, isolated region. What does separate them is light beyond paper white,
  which only the blown-out openings have. A window drawn below paper white can be named.

## Defaults that change

Items 2, 3, 5 and 6 are fixes, so default prints change where they apply:

- scratches that ran over small marks or an accent part are cut back, and lines shorter than
  `scratch_min_len` are dropped (pixels near them only);
- finger lifts lose their whorl ridges unless `skin_parts` tags the part (finger spots only);
- the mezzotint preset's ground is re-tuned (all mezzotint prints change);
- plates with light above paper white get the new tone mapping (others are unchanged).

The card asked that default prints change only for items 5 and 6. Items 2 and 3 are also
defined as default behaviour ("with nothing tagged, there are no whorls"; the stick "never"
crosses marks), so they change defaults too, locally, and this is stated in the docs.

The monotype tests are kept. The comparison sheet `docs/monotype_comparison.png` is regenerated.

## Out of scope

Per-part exposure maps, a light-field (painted) monotype, multi-plate colour registration, and
changes to the kit's scene builders.

## Acceptance

- The legacy harness reproduces all 24 cases.
- Tests: tint mode leaves pixels far from the part byte-identical to the plain print and colours
  the part; no scratch lifts ink inside the accent part or a small mark; with no skin parts the
  finger spots have no ridge texture, and with skin parts only those parts do; `second_wipe`
  lightens the second position and leaves pixels away from it unchanged; `ghost=True` is
  lighter, thin films drop out of it and heavy deposits print broken; a scene with a window brighter than paper, or a named window, keeps a wider
  mid-tone spread than before, and a scene without one is unchanged; the mezzotint's full
  ground has a small spread of values at 1600 px.
- `compare_monotype_followups` writes `docs/monotype_followups.png`: before and after crops for
  each item at full resolution, including a 1600 px mezzotint ground.
