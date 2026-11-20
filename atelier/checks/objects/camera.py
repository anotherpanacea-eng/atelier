"""World-space triangles and a perspective depth buffer for Atelier Scenes."""
from dataclasses import dataclass, field
from numbers import Integral

import numpy as np

from atelier.kit.scene_kit import Scene
from atelier.hands.pastel import rgb2lab


def _vector3(value, name):
    out = np.asarray(value, dtype=float)
    if out.shape != (3,) or not np.isfinite(out).all():
        raise ValueError(f"{name} must be a finite three-vector")
    return out


def _unit(value, name):
    length = np.linalg.norm(value)
    if not np.isfinite(length) or length <= 1e-12:
        raise ValueError(f"{name} needs a nonzero finite length")
    return value / length


def _dimensions(width, height):
    if any(isinstance(n, bool) or not isinstance(n, Integral) or n <= 0 for n in (width, height)):
        raise ValueError("width and height must be positive integers")


class Camera:
    """Look-at camera with vertical field of view in degrees and near in metres."""

    def __init__(self, eye, target, vfov=42, near=.01):
        self.eye = _vector3(eye, "eye").copy()
        self.target = _vector3(target, "target").copy()
        if not 0 < vfov < 180 or not np.isfinite(near) or near <= 0:
            raise ValueError("require 0 < vfov < 180 and positive finite near")
        self.vfov, self.near = float(vfov), float(near)
        self.forward = _unit(self.target - self.eye, "look direction")
        self.right = _unit(np.cross((0, 1, 0), self.forward), "camera right")
        self.up = np.cross(self.forward, self.right)

    def _screen(self, width, height):
        _dimensions(width, height)
        focal = height / (2 * np.tan(np.deg2rad(self.vfov) / 2))
        return focal, (width - 1) / 2, (height - 1) / 2

    def project(self, points, width, height):
        """Return pixel-center coordinates and forward depth for world points."""
        f, cx, cy = self._screen(width, height)
        pts = np.asarray(points, dtype=float)
        if pts.ndim == 0 or pts.shape[-1] != 3 or not np.isfinite(pts).all():
            raise ValueError("points must end in finite x,y,z vectors")
        from_eye = pts - self.eye
        depth = from_eye @ self.forward
        denominator = np.where(depth > self.near, depth, np.nan)
        xy = np.stack((cx + f * (from_eye @ self.right) / denominator,
                       cy - f * (from_eye @ self.up) / denominator), axis=-1)
        return xy, depth

    def rays(self, width, height):
        """Return unnormalized ray directions with forward component 1."""
        f, cx, cy = self._screen(width, height)
        yy, xx = np.mgrid[:height, :width]
        return self.forward + (xx[..., None] - cx) / f * self.right - (yy[..., None] - cy) / f * self.up


@dataclass
class Mesh:
    """Two-sided triangles with authored front-face normals and stroke directions."""

    name: str
    vertices: np.ndarray
    triangles: np.ndarray
    color: np.ndarray
    tangents: np.ndarray | None = None
    size: int = 2
    firm: bool = True
    normals: np.ndarray = field(init=False, repr=False)

    def __post_init__(self):
        self.vertices = np.array(self.vertices, dtype=float, copy=True)
        self.triangles = np.array(self.triangles, copy=True)
        color = np.asarray(self.color, dtype=float)
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("mesh name must be nonempty")
        if (self.vertices.ndim != 2 or self.vertices.shape[1] != 3
                or not np.isfinite(self.vertices).all()):
            raise ValueError("vertices must be finite x,y,z points")
        if (self.triangles.ndim != 2 or self.triangles.shape[1] != 3
                or self.triangles.dtype.kind not in "iu" or len(self.triangles) == 0
                or self.triangles.min() < 0 or self.triangles.max() >= len(self.vertices)):
            raise ValueError("triangles must be valid integer vertex triples")
        count = len(self.triangles)
        if color.shape not in ((3,), (count, 3)) or not np.all((color >= 0) & (color <= 1)):
            raise ValueError("mesh color must be sRGB in [0,1], common or per face")
        self.color = np.broadcast_to(color, (count, 3)).copy()
        if isinstance(self.size, bool) or not isinstance(self.size, Integral) or not 0 <= self.size <= 3:
            raise ValueError("mesh size must be a Scene stroke class 0..3")
        v = self.vertices[self.triangles]
        edge = v[:, 1] - v[:, 0]
        normals = np.cross(edge, v[:, 2] - v[:, 0])
        lengths = np.linalg.norm(normals, axis=-1)
        if not np.all(np.isfinite(lengths) & (lengths > 1e-12)):
            raise ValueError("triangles must have finite nonzero area")
        self.normals = normals / lengths[:, None]
        tangent = edge if self.tangents is None else np.asarray(self.tangents, dtype=float)
        if tangent.shape not in ((3,), (count, 3)) or not np.isfinite(tangent).all():
            raise ValueError("tangents must be finite world directions, common or per face")
        self.tangents = np.broadcast_to(tangent, (count, 3)).copy()


