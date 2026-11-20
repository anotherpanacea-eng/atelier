# Monotype and mezzotint

`atelier.kit.mediums.scene_monotype` prints a kit Scene by taking ink away. It does not filter the
Scene's picture. It builds an inked plate, wipes, lifts and scratches it with simulated tools,
then prints it once onto paper.

```python
from atelier.checks import object_kit_room as R
from atelier.kit.mediums.scene_monotype import render_monotype

scene = R.lamp_interior_scene(580, 435)
rgb = render_monotype(scene, "monotype", seed=1, accent=("drape", (176, 34, 30)))  # H x W x 3 uint8
rgb = render_monotype(scene, "mezzotint", seed=1, paper=(236, 236, 232))
```

`render_monotype(scene, preset="monotype", seed=1, paper=(236, 230, 216), ink=(24, 22, 22),
accent=None, *, accent_mode="poupee", skin_parts=(), openings=(), second_wipe=None, ghost=False,
stats=None, **overrides)`

- `scene` is a kit Scene, or a dict with Lab `want` (or `lab`), `ids`, `form` (screen angle in
  radians) and `parts`. It must be at least 32 x 32. The output has the Scene's size.
- `preset` is `"monotype"`, `"mezzotint"` or a `Preset`. Keyword overrides change single fields,
  for example `margin=0` (the plate fills the sheet, with no plate mark), `mirror=True`,
  `streak=.3` or `rags=200`.
- `paper` and `ink` are sRGB colours from 0 to 255. Ink is the colour at full density.
- `accent=(part_prefix, (r, g, b))` adds a second ink. It goes on the parts whose names start
  with the prefix, and nowhere else.
- `accent_mode="tint"` brushes the accent on after printing instead. `skin_parts` tags the parts
  where finger lifts carry whorl ridges. `openings` names bright openings that must not set the
  tone scale. `ghost=True` prints the ghost pull, and `second_wipe` wipes a moving part again at a
  second position. See [monotype_followups.md](monotype_followups.md).
- `stats` receives the mark counts, the plate's box, the timings and whether an opening was
  rolled off.

Every random choice comes from generators seeded by `seed`. The same inputs give the same pixels.

## Dark-field monotype

1. **Roll-up.** One film of ink, laid by a brayer in overlapping passes from top to bottom. Each
   pass has a slightly different thickness. Laps are a little heavier, faint bars repeat at the
   brayer's circumference, and the density drifts slowly over the plate.
2. **The plan.** The Scene's lightness, stretched between its 1st and 99.6th percentiles, sets how
   much film each place should keep. Light above paper white, and parts named as openings, do
   not set that scale; they roll off toward paper. The target is computed in printed L\*, so the press curve is
   inverted. A tool lifts ink only where the plate is still darker than wanted. It may overshoot
   by a small tolerance, read from a slightly warped copy of the target, so wipes stray a little
   past the drawn edges as a hand does. Everything is subtraction. Ink is only moved, never added:
   tide lines, finger rims and scratch burr redistribute ink that is already on the plate.
3. **Tools, in a printmaker's order.**
   - Turpentine blooms go in the broadest lights. Each is a lobed, feathered clearing with a
     mottled middle and a dark tide line where the dissolved ink gathers.
   - Broad rag wipes come next, then a folded rag corner. A swathe follows the Scene's form
     direction, turned to run round the light where the lightness changes (along the isophotes).
     The cloth's folds make drag streaks along the stroke. The start is pressed in and the tail
     fades as the rag loads. Pressure along the stroke follows how much light is still wanted.
   - Finger and thumb lifts go only on small lights, found with a top-hat at a fingertip's size.
     Each is a soft oval with ink pushed to its rim. On parts tagged as skin it has whorl ridges.
   - Stick scratches run along the long thin lights, the ridges of the Scene's lightness. Each is
     a near-clean line of slightly varying width, with a little burr of ink beside it. They keep
     off the accent part and off small compact lights (marks), and lines shorter than 18 px are
     not drawn.
4. **The press.** The film squashes a little under the roller and splits in its middle values
   into a faint reticulated, blotted texture. Paper grain is pressed into it. The plate's
   bevelled edge holds a line of ink, and the sheet is embossed where the plate pressed it.
   `mirror=True` prints the plate reversed. The default, False, reads the same way as the Scene.

## Mezzotint

The mezzotint shares the plan, the stroke tracer and the press. Instead of a rolled film, it starts
from a rocked ground: the plate holds a full charge of ink everywhere, which prints velvet black.
Scraper strokes are wide and fully soft-edged, without drag streaks, and are turned 25 degrees
either way of the form for two strokes in three (cross-scraping). Then come burnisher strokes, burnished lines on the thin
lights, and a burnisher's polish that evens the scraped passages within each part. At the press, the
burr's rocker texture (a dense field of soft pits about a tooth apart, with a trace of the
rocker's passes) is strongest in the half-tones. Its pitch grows only with the square root of the
plate's size, and the damp paper is driven into the burr, so the full ground prints as even velvet. It fades toward the burnished lights, which print smooth, and toward the full ground,
which prints solid. There are no blooms, fingers or film splitting.

## A second ink, a la poupee

With `accent`, the black is wiped back off the named parts. A second ink is dabbed in with a dolly
and lifted by the same marks as the black, so the part keeps its wipes and lights. A little black
stays under it. The second ink is masked to the part, and it uses its own random generator.
Away from the part (more than a few pixels, the reach of the press's squash), the print is
byte-identical to the print without the accent. The tests check both.

## Comparison

`python -m atelier.kit.harness.compare_monotype --out out/monotype` regenerates
[monotype_comparison.png](monotype_comparison.png). It shows the lamp-lit interior and the lamp
still life in scene pastel (grey sticks on a grey card), monotype and mezzotint, with enlarged
details. At 580 x 435 a monotype takes about 5 to 7 s and a mezzotint about 10 to 11 s on one core.

![Scene pastel, monotype and mezzotint of the lamp scenes, with details](monotype_comparison.png)

## Limits

- Dark-field only. There is no light-field (painted) monotype.
- Wipes find their edges from the Scene. Silhouettes are cleaner than a real hand's, even with
  the warp.
- At 580 pixels across, the fingerprint ridges and the rocker texture are drawn larger than
  life, so that they show.
- The mezzotint's evenness comes partly from the polish step. The polish averages scraped
  passages within each part, a stand-in for many fine burnisher passes.
