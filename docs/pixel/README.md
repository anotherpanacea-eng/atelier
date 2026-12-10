# Pixel sprites

One sprite-grid format and one render script for every project's pixel art. The rules are in
[docs/specs/pixel.md](../specs/pixel.md); the route is [docs/routes/pixel-sprites.md](../routes/pixel-sprites.md).

`example/` holds an invented palette and a three-sprite cast for these docs and the tests. It is not
a palette for any project: each project keeps its own palette and cast in its own folder, outside
this repo.

Try it (outputs go outside the checkout):

```
python atelier/pixel/render.py check docs/pixel/example/cast.json
python atelier/pixel/render.py render docs/pixel/example/cast.json --out <somewhere-outside>/out
python atelier/pixel/render.py sheet docs/pixel/example/cast.json --out <somewhere-outside>/out --scale 6 --background paper
```
