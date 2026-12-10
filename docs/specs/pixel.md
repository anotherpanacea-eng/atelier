# Pixel sprites: one grid format and one render script

Card ATL-PIXEL-1. Several projects drew small pixel kits on their own: an icon set, a status
loop, a teaching cast and a period cast. Each had its own palette, its own sprite JSON and its own
render script. This spec replaces the scripts with one module and the formats with one format.
The palettes and casts stay with each project, outside this repo, so two projects' art can't be
linked through shared colours or shared figures.

## What lives where

| Thing | Where | Why |
|---|---|---|
| Format, render script, checks, tests | `atelier/pixel/` and `tests/test_pixel.py` | shared code |
| One generic example (palette and three plain sprites) | `docs/pixel/example/` | documentation and test fixture |
| A project's palette and cast | that project's own folder (Dropbox, project files) | keeps projects visually unlinkable |
| Rendered PNG/SVG and contact sheets | the project's folder, never the repo | outputs follow their inputs |

The repo never holds a project's palette, sprite drawings, cast names or renders. The example in
`docs/pixel/example/` is invented for this repo and must not be copied into a project as its
palette. A project picks its own colours.

## Files

### Palette (`atelier-pixel-palette/1`)

```json
{
 "schema": "atelier-pixel-palette/1",
 "colors": {"ink": "#1E1E24", "paper": "#D9D9D4", "accent": "#A8322D"}
}
```

- `colors` maps a name to a colour. Names match `[a-z][a-z0-9_]*`. Colours are `#RRGGBB`
  (either case; output is lower case).
- Optional `note` (free text). No other keys.

### Cast (`atelier-pixel/1`)

```json
{
 "schema": "atelier-pixel/1",
 "palette": "palette.json",
 "sprites": [
  {
   "name": "cup",
   "width": 6, "height": 5,
   "keys": {"K": "ink", "W": "paper", "R": "#A8322D"},
   "variants": {"dark": {"W": "ink", "K": "paper"}},
   "rows": ["KKKKK.", "KWRWKK", "KWWWK.", "KWWWK.", ".KKK.."],
   "note": "free text"
  },
  {
   "name": "blink",
   "width": 4, "height": 2,
   "keys": {"K": "ink"},
   "frames": [["K..K", "...."], ["....", "K..K"]],
   "frame_ms": 350
  }
 ]
}
```

- Files are strict UTF-8 JSON. A repeated member name in any object is an error. Integers are
  JSON integers (not `true`/`false`, not `8.0`).
- `palette` (optional): a relative path string (no drive, no root) from the cast file's folder,
  validated even when `--palette` overrides it. The CLI's `--palette`
  overrides it and is resolved against the current directory. With neither, keys may only use
  `#RRGGBB` literals or `null`.
- `sprites`: a non-empty list. Sprite `name` matches `[a-z0-9][a-z0-9_]*` (no hyphen, so output
  names can't collide) and is unique in the file.
- `width`, `height`: integers 1 to 256.
- `keys` maps one character to a palette name, a `#RRGGBB` literal, or `null` (transparent).
  A key is one printable ASCII character other than space and `.`. `.` is always transparent.
  Every key and every variant entry is resolved, used or not, so a bad colour name fails.
- A sprite has exactly one of `rows` (one frame: a list of `height` strings, each `width`
  characters) or `frames` (a non-empty list of such row lists). `frame_ms` (positive integer) is
  allowed only with `frames` and is metadata for players; the renderer writes one image per frame.
- Every character in the rows is `.` or a key. Unused keys are allowed.
- `variants` (optional) maps a variant name (`[a-z0-9][a-z0-9_]*`, but not `f` followed only by
  digits) to a key-swap table, an overlay on the base `keys`. Each
  swapped key must already be in `keys`; the value follows the same rules as `keys`. A variant is
  the same drawing in other colours.
- Unknown fields on the file, the palette and each sprite are an error, so a typo fails loudly.
  `note` (a string) is allowed on the file and on each sprite. `keys`, `variants` and `colors`
  are open maps.

### Legacy shapes (read as-is, never written)

The loader reads the three shapes already in use so existing kits render without a rewrite:

A file with a `schema` other than the two below is an error. A file with no `schema` must match
exactly one untagged shape.

| Shape | Recognised by | Fields | Read as |
|---|---|---|---|
| `pixel-sprite/1`, one sprite per file | `"schema": "pixel-sprite/1"` | the sprite fields above (`name`, `width`, `height`, `keys`, `rows` or `frames`, optional `variants`, `frame_ms`, `note`) | one sprite; `keys` name colours in the palette given with `--palette` |
| icon grids | no schema; `palette` an object and `grids` an object; no `frames` | `palette`: one character to `#RRGGBB` or `null` (`.` must be `null`); `grids`: name to a list of equal-length row strings; optional `note` | one sprite per grid; its name is the grid key, lower-cased, with any character outside `[a-z0-9_]` replaced by `_`; a result that doesn't start with a letter or digit is an error |
| animation loop | no schema; `palette` an object and `frames` a list; no `grids` | `palette` as above; `frames`, `width`, `height`, optional `frameMs`, `note` | one sprite named from the file stem by the same rule; `frame_ms` from `frameMs` |

`render` and `check` accept a legacy file directly. `convert LEGACY --out FILE [--palette P]`
writes it as an `atelier-pixel/1` cast. Inline colours stay inline `#rrggbb` literals. For a
`pixel-sprite/1` file, `--palette` is required when its keys name colours; the output records
the palette as a path relative to the output file's folder (an error if no relative path exists,
for example across drives). The converted cast reloads to the same pixels and frame timing.