@dataclass(frozen=True)
class Pane:
    """A thin filter. Transmission coefficients operate on linear RGB."""

    mesh: Mesh
    transmission: tuple[float, float, float]

    def __post_init__(self):
        values = _vector3(self.transmission, "transmission")
        if not isinstance(self.mesh, Mesh) or not np.all((0 <= values) & (values <= 1)):
            raise ValueError("pane requires a Mesh with transmission in [0,1]")
        object.__setattr__(self, "transmission", tuple(values))


@dataclass(frozen=True)
class Projection:
    camera: Camera
    depth: np.ndarray
    pane: np.ndarray


def _dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def _triangle_depth(origins, rays, tri, cutoff):
    """Two-sided ray-triangle intersection, broadcasting origins/directions."""
    v, b, c = tri
    e1, e2 = b - v, c - v
    p = np.cross(rays, e2)
    determinant = _dot(p, e1)
    usable = np.abs(determinant) > 1e-12
    divisor = np.where(usable, determinant, 1)
    delta = origins - v
    u = _dot(p, delta) / divisor
    q = np.cross(delta, e1)
    w = _dot(q, rays) / divisor
    t = _dot(q, e2) / divisor
    return np.where(usable & (u >= -1e-10) & (w >= -1e-10)
                    & (u + w <= 1 + 1e-10) & (t > cutoff), t, np.inf)


def _primary(camera, triangles, rays, width, height):
    """Return nearest depths and face indices. Limit regular triangles to their pixel bounds."""
    depth = np.full((height, width), np.inf)
    face = np.full((height, width), -1, dtype=np.intp)
    if not len(triangles):
        return depth, face
    xy, z = camera.project(triangles, width, height)
    for i, tri in enumerate(triangles):
        if (z[i] <= camera.near).all():
            continue
        if np.isfinite(xy[i]).all():
            xmin, ymin = np.floor(xy[i].min(axis=0))
            xmax, ymax = np.ceil(xy[i].max(axis=0)) + 1
            x0, y0 = int(np.clip(xmin, 0, width)), int(np.clip(ymin, 0, height))
            x1, y1 = int(np.clip(xmax, 0, width)), int(np.clip(ymax, 0, height))
            if x1 <= x0 or y1 <= y0:
                continue
            window = np.s_[y0:y1, x0:x1]
        else:
            # A vertex before near does not disqualify the rest of this face.
            window = np.s_[:, :]
        t = _triangle_depth(camera.eye, rays[window], tri, camera.near)
        closer = t < depth[window]
        depth[window][closer] = t[closer]
        face[window][closer] = i
    return depth, face


def _shadowed(points, light, triangles):
    """Test surface-to-light rays against all opaque triangles."""
    result = np.zeros(len(points), bool)
    start = points + 1e-6 * light
    # Test only origins whose projection lies inside the triangle bounds
    # perpendicular to the light. This rejects most rays before intersection.
    axis = (1, 0, 0) if abs(light[0]) < .9 else (0, 1, 0)
    side = _unit(np.cross(light, axis), "shadow side")
    up = np.cross(light, side)
    basis = np.stack((side, up), axis=1)
    xy = start @ basis
    bounds = triangles @ basis
    for tri, projected in zip(triangles, bounds):
        lo, hi = projected.min(axis=0) - 1e-9, projected.max(axis=0) + 1e-9
        x, y = xy.T
        active = np.flatnonzero(~result & (x >= lo[0]) & (x <= hi[0]) & (y >= lo[1]) & (y <= hi[1]))
        if active.size:
            result[active] = np.isfinite(_triangle_depth(start[active], light, tri, 1e-8))
    return result


def _linear(rgb):
    return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)


def _srgb(linear):
    return np.where(linear <= .0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - .055)


