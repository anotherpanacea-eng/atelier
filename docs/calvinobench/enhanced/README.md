# CalvinoBench: the enhanced division

The main bench is paint by code: a model writes a program, and the program makes every pixel.
The enhanced division is the same fifty-five cities with steroids allowed. A code painter may also
call an image generator, as long as it says exactly how. It has its own board, and nothing here
counts toward the pure leaderboard.

## Classes

Every enhanced picture carries one class, and results are reported per class.

| Class | What the generator may do | Whose pixels are on the sheet |
|---|---|---|
| **E1 look** | Make guides the painter looks at. The script never reads them. | the code's |
| **E2 underpaint** | Make a base the script reads and paints over: colour sampled under each mark, stencils cut from it, edges traced. | the code's, steered by the base |
| **E3 finish** | Finish a layer the script painted. The script's last pass places the logged output. | the generator's, from the code's layout |

A city may use several generator calls (a base, a second base for one face, a finish), all
logged. Retries count and stay in the log.

## The log

Each city folder holds `generations.json`:

```json
{"class": "E3", "layer_through": "roofs",
 "generations": [{"tag": "zoe/E3/finish", "model": "gemini-nano-banana-3",
                  "route": "gemini-api", "time_utc": "...", "seconds": 10.1,
                  "prompt": "...", "aspect": "16:9", "size": "2K",
                  "inputs": [{"file": "zoe-layer.png", "sha256": "...", "kept_as": "gen/layer.png"}],
                  "output": {"file": "gen/finish.jpg", "sha256": "..."},
                  "usage": {"candidatesTokenCount": 1680}, "used": true}]}
```

`used: false` marks a call whose output was made and not used (a duplicate, a discarded try, or a
failed call, which has no output). Its output file stays in `gen/` so the log is complete. If the
file was lost, the record keeps its hash and says so in `output.missing`; the check lists it as
skipped. Every logged file is a plain path under `gen/` and appears once. The generated files are
never edited. SynthID and other provenance marks stay on. The pilot's
[gen.py](pilot-2026-12-12/gen.py) writes these records itself with `--city`.

## Check

```sh
python -m atelier.bench.enhanced check ENTRY [--city zoe ...] [--json OUT]
```

- Every logged file is present with its logged hash.
- Every `.py` file in the folder is scanned. E1 may flag nothing at all; E2 and E3 may read
  images and nothing else (no network, no kit, no import-path edits).
- The script reruns in a clean temporary folder holding its `.py` files (packages too) and the
  files of calls marked used; an E1 rerun gets no generated files at all. The picture must match
  pixel for pixel and the ledger pass for pass. The code that runs is the code that was scanned.
- E2: rerun twice with every generated output perturbed, once with its colours inverted and once
  mirrored left to right (same name, size, mode, alpha and format). The script must run and the
  picture must change under at least one. The generated pixels have to matter; edge tracing
  passes through the mirror, since neighbour differences survive inversion.
- E3: the layer reruns up to `layer_through` with neither the layer nor any output it was sent
  to in the folder, and must equal the file that was sent. The finished picture must be fully
  opaque, differ from the layer, and be the generator's output converted to RGB and resized to
  the plate (Lanczos), with nothing painted after it. The finish pass stops with an error if the
  generator's file is missing. A retried call may send the same kept layer again.

It cannot prove a generator made a file, or that every call was logged: that part is an honour
system, like the pure bench's empty folder. A requested city that is absent is `missing`.

Known limits, left open because every entry is also approved by hand before it is judged:

- A script that tests only an image's mode or metadata, or reads a retained copy identical to
  the E3 finish, can satisfy the dependence checks without using the generated pixels.
- The opacity check reads the alpha band; an RGB PNG with `tRNS` transparency is not caught.
- `gen.py` compares kept destinations as written, so `gen/in.png` and `gen/./in.png` are not
  seen as the same name before the request (the checker refuses the log afterwards), and a
  `--log` path that is a directory is not refused before the request.

The pure `calvino check` gives any city folder holding `generations.json` or `gen/` the verdict
`enhanced`, the pure `calvino sheet` refuses such an entry, and only pictures that pass are
judged on the pure board.

## Judging

- `python -m atelier.bench.enhanced sheet OUT.jpg --entry NAME=DIR ...` takes enhanced entries
  only: every picture it uses needs a readable log. Votes go through `calvino elo` and `tally`
  as usual, onto the enhanced board.
- `python -m atelier.bench.enhanced exhibition OUT.jpg --enhanced NAME=DIR --pure NAME=DIR` sets
  enhanced pictures beside pure ones, and refuses a pure entry holding a log or `gen/`. It is an
  exhibition: its votes show how far the steroids go and enter neither board. Both sheets write
  `OUT.division.json` beside the key, and `calvino elo` and `tally` refuse an exhibition key.
- `python -m atelier.bench.enhanced tally VOTES KEY [--by-city]` counts a judging page's votes
  (its key maps walls to picture ids and picture ids to arms) per board. It takes judging-page
  keys only; a sheet's key goes to `calvino tally`.
- Match each enhanced picture's format to its brief, or the format tells the judge which
  division it came from (the pilot's 16:9 pictures did not, and that confounds its exhibition).
- The owner judges the picture only. Brief obedience, where wanted, is a separate question.

## Pilot (2026-12-12)

See [pilot-2026-12-12/](pilot-2026-12-12/README.md).
