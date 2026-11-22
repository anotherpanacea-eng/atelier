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
- Tests protect behaviour, contracts, reproduced bugs or stable safety boundaries. Run
  `python -m pytest -q` (about five minutes) before pushing.
- PRs open as drafts and merge with a merge commit, never squash.
