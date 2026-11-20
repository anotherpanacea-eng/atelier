# NPR route: published line, tone and example-based mark methods

Add a small package, `atelier/npr/`, that draws a builder's scene with published, open
non-photorealistic rendering (NPR) methods instead of a hand-written mark engine. The builders
(pose, cloth, light) stay as they are; only the mark-making route is new.

## Goal

Hand-written dry-media engines tend to plateau: smooth shading with streaky dashes laid over it.
Draftsmen's marks are better taken from a real drawing than invented. This card puts together
four well-documented methods:

1. **Lines from 3D** (Bénard & Hertzmann, *Line Drawings from 3D Models: A Tutorial*,
   arXiv:1810.01175): occluding contours, borders, creases and suggestive contours, with
   lost-and-found edges that thin and break on the lit side and firm up on the shadow side.
   Rendered by Blender's Freestyle, run headless as an optional subprocess.
2. **Guidance passes** in the manner of StyLit (Fišer et al. 2016, *StyLit: Illumination-Guided
   Example-Based Stylization of 3D Renderings*): full shading, a light/shadow split, normals, and a
   light-path-expression-style set (direct diffuse, cast shadow, ambient occlusion, rim/specular).
3. **Example-based mark transfer**: guided patch synthesis (PatchMatch search and voting, coarse
   to fine, with a uniformity term against wash-out), so every mark is copied from an exemplar
   drawing rather than generated. Exemplars are either a drawing with guides derived from itself
   (tone, contour, hatch orientation; Image Analogies' "texture by numbers") or a lit-sphere
   exemplar (a sphere with StyLit guides drawn in the exemplar's marks).
4. **Tone masses** with X-Toon (Barla et al. 2006): a 2–4 value abstraction looked up from shading
   and an abstraction axis; and hatching direction from smoothed principal curvature (Hertzmann &
   Zorin 2000, *Illustrating Smooth Surfaces*), used as an orientation guide so the synthesis picks
   exemplar patches whose strokes run the right way.

## API

All arrays are `(H, W)` or `(H, W, C)` in screen axes: x right, y down, z toward the viewer.
Depth is in pixels of the target raster unless `z_scale` says otherwise; off-surface pixels are
`nan` or `-inf`.

- `guides.normals_from_depth(depth, *, z_scale=1, jump=None)` → `(H, W, 3)` unit normals; one-sided
  differences across depth jumps.
- `guides.inflate(mask, *, height=1)` → a rounded pseudo-depth for a flat region (square root of
  the distance transform).
- `guides.scene_depth(ids, depth=None, *, inflate_ids=(), background=None)` → a complete depth map:
  given depth where finite, inflated regions elsewhere, a flat far plane for the background.
- `guides.cast_shadow(depth, light, *, steps=64, softness=1)` → 0..1 shadow from a depth map.
- `guides.ambient_occlusion(depth, *, radii=(4, 12, 32))` → 0..1 horizon-style occlusion.
- `guides.lpe_guides(depth, light, *, z_scale=1, mask=None)` → dict of float32 maps: `normal`,
  `diffuse` (N·L clamped), `shade` (`-1..1`), `split` (soft light/shadow), `shadow`, `ao`, `rim`,
  `spec`, `full` (the composed shading).
- `tone.xtoon(shade, abstraction, levels=3, softness=.08)` → 0..1 tone in `levels` values, with
  abstraction blending fine and coarse shading as X-Toon's second axis.
- `tone.principal_directions(depth, *, sigma=3, z_scale=1)` → `(angle, strength)`: the direction of
  greatest curvature magnitude and its anisotropy; `tone.smooth_directions(angle, weight, sigma)`
  smooths in doubled-angle space.
- `mesh.grid_mesh(depth, *, step=2, jump=…)` → `(vertices, faces)`; triangles across a depth jump
  are dropped so silhouettes become mesh borders. `mesh.write_obj(path, vertices, faces)`.
- `lines.find_blender()` → path or `None` (`ATELIER_BLENDER` env var, then `PATH`, then the
  usual Windows install folder).
- `lines.blender_lines(depth, *, step=2, thickness=1.5, suggestive=True, crease_angle=…,
  timeout=600)` → `(H, W)` float alpha of Freestyle lines, or `None` if Blender is absent.
- `lines.buffer_lines(depth, normals)` → image-space lines from depth and normal discontinuities
  (Saito & Takahashi 1990), the fallback when Blender is absent.
- `lines.lost_and_found(alpha, light_term, *, seed, lost=.75, found=1.0)` → modulated alpha.
- `synth.synthesize(style, source_guide, target_guide, *, patch=5, levels=None, em_iters=…,
  pm_iters=…, style_weight=1, uniformity=…, seed=0)` → `(H, W, C)` style image for the target.
- `exemplar.procedural_exemplar(size, seed)` → a synthetic chalk-on-toned-paper study (hatching in
  several directions, a contour, a smudged mass) for tests and the public demo.
- `exemplar.drawing_guides(style)` → the exemplar's own guide set: `tone`, `line`, `orient`.
- `exemplar.lit_sphere(style, size, light, seed)` → a lit-sphere exemplar: sphere guides plus that
  sphere drawn by guided synthesis from the drawing.
- `route.render(depth, light, exemplar, *, value=None, mask=None, regions=None, lines=…, levels=3, …)` → a
  `Result` with `rgb` (uint8), the guides, tone, line alpha and the target guide stack.

## Design

Guides. Normals come from depth by finite differences that never straddle a jump. Shading is
Lambert N·L with a soft light/shadow split at the terminator. Cast shadows march a few dozen
steps toward the light over the depth map. Ambient occlusion compares each pixel's depth with
blurred neighbourhoods at a few radii. `full` composes them like a simple renderer. The LPE-style
names follow StyLit's set (full, direct diffuse, specular, first diffuse bounces) as closely as a
depth map allows; indirect bounces are replaced by occlusion.

Tone. The target darkness is the scene's local value (its region colour, if given) times the
shading, abstracted by X-Toon to `levels` values: abstraction is high in broad lit planes and low
near contours, so the mass reads in three values but turns crisply at the edge. The darkness is
mapped onto the exemplar's own tone range (paper level, darkest chalk, white heightening), so
"paper" in the target means "paper" in the exemplar.

Lines. The depth map becomes a grid mesh (one vertex per `step` pixels), cut across depth jumps,
exported as OBJ and drawn by Blender's Freestyle with an orthographic camera matched to the raster:
silhouettes, borders, creases and (optionally) suggestive contours, written as a transparent PNG.
Blender API notes (5.x): a new Freestyle lineset has no line style, so one is created. Lost and
found: line alpha is multiplied by a weight from the light term (shadow side full, lit side faded
and broken by low-frequency noise) and widened slightly in shadow.

Synthesis. Source features are the exemplar's style channels and guides, target features the
current estimate and the target guides, each guide channel weighted. PatchMatch is vectorised over
the whole image: propagation from shifted neighbours at a few jump lengths, then random search at
shrinking radii; a candidate's cost is the summed squared distance over the patch plus a
uniformity penalty proportional to how often its source patch is already used. Voting averages
the overlapping source patches. Coarse to fine over a Gaussian pyramid; the nearest-neighbour field
is upsampled between levels. Deterministic for a given seed.

Orientation guide. In the exemplar, the structure tensor gives the local stroke direction and its
coherence, encoded as `(c·cos 2θ, c·sin 2θ)`. In the target, the principal curvature direction,
smoothed in doubled-angle space, is encoded the same way and weighted where hatching is wanted
(the shadow side). Strokes then follow the form without rotating patches.

Route. `render` builds the guides, tone and lines, assembles the target guide stack (tone at two
scales and orientation; plus the shading set for a lit-sphere exemplar), synthesizes, and composites the Blender lines in the exemplar's darkest chalk colour
with paper tooth taken from the exemplar.

## Out of scope

- No change to existing builders, mediums, profiles or harness expectations.
- No neural or diffusion methods; no bundled third-party images. The repository holds code and a
  procedurally made test exemplar only. Real exemplars are supplied by the caller.
- Blender is not a dependency: absent Blender, `blender_lines` returns `None`, the route falls
  back to buffer lines, and Blender tests are skipped.
- EbSynth: public domain, but building it needs a C++ toolchain; this card uses a compact numpy
  implementation instead.
- Patch rotation and scale search, temporal coherence, and GPU backends.

## Acceptance

- Legacy harness: "all 24 cases reproduce" before and after.
- Tests: normals of an analytic sphere; inflate is zero on the boundary and peaks inside;
  cast shadow falls on the side away from the light; X-Toon yields at most `levels` plateaus;
  principal direction of a cylinder runs across its axis; grid mesh drops jump triangles; buffer
  lines find a sphere's silhouette; synthesis reproduces the source when target guides equal source
  guides, and copies marks (output pixels are exemplar pixels) otherwise; determinism for a seed;
  Blender lines (skipped when absent) find a sphere's silhouette.
- `atelier/harness/compare_npr.py` writes `docs/npr.png`: no faces and no text, a hand and a still
  life drawn with the procedural exemplar, guides beside the result.
- At close crop the result must show copied marks (hatching, tooth, chalk edges), not smooth
  gradients or uniform dashes.
