# Spec review: photogram

Self-review of `photogram.md` before building. Verdict: build-ready after the
changes below, which are folded into the spec or the build.

| Lens | Finding | Resolution |
| --- | --- | --- |
| Completeness | Positive mode did not say whether the print is mirrored. | Printed through the back of the negative (base to emulsion), so not mirrored and part masks keep their coordinates. This also explains the softer, fibrous positive. |
| Completeness | A moved hand is two shapes; their parts could collide. | Parts are keyed by shape `name`; duplicate names in one print raise `ValueError`. |
| Integration | New files only. No existing builder, medium, profile or harness expectation changes. | Confirm with the legacy harness before and after. |
| Scope | Tremor could balloon cost if averaged at full resolution. | Warp only the shape's padded box, with a fixed small number of sub-poses. |
| Physics | Creep fog must not grey contact areas, or pressed pads lose their crisp edge. | Creep strength is a saturating function of lift and is zero at contact. |
| Physics | An after-print dye is invisible on dense black. | Documented; the accent is meant for light areas (shapes in a negative, ground in a positive). |
| Adversarial | Fibres and dust could form glyph-like marks. | Fibres are short curved segments at random angles; lint hairs are long open curves; no closed loops or strokes in letter shapes. The demo is checked by eye at full size. |
| Adversarial | "Not flat" tests could pass on pure noise. | Also require the hand interior mean to stay light (well above mid-grey) in a negative. |
