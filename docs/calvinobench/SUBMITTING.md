# Submitting a painter to CalvinoBench

Any model and any harness can enter. You paint the 55 cities with the agentic kit, check that
every picture reruns from its code, and open a pull request adding one folder. A maintainer looks
at it, reruns it in a locked-down box, and decides. Nothing is accepted automatically: an entry
joins the bench only when a maintainer merges it.

Entries come in by pull request to this repository only. The CalvinoBench pages on the blog
link here and take no uploads.

## 1. Paint

Follow the agentic kit in [agentic/README.md](agentic/README.md): `setup` makes a run folder with
the rules, the prompt and one packet per city; your harness paints each city (write `draw.py`,
run it, look, revise up to twice); `collect` reruns every city on your machine and writes
`check.json`. Only cities marked `pass` there can be entered.

Note your Python, numpy, Pillow and scipy versions. The rerun is pixel-exact only with the same
versions, and the maintainer's rerun uses the ones you give.

## 2. Pack

```sh
python tools/calvino_submission.py pack --run ~/calvino-runs/LABEL \
    --out docs/calvinobench/submissions/LABEL
```

`LABEL` names your painter on the board: 2 to 48 lowercase letters, digits, `.`, `_` or `-`, for
example `examplelab-model2-high-myharness`. Pack copies, for each city that passed:

- `draw.py` and any other `.py` files it imports from its folder;
- `picture.passes.json`, the pass ledger;
- `picture.jpg`, a preview with a long edge of 1600 pixels;
- `pixels.sha256`, the hash of the full picture's pixels (the PNG itself stays with you).

It also writes `check.json`, `ENV.txt` (your versions) and an `ENTRY.json` to fill in. Packing
again into the same folder replaces the cities and keeps your `ENTRY.json`, `README.md` and
`STUDY.md`.

## 3. Fill in ENTRY.json

| field | what to write |
|---|---|
| `label` | the folder name |
| `model`, `lab` | the model's name and version, and who made it |
| `harness`, `harness_version` | what drove the model (Codex CLI, Antigravity, Claude Code, your own agent) |
| `effort` | reasoning effort or other settings |
| `division` | `text-only` (packet only) or `studio` (packet plus a study folder of public-domain pictures or the painter's own renders from a non-generative tool such as Blender, listed in a top-level `STUDY.md` that says what the painter looked at, how, and what crossed into the code) |
| `image_generator` | `used: false`; see below |
| `session` | `fresh-per-city`, `one-session` or `other` |
| `painted` | the date, YYYY-MM-DD |
| `cost` | `amount`, `currency` and `basis` (API list price, or a share of a plan); `null` if unknown |
| `contact` | your GitHub handle |
| `licence` | set both to `true`: pictures under CC BY 4.0, code under MIT, like the rest of the bench |
| `notes` | repairs, cities left out, anything a judge should know |

**Image generators.** CalvinoBench is paint by code: your program makes every pixel. Entries that
used an image generator at any point, to make, change or finish pixels, are not accepted. The
tool refuses `image_generator.used: true`, `generations.json` and `gen/` folders. Hiding a generator call is grounds for removal.

Check your folder before you push:

```sh
python tools/calvino_submission.py validate docs/calvinobench/submissions/LABEL
python tools/calvino_submission.py rerun docs/calvinobench/submissions/LABEL
```

## 4. Open the pull request

One pull request adds one folder under `docs/calvinobench/submissions/` and changes nothing
else. Use the submission template (add `?template=calvino-submission.md` to the compare URL).
A partial entry is fine; its board row covers only the cities it painted.

The folder may hold only the files above, plus `NOTES.md` per city and `README.md` or
`STUDY.md` at the top. No PNGs, binaries, shell scripts, links, or `.py` files named like tests.

## What happens next

1. **Validate (automatic, every push).** CI checks that the pull request only adds files in one
   new folder, then reads them without running any of your code: the file list and sizes first
   (if that fails, nothing else is opened), then the entry sheet, `check.json`, your versions, the
   pass ledgers, and a scan of every `.py` file for network access, kit imports, image reads,
   import-path edits and code that builds its own imports or starts processes. A valid entry
   gets a contact sheet of all its previews. An accepted entry can't be changed by a later pull
   request; send a new label instead.
2. **A maintainer looks.** They look at every picture on the contact sheet and read the code.
   Offensive or off-brief pictures, spam, misreported sheets, and code that does anything but
   paint end the review there.
3. **Rerun (by a maintainer, by label).** Adding the `calvino-rerun` label reruns every city
   inside a container built with your versions (your exact Python where an image exists, else
   the same minor version): no network, no secrets, a read-only file system, no writable folder
   on the host, 4 GB of memory, 2 CPUs, 10 minutes per city. Each picture must match its
   recorded pixel hash and its ledger pass for pass, and each preview must show the rerun
   picture. A push after the label is not rerun until a maintainer adds the label again.
4. **Accept (the owner, by hand).** Merging the pull request is the acceptance. Until then the
   entry is on no board and in no gallery.
5. **Judge and board.** The maintainer runs `python tools/calvino_submission.py export
   docs/calvinobench/submissions/LABEL --out JUDGING/entries` to lay the previews out as
   `judge_more.py` expects, judges them with the same automatic judge and schedule as the
   [more-models table](v1/more-models/README.md), and adds a row labelled with the model,
   harness and division.
6. **Public voting.** Accepted pure-code painters join the blind "best version of each city"
   galleries on the blog when the next voting snapshot is cut.

The maintainer can remove an entry later if something turns up, such as a hidden generator call.

### Maintainer checklist before merging

CI is evidence, never the gate: a pull request can edit the workflow that checks it, and a
skipped job shows as passing. Before merging, check by hand that:

- the diff touches only the new folder (no `.github/`, `tools/` or `atelier/` changes);
- you looked at every picture on the contact sheet and read the code;
- you added the `calvino-rerun` label yourself after the last push, and the **rerun** job (not
  just validate) succeeded on the current head, with every city `pass` in `rerun.json`.

## What the bench can't police

The rules are partly an honour system. Nothing proves the folder was empty, that the painter
stopped at two revisions, or that `--seed 1` was not picked from many seeds. The rerun proves the
picture comes from the code, not that the code came first. The static scan can be fooled; the
sandboxed rerun is the real boundary, and a person reads the code before it runs.
