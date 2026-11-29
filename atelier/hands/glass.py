"""Glass: how a window shows the room behind it and the street in front of it at once.

Reading for a painter, not a medium: it lays no marks. It answers the questions a painter has to
settle before painting a shop window, a glazed door, a bubble or a glass on a table:

- how strong is the reflection here (it depends on the angle you look at the glass);
- which of the two pictures wins at each place (reflection or room), and why the reflection
  "breaks" by itself wherever something dark stands behind the viewer;
- does a chosen pair of colours read as a see-through film, or as paint on top (Metelli's rule);
- will a gap in the reflection show anything (it needs an edge or a shape behind it).

All the arithmetic is in linear light (0..1 = no light .. white). Convert sRGB paint colours with
``to_linear`` before using them and back with ``to_srgb``; mixing light in sRGB numbers makes
reflections muddy and too dark.

Sources: Schlick (1994), "An inexpensive BRDF model for physically-based rendering", for the
reflectance curve; Metelli (1974), "The perception of transparency", Scientific American 230(4),
for the film rule; Singh and Anderson (2002), "Toward a perceptual theory of transparency",
Psychological Review 109(3), for judging a film by contrast ratios rather than differences.
"""
from __future__ import annotations

import numpy as np

GLASS_N = 1.52   # window glass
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


# --- how much the glass reflects --------------------------------------------------------

def reflectance(cos_theta, n1=AIR_N, n2=GLASS_N):
    """Share of light a glass surface reflects, by the cosine of the angle from its normal.

    Schlick's curve: about 4% looking straight at window glass, still only 7% at 60 degrees,
    a quarter at 75, then steeply to everything at a grazing look. A pane seen nearly face-on shows the
    room; the same pane seen along the street is a mirror. A real window has two surfaces, so a
    painter can take this as the floor, not the ceiling, of what one sees.
    """
    c = np.clip(np.asarray(cos_theta, dtype=float), 0.0, 1.0)
    r0 = ((n1 - n2) / (n1 + n2)) ** 2
    return r0 + (1.0 - r0) * (1.0 - c) ** 5


def pane_cosines(width, height, eye_distance, yaw_deg=0.0, pitch_deg=0.0, eye=None, raster=None):
    """Cosine of the viewing angle at every point of a pane.

    ``width`` x ``height`` are measured on the pane itself (not in the picture, where perspective
    squeezes them), in any unit shared with ``eye_distance``. ``raster`` is (columns, rows) of the
    returned map; by default one sample per unit, which suits sizes given in pixels. Samples sit at
    cell centres, so the same pane in metres or centimetres gives the same map at the same raster.
    The eye sits ``eye_distance`` in front of the point ``eye`` on the pane (default: its centre).
    The pane is turned as one rigid body: ``pitch_deg`` about its horizontal axis (positive tips its
    bottom edge away from you, since rows count downward), then ``yaw_deg`` about the vertical
    (positive turns its right edge away). A pane turned away from you is seen at a steeper angle across its far side,
    so its reflection grows toward that side: one reason a reflection is never equally strong
    across a window.
    """
    cols, rows = (max(1, round(width)), max(1, round(height))) if raster is None else raster
    ex, ey = (width / 2.0, height / 2.0) if eye is None else eye
    u = (np.arange(cols) + 0.5) * (width / cols) - ex
    v = (np.arange(rows) + 0.5) * (height / rows) - ey
    uu, vv = np.meshgrid(u, v)
    yaw, pitch = np.radians(yaw_deg), np.radians(pitch_deg)
    ry = np.array([[np.cos(yaw), 0.0, -np.sin(yaw)], [0.0, 1.0, 0.0], [np.sin(yaw), 0.0, np.cos(yaw)]])
    rx = np.array([[1.0, 0.0, 0.0], [0.0, np.cos(pitch), -np.sin(pitch)],
                   [0.0, np.sin(pitch), np.cos(pitch)]])
    rot = ry @ rx  # one rotation, so the pane's axes stay perpendicular
    # A point on the turned pane, in eye-centred coordinates (the eye looks along +z).
    px = rot[0, 0] * uu + rot[0, 1] * vv
    py = rot[1, 0] * uu + rot[1, 1] * vv
    pz = rot[2, 0] * uu + rot[2, 1] * vv + eye_distance
    normal = rot[:, 2]
    length = np.sqrt(px ** 2 + py ** 2 + pz ** 2)
    return np.abs(px * normal[0] + py * normal[1] + pz * normal[2]) / length


# --- the two pictures in the glass ------------------------------------------------------

def through_glass(room, street, refl, tint=(0.96, 0.98, 0.97)):
    """What the eye gets from a window: the room let through, plus the street reflected.

    ``room`` is the light coming from behind the glass, ``street`` the light the glass reflects
    (what stands behind the viewer), ``refl`` the reflectance at each place, all linear. Light adds:
    the reflection is never painted *over* the room, it is added *to* it. So a reflection can only
    lighten; a dark reflected thing reflects almost nothing and leaves a window into the room.
    """
    room, street = np.asarray(room, float), np.asarray(street, float)
    refl = np.asarray(refl, float)
    if refl.ndim == room.ndim - 1:
        refl = refl[..., None]
    return np.clip((1.0 - refl) * room * np.asarray(tint) + refl * street, 0.0, 1.0)


