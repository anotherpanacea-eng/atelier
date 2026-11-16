"""Before and after for the object kit's lamps, value-drawn glass, neutral palette and hue lock.

    py -3.12 -m atelier.harness.compare_object_lamps --out out/object_lamps

Top row: the interior as the object kit draws it by default (directional light, builder colours,
the glass as a tinted pane, the pill bottle), then the same interior lit by one standing lamp
(falloff and soft shadows), recoloured with the neutral preset, the glass and an upright bottle
drawn by value and the cloth as the one red accent with its hue locked. Bottom row: the default
glass and pill bottle close up, then the value-drawn glass and bottle under a lamp. Flat
layouts (the Scene's colours), so the comparison shows the kit, not a medium. Writes
object_kit_lamps.png into --out (docs/ keeps a copy).
"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw

from atelier.builders import object_kit_room as R
from atelier.builders import scene_kit

ROOM = (580, 435)
CLOSE = 284
GAP = 12
INK = (30, 30, 30)


def comparison(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    before = scene_kit.layout_image(R.interior_scene(*ROOM))
    after = scene_kit.layout_image(R.lamp_interior_scene(*ROOM))
    glass = scene_kit.layout_image(R.object_scene("glass", CLOSE, CLOSE))
    bottle = scene_kit.layout_image(R.object_scene("bottle", CLOSE, CLOSE))
    still = scene_kit.layout_image(R.lamp_still_life_scene(2 * CLOSE + GAP, CLOSE))
    for name, im in (("before", before), ("after", after), ("still_life", still)):
        im.save(out / f"{name}.png")
    width = 2 * ROOM[0] + 3 * GAP
    height = 3 * GAP + 2 * 20 + ROOM[1] + CLOSE + GAP
    sheet = Image.new("RGB", (width, height), (246, 246, 246))
    draw = ImageDraw.Draw(sheet)
    y = GAP
    for i, (title, im) in enumerate((("before: default key light, builder colours", before),
                                     ("after: one lamp, neutral preset, value glass and bottle, red accent", after))):
        x = GAP + i * (ROOM[0] + GAP)
        draw.text((x, y), title, fill=INK)
        sheet.paste(im, (x, y + 20))
    y += ROOM[1] + 20 + GAP
    draw.text((GAP, y), "before: pane glass, pill bottle", fill=INK)
    draw.text((GAP + ROOM[0] + GAP, y), "after: glass and bottle drawn by value, lamp-lit", fill=INK)
    sheet.paste(glass, (GAP, y + 20))
    sheet.paste(bottle, (GAP + CLOSE + GAP, y + 20))
    sheet.paste(still, (GAP + ROOM[0] + GAP, y + 20))
    path = out / "object_kit_lamps.png"
    sheet.save(path, optimize=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="out/object_lamps")
    print(comparison(parser.parse_args().out))


if __name__ == "__main__":
    main()
