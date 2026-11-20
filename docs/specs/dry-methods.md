# Named dry-media passes and executable methods

Atelier's usual dry rendering assigns tools by material kind. An explicit
`force=["graphite"]` must remove hidden pastel fallbacks and report the
tools the renderer actually used. This slice adds opt-in tool constraints,
a named part/pass override and four small executable methods.

## Dry tool controls

Add keyword-only `force=None, override=None` to drytools.render and forward
them through drytools.run. An explicit force list is a nonempty, ordered
sequence of distinct tool names with at least one depositing tool. In
strict mode retain existing assignments to allowed tools. Replace every
other assigned tool by the first allowed depositing tool, including dabs
and assignments modified by the charcoal tune. Apply that replacement after
tuning. Strict graphite dabs use the graphite lightness range and near-neutral
color, like graphite layers. Wax/light pre-marks, special
dab paths and effects may only use tools on the force list. The normal
chooser, default assignment/RNG, and original harness images are unchanged.
`--pastel` is strict `force=["soft_pastel"]` and is mutually exclusive
with an explicit force list. Charcoal smudge and lift are existing effects
of the selected charcoal tool, not separate named tools.

`override={"part": NAME, "pass": LAYER, "tool": TOOL}` applies an exact
visible-part mask at rounded stroke seeds in one uniquely named layer
in the loaded dry profile (such as
`"broken"`). Use the shared visible-part resolver including source/native
provenance. Preserve original material's density and pressure modulation;
switch tool-specific stroke dimensions and behavior. Dabs and other
layers retain their normal assignment. A force list and override can
combine only if the override's tool is allowed by the list. Report the
resolved request as `tools_requested`, normalized override as `override`, and
accepted mark counts as `marks_by_tool`; keep the chooser record in `run`.
`tools_used` is the ordered keys of the nonzero per-tool mark counts, not
the selection. Keep marks meaning geometrically accepted mark calls,
not a measurement of deposited pigment. The `glim` halo can be visible
even if its core does not register a mark. Count a halo-only invocation once for a nonzero visible halo alpha if its
core did not increment. Invalid force/override raises ValueError before
writing the final painting. Output is scene-local. No changes to the
Scene layout, saved hash expectations or legacy distribution.

## Methods library

Provide plain callables in `atelier/kit/methods.py`, with exact inputs, a
meaningful adjustment and a control. Reuse existing artist operations.

- `lifted_charcoal(sheet, light_mask, amount=.8)` lifts the light mask
  from an existing ToolSheet after charcoal. Accept a finite H×W mask in
  [0,1] and amount in [0,1]. Mutate the supplied sheet and return None. Compare two copies of the
  same deposit or two same-seed identical pre-lift sheets.
- `transparent_glaze(canvas, mask, color, *, width=11, strength=.7)` uses
  the oil Canvas glaze over caller-cured underpainting. Accept finite positive
  brush width in pixels, RGB [0,1] and a same-shape boolean mask. Positive
  strength in (0,1] mutates Canvas and returns mark count. At 0 return 0
  before modifying canvas or RNG. Compare the same dried underpainting.
- `broken_pastel(scene, *, seed=1, strength=1)` multiplies the bundled broken layer
  opacity by the finite strength in [0,1]. Preserve zero-opacity planning
  and RNG and return existing (stats, rgb). The zero pass can have counts.
- `sparse_contour(scene, out_path, *, parts, seed=1, spacing=9)` returns
  the pen report. Use a fresh bundled pen profile with follow=1, across=False
  in hatch layers and positive spacing in 800px reference units. Scene
  pen prefers authored hatch and falls back to form. Compare two spacings
  with otherwise identical settings. Resolve bundled profiles by package path.

Add `python -m atelier.kit.harness.compare_methods --out DIR` with a
control/candidate row for each method and a named-region finish row. Track
`docs/dry_methods_comparison.png`. Include images and
settings with a brief method guide. Test that forced graphite traces the
real mark writer so no forbidden tool can be hidden by the report. Test
the local override by observing renderer calls at actual seeds and pass
boundaries, allowing changes in RNG and ordinary stroke footprint beyond
the named region. Use same-environment pixel equality for old drytool
harness outputs.
