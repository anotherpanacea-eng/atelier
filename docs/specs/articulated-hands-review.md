# Independent spec review

Three independent reviewers covered six lenses in separate passes. Verdict
**BUILD-READY** after the changes below. No P1 findings. The highest project
risk was changing a legacy render path while adding the new builder.

| Lens | Findings and resolution |
| --- | --- |
| Completeness | Defined the joint order, wrist and angle units, comparison geometry, runnable checks and tracked plate. |
| Integration | Verified the legacy masks and painter order. Aligned the wrist using local y=.95, calibrated forearm and nominal palm width, and labeled the legacy point proxy. |
| Scope | Kept the comparison command separate from the legacy matrix. The new builder owns its projection and shading. |
| Project commitments | Required an additions-only diff, separate imports for regression runs, unchanged expected hashes and a disclosed yaw difference. |
| Mechanical validation | Require an analytic case where ordering by center and front surface differs. Compare the sheet against direct renders of labeled cells. |
| Adversarial | Include oblique depth, pixel-exact crop equivariance, safe light normalization and overflow rejection. Visually distinguish the relaxed and grip poses. |

Prepare the sheet and inspect how the gestures read. The raster checks
establish projection, clipping and occlusion behavior.
