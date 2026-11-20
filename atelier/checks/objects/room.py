"""Metre-sized objects for the perspective room kit."""

import numpy as np

from atelier.checks.objects.camera import Mesh, Pane, _unit


def _positive(**sizes):
    if not all(np.isfinite(n) and n > 0 for n in sizes.values()):
        raise ValueError("dimensions must be finite and positive")


def _quad(name, vertices, color, tangent, *, size=2, firm=True):
    return Mesh(name, vertices, ((0, 1, 2), (0, 2, 3)), color, tangent, size, firm)


def wall(z=2.4, width=8, height=4):
    """A back wall facing the room, extending from the floor upward."""
    _positive(width=width, height=height)
    x = width / 2
    return _quad("wall", [(-x, 0, z), (-x, height, z), (x, height, z), (x, 0, z)],
                 (.79, .73, .62), (0, 1, 0), size=0)


def floor(size=10):
    """A square floor at world y=0."""
    _positive(size=size)
    r = size / 2
    return _quad("floor", [(-r, 0, -r), (-r, 0, r), (r, 0, r), (r, 0, -r)],
                 (.55, .46, .38), (1, 0, 0), size=0)


def _box(name, lo, hi, color, tangent=(1, 0, 0), size=2):
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    vertices = [(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),
                (x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]
    faces = [(0,3,2,1),(4,5,6,7),(0,4,7,3),(1,2,6,5),(0,1,5,4),(3,7,6,2)]
    indices = [(a,b,c) for a,b,c,d in faces] + [(a,c,d) for a,b,c,d in faces]
    return Mesh(name, vertices, indices, color, tangent, size)


def _combine(name, meshes, *, size=2):
    vertices, triangles, colors, tangents = [], [], [], []
    offset = 0
    for mesh in meshes:
        vertices.append(mesh.vertices)
        triangles.append(mesh.triangles + offset)
        colors.append(mesh.color)
        tangents.append(mesh.tangents)
        offset += len(mesh.vertices)
    return Mesh(name, np.concatenate(vertices), np.concatenate(triangles),
                np.concatenate(colors), np.concatenate(tangents), size)


def table(x=0, z=.55, width=2.35, depth=1.05, height=.78):
    """A wood table centered at x,z. Its upper plane is exactly height."""
    _positive(width=width, depth=depth, height=height)
    x0, x1 = x - width/2, x + width/2
    z0, z1 = z - depth/2, z + depth/2
    slab = min(.085, height/4)
    foot = min(.06, width/12, depth/12)
    color = (.61, .36, .21)
    meshes = [_box("top", (x0, height-slab, z0), (x1,height,z1), color)]
    for px in (x0 + 2*foot, x1 - 2*foot):
        for pz in (z0 + 2*foot, z1 - 2*foot):
            meshes.append(_box("leg", (px-foot,0,pz-foot), (px+foot,height-slab,pz+foot),
                               (.48,.28,.17), tangent=(0,1,0), size=3))
    return _combine("table", meshes)


def _lathe(name, x, y, z, profile, color, n=28):
    """Revolve ordered (radius, height) pairs. Reversing height makes an inner wall."""
    theta = np.arange(n) * (2*np.pi / n)
    c, s = np.cos(theta), np.sin(theta)
    vertices = np.concatenate([
        np.column_stack((x+r*c, np.full(n, y+h), z+r*s)) for r,h in profile
    ])
    faces, tangents = [], []
    for i, ((r0, _), (r1, _)) in enumerate(zip(profile[:-1], profile[1:])):
        for j in range(n):
            k = (j + 1) % n
            a, b, d, e = i*n+j, i*n+k, (i+1)*n+j, (i+1)*n+k
            tangent = (-s[j], 0, c[j])
            if r1:
                faces.append((a,d,e))
                tangents.append(tangent)
            if r0:
                faces.append((a,e,b))
                tangents.append(tangent)
    return Mesh(name, vertices, faces, color, tangents)


def bowl(x=-.39, y=.78, z=.43, radius=.4):
    """An open ceramic bowl with an inner wall and a flat ring-foot."""
    _positive(radius=radius)
    proportions = [(0,0),(.34,0),(.34,.09),(.49,.13),(.73,.31),(.92,.59),
                   (1,.82),(.96,.86),(.89,.83),(.8,.62),(.61,.36),(.35,.24),(0,.22)]
    return _lathe("bowl", x,y,z, [(radius*r,radius*h) for r,h in proportions],
                  (.23,.61,.63), n=40)


def lamp(x=.67, y=.78, z=.67, height=.84):
    """A lamp with a brass base and stem and a closed linen shade."""
    _positive(height=height)
    profiles = [
        ([(0,0),(.19,0),(.19,.038),(.16,.067),(0,.067)], (.69,.48,.22)),
        ([(0,.067),(.031,.067),(.022,.78),(0,.78)], (.56,.42,.21)),
        ([(0,.62),(.29,.62),(.155,1),(0,1)], (.99,.86,.61)),
    ]
    bulbs = [_lathe("lamp", x,y,z, [(height*r,height*h) for r,h in shape], color)
             for shape,color in profiles]
    return _combine("lamp", bulbs)


def wire(points, radius=.012, name="wire"):
    """Capped cylindrical segments. Bent joints can show a small seam."""
    _positive(radius=radius)
    points = np.asarray(points, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or len(points) < 2 or not np.isfinite(points).all():
        raise ValueError("wire requires two or more finite world points")
    theta = np.arange(12) * (2*np.pi / 12)
    segments = []
    for begin,end in zip(points[:-1], points[1:]):
        along = _unit(end - begin, "wire segment")
        ref = (1,0,0) if abs(along[0]) < .9 else (0,1,0)
        right = _unit(np.cross(along, ref), "wire cross-section")
        up = np.cross(right, along)
        ring = radius*(np.cos(theta)[:,None]*right + np.sin(theta)[:,None]*up)
        vertices = np.vstack((begin+ring, end+ring, begin, end))
        triangles = []
        for j in range(12):
            k = (j+1) % 12
            triangles.extend(((j,12+j,12+k),(j,12+k,k),(24,j,k),(25,12+k,12+j)))
        segments.append(Mesh(name, vertices, triangles, (.19,.13,.1), along, 3))
    return _combine(name, segments, size=3)


def glass_pane():
    """A removable flat filter in front of the left side of the tabletop."""
    mesh = _quad("glass", [(-.99,.67,.02),(-.99,1.44,.02),(-.08,1.44,.02),(-.08,.67,.02)],
                 (1,1,1), (1,0,0))
    return Pane(mesh, (.65,.87,.96))
