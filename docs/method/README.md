# The method: a brief packet, a study folder, an empty folder

This is how to make a picture with atelier. Start here, not with the builders or render profiles.

## What worked, in one paragraph

A painter (a coding model) gets three things: a **feeling brief**, a **study folder** of real
works in the target medium, and an **empty folder**. It studies the folder for how the hand moves,
chooses or invents its own dry tools, and writes its own paper and stroke code from scratch, one
script per picture. The owner looks at the result and says what is wrong in plain words. Each note
becomes a **lesson** appended to the brief, so the brief turns into a **packet**. A fresh painter
handed the packet in one shot lands near the picture that took many rounds to reach.

The evidence is in [evidence.md](evidence.md).

## The steps

1. **Write the feeling brief.** Describe a mood or a small story, and say outright that nothing in
   it should be drawn literally. Add the size (for example 1600x2560 for a cover, plus a wide) and
   the hard rules (no text, no faces if that is the house rule, nothing traced, no image
   generation, never load an image into the picture). Use [PACKET-TEMPLATE.md](PACKET-TEMPLATE.md).
2. **Point at a study folder.** Ten to sixty works in the medium you want, kept outside this repo.
   The painter reads them for touch (how a stick catches the paper, how few marks a sky takes)
   and copies nothing.
3. **Give the painter an empty folder.** Do not run the painter inside this repo. With the kit in
   reach, a capable model will describe shapes and let a render profile texture them, and the
   picture comes out flat and filter-like. In an empty folder it has to draw.
4. **One shot, then look.** Make a contact sheet with `python -m atelier.method.sheet` and judge at
   cover size and at close crop.
5. **Turn each owner note into a lesson.** Add it to the packet with
   `python -m atelier.method.packet add PACKET.md "Title" "What to do, and why"`. Phrase the lesson as
   what to want and why, not as a fix to one picture. Offer brainstorms as a menu, never as a spec.
6. **Prefer a fresh painter with the full packet** over a long steering loop on one painter. If a
   round only needs one narrow fix (a gate, a wall), do that one fix and stop.
7. **Check provenance** with `python -m atelier.method.provenance draw.py --output cover.png`: a
   static scan for image loads, network calls and kit imports, then, only if the scan is clean, a
   rerun in a fresh folder that must reproduce the output pixel for pixel. The scan is a reading
   aid, not a sandbox, and the rerun has the checker's own access: read the script first.

## Running a coding model as the painter

- Name the model explicitly every time, including when resuming a session. A resume without the
  model flag can silently fall back to a different model; confirm the model from the session log.
- Give the study folder read access and the empty folder write access, nothing else.
- Keep the owner's private context (titles, names, manuscript text) in the packet on the owner's
  machine, never in this repo.

## Where the rest of the repo fits

- **Hands** (`atelier/hands/`): mark models to read. Put them in the study folder with
  `python -m atelier.method.shelf STUDY_DIR [names]`. They arrive as `.py.txt` reading, so the
  painter learns how paint drags or a stick catches the tooth and still writes its own code.
- **Checks** (`atelier/checks/`): builders for heads, hands, figures, contact, rooms and objects.
  Render one to check a proportion, a light direction or where things stand. Never trace one and
  never hand it to the painter as the picture.
- **Kit** (`atelier/kit/`): the Scene/region pipeline, render profiles and the md5 harness. Use it
  only when the owner asks for that look by name. Don't shelve it.

A painter's script imports none of these; `provenance` flags any `atelier` import.
