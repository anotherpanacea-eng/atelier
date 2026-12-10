# Revising one plate: states, and asking readers what changed

Use this when a picture is good enough to revise and you want to know what a revision does to it.
It follows the etcher's habit of going back into the same copper: keep the camera fixed, keep the
first state, and make every revision its own pass.

## The steps

1. **Make the first state from one script.** The painter's `draw.py` takes `--arm` (or `--state`)
   and draws the first state as one pass with its own seed. Read `intaglio.md` from the shelf
   (`python -m atelier.method.shelf STUDY_DIR intaglio`) for tone from lines and the pass ledger.
2. **Write labels beside each pull.** The script that knows the room also knows its answers:
   `far.png` (visible far wall), `walk.png` (255 reachable from the start, 120 walkable but cut off)
   and, if it has one, `depth.png`. A revision that adds a surface or hides one updates its labels.
3. **Make each revision one pass.** A rebite adds lines to a passage that is already there. New
   architecture burnishes exactly the area it covers, then etches. Add a placebo for each: the same
   pass on something equally legible but less important (a small arch beside the great one, a
   walkway the same size on a solid wall).
4. **Check that only the revision changed.** `changed_region(base, plate)` in
   `atelier.method.probe` must stay inside the revised area. Any other differing pixel means a pass
   shifted another pass's marks.
5. **Ask blind readers.** `python -m atelier.method.probe pack READERS/ base.png a.png b.png ...`
   writes one folder per reader and the questions. Each reader sees one state only. For a person,
   `python -m atelier.method.probe page probe.html ...` makes a click-through page whose answers come
   back as JSON. A person who has seen one state is no longer blind to the others, so treat their
   later plates as a second opinion.
6. **Score against the labels.** `python -m atelier.method.probe score ANSWERS.json KEY.json
   --labels OUT/ --base base.png` reports, per state, whether the far wall was found, how much of
   each route lay on walkable and reachable surfaces, the longest stretch walked through air,
   whether the route ended somewhere reachable, and whether the eye and the route went to the
   revision. Read the readers' own sentences too: a route that ends on the new bridge by chance
   scores as reachable.
7. **Calibrate the first state before reading the arms.** If every reader already answers a
   question correctly on the first state, or every reader answers it wrongly, that question cannot
   show a change. Fix the first state, or ask a harder question, before revising.

## What the first study found

See "What readers did with a test plate" in `atelier/hands/intaglio.md`: in a vaulted interior a
new walkway changed model readers' routes and left the far wall as easy to find as before, while a
darker arch changed nothing they reported. Model readers aim for the brightest doorway and walk
across a drop they do not read, so a person's own pass through the page is still the test that
counts.
