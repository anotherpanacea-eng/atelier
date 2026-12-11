# Going public

The checklist for making this repository public. The owner flips visibility; everything else
here can be done or checked by an agent first. Tick each line in the PR that changes it, or
note why it was skipped.

## Before the flip

- [ ] **Open PRs landed or closed.** Every open PR either merged or closed with a note, so no
      draft with private context goes public with the repo.
- [ ] **Full-history leak check.** Run
      `python tools/leak_check.py --range $(git rev-list --max-parents=0 HEAD)..HEAD --words-file PATH`
      plus `--all` on the work tree, with the owner's word list kept outside the repo. Zero
      findings. The list guards the owner's private corpus (pen names, book and character
      names, manuscript text), and the owner decided on 2026-12-10 that his own name is not on
      it and that history is not rewritten.
- [ ] **Commit identities.** Some early commits carry the owner's personal email as author.
      Making the repo public publishes them. Accept that, or rewrite before the flip (a
      rewrite changes every hash after the first such commit and breaks open branches).
- [ ] **Licence.** There is no `LICENSE` file. Pick one for the code and one for the pictures
      and briefs (the owner's call), add it, and name it in the README.
- [ ] **README read.** The install note says the repo is private; drop that clause. Point the
      README at [CalvinoBench](calvinobench/README.md) and the
      [freehand mode](method/freehand-canvas.md), the two things a visitor came for.
- [ ] **CalvinoBench state.** The round-one table matches the entries in
      `docs/calvinobench/round-1/entries/`, and any round still running is marked as running.
- [ ] **No source images.** Only pictures made in code, contact sheets of them, and comparison
      plates live here. No reference photos, study-folder pictures or owner uploads.
- [ ] **Machine paths.** No local machine names, drive letters or synced-folder paths in docs
      or code beyond generic mentions.

## The flip

- [ ] The owner changes visibility in the repository settings.
- [ ] Check that `/plugin marketplace add anotherpanacea-eng/atelier` works from a machine with
      no GitHub access to the account.
- [ ] Check that both workflows still run (`leak-check.yml` reads its word list from a secret,
      which stays secret on a public repo; forks don't get it, so a fork PR's leak check warns
      and passes).

## After the flip

- [ ] Turn on secret scanning and push protection (free on public repos).
- [ ] Protect `main`: PRs only, merge commits, leak check required.
- [ ] Hosted Actions minutes are free on public repos, so the full test suite can run on every
      non-draft PR instead of by hand. Change `tests.yml` if wanted.

## Provenance of the picture files

Pictures in this repo are the files the painters' scripts wrote, with no embedded provenance
metadata. Their provenance is the rerun: `python -m atelier.method.provenance` makes the picture
again from the script and seed and compares it byte for byte. Copies of the same pictures that
passed through Claude's project file store carry an Anthropic C2PA manifest stamped on export;
those copies are not byte-identical to the originals, so check provenance against the files here.
