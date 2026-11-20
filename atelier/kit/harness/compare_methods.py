"""Run small matched controls for four Atelier methods and a dry-tool override."""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from atelier.kit import methods
from atelier.kit.scene_kit import Scene, lch
from atelier.kit.harness.compare_pen import fixture
from atelier.kit.mediums import drytools
from atelier.hands import pastel
from atelier.hands.engine import Canvas


def _image(pixels):
    return Image.fromarray(pixels if pixels.dtype == np.uint8 else (pixels * 255 + .5).astype(np.uint8))


def _night_study():
    s = Scene(320, 200)
    s.parts = {}
    s.parts["ground"] = s.mask(np.ones((s.H, s.W), bool), lch(52, 10, 49), size=0)
    s.parts["disc"] = s.ellipse(166, 103, 73, 73, lch(27, 17, 262), ang=35, hatch=0, firm=True)
    s.glow(140, 77, 33, .55)
    return s


def _charcoal():
    profile = pastel.load_profile(str(methods.PROFILES / "pastel_scene.json"))
    w, h = 320, 200
    sheet = drytools.ToolSheet(h, w, profile, .18, np.random.default_rng(4))
    rng = np.random.default_rng(5)
    yy, xx = np.mgrid[:h, :w]
    ids = (((xx-160)/79)**2 + ((yy-100)/70)**2 <= 1).astype(np.int32)
    for y in range(33, 171, 3):
        sheet.mark("charcoal", 160, y, -.08, 83, 83, 10, drytools.CHARCOAL,
                   rng.uniform(.56,.77), 0, rng.uniform(0,4096), .55,
                   ids=ids, firm=ids.astype(bool), r=1)
    sheet.smudge(ids == 1, 3, .6)
    before = sheet.finish(.12)
    light = np.exp(-(((xx-134)/25)**2 + ((yy-75)/35)**2))
    methods.lifted_charcoal(sheet, light * (ids == 1), amount=.96)
    return _image(before), _image(sheet.finish(.12))


def _glaze():
    w,h = 320,200
    yy,xx = np.mgrid[:h,:w]
    canvas = Canvas(w,h,ground=(.83,.79,.66),seed=3)
    shape = ((xx-160)/91)**2 + ((yy-104)/69)**2 < 1
    canvas.block_in(shape, (.82,.63,.30), width=16)
    bright = ((xx-131)/40)**2 + ((yy-82)/31)**2 < 1
    canvas.block_in(bright, (.94,.85,.59), width=13, density=1.8)
    canvas.dry(1)
    methods.transparent_glaze(canvas, shape, (.50,.22,.09), width=15, strength=0)
    before = canvas.render()
    methods.transparent_glaze(canvas, shape, (.50,.22,.09), width=15, strength=.86)
    return _image(before), _image(canvas.render())


def _pastel():
    scene = _night_study()
    return tuple(_image(methods.broken_pastel(scene, strength=v, seed=3)[1]) for v in (0, 1))


def _pen(out):
    scene = fixture(320,200)
    results = []
    for name, spacing in (("dense", 4), ("sparse", 11)):
        path = out / f"{name}_pen.png"
        report = methods.sparse_contour(scene, path, parts=("left","right"), spacing=spacing, seed=7)
        with Image.open(path) as image:
            results.append(image.convert("RGB"))
    return tuple(results)


def _graphite():
    scene = Scene(320,200)
    y,x = scene.yy,scene.xx
    scene.parts = {}
    scene.parts["ground"] = scene.mask(np.ones_like(x,bool),lch(58,19,73),size=0)
    for name,cx in (("left",96),("right",224)):
        m = ((x-cx)/57)**2 + ((y-102)/64)**2 < 1
        lab = np.broadcast_to(lch(51,32,50),(scene.H,scene.W,3)).copy()
        lab[...,0] += 20 * (1 - np.clip((x-cx+57)/114,0,1))
        scene.parts[name] = scene.mask(m,lab,ang=90,hatch=35,firm=True)
        drytools.tag(scene,"metal",scene.parts[name])
    plan = {"tools":["soft_pastel","colour_pencil"]}
    profile = pastel.load_profile(str(methods.PROFILES / "pastel_scene.json"))
    action = {"part":"left","pass":"broken","tool":"graphite"}
    return tuple(_image(drytools.render(scene, plan, profile=profile, seed=9, override=o)[1])
                 for o in (None, action))


def comparison(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = [
        ("Laid charcoal","Lifted highlight / 96%",_charcoal()),
        ("Dry underpainting","Transparent glaze / 86%",_glaze()),
        ("Broken layer at zero opacity","Full broken color",_pastel()),
        ("Form-following hatch / spacing 4","Sparse form-following hatch / spacing 11",_pen(out)),
        ("Default dry tool assignment","Graphite on left / broken pass",_graphite()),
    ]
    sheet = Image.new("RGB",(676,1140),"#f7f4ec")
    draw = ImageDraw.Draw(sheet)
    for i,(control, label, pair) in enumerate(rows):
        y = 12 + i*222
        for j,(title, im) in enumerate(zip((control,label),pair)):
            x = 12+j*332
            draw.text((x,y),title,fill="#302821")
            sheet.paste(im,(x,y+17))
    path = out / "methods_comparison.png"
    sheet.save(path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="out/dry_methods")
    print(comparison(parser.parse_args().out))


if __name__ == "__main__":
    main()
