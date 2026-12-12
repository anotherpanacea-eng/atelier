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

`used: false` marks a call whose output was made and not used (a duplicate or a discarded try).
Its output file stays in `gen/` so the log is complete. If the file was lost, the record keeps its
hash and says so in `output.missing`, and the check skips it. The generated files are never edited.
SynthID and other provenance marks stay on.

## Check

```sh
python -m atelier.bench.enhanced check ENTRY
```

It confirms that every logged file is present with its logged hash, and that the script reruns
pixel for pixel in a clean folder holding only its `.py` files and the logged files. For E1 it
also confirms the script reads no image. For E3 it confirms that the layer sent to the generator
is exactly what the script paints up to `layer_through`. It cannot prove a generator made a file,
or that every call was logged: that part is an honour system, like the pure bench's empty folder.

An enhanced script reads images, so it never passes the pure `calvino check`, and only pictures
that pass are judged on the pure board.

## Judging

- `python -m atelier.bench.enhanced sheet OUT.jpg --entry NAME=DIR ...` takes enhanced entries
  only. Votes go through `calvino elo` and `tally` as usual, onto the enhanced board.
- `python -m atelier.bench.enhanced exhibition OUT.jpg --enhanced NAME=DIR --pure NAME=DIR` sets
  enhanced pictures beside pure ones. It is an exhibition: its votes show how far the steroids
  go and never enter either board's Elo. Both sheets write `OUT.division.json` beside the key.
- Judges answer two questions per city where they can: which picture obeys the brief best, and
  which is the best picture. Round one showed these can differ.

## Pilot (2026-12-12)

See [pilot-2026-12-12/](pilot-2026-12-12/README.md).
