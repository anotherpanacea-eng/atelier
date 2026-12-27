# CalvinoBench v1: more models (exhibition table)

This table is an exhibition. It is kept apart from the main v1 board in `../README.md`, whose rows and files it does not change.

Eight more models painted all 55 v1 cities, and a ninth painted two. They used the same frozen briefs (atelier commit 3dfdf4d) and the same packet (`python -m atelier.bench.calvino packet`). On 2026-12-13, Neon High and Hydrogen High painted all 55 again, this time agentically in Antigravity with the kit in `../../agentic/`: render, look, revise. Carbon High did the same on 2026-12-13 and 12-14. Claude Opus 5.6 and Sonnet 5.6 painted all 55 later in December 2026, and were judged on 2026-12-26. The same judge as v1 compared every picture: Claude Sonnet 5.5 with the frozen v0 rubric (`../rubric-v0.md`), one sandboxed call per pair that can only read the two pictures.

**Schedule.** The v1 league compared every painter with every other. Here each new picture was compared only with pictures of the same city:

- Neon and Fable, for every new painter.
- Astra 6.3 as well, for the strongest new painters: the four from the first round, plus the three agentic Gemini runs, Opus 5.6 and Sonnet 5.6.
- For agentic Hydrogen and agentic Carbon, the blind picture of the same model as well (Carbon has only two).

That makes 1,964 new pairs, with 0 ties (328 of them for the two 5.6 models). They were fitted together with the 338 v1 pairs (`../pairs.json`) by the same Bradley-Terry fit, `atelier.bench.calvino.elo`. The scale was then shifted by -36 so that the four v1 painters keep their v1 mean. Intervals come from resampling cities 300 times. Adding the agentic rows moved the earlier rows by 45 points at most (blind Carbon, which rests on two cities); every other row moved 5 points or less. Adding the two 5.6 models on 2026-12-26 moved blind Carbon by 10 points and every other row by 4 or less.

| painter | Elo (v1 scale) | 95% interval | won / judged | how it painted |
|---|---|---|---|---|
| Claude Opus 5.6 | 1936 | 1847-2048 | 138/164 | agentic: writes, runs, looks and revises |
| Claude Sonnet 5.6 | 1790 | 1728-1870 | 116/164 | agentic: writes, runs, looks and revises |
| *GPT-6.3 Astra (v1)* | 1779 | 1729-1848 |  | Codex CLI, one text reply |
| Gemini 4 Neon High, agentic | 1658 | 1602-1736 | 90/164 | Antigravity, agentic (render, look, revise), a fresh session per city |
| Gemini 4 Carbon High, agentic | 1645 | 1591-1714 | 89/166 | Antigravity, agentic, run through the queue by a scheduled task on the PC |
| Claude Sonnet 5.5 | 1616 | 1555-1695 | 81/164 | agentic: writes, runs and looks at its own code (up to two revisions) |
| *Claude Fable 5.2 (v1)* | 1583 | 1526-1650 |  | agentic |
| *Gemini 4 Neon High (v1)* | 1508 | 1454-1575 |  | agy CLI, one text reply |
| Claude Opus 5.5 | 1502 | 1434-1578 | 58/156 | agentic |
| GPT-6.2 Astra | 1472 | 1410-1547 | 51/163 | Codex CLI, one text reply (+1 repair) |
| Gemini 4 Hydrogen High, agentic | 1462 | 1407-1530 | 88/219 | Antigravity, agentic, a fresh session per city |
| *GPT-6.2 Sol (v1)* | 1436 | 1363-1509 |  | Codex CLI, one text reply |
| Gemini 4 Carbon High (partial: 2 cities) | 1329 | not meaningful | 1/6 | agy CLI, one text reply |
| Gemini 4 Hydrogen High | 1315 | 1235-1390 | 43/219 | agy CLI, one text reply (+1 repair) |
| GPT-6.1 Sol | 1296 | 1210-1364 | 21/109 | Codex CLI, one text reply |
| Claude Haiku 5.5 | 1110 | 912-1213 | 8/109 | agentic |
| GPT-6.1 Terra | 1029 | 838-1127 | 5/109 | Codex CLI, one text reply |
| GPT-6 Luna | 887 | 620-1001 | 2/109 | Codex CLI, one text reply |

**Agentic against blind, same model, same city:** Neon agentic beat Neon blind 36-19 (mean judge score 6.80 against 5.84). Hydrogen agentic beat Hydrogen blind 41-14 (6.67 against 5.24). Each model gained about 150 Elo from being able to look at its own work and revise. Agentic Neon also beat Fable 33-21, but lost to Astra 6.3 21-34. Agentic Carbon beat Neon 42-13 and Fable 28-26 and lost to Astra 6.3 17-38 (mean judge score 6.48). Its two cities against blind Carbon went 2-0.

**The 5.6 models.** Opus 5.6 beat Astra 6.3 in 42 of 55 cities, Fable in 47 of 54 and Neon in 49 of 55. It leads both Astra and Sonnet 5.6 in at least 99% of the resamples. Sonnet 5.6 beat Astra in 27 of 55, Fable in 44 of 54 and Neon in 45 of 55, and is level with Astra: it leads in 56% of the resamples.

**Is it still the same judge?** On 2026-12-26 the judge saw 40 of the 2026-12-13 pairs again and picked the same winner in 31. The rule, set beforehand, was that fewer than 28 would have kept the new pairs out of this table.

