# NPR route

`atelier/kit/npr/` draws a builder's depth map with published non-photorealistic rendering methods
instead of a hand-written mark engine: lines from 3D, StyLit-style guidance passes, X-Toon tone
masses, curvature-guided hatching direction, and guided example-based synthesis that copies every
mark from an exemplar drawing.

![Exemplar, guides, and the hand and still life drawn from the exemplar](npr.png)

Top rows: the procedural exemplar used by the demo; the hand's full shading, light/shadow split,
X-Toon tone (three values), hatching orientation from principal curvature (hue = direction,
saturation = coherence) and its lost-and-found lines. Bottom: the hand, a still life, and a 2x crop
of the hand, all drawn by guided synthesis from the exemplar.

## Under the brief-packet method

This route lives in the kit and is opt-in. Guided synthesis copies every mark from an exemplar
drawing, and the method forbids copying for a packet picture, so use it only when the owner asks
for this look by name. Its guides (light/shadow split, X-Toon tone, curvature hatching
direction, lost-and-found lines) can still serve as a check on a painter's light.

## Usage

```python
import numpy as np
from atelier.kit.npr import exemplar as E, route

drawing = np.asarray(Image.open("my_chalk_study.png").convert("RGB"), np.float32) / 255
ex = E.drawing_guides(E.rotations(drawing))        # rotated copies: strokes in every direction
res = route.render(depth, light, ex, value=local_value, regions=ids, lines="blender")
Image.fromarray(res.rgb).save("drawn.png")
```

- `depth`: (H, W) in pixels, x right, y down, z toward the viewer; `nan` off the form (bare paper).
  `guides.scene_depth(ids, depth, inflate_ids=...)` fills flat regions (hair, garments) with
  rounded domes.
- `value`: the thing's own lightness (0 black .. 1 pale), for example its colour's L*; the palest
  thing is drawn as bare paper. `regions` stretches the shading within each region.
- `lines`: `"blender"` (Freestyle; falls back to buffer lines when Blender is absent),
  `"buffer"`, `None`, or a dict from `lines.blender_lines`.
- Exemplars: `exemplar.drawing_guides(image)` derives the guides from the drawing itself (tone at
  two scales, stroke orientation); `exemplar.lit_sphere(drawing)` builds a StyLit-style sphere
  exemplar with exact shading guides; `exemplar.procedural_exemplar()` is a synthetic test sheet.
  The repository ships no third-party images.

## Blender (optional)

Found through `ATELIER_BLENDER`, then `PATH`, then the usual Windows install folder. Run headless
as a subprocess with `atelier/kit/npr/blender_freestyle.py`: the depth map becomes a grid mesh (cut
across depth jumps), drawn by Freestyle with an orthographic camera matched to the raster.
Silhouettes and borders, creases and suggestive contours come back as separate alphas. Strokes are
fitted with Bézier curves and tapered. `smooth` (px) smooths the surface first so small bumps do not
breed suggestive-contour specks. Notes for Blender 5.x: a new Freestyle lineset has no line style
(one is created), and the surface uses a holdout material so only strokes reach the transparent film.

## Methods

| step | module | after |
|---|---|---|
| lines: contours, borders, creases, suggestive contours; lost and found by light | `lines` | Bénard & Hertzmann 2018 (arXiv:1810.01175); DeCarlo et al. 2003 |
| buffer lines (fallback) | `lines.buffer_lines` | Saito & Takahashi 1990 |
| guides: full, diffuse, split, shadow, occlusion, rim, specular, normals | `guides` | Fišer et al. 2016 (StyLit) |
| tone masses in 2–4 values with an abstraction axis | `tone.xtoon` | Barla et al. 2006 (X-Toon) |
| hatching direction from smoothed principal curvature | `tone.stroke_directions` | Hertzmann & Zorin 2000 |
| guided synthesis: PatchMatch, voting, coarse to fine, uniformity | `synth` | Barnes et al. 2009; Fišer et al. 2016; Hertzmann et al. 2001 |
| lit-sphere exemplar | `exemplar.lit_sphere` | Sloan et al. 2001; Fišer et al. 2016 |

EbSynth (public domain) implements the same synthesis in C++, but needs a compiler toolchain to
build; `synth` is a compact numpy version.

## Cost

A 900 x 1200 target from a ~4 megapixel (rotated) exemplar takes about 1–1.5 minutes on one core;
Freestyle lines at one vertex per pixel take about 10 seconds.

## Demo

    py -3.12 -m atelier.kit.harness.compare_npr