def which_reads(room, street, refl):
    """At each place, how strongly the reflection outshines the room: reflected light / let-through.

    Above about 2 the reflection wins and the room is a ghost; below about 0.5 the room wins and the
    reflection is a faint film; between, both read, and that band is where glass looks like glass.
    The ratio falls wherever something dark is reflected (an awning, a doorway, a dark coat behind
    the viewer) or the room is lit, which is where a reflection breaks by itself. Paint those
    breaks where they would fall; don't spread the reflection evenly.
    """
    lit_room = (1.0 - np.asarray(refl, float)) * luminance(room)
    reflected = np.asarray(refl, float) * luminance(street)
    return reflected / np.maximum(lit_room, 1e-6)


# --- does it read as a film? ------------------------------------------------------------

def _michelson(x, y):
    """Michelson contrast of two luminances; 0 when both are black."""
    total = x + y
    return 0.0 if total <= 0 else abs(x - y) / total


def film(a, b, p, q):
    """Metelli's rule: does a pair of colours read as a see-through film over two others?

    ``a`` and ``b`` are luminances of two neighbouring background patches seen clear, ``p`` and ``q``
    the same two patches seen through the film. Returns the film's transmittance ``alpha`` (0 =
    opaque, 1 = clear), its own luminance ``t``, and ``reads`` (True when it should look like a
    film). It reads when the border between the patches carries on through the film with the same
    sign (light side stays light) and less contrast, so 0 < alpha < 1 and t lands between 0 and 1.
    Paint one place where a background edge runs under the reflection and check its four colours:
    an edge that reverses or keeps its full contrast makes the glass look like a painted panel.
    ``ratio`` is Singh and Anderson's contrast ratio, the Michelson contrast |x - y| / (x + y) of the
    edge seen through the film divided by its contrast seen clear. It tracks how clear a film
    looks better than alpha does: compare it across the pane to judge where the glass looks
    thinner (higher = clearer).
    """
    a, b, p, q = (float(v) for v in (a, b, p, q))
    if a == b:
        return {"alpha": None, "t": None, "ratio": None, "reads": False,
                "why": "the background patches have the same luminance, so there is no edge to see through"}
    alpha = (p - q) / (a - b)
    t = None if alpha >= 1.0 else (p - alpha * a) / (1.0 - alpha)
    ratio = _michelson(p, q) / _michelson(a, b)
    reads = 0.0 < alpha < 1.0 and t is not None and -1e-9 <= t <= 1.0 + 1e-9
    why = ("reads as a film" if reads else
           "the edge reverses under the film" if alpha <= 0 else
           "the edge is as strong or stronger under the film" if alpha >= 1 else
           "the film's own colour would have to be brighter than white or darker than black")
    return {"alpha": alpha, "t": t, "ratio": float(ratio), "reads": reads, "why": why}


# --- where to break it ------------------------------------------------------------------

def opens_onto(room_patch):
    """How much there is to see through a gap: contrast and edge density of the room behind it.

    A gap in the reflection only shows the glass is thin if something readable sits behind it: an
    edge, a horizon, a hand, a shelf line. Over a flat dark passage the gap reads as a smudge.
    Returns the patch's RMS contrast of log luminance and the share of its pixels on an edge.
    Compare a candidate gap with the strongest place in the room; aim for a gap that opens onto
    at least half of that.
    """
    lum = luminance(room_patch) if np.asarray(room_patch).ndim == 3 else np.asarray(room_patch, float)
    log_l = np.log(np.maximum(lum, 1e-4))
    gy, gx = np.gradient(log_l)
    mag = np.hypot(gx, gy)
    return {"contrast": float(log_l.std()), "edges": float((mag > 0.15).mean())}


def broken_strength(shape, gaps, base=1.0, floor=0.05, seed=0, wobble=0.25):
    """A reflection-strength field that is full over most of a pane and nearly gone in ``gaps``.

    ``gaps`` is a list of (cx, cy, rx, ry) ellipses, in pixels. Each falls off softly to ``floor``
    with a ragged, slow-varying edge, so the reflection melts out instead of ending at a stencil.
    Use it to scale reflection mark opacity, never as an image: the marks still make the picture.
    """
    h, w = shape
    y, x = np.mgrid[0:h, 0:w].astype(float)
    rng = np.random.default_rng(seed)
    # slow noise: a few random cosines, no grid
    noise = np.zeros((h, w))
    for _ in range(6):
        fx, fy = rng.uniform(0.5, 3.0, 2) / max(w, h)
        phase = rng.uniform(0, 2 * np.pi)
        noise += np.cos(2 * np.pi * (fx * x + fy * y) + phase)
    noise /= 6.0
    strength = np.full((h, w), float(base))
    for cx, cy, rx, ry in gaps:
        d = np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2) + wobble * noise
        fall = np.clip((d - 0.5) / 0.7, 0.0, 1.0)
        fall = fall * fall * (3 - 2 * fall)
        strength = np.minimum(strength, floor + (base - floor) * fall)
    return strength
