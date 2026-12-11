# Fixing one thing in a kept plate: repaint where the plan changed

Use this when a plate is liked and the ask is to change one thing in it: a sofa whose cushions
read wrong, a window with one bar too many. The rest of the plate must stay exactly as it is.

## Why a rerender is not enough

Passes (`docs/specs/medium-passes.md`) give each stage its own seed, so changing the light pass
never moves the block-in. A painter can also seed marks by place (each patch of canvas draws its
own randomness from the pass seed and the patch), so the same plan always paints the same marks.
Both are worth doing. Neither keeps a change local in a wet medium: each blade picks up paint
from the blades under it, so a different sofa changes the next blade over, and that one the next.

Measured on a palette-knife plate: with place-seeded marks and a plan identical outside the
sofa, a repaint still moved 14% of the pixels more than 60 px from the sofa, starting from the
second knife tier. The paint carried the change, not the random numbers.

## The steps

1. **Keep the plan as arrays.** Save what the painter decided before painting: a motif render,
   material and depth maps, a value study. A plan held only in code can still be saved by running
   the code.
2. **Change the plan, not the paint.** Edit the motif (the cushions, the transom) and render the
   whole plate again from the new plan with the same seeds.
3. **Scrape and repaint the changed area.**
   `python -m atelier.method.repaint KEPT.png NEW.png --plan-old A.npz --plan-new B.npz --out OUT.png`
   compares the plans, grows the changed area by a margin and feathers it, and lays the new paint
   in only there. Every pixel outside keeps its exact value. Make the margin at least as long as
   the marks that carry colour across an edge, so the seam falls inside the repaint.
4. **Look at the seam at full size.** A feathered edge between two paint films can show as a soft
   band in thick paint; if it does, widen the margin or end it on a value edge in the plan.
5. **Keep both states.** Save the kept plate beside the result, so the owner can compare and the
   next fix starts from the right state.

A change in the plan reaches farther than the object: a window bar casts a bar of shadow across
the floor, a sofa shades the boards beside it. Compare every plan array, not only the material
map, and the cast light comes along by itself.
