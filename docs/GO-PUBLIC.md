# Going public

The checklist for making this repository public. The owner flips visibility; everything else
here can be done or checked by an agent first. Tick each line in the PR that changes it, or
note why it was skipped.

## Before the flip

- [ ] **Open PRs landed or closed.** Every open PR either merged or closed with a note, so no
      draft with private context goes public with the repo.
- [x] **Full-history leak check.** Done 2026-12-10/11: the owner's 37-name list against all 297
      commits, every branch and PR ref, file contents, paths and commit messages, zero matches;
      prose and image sweeps clean. The list guards the owner's private corpus (pen names, book
      and character names, manuscript text); his own name is not on it, and history is not
      rewritten. Re-run `python tools/leak_check.py --range ORIGIN..HEAD --words-file PATH` on
      anything that lands after the sweep.
- [x] **Commit identities.** Some early commits carry the owner's personal email as author or
      committer. The owner accepted publishing them (2026-12-11); no rewrite.
- [x] **Licence.** The owner chose MIT for the code and CC BY 4.0 for the pictures
      (2026-12-11): `LICENSE` and `LICENSE-pictures.md`. Name both in the README.
- [x] **README read.** Dropped "the repo is private" from the install note, pointed the README
      at [CalvinoBench](calvinobench/README.md) and [freehand mode](method/freehand-canvas.md),
      and named both licences (2026-12-11).
- [ ] **CalvinoBench state.** The round-one table matches the entries in
      `docs/calvinobench/round-1/entries/`, and any round still running is marked as running.
- [ ] **No source images.** Only pictures made in code, contact sheets of them, and comparison
      plates live here. No reference photos, study-folder pictures or owner uploads. The
      exceptions are the routes that log every generator call (the design handoff, results under
      `docs/handoff/*/results/`; CalvinoBench's enhanced division), labelled with the image model
      and keeping its watermark.
- [x] **No embedded provenance metadata.** An audit on 2026-12-11 found one image with an
      Anthropic C2PA manifest (`docs/water_day_night.jpg`, copied in from project files). Its
      APP11 segment was removed; a fresh render from the study script reproduces the result byte
      for byte, so the file is the original. Check new images the same way.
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
metadata. (Image-model results on the design-handoff route are the exception: they cannot be
rerun, so each result's size and sha256 are recorded beside its measurements, and the design that
went in can be rendered again from its page.) Their provenance is the rerun: `python -m atelier.method.provenance` makes the picture
again from the script and seed and compares it byte for byte. Copies of the same pictures that
passed through Claude's project file store carry an Anthropic C2PA manifest stamped on export;
those copies are not byte-identical to the originals, so check provenance against the files here.
