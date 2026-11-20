# Atelier method studies

Run `python -m atelier.kit.harness.compare_methods --out out/dry_methods`
to generate the [control and candidate panels](dry_methods_comparison.png).

| Method | What it changes | Inputs |
| --- | --- | --- |
| `lifted_charcoal` | Lifts a spot of light toward the paper while preserving the surrounding charcoal. | Existing `ToolSheet` with charcoal, a same-size light mask and lift amount. The method mutates the sheet. |
| `transparent_glaze` | Tints existing paint without replacing the underpainting. | Existing `Canvas` after `dry(1)`, a boolean region mask, pigment RGB, brush width in pixels and glaze strength. The method mutates the canvas. Strength zero is a no-op. |
| `broken_pastel` | Varies the visible broken-color pass over the other layers. | A Scene, seed and opacity multiplier. Returns render stats and RGB. At zero the pass still plans marks and draws no pigment. |
| `sparse_contour` | Keeps pen contours and varies how closely the form-following hatch lines are spaced. | A region-only Scene, named visible parts, an output path, seed and spacing in reference pixels (800 px wide). Returns the pen report. |

Pass `force=["graphite"]` to `drytools.render` or `drytools.run` to use
only graphite. The report distinguishes `tools_requested` from `tools_used`
and records geometrically accepted mark counts by tool. A tool can have
accepted marks with little or no pigment deposition.

Pass `override={"part":"bowl","pass":"broken","tool":"graphite"}` to use
graphite for the broken pass's stroke seeds in the visible bowl. The same
assignment rules apply elsewhere. Changing a tool can change the sampling
sequence, stroke footprint and material behavior. If force is also set,
the override tool must be on its list.
