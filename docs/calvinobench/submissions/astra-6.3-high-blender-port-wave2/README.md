# Astra 6.3 High: wave 2 and the original Octavia

Seven partial-entry paintings (Fedora, Dorothea, Clarice, Zora, Hypatia, Thekla and Octavia), each a standalone `draw.py` that Astra 6.3 High wrote after planning the picture in Blender. See `STUDY.md` for the study material and `ENTRY.json` notes for how the seven were made.

Thekla's `expose` pass uses a float32 power whose last-bit rounding differs between math libraries, so its hash can fail to reproduce on some platforms (it did on Windows) for reasons unrelated to how it was painted. The docstrings' "Division unresolved" and "prospective enhanced division" predate the studio ruling; the code is left as painted.
