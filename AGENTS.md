# AGENTS.md: atelier

## Routes

The README's "What are you making?" table sends each job to one workflow (`docs/routes/`). Plates
follow the method below; teaching diagrams use the Pele skill; drawings from 3D use the opt-in NPR
kit. Generated images are references only and never enter a plate, except in a route that logs every generator call and is checked by its own tool (the design handoff, CalvinoBench's enhanced division). The design-rebuild route traces a generated design into a print file, which is never a plate. All such pictures are labelled with the image model and never compete with pure code. (Routes: `docs/routes/design-handoff.md`, `docs/calvinobench/enhanced/README.md`,
`docs/routes/design-rebuild.md`.) Skills live in `skills/`, one
folder each, and ship as the `atelier-skills` plugin (`.claude-plugin/`).

## Making a picture

Follow [docs/method/README.md](docs/method/README.md). In short: feeling brief plus lessons (a
packet), a study folder outside this repo, and an empty working folder where you write your own
paper and stroke code. Do not route a picture through `scene_kit.render` or another render
profile unless the owner asks for that look by name. Builders are optional checks, never traced.

When resuming a coding-model session as a painter, pass the model explicitly and confirm it from
the session log.

## Working on the repo

- New visual skills go in `skills/<name>/SKILL.md`, with a route page in `docs/routes/` when they
  add a job.
- Generic only. No pen names, imprint names, book or character names, the owner's prompts or
  briefs, manuscript text or source images. Before every push, grep the tree and every
  commit the push would newly publish, including commit messages.
- The package is grouped by role: `atelier/method/` (the front door), `atelier/hands/` (mark models
  to read), `atelier/checks/` (builders, never traced) and `atelier/kit/` (Scene pipeline, render
  profiles, harness; opt-in). Put new work in the folder that matches its job under the method.
- New helpers that support the method go in `atelier/method/`. New builders go in `atelier/checks/`
  and new mediums in new files; keep existing plates reproducible against the harness.
- Artists outside the repo import these modules by path. When a module moves, update their imports
  in the same change.
- Tests protect behaviour, contracts, reproduced bugs or stable safety boundaries. Tests that
  render a full plate or scene for several seconds carry `@pytest.mark.slow`. The quick suite,
  `python -m pytest -q -m "not slow"`, runs in under two minutes; the full suite,
  `python -m pytest -q`, takes about twelve. Run the quick suite while working and the full suite
  before pushing a change to a hand, check or kit module. Mark a new test slow when it takes more
  than about two seconds.
- CI: `.github/workflows/leak-check.yml` runs the leak check on every push to a PR, drafts
  included. `.github/workflows/tests.yml` runs the quick suite only on non-draft PRs (on
  ready-for-review and on later pushes) and skips diffs that touch only Markdown, except
  Markdown the tests read (`atelier/` and `docs/method/PACKET-TEMPLATE.md`). The full suite
  runs only when `tests.yml` is dispatched by hand (Actions tab, or
  `gh workflow run tests.yml --ref BRANCH`), because Actions minutes are billed here. Run the
  quick suite locally while a PR is a draft.
- The leak check (`tools/leak_check.py`) scans every blob, path, commit message and commit
  author/committer name and email a range adds for private words, and for private prose pasted
  without any name (`tools/prose_fingerprint.py`). Both inputs stay off GitHub, Actions secrets
  included: the word list (one word or phrase per line) and the prose fingerprint file (hashes of
  every 8-word run of the private fiction, no text) live in the owner's Dropbox. In CI,
  `leak-check.yml` therefore warns and passes; the owner's PC runs the real check: an on-demand
  sweep of every repo, all branches and PRs, before a repo goes public (fleet-coordination
  `tools/prose_sweep.py`), and locally before a push:
  `python tools/leak_check.py --range origin/main..HEAD --words-file PATH --prose-fingerprints PATH`
  (or set `LEAK_WORDS_FILE` / `ATELIER_LEAK_WORDS` and `LEAK_PROSE_FINGERPRINTS`). Use `--all`
  in place of `--range` to scan the whole work tree. A word phrase also matches joined by
  punctuation or nothing (`a-b`, `a_b`, `AB`) and wrapped across lines; a prose finding is a
  run of 12 or more matching words. Findings print the file and line and the word's number in
  the list or the run's length, never the words.
- PRs open as drafts and merge with a merge commit, never squash.