def _even(factor, visible, selected, meshes, sigma):
    """Low-pass the per-pixel light factor over each size-0 mesh's own visible pixels."""
    from scipy import ndimage as ndi
    out = factor.copy()
    owner = np.concatenate([np.full(len(m.triangles), k) for k, m in enumerate(meshes)])[selected]
    for k, m in enumerate(meshes):
        if m.size != 0:
            continue
        own = owner == k
        if not own.any():
            continue
        mask = np.zeros(visible.shape)
        mask[visible] = own
        weight = ndi.gaussian_filter(mask, sigma)
        for c in range(factor.shape[1]):
            full = np.zeros(visible.shape)
            full[visible] = np.where(own, factor[:, c], 0.0)
            smooth = ndi.gaussian_filter(full, sigma) / np.maximum(weight, 1e-9)
            out[own, c] = smooth[visible][own]
    return out


def render_scene(camera, meshes, width, height, *, light=(-.45, .8, -.35), pane=None,
                 lamps=(), ambient=.32, key=.68, glow=None, even=0.0):
    """Compose named opaque geometry and an optional transparent filter into a Scene.

    Light on a face: ambient + key * (directional light, with cast shadows) + every lamp
    (atelier.checks.objects.lighting.Lamp: inverse-square falloff, soft radius, cast shadows).
    glow = {mesh name: strength} adds the mesh's own colour times strength, unshadowed
    (a lit shade). even (pixels, default 0) evens out large flat surfaces (meshes of stroke size
    0: walls, floors): the light on each is low-passed over that many pixels within its own
    visible area, which melts the stepped rings a few shadow samples leave in a soft penumbra
    and any other patchiness in the light, while keeping its slow falloff. With the defaults
    (no lamps, ambient .32, key .68, no glow, even 0) the result is the original directional
    render, unchanged."""
    legacy = not lamps and not glow and ambient == .32 and key == .68 and not even
    rays = camera.rays(width, height)
    light = _unit(_vector3(light, "light"), "light")
    meshes = tuple(meshes)
    scene = Scene(width, height)
    scene.parts = dict.fromkeys(m.name for m in meshes)
    for n, name in enumerate(scene.parts, 11):
        scene.parts[name] = n
        scene.nid = n

    triangles = np.concatenate([m.vertices[m.triangles] for m in meshes]) if meshes else np.empty((0, 3, 3))
    depth, faces = _primary(camera, triangles, rays, width, height)
    visible = faces >= 0
    rgb = np.broadcast_to(_linear(np.array((.84, .85, .86))), (height, width, 3)).copy()
    if visible.any():
        selected = faces[visible]
        normals = np.concatenate([m.normals for m in meshes])[selected]
        diffuse = np.clip(normals @ light, 0, 1)
        cast = diffuse > 0
        points = camera.eye + rays[visible] * depth[visible, None]
        if legacy or key:
            diffuse[cast] *= ~_shadowed(points[cast], light, triangles)
        colors = np.concatenate([m.color for m in meshes])[selected]
        if legacy:
            rgb[visible] = _linear(colors) * (.32 + .68 * diffuse[:, None])
        else:
            from atelier.checks.objects.lighting import shade_lamps
            factor = ambient + key * diffuse[:, None] + shade_lamps(lamps, points, normals, meshes)
            if even:
                factor = _even(factor, visible, selected, meshes, float(even))
            rgb[visible] = _linear(colors) * factor
            for name, strength in (glow or {}).items():
                own = np.concatenate([np.full(len(m.triangles), m.name == name) for m in meshes])[selected]
                rgb[visible] += own[:, None] * strength * _linear(colors)

        scene.ids[visible] = np.concatenate([np.full(len(m.triangles), scene.parts[m.name]) for m in meshes])[selected]
        scene.firm[visible] = np.concatenate([np.full(len(m.triangles), m.firm) for m in meshes])[selected]
        scene.size[visible] = np.concatenate([np.full(len(m.triangles), m.size) for m in meshes])[selected]
        tangent = np.concatenate([m.tangents for m in meshes])[selected]
        ray = rays[visible]
        # Differential of perspective projection in the direction of the tangent.
        along = tangent @ camera.forward
        dx = tangent @ camera.right - (ray @ camera.right) * along
        dy = -(tangent @ camera.up - (ray @ camera.up) * along)
        angle = np.where(np.hypot(dx, dy) > 1e-12, np.arctan2(dy, dx), 0)
        scene.form[visible] = scene.hatch[visible] = angle

    pane_mask = np.zeros((height, width), bool)
    if pane is not None:
        pane_depth, _ = _primary(camera, pane.mesh.vertices[pane.mesh.triangles], rays, width, height)
        pane_mask = pane_depth < depth
        rgb[pane_mask] *= pane.transmission
    scene.want[:] = rgb2lab(_srgb(rgb))
    scene.projection = Projection(camera, depth, pane_mask)
    return scene
