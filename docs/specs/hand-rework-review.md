# Review of the anatomical hands spec

- **Cost.** Sphere tracing in numpy is slower than the analytic tube
  hands (seconds per hand at plate size). Acceptable for plates; the
  tracer only visits pixels inside some primitive's projected bound.
- **Distance-field accuracy.** Superelliptic sections and asymmetric
  ellipsoids give bounds, not exact distances. Tracing uses a 0.8 step
  and bisection refinement; any per-side scale factor must be continuous
  or normals show false creases (found and fixed while building).
- **Legacy frames.** The plate builder reuses the legacy wrist frame per
  gesture name, so `cup` and `pinch` on the plate figure are only reachable
  through `HandStyle.gestures`, borrowing the pose's own frame. A real
  per-gesture wrist would need a new pose model; out of scope.
- **Cheek presets.** The hand is placed by putting one local contact point
  (finger pads, palm heel or index knuckle) on the existing face anchors
  and matching the face depth there. Hand scale is set from the head,
  larger than the legacy hand, which was undersized.
- **Mark hints** are exported but unused by mediums in this change; that
  is deliberate so medium output stays unchanged.
- **Faces.** The cheek builder draws a face; the demo sheet must crop to
  hands only.
