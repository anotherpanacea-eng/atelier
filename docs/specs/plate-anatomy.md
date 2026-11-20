# ATL-2 · Full-plate figure and hand quality

Candidate spec against Atelier main d5c9d02. Use the contact work as
geometry evidence if it is available. The full-plate anatomical
judgment stays on this card.

## What to ship

Add an opt-in builder and generic comparison fixture under new files.
Use `posable_figure.build_figure` as the control for a revised clothed
single-sitter study. The primary pose shares the frame, normalized
light vector, gaze, and shoulder/elbow/wrist anchors of
`pointing_pose()`. The resting hand meets the bodice at the waist; the
other hand points. Use `raised_palm_pose()` as a secondary targeted
palm and wrist comparison. Keep the exact endpoints shared so the
quality comparison includes genuine silhouette and surface changes.
Use the real articulated joint chains and vary digit flexion, thumb
opposition, wrist orientation, and the amount of foreshortening. A
shift in model proportions must alter the visible figure and landmarks.

Work in order of the details that survive reproduction.

1. **Figure silhouette.** Give the shoulder, rib cage, neck and elbow
   a consistent direction and proportion. Motivate the hand by the
   forearm and the sitter's gaze. Use the existing identity controls.
2. **Anatomical planes.** Put the volume in knuckles, palm pads, the
   thumb web, connected wrist and forearm rather than grooves and
   noise. Draw joint overlap by depth. Add nail and tendon accents
   only where their underlying pose and light call for them.
3. **Mark-making.** Separate large form planes from brows, lid edges,
   and hand accents in native Scene IDs and hatch directions. Verify
   that the shapes survive real chalk and ink at their intended scale.

Render four primary plates (control and candidate in chalk and ink)
at 1200 × 1600 and take 1:1 crops for face, active hand, and wrist. The
secondary pose supplies matched anatomy crops. Add a dedicated
`python -m atelier.harness.compare_plate_anatomy --out DIR` command.
Keep resolution and crop coordinates fixed between comparison arms. This is 2.5× the legacy harness
dimensions on each axis. Render at this actual size. Keep a coarse
preview only for iteration.

## Media contract

Ink uses `scene_pen.draw_from_scene`, a region-only Scene, and a
shared profile and seed across the control and candidate. Keep the
selected figure silhouette continuous across named subregions. Use
disjoint aggregate native-ID groups covering the full visible figure;
join IDs where a boundary should stay a tone transition. Exercise the
merged and split partitions through the real Scene pen path.
Inspect broad tone, lost edges and accents in actual ink output.

Chalk uses a small opt-in recipe over the existing `ToolSheet.mark`
path. Give dark, sanguine and white each a single fixed RGB color on
one toned sheet. Pass those colors explicitly to the real dry tool
writer. Use matched settings in the two comparison arms. Require actual
mark calls in all three roles and a visible difference in the intended
crop when leaving out each role after fixed-seed mark planning. Check
the three swatches at writer input; paper and pigment can mix in the
output. Tool selection counts alone are insufficient.
A 96 × 96 probe of the existing forced three-tool path still produced
multiple colors per tool. Keep the default dry-tool selection and
palette behavior intact.

## Acceptance

- Compare the same identity at native plate scale in both real media,
  with identical framing, light, paper settings per medium and fixed
  seed. Include paired, equally sized crops for gaze, thumb web,
  knuckles, and the wrist join.
- Check the actual visible part/depth masks, wrist continuity, distinct
  fingertip positions, thumb opposition and foreshortening. Confirm
  that the detail survives into marked pixels. Tests establish geometry
  and render behavior; anatomy and expressive quality are judged by eye.
- Freeze the reference, four primary plates, identical framing, and
  1:1 crops before review. Supply full-size originals and verify that
  crops copy the corresponding original pixel rectangles. Freeze a
  random A/B permutation, label plates neutrally, and keep the mapping
  out of filenames, PNG metadata and captions. Ask the owner to judge face/gaze,
  thumb and wrist in each medium before revealing the key. A tie, a
  rejection or no response leaves the owner quality gate open. Keep
  private references, keys, and identifying derivatives off GitHub.
- Freeze the old builders, legacy harness, defaults and reference files.
  Regenerate all 24 legacy plates and four layouts under identical
  runtime and encoder settings. Compare exact case names, modes,
  dimensions, decoded pixels and PNG file bytes. Exclude timing/report
  JSON from image equality.
