# Study folder

Studio division, by maintainer ruling on 2026-12-18: a painter may study its own renders from a
non-generative tool, here Blender 4.3.2, the way other studio entries study public-domain
pictures. The renders are looked at only; nothing raster is imported.

**What the painter looked at.** For each city, Astra 6.3 High laid the brief out in Blender as
flat shapes, plates and marks, rendered it, looked, and revised. No outside pictures, earlier
entries or image-model output were in its study material. The number of render-look-revise
rounds was not recorded, and neither was the full content of the Codex task's workspace.

**What crossed into the code.** The shape coordinates in each `plan()`, Baucis's light polygons
between the projected joists included, were carried over by hand from the painter's own Blender
layouts, together with the mark and material recipes. No render pixels, depth maps or textures
were carried over, and Blender is not needed to rerun the programs. The pictures come only from
the standalone programs.

**Shared code.** Only `plan()` and `paint()` were written per city. The mark, noise, finish and
command-line code (lines 1-74 and the closing lines of every `draw.py`) was written once and
copied into each city, so each `finish()` carries branches for media the city does not use. The
packet asks for each city to start from an empty folder; this entry did not.

The docstrings' "prospective enhanced division" predates the ruling. The code is left as painted.
