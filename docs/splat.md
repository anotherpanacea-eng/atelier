# Splat (experimental medium)

`atelier/kit/mediums/scene_splat.py` draws a perspective object-kit Scene as procedurally generated
surfels pushed through a Gaussian-splat-style rasteriser, then optionally pixelated and degraded
in screen space.

![The object-kit interior in the three presets, with scene pastel for reference, and the room under two of the kit's lighting states in pointillist](splat_comparison.png)

The last row shows the same room under two of the object kit's lighting states, both in pointillist:
the kit's default key light, and the same light from behind the back wall, which leaves the whole
room in shadow. The kit's light is a direction with a fixed ambient, so "dimmer" means more of the
room in shadow. The splat's mean luminance follows the scene's: 0.46 and 0.34, against the Scene's
own 0.46 and 0.34. The lit state has cast shadows and the shadowed state has none.

## How it works

1. **Surfels from the G-buffer.** The object kit renders into buffers (lit colour as Lab, part
   ids, form angle, camera-axis depth), not into a kept mesh, so the visible surfaces are sampled
   from those buffers. Each depth pixel is unprojected to a world point; normals come from
   finite differences of those points (only between pixels of the same part with no depth jump),
   turned toward the eye. A pixel with no usable pair of derivatives (a one-pixel sliver, a thin
   pole, an isolated pixel) borrows the normal of the nearest good pixel of the same part within 10%
   of its depth, never another part's. With nothing to borrow, a missing derivative is taken as the
   screen step at that depth, so the pixel faces the view along that axis. Every visible pixel ends
   up with a finite normal and tangent.
2. **Size.** A per-pixel size factor shrinks with distance (`dist_pow`), with curvature (normal
   change per pixel, `curv`) and near a part's outline (`edge_keep`: the long radius shrinks most,
   so silhouettes stay drawn and thin parts such as pipes and rails stay continuous).
3. **Sampling.** A jittered grid per size octave, so the sample spacing follows the size and the
   surfaces tile without bubbly gaps.
4. **Orientation.** Each disc's long axis is the surface's form direction: the Scene's authored
   `form` angle carried into the surface plane through the pixel derivatives of position (without
   a `form` buffer, the direction of least normal change). A few degrees of turn, size and tone
   jitter per disc.
5. **Splatting.** Each disc (radii `r_along = elong * r_across`) is projected through the
   Jacobian of the perspective projection (EWA), so it is foreshortened by the angle between its
   normal and the view. `tilt_comp` partially undoes the foreshortening so grazing planes (the
   floor) still tile. Discs are sorted far to near (stable sort) and alpha-blended onto a toned
   ground (the scene blurred and dimmed). `edge` firms the Gaussian's falloff.
6. **Light.** The splat keeps the Scene's own lit colour as it is. Nothing is renormalised,
   re-exposed or re-lit, so a dim scene stays dim, a bright one stays bright, and the kit's cast
   shadows stay. Greying for `accent` only zeroes Lab a and b, so lightness is untouched. Extra
   light is optional and off by default (`night=0`, `lamp=None`); only the cctv preset turns it on.
   With `night > 0` (or a `lamp=` position), each disc's scene colour is multiplied by a low
   ambient (.05) plus a lambert point lamp of fixed intensity, `.8 * lamp_power / d^2`, with `d` in
   metres and the fall-off capped at 2.5. `lamp_power` (default 11: unit light at about 3.3 m) is
   the same for every scene, so the lamp does not rescale itself to the scene's depth range. It
   multiplies the scene's light rather than replacing it, so a dimmer scene is still dimmer under
   it. By default the lamp sits beside the lens at `eye + .35 * up - .25 * right`: 35 cm above and
   25 cm left of the camera, in the camera's own axes. Its shading is then not quite flat, and faces
   turned up and to the left catch a little more of it. `lamp=(x, y, z)` puts it anywhere, in world
   metres.
