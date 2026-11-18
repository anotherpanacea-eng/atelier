"""Lines from 3D: Blender Freestyle on a depth mesh, or buffer lines; lost-and-found by light.

Bénard and Hertzmann, "Line Drawings from 3D Models: A Tutorial" (arXiv:1810.01175): occluding
contours, borders, creases and suggestive contours; line weight that answers to the light.
Saito and Takahashi, "Comprehensible Rendering of 3-D Shapes" (1990): buffer lines from depth and
normal discontinuities, used when Blender is not installed.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from atelier.npr.mesh import grid_mesh

SCRIPT = Path(__file__).with_name("blender_freestyle.py")
_WINDOWS_ROOT = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation"


def find_blender():
    """Path to a Blender executable, or None: $ATELIER_BLENDER, then PATH, then the newest
    version under the usual Windows install folder."""
    env = os.environ.get("ATELIER_BLENDER")
    if env:
        return env if Path(env).is_file() else None
    found = shutil.which("blender")
    if found:
        return found
    if _WINDOWS_ROOT.is_dir():
        exes = sorted(_WINDOWS_ROOT.glob("Blender*/blender.exe"))
        if exes:
            return str(exes[-1])
    return None


def blender_lines(depth, *, step=2, jump=None, thickness=1.5, crease_angle=150.0, suggestive=True,
                  kr_epsilon=0.0, sphere_radius=1.0, min_length=0.0, z_scale=1.0, timeout=900,
                  blender=None, keep=None, clean=True, min_component=24, smooth=0.0):
    """Freestyle line alpha for a depth map, or None when Blender is unavailable.

    Returns a dict of (H, W) float32 alphas: `outline` (silhouettes and borders), `crease`,
    `suggestive`, and `all` (their maximum). `keep`: a folder to keep the mesh and PNG in.
    smooth: Gaussian sigma (px) applied to the surface before meshing, within each continuous
    piece, so small bumps do not breed suggestive-contour specks.
    clean: apply `clean_lines` (far-side borders, frame edges, specks smaller than `min_component`).
    """
    exe = blender or find_blender()
    if not exe:
        return None
    depth = np.asarray(depth, float)
    H, W = depth.shape
    mesh_depth = smooth_surface(depth, smooth, jump=4.0 * step if jump is None else jump) if smooth else depth
    verts, faces = grid_mesh(mesh_depth, step=step, jump=jump, z_scale=z_scale)
    names = ["thickness", "crease_angle", "suggestive", "kr_epsilon", "sphere_radius", "min_length",
             "smooth_error"]
    values = [thickness, crease_angle, float(bool(suggestive)), kr_epsilon, sphere_radius, min_length,
              1.5 * step]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(keep) if keep else Path(tmp)
        work.mkdir(parents=True, exist_ok=True)
        src, out = work / "mesh.npz", work / "lines.png"
        np.savez(src, vertices=verts, faces=faces, size=np.array((W, H)),
                 option_names=np.array(names), option_values=np.array(values, float))
        cmd = [exe, "--background", "--factory-startup", "--python", str(SCRIPT), "--", str(src), str(out)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if proc.returncode != 0 or not out.is_file() or "FREESTYLE_OK" not in proc.stdout:
            raise RuntimeError("Blender Freestyle failed:\n" + proc.stdout[-2000:] + proc.stderr[-2000:])
        rgba = np.asarray(Image.open(out).convert("RGBA"), np.float32) / 255
    a = rgba[..., 3]
    # Edge types are told apart by colour (premultiplied by coverage in the PNG's straight alpha).
    out = {"outline": a * rgba[..., 0], "crease": a * rgba[..., 1], "suggestive": a * rgba[..., 2]}
    out = {k: np.clip(v, 0, 1).astype(np.float32) for k, v in out.items()}
    if clean:
        out = clean_lines(out, depth, jump=4.0 * step if jump is None else jump, min_component=min_component)
    out["all"] = np.maximum.reduce([out[k] for k in ("outline", "crease", "suggestive")])
    return out


def smooth_surface(depth, sigma, *, jump=8.0):
    """Gaussian-smooth a depth map without blurring across its jumps or off the surface: each
    pixel averages only neighbours on its own side of any nearby jump (approximated by a
    normalized convolution restricted to depths within `jump` of a locally smoothed level,
    iterated twice)."""
    depth = np.asarray(depth, float)
    ok = np.isfinite(depth)
    z = np.where(ok, depth, 0.0)
    out = z.copy()
    for _ in range(2):
        w = ok.astype(float)
        num = ndi.gaussian_filter(z * w, sigma)
        den = ndi.gaussian_filter(w, sigma)
        level = np.where(den > 1e-6, num / np.maximum(den, 1e-6), z)
        same = ok & (np.abs(z - level) < jump)
        num = ndi.gaussian_filter(z * same, sigma)
        den = ndi.gaussian_filter(same.astype(float), sigma)
        cand = np.where(den > .2, num / np.maximum(den, 1e-6), z)
        out = np.where(same & (np.abs(cand - z) < jump), cand, z)
    return np.where(ok, out, depth)


def clean_lines(lines, depth, *, jump=8.0, min_component=24, frame=2, hug=6.0):
    """Tidy line alphas from a cut depth mesh.

    - A cut leaves a border on both sides of a depth jump. The far side's border lies one pixel
      outside the near side's and is drawn as the same stroke, except where it runs on beyond
      the near edge; those runs (far-side outline pixels with no near-side edge within two
      pixels) are dropped.
    - Drop borders lying on the image frame (where the surface leaves the picture, not an edge).
    - Drop specks: connected pieces with fewer than `min_component` pixels (suggestive-contour
      noise on nearly flat regions).
    """
    depth = np.asarray(depth, float)
    ok = np.isfinite(depth)
    z = np.where(ok, depth, -np.inf)
    far_edge = np.zeros(z.shape, bool)
    near_edge = np.zeros(z.shape, bool)
    with np.errstate(invalid="ignore"):
        for axis in (0, 1):
            for shift in (1, -1):
                nb = np.roll(z, shift, axis)
                far_edge |= ok & (nb - z > jump)
                near_edge |= ok & ((z - nb > jump) | ~np.isfinite(nb))
    H, W = depth.shape
    framed = np.zeros((H, W), bool)
    framed[:frame + 1], framed[-frame - 1:], framed[:, :frame + 1], framed[:, -frame - 1:] = True, True, True, True
    out = {}
    for k, a in lines.items():
        if k == "all":
            continue
        a = np.asarray(a, np.float32).copy()
        if k == "outline":
            stray = ndi.binary_dilation(far_edge, iterations=2) & ~ndi.binary_dilation(near_edge, iterations=3)
            a[stray] = 0
            a[framed] = 0
        if min_component:
            lab, n = ndi.label(a > .1, structure=np.ones((3, 3)))
            if n:
                sizes = ndi.sum(np.ones_like(a), lab, index=np.arange(1, n + 1))
                small = np.zeros(n + 1, bool)
                small[1:] = sizes < min_component
                a[small[lab]] = 0
        out[k] = a
    if "suggestive" in out and "outline" in out:
        # A suggestive contour hugging an outline only doubles it.
        near_outline = ndi.distance_transform_edt(out["outline"] < .1) < hug
        out["suggestive"][near_outline] = 0
    return out


def buffer_lines(depth, normals=None, *, jump=None, crease=.35, width=1.0):
    """Image-space lines: depth jumps (silhouettes) and normal creases. Returns a dict like
    blender_lines (no suggestive contours)."""
    depth = np.asarray(depth, float)
    ok = np.isfinite(depth)
    z = np.where(ok, depth, np.nanmin(depth[ok]) - 1 if ok.any() else 0.0)
    if jump is None:
        jump = max(4.0, .04 * (np.ptp(z[ok]) if ok.any() else 1))
    dz = np.maximum(np.abs(np.diff(z, axis=0, append=z[-1:])), np.abs(np.diff(z, axis=1, append=z[:, -1:])))
    border = ok ^ ndi.binary_erosion(ok, border_value=0)
    near = z >= ndi.maximum_filter(z, 3) - jump      # mark the near side of a jump
    outline = ((dz > jump) & near) | border
    out = {"outline": outline.astype(np.float32)}
    if normals is not None:
        n = np.asarray(normals, float)
        dn = np.zeros(z.shape)
        for axis in (0, 1):
            d = 1 - np.sum(n * np.roll(n, -1, axis), -1)
            dn = np.maximum(dn, d)
        out["crease"] = ((dn > crease) & ok & ~outline).astype(np.float32)
    else:
        out["crease"] = np.zeros(z.shape, np.float32)
    out["suggestive"] = np.zeros(z.shape, np.float32)
    if width > 1:
        out = {k: ndi.grey_dilation(v, size=int(round(width))) for k, v in out.items()}
    out = {k: ndi.gaussian_filter(v.astype(np.float32), .6) for k, v in out.items()}
    out["all"] = np.maximum.reduce(list(out.values()))
    return out


def _noise(shape, sigma, rng):
    n = ndi.gaussian_filter(rng.standard_normal(shape), sigma)
    return (n - n.mean()) / (n.std() + 1e-9)


def lost_and_found(alpha, light, *, seed=0, lost=.8, found=1.0, break_scale=14.0, widen=1.6,
                   reach=3.0):
    """Modulate line alpha by the light on the form beside it.

    light: (H, W) 0..1, 1 where the adjacent form is fully lit (for example lpe_guides' `split`);
    nan off the form.
    On the lit side a line fades and breaks (lost), in shadow it is full and slightly wider
    (found). The light is sampled over a small neighbourhood (`reach` px) so a line on a
    silhouette reads the form it bounds, not the background beyond it.
    """
    rng = np.random.default_rng(seed)
    a = np.clip(np.asarray(alpha, float), 0, 1)
    light = np.asarray(light, float)
    # nan marks "no form here" (the ground): a silhouette reads only the form it bounds.
    lit = ndi.maximum_filter(np.where(np.isfinite(light), light, -1.0), size=int(2 * reach + 1))
    lit = np.where(lit < 0, 1.0, lit)
    lit = ndi.gaussian_filter(lit, reach)
    breaks = 1 / (1 + np.exp(-(_noise(a.shape, break_scale, rng) + .3) * 2.5))
    keep = (1 - lost * lit) + lost * lit * (1 - breaks) * .6
    keep = np.clip(keep, 0, 1)
    wide = ndi.grey_dilation(a, size=3)
    shade = 1 - lit
    a = np.maximum(a, (widen - 1) * shade * wide)
    return np.clip(found * a * keep, 0, 1).astype(np.float32)
