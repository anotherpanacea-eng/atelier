# December lessons: six things to want in a picture (December 2026)

Generic notes for a fresh painter planning a picture in code: six lessons from the owner's board
after December's runs. Each "Do" is this page's reading of a one-line board note. Each "Why" says
what a run showed. Where the records show nothing, the lesson is marked as an owner observation:
try it on a small study before trusting it.

## The evidence, and its limits

- **A run record** (10 December 2026). One painter, text only and blind, one shot with at most one
  repair, painted a set of city descriptions: 59 pictures in dozens of media. 58 have a short read,
  five by the person running the bench and 53 by a model reader looking at reduced JPGs. None is
  the owner's, and the record calls them "not a critique".
- **A job list** for the next round, which quotes six owner notes on earlier pictures.
- No painter's script is in the records, so nothing here is taken from code.

A read names one or two weaknesses, so the counts below are floors. They show what went wrong,
never a fix that was tested.

## 1. Lead with saturated colour

**Do.** Choose the colour before the marks. Write the palette into the plan in one sentence
([scenes](scenes.md) says why naming a tradition won't do it). Put the strongest colour on the
subject at full strength and let greys and earths support it.

**Why.** Owner observation. No run set a saturated picture against a pale one. The run record shows
the other side: at least nine reads name pale, muddy or low-contrast colour as a weakness ("washed
out", "muddy mid-grey", "nearly one tone").

**Check.** At thumbnail size, the leading colour should be nameable in one word and should sit on
the subject. Then run `python -m atelier.method.manner PLATE.png --against STUDY1.jpg STUDY2.jpg`
and read your palette beside the study works'. The numbers describe; they are not targets.

## 2. The subject must read at thumbnail size

**Do.** Decide what the one subject is. Give it a silhouette and a step in value against its ground
that survive shrinking. Draw each object so a stranger could name it. A dark shape with no telling
outline reads as a fault.

**Why.** Two of the owner's six notes say it: "the fires are too small and indistinct in the
darkness" and "not really clear what's going on". The job list requires every packet to contain
"It must read small"; that round's pictures are not in the records, so its effect isn't shown. In
the run record, four reads name a failure at thumbnail size, four more find no legible city, and
others report objects that read as errors: "censor bars", a "stray" blob, "glitches".

**Check.** Reduce the picture to about 200 px on its long edge (a starting choice; the records give
no size). Ask a reader who has not seen the brief what it shows. The painter's own answer doesn't
count ([principles](principles.md)). While working, use
`python -m atelier.method.look PLATE --mode squint --out VIEW.png`.

## 3. Zoom in

**Do.** Pick one subject and crop until it is the largest thing in the frame. Let the place show
behind and around it, cut by the edges. Prefer one thing seen close to many things seen small.

**Why.** Owner observation; the run record shows the failing side. At least twelve reads say the
subject came out too small ("the city is tiny in a very wide frame", "only specks on the hill").
At least six say a mass of small parts cluttered or tangled. No run set a close crop against a wide
view of the same brief. Two close views read as one place in a true medium, and the reader faulted
each as "not a city": a close view must still imply the place the brief asks for.

[The bar](media-that-suit-code.md) asks for a near, a middle and a far, and its favourite pictures
are whole places. No run sets that against this lesson. Until one does, keep both: the subject
large in the near, the place going back behind it.

**Check.** Before painting, set the wide plan beside the cropped one as small trials. Afterwards,
at thumbnail size, the subject should be the first thing seen. Mass or cut anything too small to
name.

## 4. Choose subjects code can carry: no draped cloth, no full figures

**Do.** Don't rest the picture on a whole body or on hanging fabric. If a person is needed, show
part of one, turned away or cut by the frame; see [figures](figures.md) for poses and
[scenes](scenes.md) for staging from a guide. Where cloth would go, prefer a thing with decided
edges and flat planes.

**Why.** Figures: [figures](figures.md) found a whole body out of reach for a painter that can't
see its render, and the run record agrees. Seven reads fault the figures: "stick-legged", "black
rectangles", "near-identical columns", "stamps", "all one stiff pose". Cloth: owner observation. No
run tested drapery alone; the one read that mentions robes is the "near-identical columns" one.

[The bar](media-that-suit-code.md) still wants a few small figures. The reads faulted small ones
too when identical or stiff, so keep them few and give each its own shape.

**Check.** In close crops, no two figures should share a pose or an outline. Then use the
three-material crop check in [figures](figures.md).

## 5. Oil relief: a lit height map, supersampled

**Do.**

1. Keep a second array beside the colour: the height of the paint. Every stroke adds to both: more
   height where the brush is loaded, ridges along the bristles, a lip at the stroke's edge, almost
   none where paint is scrubbed thin.
2. As the last pass, light that surface once: one light, low and to one side, brightening slopes
   that face it and darkening the rest. Keep it gentle enough that colour still leads.
3. Paint at two or more times the final size and reduce at the end by averaging, so ridges come out
   soft-edged, not stair-stepped.

The height must come from the strokes. Embossing the finished colour is the texture tic
[figures](figures.md) describes.

**Why.** Owner observation: no run in the records tried this. The records show the problem it
answers. Of six oil pictures with a read, four fault the paint: "smeared rectangular dabs",
"pill-shaped digital dabs", "uniform, like digital stamps", "no glaze or scumble depth". Relief
will not mend strokes that are all one shape; for that see [principles](principles.md).

**Check.** `python -m atelier.method.passes states draw.py --out DIR` gives the picture before and
after the lighting pass. At thumbnail size the two should look alike. Up close the second should
show paint standing up, lit from one side, more in a thick light than in a thin dark, with no
stair-steps along a ridge.

## 6. A strong surface pass

**Do.**

1. Before painting, write down three or four things the medium physically does to its sheet. From
   the reads: a screenprint's halftone and misregistration; a carpet's knots, colour bands and worn
   patches; a watercolour's bleeds and reserved paper white; a linocut's gouge marks.
2. Make each one happen where the medium would make it, differently from passage to passage. Never
   lay one grain, speckle or swirl over the whole sheet.
3. Let the support show somewhere: bare paper, a margin, a brushed edge.
4. Lay the surface as its own pass, after shapes and colour are settled
   ([relief printing](relief-printing.md)).

**Why.** That one painter's surfaces were strong is the owner's observation. The records hold no
owner verdict on them and no scripts, so these steps come from what the reads describe. Thirteen
reads call the medium true outright, and most name two or more physical events like those in
step 1. At least five describe one texture laid over everything and call it a filter or an
overlay: a "procedural marble swirl" over sky, water and roofs, a speckle "like snow".

**Check.** In the close crops from `python -m atelier.method.sheet OUT.jpg --row a.png --crops 3`,
each crop should show a different surface event, and a reader should be able to name the medium
from one crop.

## Using these in a packet

Add the lessons a picture needs as what to want and why, not as faults to avoid
([principles](principles.md)). Lessons 1 to 3 come first: relief and surface are wasted on a
picture whose colour, subject and crop are wrong ([evidence](evidence.md)).
