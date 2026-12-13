# CalvinoBench v1 league

Five AI models painted the 55 cities of Italo Calvino's *Invisible Cities* in code: a Python program
(numpy, PIL and scipy, no image models, seed 1) that draws the picture. Every painter got the same written brief per city.
An automatic judge compared every pair of pictures of the same city, blind, and the pairs were fitted to Bradley-Terry Elo.

- **Briefs:** CalvinoBench v1, frozen at atelier commit 3dfdf4d (`docs/briefs/invisible-cities/`, see `AUDIT-v1.md`).
- **Judge:** Claude Sonnet 5.5 (`claude-sonnet-5-5`), one sandboxed call per pair that can only read the two pictures,
  using the frozen v0 rubric calibrated against the owner's blind votes.
- **Date:** 2026-12-12. **Pairs judged:** 338 (0 ties, 0 missing).

| painter | Elo | 95% interval | cities | how it painted |
|---|---|---|---|---|
| GPT-6.3 Astra | 1793 | 1702–1891 | 55 | Codex CLI at high effort, one text reply (+1 repair) |
| Claude Fable 5.2 | 1595 | 1517–1676 | 54 | Claude Code, agentic (writes, runs and looks at its own code) |
| Gemini 4 Neon (High) | 1490 | 1415–1564 | 55 | agy CLI, one text reply (+1 repair) |
| GPT-6.2 Sol | 1429 | 1339–1501 | 55 | Codex CLI, one text reply (+1 repair on a crash) |
| Claude Opus 5.5 | 1194 | 967–1360 | 3 | Claude Code, agentic |

The interval comes from resampling the cities 1000 times and refitting (`elo_ci` in `league.json`).
Overlapping intervals mean the order between those painters is not settled.

**Reference row (not ranked):** a brief-blind baseline script (`baseline/draw.py`) that paints the same generic street for every city lost all 222 of its pairs, mean score 2.03. In a separate six-way fit it sits at Elo 633 (600-657), about 720 points below the lowest painter on that scale. Its pictures are in `entries/baseline/`; the row is `reference` in `league.json`.


## Files

- `league.json`: Elo, intervals, wins, per-picture scores, and the great (score at least 8.5) and terrible (at most 3.5) lists.
- `rubric-v0.md`: the frozen judge rubric (the judge sees everything before its Calibration section).
- `pairs.json`: every judged pair, both scores and the winner.
- `entries/<painter>/<city>.jpg`: exactly the picture the league judged.
- `costs.json`: median minutes and mean tokens per city, with where each number came from.
- `headroom.json`: score distribution and head-to-head win rates.
- `DATASHEET.md`: what this measures and its known limits. `CHANGELOG.md`: how v1 came to be.
- `judge2.json`: a second-vendor judge (Gemini 4 Neon High) on every pair with the same rubric: 77% agreement with the main judge, same order for the four painters with full sets (Astra, Fable, Neon, Sol).
- `order-swap.json`: the main judge again on 100 random pairs with the pictures' order swapped; 20% of winners changed.
- `repeat-runs.json`: Fable, Sol, Neon and Astra repainted 10 random cities from scratch; mean scores moved by -0.1 to +0.4 and win rates by -3 to +13 points, and Astra stayed first. Not part of the Elo.
