# Monotype follow-ups: spec review

| Lens | Finding | Resolution |
| --- | --- | --- |
| Regression | Filtering scratch seeds by a mask would change the random stream and move every later scratch. | Seeds and paths stay as they were; only the lift is cut back. Same for whorls. |
| Regression | The opening test could fire on the existing lamp scenes (a lamp is a small bright source) and silently re-tone them. | Measured: the percentile test fired on both lamp scenes and could not be tuned apart from the failing plate. Redesigned to light above paper white plus named openings; the lamp scenes are untouched by it. |
| Defaults | Items 2 and 3 are worded as default behaviour, but the card limits default changes to items 5 and 6. | Treat 2 and 3 as defaults too (the card defines them that way), keep their changes local, and say so in the docs and PR. |
| Mirror | A tint is brushed on the printed sheet, so with `mirror=True` it must follow the reversed part. | The tint mask is mirrored with the print. Tested. |
| Interaction | Scratch avoidance of the accent part applies in both accent modes. With tint, the plate otherwise equals the plain plate. | The far-field equality test runs for both modes. |
| Inputs | `second_wipe` needs validation: same size, a finite Lab array, a matching part, strength in 0..1. | Raise ValueError otherwise, before any work. |
| Scope | A per-part exposure map would be more general than an opening test. | Out of scope; the opening test is one inspectable rule with three numbers. |
| Honesty | "Velvet" is a visual claim. | The demo shows the 1600 px ground at 1:1 before and after; a test bounds the full ground's spread. |
