# Plotting pen contours and hatches

Pass `svg_path` to either pen entry point to save the contour and hatch
centerlines alongside the PNG.

```python
from atelier.kit.harness.compare_pen import PARTS, fixture
from atelier.kit.mediums.linework import draw_from_image
from atelier.kit.mediums.scene_pen import draw_from_scene

scene = fixture()
draw_from_scene(scene, "pen", "scene.png", parts=PARTS, svg_path="scene.svg")
draw_from_image("layout.png", "pen", "inferred.png", svg_path="inferred.svg")
```

Hatch and Contour each have a group of selectable paths in stroke order.
Their coordinates use the PNG's page units, with the origin at the top
left. Pressure gaps and off-page movement break the paths. The preview
uses one-pixel ink; set the physical page size and nib in your plotter.
Wash, paper, chalk and the variable-width ribbon are raster effects.
SVG export requires a pen profile and a distinct destination. Direct
Scene's `contour_only` override is a raster effect and requires PNG-only output.

Run `python -m atelier.kit.harness.compare_pen_svg --out out/pen_svg` to make
the fixture's layouts, PNGs, SVGs and comparison.

[Example SVG](pen_scene_centerlines.svg)

![Paired PNGs and centerline previews](pen_svg_comparison.png)
