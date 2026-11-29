"""Water: why a reflection on calm water reads dark by day and light by night.

Reading for a painter, not a medium: it lays no marks. It answers the questions a painter has to
settle before painting a harbour, a canal, a wet street or a lake, in daylight or at night:

- how strongly the water reflects at each row of the picture (it depends on how steeply you look
  down at it, so far water is a mirror and near water lets you see into it);
- whether a reflected thing reads lighter or darker than the water around it (it is decided by
  the thing against the sky it hides, not by how bright the scene is overall);
- why darkening a day picture never turns it into night (a uniform multiply keeps every
  light-dark order, so the reflections keep their day polarity);
- where a distant light's glitter falls on rippled water, and why it is a tall streak, not a pool.

All arithmetic is in linear light (0..1 = no light .. white). Convert sRGB paint colours with
``to_linear`` before using them and back with ``to_srgb``.

Sources: Schlick (1994), "An inexpensive BRDF model for physically-based rendering", for the
reflectance curve (water's index 1.333); Minnaert, *Light and Colour in the Open Air* (1937,
English 1954), chapters on reflections in water and the glitter path, for the streak geometry.
"""
from __future__ import annotations

import numpy as np

WATER_N = 1.333
AIR_N = 1.0


# --- colour --------------------------------------------------------------------------------

def to_linear(srgb):
    """sRGB values 0..1 to linear light."""
    c = np.asarray(srgb, dtype=float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(linear):
    """Linear light 0..1 to sRGB values."""
    c = np.clip(np.asarray(linear, dtype=float), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def luminance(linear_rgb):
    """Relative luminance of linear RGB (last axis = 3 channels)."""
    c = np.asarray(linear_rgb, dtype=float)
    return c[..., 0] * 0.2126 + c[..., 1] * 0.7152 + c[..., 2] * 0.0722


def signed_contrast(x, y):
    """(x - y) / (x + y): positive when x is lighter than y, 0 when both are black.

    It is unchanged when both are multiplied by the same number, which is the whole reason a
    uniformly darkened day picture keeps day's light-dark order.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    total = x + y
    return np.where(total > 0, (x - y) / np.where(total > 0, total, 1.0), 0.0)


# --- how much the water reflects ---------------------------------------------------------

def reflectance(cos_theta, n1=AIR_N, n2=WATER_N):
    """Share of light a calm water surface reflects, by the cosine of the angle from straight down.

    About 2% looking straight down, about 6% at 60 degrees from vertical, and rising steeply toward
    a grazing look: the water near the horizon is close to a mirror, the water at your feet shows
    what is under it.
    """
    c = np.clip(np.asarray(cos_theta, dtype=float), 0.0, 1.0)
    r0 = ((n1 - n2) / (n1 + n2)) ** 2
    return r0 + (1.0 - r0) * (1.0 - c) ** 5


def row_cosines(rows, horizon_row, focal):
    """Cosine of the viewing angle from the water's normal for each picture row below the horizon.

    ``focal`` is the focal length in pixels (picture width / (2 * tan(half the horizontal field of
    view))). A row ``d`` pixels below a level horizon looks down at ``atan(d / focal)``, and the
    cosine from the vertical normal is the sine of that look-down angle. Rows at or above the
    horizon get 0 (a grazing look, a perfect mirror).
    """
    d = np.maximum(np.asarray(rows, dtype=float) - horizon_row, 0.0)
    return np.sin(np.arctan2(d, float(focal)))


def surface(reflected, body, refl):
    """Light leaving the water: what it reflects, plus the water's own body colour.

    ``reflected`` is the light from whatever the water mirrors at this place (sky, a sail, a
    facade), ``body`` is the light coming up from inside the water (its colour, silt, the bottom),
    ``refl`` the reflectance there. Light adds, as with glass.
    """
    reflected, body = np.asarray(reflected, float), np.asarray(body, float)
    refl = np.asarray(refl, float)
    if refl.ndim == reflected.ndim - 1 and reflected.ndim > 0:
        refl = refl[..., None]
    return np.clip(refl * reflected + (1.0 - refl) * body, 0.0, 1.0)


def reflection_reads(thing, sky, body, refl):
    """Does a reflected thing read lighter or darker than the water around it?

    The water around the reflection mirrors the sky; inside it, the water mirrors the thing. Both
    share the same body light, so the sign of the answer is the sign of ``thing - sky``: a sail
    darker than the day sky makes a dark reflection, the same sail lit by lamps or the moon against
    a dark sky makes a light one. ``refl`` and ``body`` only set how strong the difference is.
    Returns the signed contrast (positive = the reflection reads lighter than the water) of
    luminances, inputs in linear light (scalars or RGB).
    """
    def lum(v):
        v = np.asarray(v, float)
        return luminance(v) if v.ndim and v.shape[-1] == 3 else v
    inside = lum(surface(thing, body, refl))
    around = lum(surface(sky, body, refl))
    return signed_contrast(inside, around)


# --- a light on rippled water ------------------------------------------------------------

def glitter_slopes(shape, horizon_row, focal, light_px):
    """For each pixel of the water, the wave slope (degrees) that would send a light's image there.

    ``shape`` is (rows, columns) of the picture, ``horizon_row`` the level horizon, ``focal`` the
    focal length in pixels, ``light_px`` the (column, row) where a distant light sits in the
    picture (at or above the horizon). A facet of water reflects the light into a pixel when its
    normal is halfway between the look direction and the light's direction; this returns how far
    that halfway normal tilts from vertical. Calm water (slope near 0) gives one mirror point; the
    pixels the waves can reach, ``glitter_slopes(...) <= steepest wave slope``, form the streak.
    Waves seen at a low angle are foreshortened, so the streak runs far down and stays narrow.
    Rows at or above the horizon get NaN.
    """
    rows, cols = shape
    cx = (cols - 1) / 2.0
    r = np.arange(rows, dtype=float)[:, None]
    c = np.arange(cols, dtype=float)[None, :]
    # eye coordinates: x right, y up, z into the picture
    vx = (c - cx) / focal
    vy = (horizon_row - r) / focal
    vz = np.ones_like(vx)
    vn = np.sqrt(vx ** 2 + vy ** 2 + vz ** 2)
    v = np.stack(np.broadcast_arrays(vx / vn, vy / vn, vz / vn))
    lx = (light_px[0] - cx) / focal
    ly = (horizon_row - light_px[1]) / focal
    lv = np.array([lx, ly, 1.0]) / np.sqrt(lx ** 2 + ly ** 2 + 1.0)
    # incoming ray v hits the water and must leave along lv: normal ~ lv - v
    n = lv[:, None, None] - v
    with np.errstate(invalid="ignore", divide="ignore"):  # zero only at the light itself
        n /= np.linalg.norm(n, axis=0, keepdims=True)
    slope = np.degrees(np.arccos(np.clip(n[1], -1.0, 1.0)))
    slope[np.broadcast_to(r <= horizon_row, slope.shape)] = np.nan
    return slope


def streak_extent(slopes, max_slope_deg):
    """Rows and columns reached by a light's glitter: (top, bottom, left, right) or None."""
    reach = np.nan_to_num(slopes, nan=np.inf) <= max_slope_deg
    if not reach.any():
        return None
    rr, cc = np.nonzero(reach)
    return int(rr.min()), int(rr.max()), int(cc.min()), int(cc.max())
