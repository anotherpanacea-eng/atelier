# CalvinoBench agentic runs (Codex, Antigravity)

In the v1 "more models" table (`../v1/more-models/`), the Claude painters worked as agents. They wrote `draw.py`, ran it, looked at the picture and revised it up to two times. The Gemini and OpenAI painters wrote one program blind, with one repair if it crashed, and they ranked lower. This kit gives Codex and Antigravity the same loop inside their own harnesses, so the comparison is fair.

## 1. Set up a run

Do this from an atelier checkout at main (the v1 briefs are frozen at 3dfdf4d), in a Python with numpy, Pillow and scipy:

```sh
python tools/calvino_agentic.py setup --label codex-astra63 --root ~/calvino-runs
python tools/calvino_agentic.py setup --label agy-hydrogen  --root ~/calvino-runs
```

Add `--cities zoe,trude,hypatia` for a trial. Each run folder gets:

- `AGENTS.md`: the painter's rules. Both Codex and Antigravity read it from the workspace.
- `PROMPT.md`: the prompt to paste.
- `QUEUE.md`: the cities in order.
- One folder per city, holding only `PACKET.md`.
- `look/`: scratch space for viewing pictures.

Keep each run folder outside any git repository, so the agent cannot see the briefs' history, the judge, or other painters' pictures.

## 2. Run it

**Codex** (CLI or desktop):

- Open a session with the run folder as the workspace. For the CLI, `cd ~/calvino-runs/codex-astra63 && codex`.
- Choose the model and effort, then paste the prompt from `PROMPT.md`.
- Codex can open the JPEGs in `look/` with its image viewer. Turn web search off.

**Antigravity** (agy or the app):

- Open the run folder as the workspace, choose the Gemini model, and paste the prompt.
- Allow shell commands for `python` in this folder.
- The rules forbid the built-in image generator. Check the conversation for `generate_image` or `image-generator` calls afterwards: a city that used one is excluded.

**Fairness.** Use one fresh session per city where you can (the per-city prompt in `PROMPT.md`), since that is how the Claude painters ran. One long session working through the whole queue is fine too, but say so, because later cities can benefit from what the agent learned earlier.

Check progress at any time:

```sh
python tools/calvino_agentic.py status --run ~/calvino-runs/codex-astra63
```

## 3. Check and collect

Run this on the machine that painted:

```sh
python tools/calvino_agentic.py collect --run ~/calvino-runs/codex-astra63
```

It reruns every finished city through the same provenance check as v1 (`atelier.bench.calvino check`), which requires a byte-identical rerun with ledger replay. It writes `check.json`, and writes `entries/<label>/<city>.jpg` for the cities that pass (removing stale JPGs for cities that fail). Pass `--cities zoe,trude` to recheck a subset and merge into `check.json`, or `--timeout N` to override the 900 s per-city limit. Only passing cities are judged.

## 4. Judge into the more-models table

Use `../v1/more-models/judge_more.py`. In a folder holding that script, `briefs/` (`docs/briefs/invisible-cities/`), `rubric-v0.md`, `pairs.json` (from `../v1/`), and `entries/` with the v1 anchors (`../v1/entries/{astra,fable,neon,sol}`) plus the new painter's folder, run:

```sh
python judge_more.py --anchors neon,fable --new codex-astra63
python judge_more.py --anchors astra --new codex-astra63   # if it lands near the top
python judge_more.py --fit
```

This uses the same judge, rubric and schedule as the more-models table, so the new row sits on the same scale. Shift the fitted ratings by the offset that keeps the four v1 anchors (`astra`, `fable`, `neon`, `sol`) at their v1 mean (as `v1_scale_offset` does in `../v1/more-models/board.json`; include the existing `more-models` pairs in `pairs/` if you want a single joint fit). Label the row with its harness: "agentic (Codex)" or "agentic (Antigravity)".
