# Relief printing with tone blocks

Use this with the [packet method](README.md) when a woodcut needs to model a figure or another rounded form. Start with a small passage where the light turns and two forms meet. A bent knee against cloth or a vessel partly covered by a leaf is enough to test the cut.

In a digital study, a pull is a composite of selected block masks. For physical pulls, scan or photograph the impressions at the same scale and crop before comparing them with Atelier's tools.

## Give tone and overlap different jobs

1. **Draw the lit planes.** Reserve the paper for selected lights. Give the crown of a form a broad light and use a patch of middle tone where it turns away. Keep the directions and lengths of these patches distinct from folds in the background. A shoulder should turn into an upper arm. A bend should lead into the next segment.
2. **Separate overlapping masses with tone first.** Let a resting limb read against the surface below it by changing the values on either side. Follow the forearm through the wrist, then find the silhouette of the hand as one mass. Compare a joined group of fingers with one short separation at the intended plate size. Keep the separation only if it clarifies the gesture. For a vessel, check whether a curved patch of tone carries the wall into the rim and whether the leaf interrupts that turn where the two meet.
3. **Keep the darkest block for selected overlaps in this exercise.** Use short dark marks where one plane actually crosses another, such as a cuff over an arm or a vessel seated on cloth. Give each mark a start and a stop. Keep the shape of a joint or broad round surface in the tone blocks.
4. **Decide what stays raised.** Raised areas take ink. Clear the paper highlights on every block and leave only the intended marks raised on the dark block. In a digital mask, covered areas represent the raised printing surface. If displaying matrices, mirror them relative to the impressions.

Study Ugo da Carpi's *Diogenes* after Parmigianino. The National Gallery of Art describes its impression as a brown line block with three tone blocks. Follow the broad light over the kneecap and look for the darker accents where the leg meets the drapery. A single impression leaves some of the original block boundaries uncertain. [National Gallery of Art](https://www.nga.gov/artworks/94385-diogenes)

## Pull the same image three ways

Print the tone blocks together, the dark block alone, and the complete impression, with the same registration, crop, and scale. Make `pulls.jpg` to compare the whole image and a few matched crops. Open the same close detail in each pull when the generated crops miss the passage you are judging.

```sh
python -m atelier.method.sheet pulls.jpg --row tones.png dark.png full.png --crops 3
python -m atelier.method.look tones.png --mode squint --out squint.png
```

- If a body reads as bedding, trace the visible shoulder, elbow, and wrist with your eye. Change the shape and direction of the broad planes where that path gets lost. Check again in the tone-only impression.
- If a joint reads as a bubble, break the rim highlight into a light plane and a turn that leads into the connected form. Look for the change at plate size before adding small cuts.
- If a hand only reads in the close-up, compare two simpler silhouettes at the same scale. Keep the one that carries the action in the whole plate.
- If the dark block reads as a continuous outline, identify the crossings that actually need it and shorten the marks to those contacts.

When correcting form, hold the dark block fixed for the comparison as long as its marks still sit where the forms meet. If a contact moves, check the mark at the new location.

## Check figure direction and contact

Before refining a limb, identify its side on the figure and trace it from the torso or pelvis to its contact point. Check that the hand or foot points with the pose and that the contact shows where the weight lands. Repeat the check when changing mediums.

## Proof color after the forms read

Keep the masks fixed for side-by-side palette proofs. Compare the value grouping as well as the colors. A palette that gives the light and shadow a different order can flatten a form even with the same masks. A digital proof can recolor the resulting combinations directly. A physical print needs separate tests of paper, ink load, and overprinting.

## Add finish to the settled forms

Keep texture in a separate pass that follows the existing light and shadow. In a digital black-and-gold study inspired by Japanese maki-e, one approach is to concentrate the brightest grains on a few selected lights. Let them cluster and fall away unevenly across each turn. Compare the whole plate and a detail at full size. [Maki-e writing box at The Met](https://www.metmuseum.org/art/collection/search/57184)
