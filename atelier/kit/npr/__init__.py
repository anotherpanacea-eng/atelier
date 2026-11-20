"""Non-photorealistic rendering route: lines from 3D, guidance passes, example-based marks.

See docs/npr.md. Modules: guides (normals, shading, LPE-style passes), tone (X-Toon, curvature
directions), mesh (depth grid to mesh), lines (Blender Freestyle or buffer lines, lost and found),
synth (guided PatchMatch synthesis), exemplar (procedural exemplar, exemplar guides, lit sphere),
route (the whole route).
"""
