# CalvinoBench v1 datasheet

## What it measures
Whether a model can turn a short written brief (a feeling, a medium, a vantage) into a picture made entirely by code
that a particular viewer finds beautiful and true to the city. It rewards seeing a scene and building it from shapes
and marks, not recalling the book.

## How the score is made
- 55 cities, one brief each, same packet for every painter, seed 1. Each picture is rendered twice and must come out
  byte-identical, so anyone can rerun a painter's `draw.py` and get the same image.
- Each same-city pair is judged blind by Claude Sonnet 5.5 with the frozen v0 rubric. The rubric was fitted to the owner's
  blind pairwise votes: on a held-out set the judge picked the owner's winner 33 of 42 times (79%); on a later blind round
  pitting Astra against the judge's favourite picture per city it agreed 22 of 33 times (67%).
- Elo is a Bradley-Terry fit over decided pairs; 95% intervals come from a 1000-draw bootstrap over cities.

## Headroom
The best picture scores 8.67 out of 10, the median 6.33, and 17% of pictures score 8 or more;
one clears the "great" bar (8.5 or more). The benchmark is far from saturated.

## Known limits
- **One person's taste.** The judge is calibrated to the owner's votes; a panel of other viewers has not been run yet.
- **Same-family judging.** The judge is a Claude model and two painters are Claude models.
- **Small samples.** One picture per painter per city; Opus painted only 3 cities.
- **Unequal harnesses.** Claude painters worked agentically (they could run and look at their code); the others wrote one
  program from the brief with one repair. This is how each was offered, and is stated per painter in the README.
- **Media.** Some traditional media (pastel, faint dry drawing) failed in code for every painter and were retired from the
  briefs before v1; the benchmark covers media that suit code.
- **Contamination.** Calvino's text is in every model's training data. The pictures are new code, so they cannot have been
  memorised, but familiarity with the book may help.

## Cost
See `costs.json`: median wall-clock minutes per city ranged from 5.4 to 11.6.
Token counts are each vendor's own accounting and are only roughly comparable.
