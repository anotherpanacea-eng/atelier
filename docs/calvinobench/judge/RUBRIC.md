# The CalvinoBench judge

The automatic judge is meant to pick the way the owner picks. This rubric codifies his blind
same-city judgments and the notes he left on them. It is checked against his votes on cities it
was not written from (see "Calibration" below) before its scores count for anything.

The judge sees one city's whole brief, the same one the painters had, and two or more pictures of
that city, unsigned, at full size. It answers in JSON.

How to read the brief: "What the picture might hold" is a menu, so a picture may choose from it or
bring its own idea. "Leave out" is firm, and a picture that shows what it rules out has missed the
brief (rule 2). The size, the hands to shelve, the passes and the study folder are working notes
for the painter; don't mark a picture on them.

## What wins, in order of weight

1. **It reads as a place, at a glance.** At thumbnail size the picture is a city, seen from
   somewhere: a decided viewpoint, near and far, one light. A pattern, an emblem, a map or a
   diagram of the city's idea loses to a place that carries the idea. A picture that reads as
   static, texture or wallpaper loses to almost anything.
2. **It carries the brief's feeling and story.** The city's conceit is there to be found, and the
   feeling line is the mood. A handsome picture that has lost what the city is about loses to a
   plainer one that keeps it, but a picture that spells the idea out (labels, symbols, a cartoon
   of the concept) loses too.
3. **The medium is believable.** It looks made by a hand in a material: the brief's medium, done
   with conviction. Noise loses, whatever the medium was meant to be. Honour what the brief names: its medium, and any colour it singles
   out.
4. **Design decisions, not defaults.** Clean value structure, a set palette, deliberate
   composition and one or two specific, witty details (a tail out of a door, a single colour where
   the brief puts it) beat busy, even, everything-everywhere pictures.
5. **No greeting card.** Glowing windows, airbrushed skies, storybook charm, smiling faces,
   clip-art outlines and childish drawing lose. So does incoherence: a picture that makes the
   viewer ask what it is.

## Ties

Call a tie when both pictures are strong and the difference is taste, or when both are so weak
that neither deserves the win. Don't break a tie on technical polish alone.

## Scores

Besides the pick, give each picture a score from 1 to 10 for how good it is as a picture of this
city, on one scale for all cities:

- **9-10, great:** the owner would want more like it. A place, a mood, a material, a decision.
- **7-8, good:** works, with one clear weakness.
- **4-6, middling:** promising or competent, but needs another pass or another take.
- **1-3, terrible:** illegible, noise, incoherent, childish, or the medium failed.

The great and terrible shelves on the bench's pages come from these scores, averaged over
judges. The shelves are experimental: calibration checks the judge's picks, and a judge could
agree on every pick while putting pictures on the wrong shelf. They need checking against the
owner's own quality calls before they count.

## Answer

The pick is one of the letters shown, or `"tie"`. Every picture shown gets a whole-number score
from 1 to 10, and the picked picture gets the highest score. For two pictures:

```json
{"pick": "A", "scores": {"A": 7, "B": 4}, "why": "one sentence"}
```

An answer that breaks these rules is not saved, and the decision is asked again on the next run.

## Calibration

`owner-judgments.json` holds the owner's 110 blind same-city decisions (round one, and Neon
against his round-one pick), split by city into `tune` and `holdout`. This rubric was drafted from his
notes on `tune` cities, but it is not blind to `holdout`: the colour rule (rules 3 and 4,
"any colour it singles out", "a single colour where the brief puts it") matches his one public
note about colour, which is on a `holdout` city, and six of the seven public notes on these
decisions are on `holdout` cities. Read holdout agreement on colour with that in mind. Agreement is reported per split and per round, on decisions he
didn't call a tie, with any unanswered decisions counted.

- **This judge is not calibrated yet.** On 2026-12-21 the judge changed in two ways. It now
  reads the whole brief, where it used to see only the feeling line and medium, and it is asked
  every decision twice, with the pictures' letters reversed the second time. The old judge leaned
  on order: across the v1 league and the extra-painter pairs the picture shown second won 1,166 of
  1,974 times (59%). Agreement figures published with v1 (`docs/calvinobench/v1/`) belong to the
  old judge. Run `holdout` again, and report how many decisions split on order, before this judge's
  scores count.
- **Briefs.** The judge reads each city's whole brief as it stood in round one
  (`4c6b72d`), stored in `round-one-briefs.json`. A decision whose two
  pictures were painted from different briefs is marked `same_brief: false` there and left out:
  the Neon-vs-pick decisions in the 14 cities whose feeling or medium changed before Neon
  painted them (`b48bf33`), and the three where Neon's v2 was painted from a revised brief body
  (Leonia, Despina, Raissa). Zoe's medium also changed, but Neon's Zoe came from the earlier
  revision round on the round-one brief, so it stays in. That leaves 93 of 110 decisions
  (`tune` 51, 44 not ties; `holdout` 42, 40 not ties). Membership is data, so later brief edits do not move it.
- **Baseline.** A Sonnet 5.5 judge with the bench's built-in prompt and no rubric matched the owner on 19 of 24 decided
  round-one `holdout` cities (16 of 23 on `tune`; 35 of 47 overall). Compare the rubric judge on
  the same round-one `holdout` cases. It is not a no-rubric control: that prompt
  (`atelier/bench/calvino.py`) already tells the judge to penalise scattered marks, greeting-card
  gloss and diagrams, and it saw the full feeling text and one labelled contact row. There is no
  such baseline for the Neon round.
