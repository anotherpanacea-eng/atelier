# Brief re-spec for the ten weakest cities (drafts, 2026-12-18)

The owner ranked all 55 cities by pairwise vote: 608 picks between two cities at a time, each city
shown by the version he chose as its best. A split-half check put the ranking's reliability at
about 0.93. The rewrites of the bottom ten briefs are drafts in [`v2-drafts/`](v2-drafts/). The live
briefs stay at v1 (frozen at 3dfdf4d) until the owner promotes one brief per city, so new entries
are still painted and judged on the v1 scale.

The v2 test paintings (agentic Sonnet, Hydrogen and Helium) used these drafts as committed at
c8fdf8d. Zemrude's draft changed afterwards (1bd957f: a bigger, clearer puddle), so "v2 Zemrude"
names two texts; the paintings used the earlier one.

## What the vote said

- **Prompts matter more than mediums.** The spread within a medium is wider than between them:
  woodblock has Olinda 10th and Eutropia 54th.
- **Losing media.** Cut paper (both cities lost), the invented media (both lost), linocut and
  flat-brush gouache trail. Watercolour and ink wash, mezzotint, cyanotype and pen line lead.
- **Pale marks on a deep blue ground win across media.** Thekla, Andria, Perinthia, Zobeide and
  Valdrada average about 370 Elo above the rest.
- **Pictures of a conceit lose.** Fields of identical things (Eutropia, Zoe), crowds (Procopia,
  Melania), a chain of touches (Raissa) and a deliberately dull town (Pyrrha) sit at the bottom.
  The audit's rule, [a place to stand](AUDIT-v1.md), still holds.

## Changes

The table below describes the first drafts. The picks that replaced most of them are recorded in
[`v2-drafts/README.md`](v2-drafts/README.md); that table is the record for the release.

"Medium" changes the medium only, "view" changes the vantage and menu only, and "both" changes
both. With one repaint per city these labels describe the edit; they can't attribute a result to
one axis.

| Rank | City | Change | Was | Now |
|---|---|---|---|---|
| 55 | Ersilia | medium | linocut, gouged white strings | cyanotype photogram of real string and poles, seen from the hill |
| 54 | Eutropia | both | woodblock, many cities across a plateau | ink and wash from the gate of the one lived-in city, three or four empty ones under their own weather |
| 53 | Melania | both | cut-paper silhouettes on a gouache backdrop | cyanotype of paper-theatre cut-outs, white on deep blue, one lifted figure paler |
| 52 | Raissa | both | grisaille illumination on vellum | mezzotint from the river railing at dusk, tiny colour à la poupée |
| 51 | Zoe | medium | two-ink block print on cotton | indigo resist (dabu): pale street on deep indigo, madder only in the doorways |
| 50 | Procopia | both | flat-brush gouache, choose a year | reed pen and wash, the middle year from the inn window |
| 49 | Dorothea | view | woodblock, city laid out like a diagram | same woodblock, on the ground at the open gate on the market morning |
| 48 | Zemrude | both | screenprint, gutter with a bright top strip | screenprint on dark blue stock, the upper city only as a reflection in a puddle |
| 47 | Pyrrha | both | lithograph in dusty yellows, "slightly dull" | watercolour, dust as a wet wash over the far half; the "dull" instruction dropped |
| 46 | Berenice | both | invented ageing oil | etching in states, earlier states burnished out but still showing |

Zoe was rewritten in the v1 audit (street of open doors) and still finished 51st, so this draft
changes only its medium. Dorothea keeps its woodblock. Melania and Berenice also gained a vantage
line, and Pyrrha rewrote its trap, so all three are "both".

Berenice's draft asks for etching in states, which [the method guide](../../method/media-that-suit-code.md)
lists among media that came out static or muddy for every painter. The v3 draft (tunnel book) drops
it; don't promote the v2 Berenice draft as written.

## Next

These drafts are headed for a v2 release of the bench, not a city-by-city drift. Third-round
drafts are in [`v3-drafts/`](v3-drafts/). When the owner has picked a brief for each city being
rewritten, promote them all to the live folder in one change, freeze that as v2 (tag and changelog
line), and paint v2 anchors so new entries have a v2 scale to be judged on. Keep every pair across
brief versions out of same-brief Elo. Pictures painted to the frozen v1 briefs stay v1.

At promotion, collapse the two draft folders: copy each pick over its live file, delete the rest,
and move the brainstorm test briefs off `main` to the run folders. Run the quick CalvinoBench
tests locally, since CI skips Markdown under `docs/briefs`.
