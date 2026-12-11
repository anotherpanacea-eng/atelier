# AGENTS.md: atelier

## Routes

The README's "What are you making?" table sends each job to one workflow (`docs/routes/`). Plates
follow the method below; teaching diagrams use the Pele skill; drawings from 3D use the opt-in NPR
kit; generated images are references only and never enter a plate. Skills live in `skills/`, one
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
  author/committer name and email a range adds for private words. A phrase also matches joined
  by punctuation or nothing (`a-b`, `a_b`, `AB`) and wrapped across lines, `#` comments included. The list lives only in the `ATELIER_LEAK_WORDS` Actions secret (set from a private Dropbox copy that is never shared by link), one word or
  phrase per line, never in the repo; without it the check warns and passes. Before a push, run
  it locally against a list kept outside the repo:
  `python tools/leak_check.py --range origin/main..HEAD --words-file PATH` (or set
  `ATELIER_LEAK_WORDS` or `LEAK_WORDS_FILE`). Use `--all` in place of `--range` to scan the whole work tree.
  Findings print the file and line and the word's number in the list, never the word.
- The same check also catches private prose pasted without any name (`tools/prose_fingerprint.py`).
  It reads a fingerprint file kept outside the repo: hashes of every 8-word run of the private
  fiction, no text. CI downloads it from a Dropbox folder whose share link is the `LEAK_CHECK_FOLDER_URL` secret (that folder holds only hashes, never readable names);
  locally pass `--prose-fingerprints PATH` or set `LEAK_PROSE_FINGERPRINTS`. A run of 12 or more
  matching words is a finding, printed as file, line and word count, never the words.
- PRs open as drafts and merge with a merge commit, never squash.
