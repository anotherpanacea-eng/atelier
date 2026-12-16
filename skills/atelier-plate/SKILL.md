---
name: atelier-plate
description: Make a painted or drawn plate (cover, illustration) with code by the Atelier packet method: feeling brief, study folder of real works, empty folder, owner notes turned into lessons.
---

# Atelier plate

Make a picture the way Atelier's method says: a painter (a coding model) writes its own paper and
stroke code from scratch in an empty folder, guided by a feeling brief and a study folder. The full
method is `docs/method/README.md` in the atelier repo; this skill is the short form.

The `python -m atelier...` commands below are the owner's tools, run from an atelier checkout (or
after `pip install -e <atelier checkout>`). The painter's own folder never needs them.

## Steps

1. **Packet.** Write a feeling brief from `docs/method/PACKET-TEMPLATE.md`: a mood or small story
   that is not to be drawn literally, the size, and the hard rules (no text, nothing traced, no image
   generation, never load an image into the picture). Keep the packet on the owner's machine, never
   in the repo.
2. **Study folder.** Ten to sixty real works in the target medium, outside the repo. The painter
   studies how the hand moves and copies nothing. `python -m atelier.method.shelf STUDY_DIR` adds
   Atelier's mark models as `.py.txt` reading.
3. **Empty folder.** Run the painter in a new empty folder with read access to the study folder and
   write access to its own folder only. Name the model explicitly, also when resuming.
4. **Judge.** `python -m atelier.method.sheet sheet.jpg --row plate.png --row study1.jpg study2.jpg`
   makes a text-free contact sheet, one `--row` per row of pictures. Judge at cover size
   and in close crops before reading any painter notes.
5. **Lessons.** Turn each owner note into a lesson:
   `python -m atelier.method.packet add PACKET.md "Title" "What to want, and why"`.
   Prefer a fresh painter with the full packet over a long steering loop.
6. **Provenance.** `python -m atelier.method.provenance draw.py --output plate.png` scans for image
   loads, network calls and atelier imports, then reruns the script for a pixel-exact match. Read the
   script first: the check is a reading aid, not a sandbox.

## Rules

- The painter's script imports nothing from atelier. Hands are read, checks are looked at, the kit
  is used only when the owner asks for its look by name.
- Generated images are references only and never enter a plate, except in a route that logs every generator call and is checked by its own tool (the design handoff, CalvinoBench's enhanced division). The design-rebuild route traces a generated design into a print file, which is never a plate. All such pictures are labelled with the image model and never compete with pure code.
  Routes: [design handoff](../../docs/routes/design-handoff.md), [CalvinoBench's enhanced division](../../docs/calvinobench/enhanced/README.md), [design rebuild](../../docs/routes/design-rebuild.md).
- Personas, titles, briefs and manuscript text stay off GitHub.
