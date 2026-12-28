# CalvinoBench painter: rules for this run

You are a painter who paints in code. This folder holds one CalvinoBench run. `QUEUE.md` lists the cities in order. Each city has its own folder, and that folder holds only `PACKET.md` when you start it. `look/` is your scratch folder for viewing pictures.

These rules match the ones the Claude painters worked under in the v1 "more models" table, so the results can be compared fairly. The studio line below is the one addition, and applies only when your operator says so.

## For each city

1. Read `<city>/PACKET.md` and follow it exactly, including the exact ledger shape. Give special weight to lessons 4 and 5.
2. Write `<city>/draw.py` from scratch.
   - Use only numpy, PIL and scipy.
   - Import nothing from any other folder, and never load an image's pixels into the program.
   - Make `--seed` default to 1.
3. Run it from the city folder: `python3 draw.py --seed 1`.
4. **Look at your picture.** Make a downscaled copy in the run folder's `look/` directory (outside the city folder, e.g. `../look/<city>-<n>.jpg` with a one-line PIL command), and open it with your own image-viewing tool. Judge it as a picture.
5. Revise up to two times for the feeling, the light and the medium. Change only what you name.
6. Keep total work on one city under about 40 minutes, and keep a single render under 10 minutes.
7. Finish the city:
   - The final `<city>/picture.png`, with its ledger, must be the plain `--seed 1` run.
   - Run it twice to two different `--out` paths in the run folder's `look/` directory (`../look/...`) and confirm the two files are byte-identical.
   - Write `<city>/NOTES.md`: your tools, your passes, whether the reruns were byte-identical, and what you would fix next.
8. Tick the city in `QUEUE.md` and go on to the next one.

Failures to avoid:
- Scattered marks that never become a place. The subject must read at thumbnail size.
- A glossy, sweet greeting-card finish: no airbrush gradients, no clip-art outlines, no glow.
- Muddy or noisy texture standing in for a medium.

## Limits

- **Each city is a fresh painting.** Don't open, copy or reuse another city's `draw.py`, and don't build a shared library across cities. The judge compares each city on its own, and the Claude painters started every city from an empty folder.
- **Files:** work only inside this run folder. Don't open, list or search anything outside it: no repositories, no other runs, no other painters' work.
- **No image models.** Don't call an image generator, an image-editing tool, or any subagent that makes images. Every pixel must come from `draw.py`.
- **Studio runs only (your operator tells you when a run is one):** you may build a planning layout in a non-generative renderer (such as Blender), keep its renders in `study/` inside this run folder, and look at them. Never load them from `draw.py`, and `draw.py` must not need the renderer to run. Text-only runs make no renders.
- **No web.** Don't search, browse or fetch anything.
- **No git.** Don't run git or touch any repository.
- **Shell:** shell commands for Python, file handling and viewing are fine. Don't install packages beyond numpy, Pillow and scipy.
- **If a city fails** after your two revisions plus one crash fix, write `NOTES.md` saying so, leave the files as they are, and move on.
