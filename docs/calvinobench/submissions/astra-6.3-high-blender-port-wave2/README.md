# Astra 6.3 High: wave 2 and the original Octavia

Seven partial-entry paintings: Fedora, Dorothea, Clarice, Zora, Hypatia, Thekla, and Octavia. No earlier Dot or league versions.

Fedora, Dorothea, Clarice, Zora, Hypatia, and Thekla were authored together in the later Codex cloud run at High effort and Standard speed. Octavia was authored and completed separately in an earlier run/turn of the original Astra 6.3 High Codex task. It is the original standalone port: its draw.py, preview, pixel hash and pass ledger are included byte for byte from the original package, with no repaint. This entry groups those completed outputs; it is not a claim that all seven were authored in one run.

Astra used the frozen v1 city briefs, drew using procedural geometry and medium-specific passes in Blender 4.3.2, inspected the proofs, and revised. It then ported its own geometry and mark recipes to self-contained standalone Python scripts. The submitted previews, ledgers and pixel hashes come from those standalone scripts. Blender is not used to rerun them.

Division: studio, per the maintainer classification documented in PR #87. The sole study images were the painter's self-authored Blender proofs; see STUDY.md. No image generation or imported image pixels at any stage.

Code-PC verification uses tools/calvino_submission.py validate and rerun on this combined entry. Linux (Python 3.12.14, numpy 2.3.5, Pillow 13.0.0, scipy 1.17.0) reproduces all seven recorded pixel hashes, pass ledgers and previews. The originating packages record Python 3.12.16. The earlier native Windows check reproduced five of the six later cities; Thekla differs in its final expose pass on Windows. Octavia is separately replayed when verifying this combined entry.

No maintainer sandbox rerun, ranking or acceptance yet. Task cost is unknown. Pictures: CC BY 4.0. Code: MIT.
