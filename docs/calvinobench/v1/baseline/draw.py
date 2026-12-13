"""CalvinoBench baseline: one brief-blind program for every city.

It never reads the brief. It paints the same generic subject (a flat sky, a
far skyline and a near row of houses with lit windows) in the same palette,
seeded only by the city's name so the 55 pictures differ in layout. It is the
floor a real painter should clear.

    python draw.py <city> <out.jpg>
"""
import hashlib, random, sys
from PIL import Image, ImageDraw
W, H = 1600, 1000
def main(city, out):
    rnd = random.Random(int(hashlib.sha256(city.encode()).hexdigest()[:8], 16))
    im = Image.new("RGB", (W, H)); d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(40 + 150 * t), int(60 + 120 * t), int(110 + 90 * t)))
    d.ellipse([W * 0.72, 120, W * 0.72 + 90, 210], fill=(245, 235, 200))
    x = 0
    while x < W:
        w = rnd.randint(40, 110); h = rnd.randint(120, 320)
        d.rectangle([x, 640 - h, x + w, 640], fill=(70, 80, 105)); x += w
    d.rectangle([0, 640, W, H], fill=(60, 58, 62))
    x = 0
    while x < W:
        w = rnd.randint(120, 220); h = rnd.randint(180, 300); top = 820 - h
        d.rectangle([x, top, x + w, 820], fill=(rnd.randint(120, 160), 100, 85))
        d.polygon([(x, top), (x + w / 2, top - 50), (x + w, top)], fill=(90, 60, 55))
        for wy in range(top + 25, 800, 55):
            for wx in range(x + 18, x + w - 30, 45):
                lit = rnd.random() < 0.5
                d.rectangle([wx, wy, wx + 22, wy + 30], fill=(250, 210, 120) if lit else (40, 40, 55))
        x += w + rnd.randint(0, 30)
    im.save(out, "JPEG", quality=90)
if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
