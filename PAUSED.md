# Paused: brush module (feat/brush)

Paused at the coordinator's request before any module code was written. Nothing pushed, no PR.

## Done
- Worktree on `feat/brush` off `origin/main` (5c3fefc).
- Surveyed the repo: `atelier/mediums/engine.py` already has an oil `Canvas` with IMPaSTo-style
  transfer constants, a Kubelka-Munk film (`km_over`), linen grain, drag, splay and raking light.
  A new brush module should reuse or deliberately replace these, not duplicate them by accident.
- Read the shared brush code (a numba tapered-bristle rasteriser, 3-channel KM pigments, an oil
  pipeline). It needs numba and opencv; the repo depends only on numpy, scipy and Pillow.
- Installed numba 0.68.1 into the 3.12 interpreter (numpy 2.4.4 unchanged).
- Legacy harness baseline was started but stopped for the pause; it has not yet been confirmed.

## Next (if the approach stands)
1. Run `py -3.12 -m atelier.harness.run` and confirm "all 24 cases reproduce".
2. Write `docs/specs/brush.md` and `docs/specs/brush-review.md` (prior art and licences: IMPaSTo,
   Hertzmann 1998, libmypaint smudge (ISC), Chu et al. 2010; own KM, no Mixbox).
3. Build `atelier/brush/`: tracked bristles with per-bristle reservoir and pickup buffer
   (bidirectional transfer, KM mixing), height map, linen-like weave, raking light, Hertzmann
   planner, plus drawing helpers (hair-lock paths along a flow field, form-following strokes
   from a normal or shading guide). Decide whether numba becomes an optional extra.
4. Tests, `compare_brush.py` writing `docs/brush.png`, docs, draft PR, Codex review.
