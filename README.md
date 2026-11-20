# atelier

Procedural picture-making in plain numpy, scipy and Pillow. No photographs and no image generation:
every picture is invented and drawn in code, mark by mark.

## Start here: the method

To make a picture, follow **[docs/method/README.md](docs/method/README.md)**, not the kit below.

1. Write a **feeling brief** ([template](docs/method/PACKET-TEMPLATE.md)) and point at a **study
   folder** of real works in the medium, kept outside this repo.
2. Give a painter (a coding model) an **empty folder**. It writes its own paper and stroke code,
   one script per picture. Don't run it inside this repo: with render profiles in reach it
   describes shapes and lets a profile texture them, and the picture comes out flat.
3. Look, then turn each note into a **lesson** in the packet (`python -m atelier.method.packet add`).
   A fresh painter with the full packet usually beats a long steering loop.
4. Judge on a text-free sheet (`python -m atelier.method.sheet`) and check provenance
   (`python -m atelier.method.provenance`).

Why: [docs/method/evidence.md](docs/method/evidence.md).

## Layout

The package is grouped by the job each part does under the method.

| folder | what it is | how to use it |
|---|---|---|
| `atelier/method/` | packets, text-free contact sheets, the provenance check, the study shelf | the front door |
| `atelier/hands/` | mark models: the oil engine, the loaded oil brush (`hands/brush/`), pastel tooth and sticks; written notes such as three chalks on toned paper | reading. `python -m atelier.method.shelf` copies them into a study folder |
| `atelier/checks/` | builders: heads, hands, figures, contact, rooms, objects | optional checks on proportion, light or place. Never traced |
| `atelier/kit/` | the Scene/region pipeline, its mediums and render profiles, the md5 harness | opt-in, only when the owner asks for that look by name |

A painter's script never imports any of these (the provenance check flags it). Hands are read,
checks are looked at, and the kit stays reproducible for anyone who wants its look.

Module reference, running the harness and the Scene entry points: [docs/kit/README.md](docs/kit/README.md).