## Rendering

All output is a pure function of the normalised sprite, the resolved colours and the scale.
No timestamps, no platform text, no randomness.

- **Scales.** Whole numbers 1 to 8. Each grid pixel becomes an `s x s` block (nearest
  neighbour). Scales outside 1 to 8, and non-integers, are refused.
- **Size limits.** A rendered image is at most 2048 x 2048 pixels; a contact sheet at most
  16,777,216 pixels. Larger requests fail before anything is written.
- **Images per sprite.** One per (variant, frame): the base drawing first, then variants in
  sorted name order; frames in list order. File stem: `<name>`, then `-<variant>` if any, then
  `-f<i>` for every frame of a sprite that uses `frames` (even a single frame; `i` from 0), then
  `@<s>x`. The name rules make stems unique; the writer still checks for duplicates first.
- **PNG.** Indexed colour (type 3), bit depth 8, no interlace. If the image has any transparent
  pixel, palette index 0 is transparent (PLTE entry `000000`, a one-byte tRNS of `00`). The opaque
  colours follow in order of first appearance in a row-major scan of the 1x image. Two keys that
  resolve to the same colour share one entry. Rows use filter 0. IDAT is one chunk compressed with `zlib` level 9.
  Only the signature, IHDR, PLTE, tRNS (when needed), IDAT and IEND are written, in that order,
  with big-endian lengths and CRC-32 over type plus data. Distinct opaque colours plus one for
  transparency (if any) may not exceed 256, counted after variants and, for a sheet, after
  compositing. An all-transparent image is written with one black PLTE entry and `tRNS` `00`.
- **SVG.** `<svg xmlns="http://www.w3.org/2000/svg" width="W*s" height="H*s" viewBox="0 0 W H"
  shape-rendering="crispEdges">`, then one `<path>` per opaque colour in the same first-appearance
  order, `fill="#rrggbb"`, whose `d` lists that colour's maximal horizontal runs in row-major
  order, each written `M{x} {y}h{n}v1h-{n}z` and separated by one space. Attributes in the order
  shown, UTF-8, `\n` after every element including the last, no transform, stroke or comments.
  Files are written as bytes, so no newline translation. Transparent pixels draw nothing.
