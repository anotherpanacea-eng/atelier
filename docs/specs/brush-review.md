# Spec review: loaded brush

Self-review of `brush.md` before building. Verdict: build-ready after the changes below, which
are folded into the spec or the build.

| Lens | Finding | Resolution |
| --- | --- | --- |
| Integration | A third canvas would split the oil state in two. | `OilCanvas` subclasses `engine.Canvas` and uses its arrays and KM helpers; `engine.py` is not edited, so legacy renders cannot move. |
| Integration | The shared in-house rasteriser needs numba and opencv; the repo needs neither. | Port the ideas (taper profile, glaze normalisation) to numpy/scipy; no new dependency. |
| Physics | Volume conservation can fail where two bristles take paint from one pixel in the same step. | Pickup at a pixel is split by the number of samples on it in that step, so a pixel can never give more than it holds. The post-stroke levelling is optional (`flow=0` for exact conservation). |
| Physics | A thin film of a loaded light paint read as a glaze, so loaded strokes looked transparent. | Laid paint has an optical thickness several times its height (body colour hides); the height still drives the relief. |
| Physics | Furrows modulating the colour made loaded strokes show the ground in lines. | Furrows modulate the height only; the colour of a clump is evened. |
| Appearance | A one-pixel sample per bristle aliased into gaps between bristles. | Each bristle wets two half-weight samples either side of its centre line. |
| Appearance | A regular weave reads as a printed screen at close crop. | Threads at gamma-distributed spacing, own thickness, wander and slubs; the weave's relief fades fast under paint. |
| Scope | Spectral KM, 3D bristle dynamics and drying chemistry would each be a card. | Out of scope, listed. |
| Performance | One numpy step per 0.6 px is slow for big brushes. | Steps are processed in chunks of a fraction of the brush width; the brush state updates per chunk. |
| Adversarial | Tests of "dirtying" could pass on noise. | The test compares red minus blue of the brush colour before and after, and checks the next stroke on clean ground. |
| Privacy | Demo must be generic. | Swatches and a procedural still life (jug, fruit, checked cloth); no figures, faces or text. |
