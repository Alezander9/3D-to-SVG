# Cube, square pyramid and octahedron, each turning once per loop. Convex solids: back-face culling alone is exact.
# Run from the repo root: uv run --with numpy examples/shapes/build.py
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, 'scripts')
from mesh2svg import render, rot_x, rot_y, rot_z, Ortho, stats  # noqa: E402

HERE = Path(__file__).parent

cube_v = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) * 0.62
cube_f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
pyr_v = np.array([(-1, -.7, -1), (1, -.7, -1), (1, -.7, 1), (-1, -.7, 1), (0, .95, 0)], float) * 0.8
pyr_f = [(0, 1, 2), (0, 2, 3), (0, 4, 1), (1, 4, 2), (2, 4, 3), (3, 4, 0)]
oct_v = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float) * 1.05
oct_f = [(0, 2, 4), (4, 2, 1), (1, 2, 5), (5, 2, 0), (4, 3, 0), (1, 3, 4), (5, 3, 1), (0, 3, 5)]


def outward(V, F):
    """Wind every triangle counter-clockwise seen from outside (normal away from the center)."""
    out = []
    for a, b, c in F:
        n = np.cross(V[b] - V[a], V[c] - V[a])
        out.append((a, b, c) if n @ (V[a] + V[b] + V[c]) > 0 else (a, c, b))
    return out


shapes = [(cube_v, cube_f, (0, 135, 164), rot_x(18) @ rot_z(12)),
          (pyr_v, pyr_f, (224, 162, 64), rot_x(-8)),
          (oct_v, oct_f, (205, 92, 112), rot_z(-20))]
V, F, C = [], [], []
for i, (v, f, color, tilt) in enumerate(shapes):
    F += [tuple(np.array(t) + len(V)) for t in outward(v, f)]
    V += list(v)
    C += [color] * len(f)
V, F = np.array(V), np.array(F)
offsets = np.repeat([[-2.6, 0, 0], [0, 0, 0], [2.6, 0, 0]], [8, 5, 6], axis=0)
parts = np.repeat([0, 1, 2], [8, 5, 6])
DUR = 6.0


def verts(t):
    a = 360 * t / DUR
    out = np.empty_like(V)
    for i, (_, _, _, tilt) in enumerate(shapes):
        m = parts == i
        spin = rot_y(a if i != 1 else -a)
        out[m] = V[m] @ (tilt @ spin).T + offsets[m]
    return out


svg = render(verts, F, C, Ortho(yaw=0, pitch=12, scale=62), samples=36, stable=True, prune=(0.5, 3), duration=DUR, size=(480, 160),
             title='A cube, a pyramid and an octahedron turning')
(HERE / 'shapes.svg').write_text(svg, encoding='utf-8')
print(stats(svg))
