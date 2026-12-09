# For coding agents: how to make a 3D animation that plays in a GitHub README

Read in this order:

1. [pipeline.md](pipeline.md): the steps from a mesh to an animated SVG, and the encodings to pick from.
2. [github.md](github.md): what renders in a README `<img>` and what fails, per browser engine.
3. [optimization.md](optimization.md): byte and frame budgets, sizes of every example here, learnings.
4. [case-study.md](case-study.md): how the Mainplane README hero was built, failures included.
5. [pixel-art-to-svg.md](pixel-art-to-svg.md): a whole video (Bad Apple!!) as a frame-perfect pixel SVG.

## Tools

- `scripts/mesh2svg.py`: the engine (numpy only; `fast-simplification` for decimation). Load OBJ, ASCII PLY or a rigged, animated glTF (`Glb`), or build from `box()`; give `render()` a function of time for the vertices and a camera (`Ortho`, `Persp`, or a function of time for a moving camera). Its docstring has a 5-line example.
- `scripts/check_img.mjs`: renders an SVG at given times and as an `<img>` in Chromium, Firefox or WebKit (Playwright). Usage in its header. Look at the PNGs it writes: a file that animates can still draw wrong faces.

## Build the examples

From the repo root, each example rebuilds its SVG:

```
uv run --no-project --with numpy examples/shapes/build.py
uv run --no-project --with numpy --with fast-simplification examples/plane/build.py
uv run --no-project --with numpy --with fast-simplification examples/bunny/build.py
uv run --no-project --with numpy examples/torus/build.py
uv run --no-project --with numpy examples/hoover-tower/build.py
uv run --no-project --with numpy examples/sampling/build.py
uv run --no-project --with numpy --with pyfqmr examples/robot/build.py

uv run --no-project --with numpy examples/coin-rain/build.py
```

`examples/bunny/build.py` also writes `bunny-hero.svg`, the README hero: a picture of the pipeline (selected triangles, each one animated, then all of them).

## A new example, step by step

1. Get or build a mesh. Simplify to the fewest triangles that still read (100 to 400).
2. Write `verts(t)` for the motion and pick a camera. Make the loop seamless: the pose at `t = duration` must equal the pose at 0.
3. `render(...)`, then print `stats(svg)`. Aim for under 100 KB gzip.
4. Run `check_img.mjs` in all three engines. Look at the frame sheets for holes, wrong faces in front, and seams.
5. Push, then look at the README on github.com: the `<img>` must move there too.
