"""Three fixed chalks on toned paper for dab-free Atelier figure scenes."""

from numbers import Integral
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt

from atelier.kit.mediums.drytools import ToolSheet


PAPER = (.81, .736, .622)
SWATCHES = {
    "sanguine": (.59, .266, .196),
    "dark": (.15, .119, .108),
    "white": (.981, .958, .885),
}
_TOOLS = {"sanguine": "conte", "dark": "charcoal", "white": "pastel_pencil"}
_PAPER_PROFILE = {"paper": {"color": PAPER, "grit": .83, "slow": 6.0,
                            "slow_part": .74, "soft": .11, "relief": .026}}


def _strokes(scene, strengths, figure, unit, rng, *, broad):
    """Plan a jittered pass, sampling the authored stroke direction at each centre."""
    cell = max(1.25, unit * (6.4 if broad else 3.4))
    rows, cols = np.mgrid[0:int(scene.H / cell) + 1, 0:int(scene.W / cell) + 1]
    centers = np.column_stack((cols.ravel(), rows.ravel())) + rng.uniform(.08, .92, (rows.size, 2))
    centers *= cell
    x, y = centers.T.astype(np.intp)
    inside = (x < scene.W) & (y < scene.H)
    centers = centers[inside]
    x, y = x[inside], y[inside]
    keep = figure[y, x] & (rng.random(len(x)) < strengths[y, x])
    centers, x, y = centers[keep], x[keep], y[keep]
    count = len(x)
    angle = (scene.form if broad else scene.hatch)[y, x]
    angle = angle + rng.normal(0, .10 if broad else .19, count)
    detail = np.clip(scene.size[y, x], 0, 3)
    length = np.array((38, 31, 24, 15) if broad else (21, 17, 13, 8))[detail]
    width = np.array((14, 12, 10, 7) if broad else (4.6, 3.8, 3, 2.3))[detail]
    half = np.maximum(.8, .5 * unit * length * rng.uniform(.70, 1.36, count))
    width = np.maximum(.95, unit * width * rng.uniform(.78, 1.22, count))
    phase = rng.uniform(0, 4096, count)
    return centers, x, y, angle, half, width, phase


def render(scene, out_path=None, *, seed=1, omit=()):
    """Write a chalk PNG and return (mark statistics, RGB in 0..1).

    Name the paper region ground or leave it at Scene's default ID 0.
    The omit collection suppresses named pigments after mark planning.
    Paper and surviving marks are the same as in the complete plate.
    """
    if isinstance(seed, bool) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if any(not isinstance(n, Integral) or isinstance(n, bool) or n < 32
           for n in (scene.W, scene.H)):
        raise ValueError("scene dimensions must be integers of at least 32")
    if scene.dabs:
        raise ValueError("three-chalk rendering requires a region-only Scene")
    if isinstance(omit, str):
        raise ValueError("omit requires a collection of chalk roles")
    try:
        omitted = set(omit)
    except TypeError:
        raise ValueError("omit requires a collection of chalk roles") from None
    if omitted - SWATCHES.keys():
        raise ValueError("unknown chalk role in omit")
    paper_rng, marks_rng = (np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(2))
    unit = (scene.W * scene.H / (1200 * 1600)) ** .5
    sheet = ToolSheet(scene.H, scene.W, _PAPER_PROFILE, unit, paper_rng)
    ground = getattr(scene, "parts", {}).get("ground", 0)
    figure = (scene.ids != 0) & (scene.ids != ground)
    silhouette = figure.astype(np.int32)
    firm = np.ones_like(figure)
    lightness = np.clip(scene.want[..., 0] / 100, 0, 1)
    warmth = np.clip((scene.want[..., 1] + .38 * scene.want[..., 2]) / 41, 0, 1)
    near_edge = np.clip(1 - (distance_transform_edt(figure) - 1) / max(4 * unit, 1), 0, 1)
    shade = np.clip((.68 - lightness) / .58, 0, 1) ** 1.65
    red_tone = np.clip((.76 - lightness) / .44, 0, 1)
    red = np.clip(.16 + warmth * (.30 + .62 * red_tone) + .13 * near_edge, 0, 1)
    light = np.clip((lightness - .585) / .24, 0, 1)
    lay_in = (
        ("sanguine", red, .09 + .51 * warmth * red_tone),
        ("dark", np.clip(1.33 * shade, 0, 1), .75 * shade),
    )
    detail = (
        ("sanguine", np.clip(.48 * red + .31 * warmth * near_edge, 0, 1),
         .04 + .31 * warmth * red_tone + (.09 + .23 * warmth) * near_edge),
        ("dark", np.clip(.84 * shade + .16 * near_edge, 0, 1),
         np.clip(.80 * shade + .12 * near_edge, 0, 1)),
        ("white", .46 * light, .20 + .32 * light),
    )
    for broad, passes in ((True, lay_in), (False, detail)):
        if not broad:
            sheet.smudge(figure, max(.65, 2.55 * unit), .74)
        ids = silhouette if broad else scene.ids
        for role, strength, opacity in passes:
            centers, x, y, angle, half, width, phase = _strokes(
                scene, strength, figure, unit, marks_rng, broad=broad)
            press = np.clip(scene.press[y, x], .60, 1.25) * (.94 if broad else .82)
            press *= marks_rng.uniform(.92, 1.05, len(x))
            if role in omitted:
                continue
            regions, levels = ids[y, x], opacity[y, x] * (.74 if broad else .86)
            tool, swatch = _TOOLS[role], np.asarray(SWATCHES[role])
            for (cx, cy), a, h, w, ph, pr, op, region in zip(
                    centers, angle, half, width, phase, press, levels, regions):
                sheet.mark(tool, cx, cy, a, h, h, w, swatch, pr, 0, ph, op,
                           lift=.15, streak=.28, ids=ids, firm=firm, r=region)

    rgb = sheet.finish(_PAPER_PROFILE["paper"]["relief"])
    if out_path is not None:
        path = Path(out_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray((255 * rgb + .5).astype(np.uint8)).save(path, format="PNG")
    stats = {"size": [scene.W, scene.H], "seed": int(seed),
             "marks_by_role": {role: sheet.count[tool] for role, tool in _TOOLS.items()}}
    return stats, rgb
