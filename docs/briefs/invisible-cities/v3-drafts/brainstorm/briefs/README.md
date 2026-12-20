# Brainstorm test briefs

One test brief per idea that only one brainstorm model raised: round 1 (26 ideas: Ersilia, Procopia,
Berenice, Eutropia), round 2 (23: Eutropia, Pyrrha) and round 3 (80: Laudomia, Penthesilea, Argia,
Isaura, Adelma, Esmeralda). Each keeps
its city's "The feeling" section verbatim and asks the painter to paint the one idea. These are
tests for choosing directions; none replaces a frozen brief.

To paint one, copy it over its city brief, build the packet, then restore the brief:

    cp docs/briefs/invisible-cities/v3-drafts/brainstorm/briefs/procopia-I37.md docs/briefs/invisible-cities/48-procopia.md
    python tools/calvino_agentic.py setup --label bs-procopia-I37 --root RUNS --cities procopia
    git checkout -- docs/briefs/invisible-cities/48-procopia.md
