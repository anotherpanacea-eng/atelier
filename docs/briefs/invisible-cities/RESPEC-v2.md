# Brief re-spec for the ten weakest cities (draft, 2026-12-18)

The owner ranked all 55 cities by pairwise vote: 608 picks between two cities at a time, each city
shown by the version he chose as its best. A split-half check put the ranking's reliability at
about 0.93. This draft rewrites the bottom ten briefs. Nothing has been repainted on them yet.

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

"Medium" changes the medium only, "view" changes the vantage and menu only, and "both" changes
both. Keeping some changes to one axis lets a repaint show which one did the work.

| Rank | City | Change | Was | Now |
|---|---|---|---|---|
| 55 | Ersilia | medium | linocut, gouged white strings | cyanotype photogram of real string and poles, seen from the hill |
| 54 | Eutropia | both | woodblock, many cities across a plateau | ink and wash from the gate of the one lived-in city, three or four empty ones under their own weather |
| 53 | Melania | medium | cut-paper silhouettes on a gouache backdrop | cyanotype of paper-theatre cut-outs, white on deep blue, one lifted figure paler |
| 52 | Raissa | both | grisaille illumination on vellum | mezzotint from the river railing at dusk, tiny colour à la poupée |
| 51 | Zoe | medium | two-ink block print on cotton | indigo resist (dabu): pale street on deep indigo, madder only in the doorways |
| 50 | Procopia | both | flat-brush gouache, choose a year | reed pen and wash, the middle year from the inn window |
| 49 | Dorothea | view | woodblock, city laid out like a diagram | same woodblock, on the ground at the open gate on the market morning |
| 48 | Zemrude | both | screenprint, gutter with a bright top strip | screenprint on dark blue stock, the upper city only as a reflection in a puddle |
| 47 | Pyrrha | medium | lithograph in dusty yellows, "slightly dull" | watercolour, dust as a wet wash over the far half; the "dull" instruction dropped |
| 46 | Berenice | medium | invented ageing oil | etching in states, earlier states burnished out but still showing |

Zoe was rewritten in the v1 audit (street of open doors) and still finished 51st, so this draft
changes only its medium. Dorothea keeps its woodblock, so its repaint tests the view alone.

## Next

Merging this makes these ten briefs v2. Repaint the ten with the strongest painter, then put each
new picture against the old best in a blind pair for the owner.

Label every v1-against-v2 pair as a deliberate brief change and keep it out of same-brief Elo.
The v1 judge ([judge_more.py](../../calvinobench/v1/more-models/judge_more.py)) sees only the
feeling and the medium, so a view-only change such as Dorothea's gate vantage is invisible to it:
record the vantage separately for that city. Pictures painted to the frozen v1 briefs stay v1.