**A second judge from outside Anthropic.** On 2026-12-27 Gemini 4 Neon High judged the same 328 pairs with the 5.6 models: same pictures, rubric, prompt and picture order, with painters' names hidden. It also judged the 110 pairs against Astra 6.3 with the two pictures swapped. How the result would be read was fixed beforehand. These answers are not part of the ratings above, which rest on Sonnet 5.5 alone.

| | Neon High | Sonnet 5.5 |
|---|---|---|
| Opus 5.6 against Astra 6.3 | 68% of cities (56-80%), both orders | 76% (65-87%), one order |
| Sonnet 5.6 against Astra 6.3 | 57% (45-68%), both orders | 49% (36-62%), one order |
| A Claude picture over Astra's | 64% of 110 pairs (54-74%) | 63% (52-73%) |
| Neon's own picture over a 5.6 one | 7% of 110 pairs (2-12%) | 15% (7-23%) |

Both judges put Opus 5.6 ahead of Astra, and for both the interval for Sonnet 5.6 includes an even split. They named the same winner in 266 of the 328 pairs. Neon picked its own pictures less often than Sonnet 5.5 picked them. Swapping the pictures changed Neon's verdict in 17 of 110 pairs. The last two rows use the shared picture order. Ties count half, and intervals come from resampling cities. Two AI judges can still share a taste that people don't.

Italic rows are the v1 painters as anchors. Their numbers move slightly from the v1 board because the fit now includes the new pairs.

## Caveats

- **Harnesses differ by vendor, as in v1, except for the three agentic Gemini rows.** The Claude painters ran as agents that could look at their picture and revise it (`claude-painter-prompt.txt`). The Gemini (`gemini_harness.py`) and OpenAI painters wrote one program blind from the packet, with one repair if it crashed. That gap favours the Claude rows.
- **Fewer comparisons than v1.** The new painters were never compared with each other, so their order relative to one another rests on the anchors alone. The four strongest first-round newcomers, the agentic Gemini runs and the 5.6 models also met Astra 6.3, while the rest met only Neon and Fable.
- **The judge is Claude Sonnet 5.5, and the 5.6 models are its successors.** It agreed with the benchmark owner's own picks, made with painters' names showing, on 39 of 64 of the same pairs.
- **The packets differ slightly.** Every painter in this table had the final v1 packet. For cities whose brief never changed, the v1 pictures by Fable, Sol and Astra came from an earlier packet with the same brief but without general lessons 4 and 5 (see `docs/briefs/invisible-cities/AUDIT-v1.md`).
- **Rerun checks.**
  - Sonnet passed 55/55 and Haiku 55/55. Sonnet's Zemrude and four Haiku cities were repainted once after failing the check: a dynamic import, and repeated pass names that broke ledger replay.
  - Opus passed 52/52. Its other three pictures (Irene, Moriana, Valdrada) are the v1 ones.
  - Opus 5.6 passed 55/55 and Sonnet 5.6 passed 50/55, checked on 2026-12-26 on the PC where they were painted (atelier commit 35050250, Python 3.12). The five that failed are Sonnet's Octavia, Perinthia, Phyllis, Sophronia and Zenobia. The cause is a version difference: the painters worked under Python 3.13. Run directly under the painters' setup, all five programs give the same picture byte for byte. That match comes from running each `draw.py` by itself, because the checker could not start under Python 3.13 on that PC: it launches programs with `-E -s`, which hides the folder where that Python keeps its packages.
    - Painters' setup: Python 3.13.14, Pillow 13.0.0, numpy 2.4.4, scipy 1.17.1.
    - Checker's setup: Python 3.12.10, Pillow 12.2.0, numpy 2.4.4, scipy 1.17.1.
    - Both on Windows 11 Enterprise, build 10.0.26300.10253. These versions were read on 2026-12-26, after the painting was done.
  - Hydrogen and Carbon reran byte-identical on the Mac where they were painted. A cloud rerun matches to rounding noise.
  - The OpenAI rows reran byte-identical on the PC where they were painted. They wrote no ledgers.
  - Agentic Neon and agentic Hydrogen each passed 55/55 under `tools/calvino_agentic.py collect` on the Mac. An audit of the 110 worker transcripts found no image-generator and no web-search calls.
  - Agentic Carbon passed 55/55 under `collect` on the PC where it painted, with byte-identical reruns, no image-generator calls and no refused commands. One Fable pair (of 166) got no usable verdict and is left out.

## Files

- `board.json`: the joint fit (`elo`, `elo_ci`), the same numbers on the v1 scale (`elo_v1_scale`, `elo_ci_v1_scale`), wins in the new pairs, and mean scores.
- `pairs.json`: every new pair in the same shape as `../pairs.json`.
- `pairs-neon.json`: Neon High's answers on the 328 pairs with the 5.6 models, in the same shape as `pairs.json`, plus `shown_first`, the painter whose picture was labelled A.
- `pairs-neon-swapped.json`: the 110 pairs against Astra 6.3 again, with the pictures the other way round.
- `entries/<painter>/<city>.jpg`: exactly the pictures that were judged, with the long edge at most 1600 px.
- `judge_more.py`: the schedule and the fit. Its judge call matches `tools/calvino_judge.py`.
