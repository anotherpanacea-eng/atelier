# Independent pixel spec review

Reviewer: Codex (cross-vendor), read-only, 2026-12-09. Verdict on the first draft: needs rework.
All findings were folded into the spec before the build.

| # | Finding | Resolution |
| --- | --- | --- |
| 1 | Output names could collide (`cup-dark` sprite vs `dark` variant, `-f0`, a sprite named `sheet`). | Names drop `-`; variants can't look like `f<digits>`; a `frames` sprite always gets `-f<i>`; sheet files start with `_`; the writer checks for duplicate names first. |
| 2 | Outputs could overwrite inputs through hard links or symlinks. | Same-file check against cast and palette before writing; temp file plus rename so a link is replaced, not followed. |
| 3 | Legacy shapes could match twice; fields and names underspecified. | Unknown schemas fail; untagged files must match exactly one legacy shape; fields listed per shape; one name rule. |
| 4 | `convert` had no way to name a palette. | `convert --palette`; recorded relative to the output; error when no relative path exists; round trip tested. |
| 5 | The 256 limit must count transparency. | Stated and tested (256 opaque passes, 256 plus transparent fails); all-transparent images specified. |
| 6 | Sheet size and render cost unbounded. | Sprite sides at most 256 (2048 px at 8x); sheet at most 16,777,216 px; columns >= 1, gutter >= 0; checked before writing. |
| 7 | Privacy rests on discipline alone. | `--out` may not resolve inside the checkout; the example is invented and labelled as no project's palette; migration notes stay generic. |
| 8 | Sheet geometry ambiguous. | Layout at 1x with independent max width and height, a stated offset formula, then one scale. |
| 9 | Sheet SVG titles vs shared paths. | One `<g>` per image with its `<title>` and its own paths. |
| 10 | Byte identity lacked a serialization contract and cross-process test. | Exact SVG bytes specified; PNG bytes scoped to the zlib build; a test renders in two processes with different hash seeds. |
| 11 | JSON strictness (duplicate members, booleans, Unicode keys, unused keys). | Duplicate members rejected; booleans and floats rejected; keys are printable ASCII; every key resolved. |
| 12 | CLI scales, `--only` and path rules incomplete. | Grammar and default given; unknown `--only` names fail before writing; palette path rules stated. |
| 13 | The spec's example didn't validate. | Fixed; the repo example is checked by the tests. |
