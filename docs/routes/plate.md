# Route: a painted or drawn plate

For covers, illustrations and any picture made mark by mark.

Workflow: the packet method, [docs/method/README.md](../method/README.md). Skill:
[skills/atelier-plate](../../skills/atelier-plate/SKILL.md).

In reach of the painter: the feeling brief and lessons (the packet), the study folder, and Atelier's
hands as `.py.txt` reading. Not in reach: the kit, render profiles, builders' code, generated images.

Checks: render a builder from `atelier/checks/` to test a proportion, a light direction or where
things stand. Never trace one.

## A/B studies

To test one visual idea (a reflection that fades over part of a window, a lost edge, a highlight
left out), run the plate as a controlled A/B: one painter script renders every arm through an
`--arm` flag, only the tested pass changes, and a placebo arm makes the same size of change where
it should not help. Skill: [skills/atelier-ab-study](../../skills/atelier-ab-study/SKILL.md).
Check the arms with `python -m atelier.method.abdiff A.png B.png --box L,T,R,B` before judging.
