# Lessons: six things to want in a picture (December 2026)

Generic notes for a fresh painter planning a picture in code: six lessons from the owner's board
after December's runs. Each "Do" is this page's reading of a one-line board note. Each "Why" says
what a run showed. Where the sources show nothing, the lesson is marked as an owner observation:
try it on a small study before trusting it.

## Sources

- **A CalvinoBench entry**: one text-only painter's 59 round-one pictures
  ([pictures](../calvinobench/round-1/entries/neon-high/)), and the owner's blind votes on its
  cities, each against the owner's round-one pick: it won 28 of 55
  ([votes](../calvinobench/round-1/votes-owner-neon.json)). The short reads quoted below are a
  model's and the bench runner's, not the owner's, and are not in the repo.
- **A job list** for the next round, quoting six owner notes on earlier pictures (not in the repo).

## 1. Lead with saturated colour

**Do.** Choose the colour before the marks. Write the palette into the plan in one sentence
([scenes](scenes.md) says why naming a tradition won't do it). Put the strongest colour on the
subject at full strength and let greys and earths support it.

**Why.** Owner observation. The reads show the other side: several name pale, muddy or low-contrast
colour as a weakness ("washed out").

**Check.** At thumbnail size, the leading colour should be nameable in one word and should sit on
the subject. Then run `python -m atelier.method.manner PLATE.png --against STUDY1.jpg STUDY2.jpg`
and read your `colour` numbers (`chroma_p50`, `chroma_p90`) beside the study works'. The numbers
describe; they are not targets.

## 2. The subject must read at thumbnail size

**Do.** Decide what the one subject is. Give it a silhouette and a step in value against its ground
that survive shrinking. Draw each object so a stranger could name it. A dark shape with no telling
outline reads as a fault.

**Why.** Two of the owner's six notes say it: "the fires are too small and indistinct in the
darkness" and "not really clear what's going on". Every CalvinoBench packet already says "It must
read small" (lesson 5 in the [packet builder](../../atelier/bench/calvino.py)), and most of the
entry was painted from packets that said so. Its reads still name pictures that fail at thumbnail
size, cities that don't read at all, and objects that read as errors ("censor bars"): the sentence
alone did not prevent them.

**Check.** Look at the picture 400 px wide, the size the packet gives. Ask a reader who has not
seen the brief what it shows. The painter's own answer doesn't count ([principles](principles.md)).
While working, use `python -m atelier.method.look PLATE --mode squint --out VIEW.png`.

## 3. Zoom in

**Do.** Pick one subject and crop until it is the largest thing in the frame. Let the place show
behind and around it, cut by the edges. Prefer one thing seen close to many things seen small.

**Why.** Owner observation; the reads show the failing side. Many say the subject came out too
small ("the city is tiny in a very wide frame"), others that a mass of small parts cluttered or
tangled. Two close views read as one place in a true medium, and the reader faulted each as "not a
city": a close view must still imply the place the brief asks for.

[The bar](media-that-suit-code.md) asks for a near, a middle and a far, and its favourite pictures
are whole places. Keep both: the subject large in the near, the place going back behind it.

**Check.** Before painting, set the wide plan beside the cropped one as small trials. Afterwards,
at thumbnail size, the subject should be the first thing seen. Mass or cut anything too small to
name.

## 4. Choose subjects code can carry: part of a figure, things with decided edges

**Do.** If a person is needed, show part of one, turned away or cut by the frame; see
[figures](figures.md) for poses and [scenes](scenes.md) for staging from a guide. Where cloth would
go, prefer a thing with decided edges and flat planes.

**Why.** Figures: [figures](figures.md) found a foreshortened whole body out of reach for a painter
that can't see its render, and the reads fault the entry's figures ("all one stiff pose"). Cloth:
owner observation.

[The bar](media-that-suit-code.md) still wants a few small figures. The reads faulted small ones
too when identical or stiff, so keep them few and give each its own shape.

**Check.** In close crops, no two figures should share a pose or an outline. Then use the
three-material crop check in [figures](figures.md).

## 5. Oil relief: a lit height map, supersampled

**Do.**

1. Keep a second array beside the colour: the height of the paint. Every stroke adds to both: more
   height where the brush is loaded, ridges along the bristles, a lip at the stroke's edge, almost
   none where paint is scrubbed thin.
2. Light that surface once, as the finish, not as a pass: one light, low and to one side,
   brightening slopes that face it and darkening the rest. Keep it gentle enough that colour still
   leads.
3. Paint at two or more times the final size and reduce at the end by averaging, so ridges come out
   soft-edged, not stair-stepped. At twice the size the script lays four times the pixels, so time
   a full rerun (a CalvinoBench rerun gets 15 minutes a city).

The height must come from the strokes. Embossing the finished colour is the texture tic
[figures](figures.md) describes.

**Why.** Steps 1 and 2 have been tried. [Linen oil](../../atelier/hands/linen_oil.md) is a medium
a painter wrote in an empty folder: its relief is built by the strokes and lit by a gentle raking
light, and after three rounds the owner rated its surface highly.
[Knife oil](../../atelier/hands/knife_oil.md) lights its relief the same way, as the finish.
Supersampling is an owner observation. The reads fault the entry's oil paint ("uniform, like
digital stamps"), but the owner's blind pairs on its oil cities went both ways, and model judges
are near a coin flip against the owner on oil ([audit](../briefs/invisible-cities/AUDIT-v1.md)),
so weigh those reads lightly. Relief will not mend strokes that are all one shape; for that see
[principles](principles.md).

**Check.** Have the script save the picture with the light off as well as on, then run
`python -m atelier.method.sheet OUT.jpg --row flat.png lit.png --crops 3`, which cuts the same
windows from both. At thumbnail size the two should look alike. Up close the lit one should show
paint standing up, lit from one side, more in a thick light than in a thin dark, with no
stair-steps along a ridge.

## 6. A strong surface

**Do.**

1. Before painting, write down three or four things the medium physically does to its sheet. From
   the reads: a screenprint's halftone and misregistration; a carpet's knots, colour bands and worn
   patches; a watercolour's bleeds and reserved paper white; a linocut's gouge marks.
2. Make each one happen where the medium would make it, differently from passage to passage. Never
   lay one grain, speckle or swirl over the whole sheet.
3. Let the support show somewhere: bare paper, a margin, a brushed edge.
4. Make each event inside the pass that causes it: the pull, the wash, the cut. Only a true
   finishing material (varnish, gold, a burnish) gets its own late pass
   ([relief printing](relief-printing.md), [passes](../specs/medium-passes.md)).

**Why.** That the entry's surfaces were strong is the owner's observation. The owner's blind votes
judge whole pictures, not surfaces: one note reads "A is the better city, B the better art", with
this painter as A. The entry's scripts are not in the repo, so these steps come from what the reads
describe. Many call the medium true outright and name physical events like those in step 1; others
describe one texture laid over everything and call it a filter or an overlay (a "procedural marble
swirl" over sky, water and roofs).

**Check.** In the close crops from `python -m atelier.method.sheet OUT.jpg --row a.png --crops 3`,
the crops should not all show the same grain, and a reader should be able to name the medium from
one crop.

## Using these in a packet

Add the lessons a picture needs as what to want and why, not as faults to avoid
([principles](principles.md)). Lessons 1 to 3 come first: relief and surface are wasted on a
picture whose colour, subject and crop are wrong ([evidence](evidence.md)).
