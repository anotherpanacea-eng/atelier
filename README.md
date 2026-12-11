# atelier

The home for making pictures with code: painted and drawn plates, teaching diagrams that draw
themselves, drawings from 3D setups. Plates use no photographs and no image generation: every picture
is invented and drawn in code, mark by mark.

**[CalvinoBench](docs/calvinobench/README.md)** is the showcase: fifty-five of Calvino's invisible
cities, each painted by a model that writes its own program, rerun pixel for pixel and judged blind.
For the quickest way in, try [freehand mode](docs/method/freehand-canvas.md): a light, ambitious
brief and an empty canvas page.

## What are you making?

Each answer is one workflow. Keep each route's tools out of the other routes' working folders: tools
in reach set the look.

| you are making | route | skill |
|---|---|---|
| a painted or drawn plate (cover, illustration) | [plate](docs/routes/plate.md): the packet method below | `atelier-plate` |
| a teaching diagram that draws itself step by step | [teaching diagram](docs/routes/teaching-diagram.md) | `pele-teaching-animation` |
| a drawing from a 3D setup (lines, hatching, tone) | [drawing from 3D](docs/routes/drawing-from-3d.md), opt-in | none |
| a reference image the owner looks at | [reference image](docs/routes/reference-image.md), never part of a plate | `image-api-workflow` |

The skills live in `skills/`. Install them all in Claude Code with
`/plugin marketplace add anotherpanacea-eng/atelier`, then `/plugin install atelier-skills@atelier-skills`.

## Plates: the method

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
| `atelier/hands/` | mark models: the oil engine, the loaded oil brush (`hands/brush/`), pastel tooth and sticks; glass and reflections (`glass`); a woodblock press (`woodblock`); water reflections by day and night (`water`); black ink and white gel pen on blue paper (`toned_ink`); black pen on white paper, every twig drawn (`pen_ink`); written notes such as three chalks on toned paper | reading. `python -m atelier.method.shelf` copies them into a study folder |
| `atelier/checks/` | builders: heads, hands, figures, contact, rooms, objects, sail outlines (`sail`) | optional checks on proportion, light or place. Never traced |
| `atelier/kit/` | the Scene/region pipeline, its mediums and render profiles, the md5 harness | opt-in, only when the owner asks for that look by name |
| `skills/` | Claude Code skills, one folder each, installed as the `atelier-skills` plugin | one per route |
| `docs/routes/` | one page per route | read the one for your job |

A painter's script never imports any of these (the provenance check flags it). Hands are read,
checks are looked at, and the kit stays reproducible for anyone who wants its look.

Module reference, running the harness and the Scene entry points: [docs/kit/README.md](docs/kit/README.md).

## Licence

Code is under the [MIT licence](LICENSE). Pictures are under
[CC BY 4.0](LICENSE-pictures.md); credit "Atelier (anotherpanacea)".