- **Byte identity.** Two renders of the same input produce the same bytes, in one process or two
  (hash seeds don't matter: no set iteration reaches the output). PNG bytes are fixed for a given
  `zlib` build; the decoded pixels don't depend on it. SVG bytes depend on nothing outside the
  input.
- **Writing.** Outputs are written to a temporary file in the target folder and moved into
  place, so a symlink at the target is replaced rather than followed. A target that is the same
  file as any input (cast or palette) is refused before anything is written. `--out` may not
  resolve inside the atelier checkout (project outputs never land in the repo); tests and the
  example write to a temporary folder.

## Contact sheet

`sheet` lays every image of a cast (all variants, all frames, in image order) on one canvas. The
layout is done at 1x and the whole sheet is then scaled once, so it obeys the same nearest-
neighbour rule. Cell width is the widest image plus `2 x gutter`; cell height is the tallest
image plus `2 x gutter` (`--gutter` default 2, a whole number >= 0). There are
`min(columns, images)` columns (`--columns` default 8, >= 1) and as many rows as needed. Image
`k` sits in column `k mod cols`, row `k div cols`, offset inside its cell by
`gutter + floor((max - size) / 2)` on each axis. `--background` (a palette name or `#RRGGBB`)
fills the whole canvas, unused cells included; without it the sheet is transparent. It writes
`_sheet@<s>x.png` and `_sheet@<s>x.svg` (the underscore can't start a sprite name) with the same
pixels. The SVG draws an optional background `<rect>`, then one `<g>` per image holding a
`<title>` with its stem and its paths in sheet coordinates; viewers that show titles show them
when hovering painted pixels.

## Checks

`check CAST [--palette P]` validates the cast, then for every image and every scale 1 to 8:

1. renders the PNG and SVG twice and compares bytes;
2. decodes the PNG strictly (signature, exact chunk list and lengths, CRCs, IHDR fields, one
   complete zlib stream with nothing after it, palette indices), compares its pixels with an
   independent nearest-neighbour expansion of the 1x grid, and its palette with the specified
   order;
3. parses the SVG back (header, `viewBox`, every run), compares the grid it draws with the 1x
   grid and its paths with independently derived maximal runs in the specified order, and checks
   the SVG `width` and `height` against the PNG size.

The scales to check must be a non-empty list of valid scales. Decode errors are reported as
problems, not crashes.

It prints one summary line and exits non-zero on any mismatch. A project's own determinism test
calls this (or the same functions by path) on its private cast; nothing private enters the repo.

An optional browser comparison (rasterise the SVG in a pinned Chromium and diff against the PNG)
is out of scope for the module because it needs a browser; a project may run one if it wants the
extra assurance.

## Command line and import

`python -m atelier.pixel <command> ...`, or by path:
`python <atelier>/atelier/pixel/render.py <command> ...`. The module is standard library only, so
it runs from any project folder with any Python 3.10+, without installing atelier's numpy, scipy
or Pillow.

| Command | Does |
|---|---|
| `render CAST [--palette P] --out DIR [--scales 1-8] [--only NAME ...]` | writes PNG and SVG per image per scale |
| `sheet CAST [--palette P] --out DIR [--scale 4] [--columns 8] [--gutter 2] [--background C]` | writes the contact sheet |
| `check CAST [--palette P]` | the checks above |
| `convert LEGACY --out FILE` | writes a legacy shape as `atelier-pixel/1` |

`--scales` takes an ascending range `a-b`, a comma list (`1,2,4`) or one number; default `1-8`;
duplicates collapse and scales run in ascending order; anything outside 1 to 8 is an error.
`--only` takes base sprite names; an unknown name is an error before anything is written. `--out`
is created if missing; existing outputs are overwritten (see Writing). `convert` refuses to
write over its input or its palette. The by-path form works from any folder; `-m` needs atelier
importable (its checkout on `PYTHONPATH` or installed).

Python API (same module): `load_cast(path, palette=None)`, `render_png(image, scale)`,
`render_svg(image, scale)`, `images(cast)`, `contact_sheet(cast, ...)`, `check(cast)`.

## How a project uses it

1. Make a folder in the project's own space (not this repo): `palette.json`, `cast.json`, and an
   `out/` for renders.
2. Draw sprites as rows. Keep colour choices in the palette by name so a palette change recolours
   the whole cast.
3. `render`, `sheet`, `check` from that folder, pointing at atelier by path.
4. Keep a short style sheet there (grid size, outline rule, light direction, what each colour
   means). The style sheet is the project's, not atelier's.

Two projects must not share a palette file or copy sprites between casts. If a project wants a
figure another project has, it draws its own.

## Migration notes for the existing kits

- **Icon set (desktop app).** Its `sprites.json` is the icon-grid legacy shape; `render`/`check`
  read it now. Its build script also renders the vector master and packs ICO/ICNS, which stays in
  that repo; only the grid-to-PNG step could call this module. No change is required.
- **Status loop (web app).** The animation-loop legacy shape; reads as-is. Its React component
  draws the grid itself at runtime and needs no change.
- **Teaching kit and period kit.** Both use `pixel-sprite/1` with a named palette; read with
  `--palette`. Their `render.py` and `verify.py` can retire in favour of `render` and `check` once
  each project checks that the new PNGs decode to the same pixels as its old ones (bytes may
  differ: the old scripts wrote RGBA PNGs). Their palettes and casts stay in their project folders.
- **The parked garden kit.** When it resumes, it starts in this format with its own palette.

## Out of scope

Palette contrast scoring, animation playback (GIF, APNG, video), non-integer scaling, text
labels drawn into pixels, and any shared cast.
