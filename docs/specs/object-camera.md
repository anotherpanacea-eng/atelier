# Camera and perspective object kit

Add an opt-in perspective kit under `atelier/checks/objects` and a new
`atelier/checks/object_room.py` builder. Existing Scene construction,
dab settling and all original builders stay byte-identical.

## Interfaces and coordinates

Use world metres, x right, y up, z back, floor y=0. Construct
`Camera(eye, target, vfov=42, near=.01)` with up (0,1,0). Right is
cross(world-up, forward), camera up is cross(forward, right), and center
is ((W-1)/2,(H-1)/2). With f = H/(2*tan(vfov/2)), a point's screen x is
cx + f*x_camera/depth and screen y is cy - f*y_camera/depth.
`project(points,width,height)` returns xy and camera-axis depth, with
NaN xy at or behind near. `rays(width,height)` returns (H,W,3) directions
at integer pixel centers, with forward component 1. Reject invalid
camera geometry, dimensions and nonfinite positions.

Expose `Mesh(name, vertices, triangles, color, tangents=None, size=2,
firm=True)`. Triangle winding determines the normal. Rays intersect
both sides. Colors are sRGB triples per mesh or face. Tangents are world
vectors per mesh or face, defaulting to each face's first edge.
`render_scene(camera, meshes, width, height, *, light=..., pane=None)`
composes them. Only hits with depth > near are eligible, even if a triangle
straddles near. Break exact depth ties by input order. Light points toward
the light, with world directional shading and opaque cast shadows.
Offset shadow origins along the light ray and test positive shadow distance
independent of the camera near plane.

In `atelier.checks.objects.room` expose `wall(z=...,width=...,height=...)`,
`floor(size=...)`, `table(x=...,z=...,width=...,depth=...,height=...)`,
`bowl(x=...,y=...,z=...,radius=...)`, `lamp(x=...,y=...,z=...,height=...)`,
and `wire(points,radius=...,name="wire")`. These build a wall and floor,
table with four legs and flat top, open bowl with rim and foot, lamp
with base, stem and shade, and solid capped cylinders along a polyline.
Reject zero-length wire segments. The straight wire is the comparison
fixture, and separate capped cylinders can show seams at bent joins.
All opaque surfaces including the wire use the same pixel-depth test.

`build_room(width,height,*,camera=...,wire=True,glass=False)` constructs
one metre-layout. Bowl and lamp feet rest on the table. The return is an
ordinary region-only Scene. Its Lab field describes shaded object color.
All faces of a name share a native integer ID, and nid is at least that
high. Color outside geometry is a fallback paper color, ID 0, depth +inf.
Derive visible masks from Scene.parts and Scene.ids. Occluded names can
have empty masks. Project each tangent at the hit to populate form/hatch
in image-space radians, with angle zero for an end-on tangent. Expose
camera, depth and pane mask in Scene.projection as render snapshots.
The builder emits no explicit dabs. Scene edits do not recompute projection.

## Transparency

Support one opt-in flat transparent `Pane(mesh, transmission)`.
Multiply the opaque result's linear RGB by three coefficients in [0,1]
only where the pane is strictly closer than the opaque hit. It can tint
the fallback color where the opaque ray misses. Keep the underlying opaque
ID and depth. The pane is not a named opaque part and has no refraction
or cast shadow. Convert shaded linear RGB back to sRGB before Lab.

## Acceptance

`python -m atelier.kit.harness.compare_room --out DIR` saves two views of the
same metre-layout, matched crops of wire overlap and the transparent pane,
and a pastel render of the opaque layout. Track
`docs/object_room_comparison.png`. Show the full wire as a distinct overlay
from the same camera with only occluders removed. Paint sampling may omit
a very thin mark. Prove visibility in the projection and ID fields.
Check contact from actual meshes and physically identical layouts across
both viewpoints. Use a small analytic scene to verify a front quad masks
the center of a rear wire while both ends survive, that the pane only
tints visible pixels and preserves IDs/depth, and that an off-eye-ray
object can cast a shadow. Verify projection/ray inversion and screen
handedness, exact depth ties, rejected near hits leaving farther eligible
ones, and a near-straddling triangle.

Run the original harness on the same environment and compare all 24 legacy
plates and four layouts with the base. Keep legacy files and expected
hashes unchanged. Never invoke baseline update.