7. **Screen passes.** `pixel` block-averages (or `pixel_mode="nearest"`) in screen space.
   `degrade` works on the small image: mostly grey colour, lens fall-off, shot and read noise,
   faint row banding, a one-pixel red-channel lag (a shift, not a wrap: the first column repeats), crushed blacks, a low-quality JPEG round trip
   (8 x 8 blocks, chroma subsampling), then alternate-row scanlines after upscaling. No overlays,
   timestamps or characters.

`pixel=0` (or `None`) turns the grid off; pointillist has none. A view with nothing in it (every
depth `inf`) gives the toned ground and no surfels.

`accent` names the parts that keep their colour; every other part becomes grey (Lab a = b = 0).

## Presets

| preset | what | main settings |
|---|---|---|
| `pointillist` | small firm-edged discs, no grid | spacing 3.6, elong 2.4, edge .7, tone jitter .09 |
| `mosaic` | the splat render on a coarse block-average grid | spacing 4.5, pixel 9 |
| `cctv` | night lamp at the camera, 3 px grid, degraded | spacing 3.5, pixel 3, night 1, degrade |

Sizes are in pixels at the reference width of 580 and scale with the picture's width. Any field of
`Preset` can be overridden by keyword.

## Calling it

```python
from PIL import Image
from atelier.checks import object_kit_room as R
from atelier.kit.mediums.scene_splat import render_splat

scene = R.interior_scene(580, 435)                 # any kit.render_items / camera.render_scene Scene
rgb = render_splat(scene, preset="cctv", seed=1, accent=("coat",))    # (435, 580, 3) uint8
Image.fromarray(rgb).save("room_cctv.png")
```

Your own room, built the way `object_kit_room` builds one:

```python
from atelier.checks.objects.camera import Camera
from atelier.checks.objects.kit import render_items
from atelier.checks.object_kit_room import neutral_room, chair_with_drape, plinth

cam = Camera((.5, 1.15, -.5), (0, .6, .9), vfov=48)
scene = render_items(cam, [chair_with_drape(), plinth((.5, 1.0))], 580, 435, extra=neutral_room())
rgb = render_splat(scene, "pointillist", seed=7, accent=("drape",), spacing=4.0, elong=3.0)
```

Plain buffers work too: a dict with `"depth"` (H x W camera-axis metres, `inf` where nothing),
`"color"` (H x W x 3 sRGB: integers 0..255, or floats in [0,1]; floats above 1 are read as
0..255) or `"lab"`, `"camera"` (an
`atelier.checks.objects.camera.Camera` matching the buffers), and optionally `"ids"`, `"form"` (screen
angle of the form direction in radians, image y down) and `"parts"` (name to id, for `accent`).

`surfels(scene, preset, seed)` returns the sampled discs (position, normal, tangent, radii, colour)
if you want them without the rasteriser. Pass `stats={}` to `render_splat` to get the surfel count
and timings.

Regenerate the sheet (writes into `--out`; copy the sheet to `docs/`):

    py -3.12 -m atelier.kit.harness.compare_splat --out out/splat

Test: `py -3.12 -m unittest tests.test_scene_splat` (about 6 s).

## Timings

The 580 x 435 interior on one CPU core: pointillist about 3.1 s (67k surfels), mosaic 3.5 s (52k),
cctv 4.0 s (73k); building the Scene itself takes about 6 s. The rasteriser is a Python loop over
surfels, so time grows with the surfel count (smaller `spacing` or a larger picture).

## Known limits

- Surfels come from the visible pixels only, so nothing behind the first surface is splatted, and
  a part thinner than a pixel is not sampled.
- Normals are from depth differences, so faceted meshes give faceted normals, and the night lamp
  shades by them; the day presets use the kit's own shading.
- The night lamp has no shadows of its own (beside the lens they would be mostly hidden anyway).
  It multiplies the scene's lit colour, so the scene's cast shadows stay faintly in the night
  picture. That is deliberate: the scene's own light level has to survive the lamp.
- The pane (glass walls) is part of the colour, not a separate translucent layer of surfels.
- The degrade pass relies on Pillow's JPEG encoder; another Pillow or libjpeg version can move
  pixels. Results are deterministic for one set of library versions.
- Marks larger than about `spacing=6` begin to show as individual soft dabs on flat areas; the
  presets stay below that.
