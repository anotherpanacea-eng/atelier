# CalvinoBench v1: more models (exhibition table)

This table is an exhibition. It is kept apart from the main v1 board in `../README.md`, whose rows and files it does not change.

Eight more models painted all 55 v1 cities, and a ninth painted two. They used the same frozen briefs (atelier commit 3dfdf4d) and the same packet (`python -m atelier.bench.calvino packet`). On 2026-12-13, Neon High and Hydrogen High painted all 55 again, this time agentically in Antigravity with the kit in `../../agentic/`: render, look, revise. Carbon High did the same on 2026-12-13 and 12-14. The same judge as v1 compared every picture: Claude Sonnet 5.5 with the frozen v0 rubric (`../rubric-v0.md`), one sandboxed call per pair that can only read the two pictures.

**Schedule.** The v1 league compared every painter with every other. Here each new picture was compared only with pictures of the same city:

- Neon and Fable, for every new painter.
- Astra 6.3 as well, for the strongest new painters: the four from the first round, plus the three agentic Gemini runs.
- For agentic Hydrogen and agentic Carbon, the blind picture of the same model as well (Carbon has only two).

That makes 1,636 new pairs, with 0 ties. They were fitted together with the 338 v1 pairs (`../pairs.json`) by the same Bradley-Terry fit, `atelier.bench.calvino.elo`. The scale was then shifted by -87 so that the four v1 painters keep their v1 mean. Intervals come from resampling cities 300 times. Adding the agentic rows moved the earlier rows by 45 points at most (blind Carbon, which rests on two cities); every other row moved 5 points or less.

| painter | Elo (v1 scale) | 95% interval | won / judged | how it painted |
|---|---|---|---|---|
| *GPT-6.3 Astra (v1)* | 1783 | 1715-1864 | | Codex CLI, one text reply |
| Gemini 4 Neon High, agentic | 1659 | 1599-1745 | 90/164 | Antigravity, agentic (render, look, revise), a fresh session per city |
| Gemini 4 Carbon High, agentic | 1646 | 1591-1719 | 89/166 | Antigravity, agentic, run through the queue by a scheduled task on the PC |
| Claude Sonnet 5.5 | 1616 | 1559-1699 | 81/164 | agentic: writes, runs and looks at its own code (up to two revisions) |
| *Claude Fable 5.2 (v1)* | 1585 | 1527-1654 | | agentic |
| *Gemini 4 Neon High (v1)* | 1504 | 1448-1574 | | agy CLI, one text reply |
| Claude Opus 5.5 | 1502 | 1435-1578 | 58/156 | agentic |
| GPT-6.2 Astra | 1472 | 1411-1552 | 51/163 | Codex CLI, one text reply (+1 repair) |
| Gemini 4 Hydrogen High, agentic | 1461 | 1402-1529 | 88/219 | Antigravity, agentic, a fresh session per city |
| *GPT-6.2 Sol (v1)* | 1435 | 1364-1501 | | Codex CLI, one text reply |
| Gemini 4 Carbon High (partial: 2 cities) | 1319 | not meaningful | 1/6 | agy CLI, one text reply |
| Gemini 4 Hydrogen High | 1314 | 1228-1391 | 43/219 | agy CLI, one text reply (+1 repair) |
| GPT-6.1 Sol | 1294 | 1192-1350 | 21/109 | Codex CLI, one text reply |
| Claude Haiku 5.5 | 1108 | 934-1202 | 8/109 | agentic |
| GPT-6.1 Terra | 1027 | 865-1116 | 5/109 | Codex CLI, one text reply |
| GPT-6 Luna | 885 | 626-1000 | 2/109 | Codex CLI, one text reply |

**Agentic against blind, same model, same city:** Neon agentic beat Neon blind 36-19 (mean judge score 6.80 against 5.84). Hydrogen agentic beat Hydrogen blind 41-14 (6.67 against 5.24). Each model gained about 150 Elo from being able to look at its own work and revise. Agentic Neon also beat Fable 33-21, but lost to Astra 6.3 21-34. Agentic Carbon beat Neon 42-13 and Fable 28-26 and lost to Astra 6.3 17-38 (mean judge score 6.48). Its two cities against blind Carbon went 2-0.

Italic rows are the v1 painters as anchors. Their numbers move slightly from the v1 board because the fit now includes the new pairs.

## Caveats

- **Harnesses differ by vendor, as in v1, except for the three agentic Gemini rows.** The Claude painters ran as agents that could look at their picture and revise it (`claude-painter-prompt.txt`). The Gemini (`gemini_harness.py`) and OpenAI painters wrote one program blind from the packet, with one repair if it crashed. That gap favours the Claude rows.
- **Fewer comparisons than v1.** The new painters were never compared with each other, so their order relative to one another rests on the anchors alone. The top four also met Astra 6.3, while the rest met only Neon and Fable.
- **Rerun checks.**
  - Sonnet passed 55/55 and Haiku 55/55. Sonnet's Zemrude and four Haiku cities were repainted once after failing the check: a dynamic import, and repeated pass names that broke ledger replay.
  - Opus passed 52/52. Its other three pictures (Irene, Moriana, Valdrada) are the v1 ones.
  - Hydrogen and Carbon reran byte-identical on the Mac where they were painted. A cloud rerun matches to rounding noise.
  - The OpenAI rows reran byte-identical on the PC where they were painted. They wrote no ledgers.
  - Agentic Neon and agentic Hydrogen each passed 55/55 under `tools/calvino_agentic.py collect` on the Mac. An audit of the 110 worker transcripts found no image-generator and no web-search calls.
  - Agentic Carbon passed 55/55 under `collect` on the PC where it painted, with byte-identical reruns, no image-generator calls and no refused commands. One Fable pair (of 166) got no usable verdict and is left out.

## Files

- `board.json`: the joint fit (`elo`, `elo_ci`), the same numbers on the v1 scale (`elo_v1_scale`, `elo_ci_v1_scale`), wins in the new pairs, and mean scores.
- `pairs.json`: every new pair in the same shape as `../pairs.json`.
- `entries/<painter>/<city>.jpg`: exactly the pictures that were judged, with the long edge at most 1600 px.
- `judge_more.py`: the schedule and the fit. Its judge call matches `tools/calvino_judge.py`.
