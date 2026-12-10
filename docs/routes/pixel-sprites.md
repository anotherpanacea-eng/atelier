# Route: pixel sprites

For small pixel art drawn by hand as grids: icons, motif sets, cast sheets, loops and covers built
from sprites. Format and rules: [docs/specs/pixel.md](../specs/pixel.md). Script:
`atelier/pixel/render.py` (standard library only; run it by path).

1. Make a folder in the project's own space, outside this repo: `palette.json`, `cast.json`, a
   style sheet, and `out/`.
2. Pick the project's own palette. Never reuse another project's palette or sprites; the projects
   must stay visually unlinkable.
3. Draw sprites as rows of characters. `check` validates the cast and proves byte-identical,
   nearest-neighbour PNG and SVG at 1x-8x; `render` writes them; `sheet` writes a contact sheet.

The script refuses to write inside the atelier checkout. This route uses none of the painting
method's tools, and the painting method uses none of its.
