# A tumbling torus: a shape that hides parts of itself, so back-face culling alone is not enough and the paint order matters.
# Run from the repo root: uv run --with numpy examples/torus/build.py
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, 'scripts')
from mesh2svg import render, rot_x, rot_y, rot_z, stats, Ortho  # noqa: E402

HERE = Path(__file__).parent
N, M, R, r = 12, 6, 1.0, 0.42  # segments around the ring, around the tube; radii
V = np.array([((R + r * math.cos(b)) * math.cos(a), r * math.sin(b), (R + r * math.cos(b)) * math.sin(a))
              for a in np.linspace(0, 2 * math.pi, N, endpoint=False) for b in np.linspace(0, 2 * math.pi, M, endpoint=False)])
F, C = [], []
for i in range(N):
    for j in range(M):
        p, q, s, u = i * M + j, ((i + 1) % N) * M + j, ((i + 1) % N) * M + (j + 1) % M, i * M + (j + 1) % M
        F += [(p, s, q), (p, u, s)]  # outward winding
        C += [(232, 120, 70) if i % 2 else (246, 170, 90)] * 2  # alternate bands so the turning reads
F = np.array(F)
DUR = 6.0


def verts(t):
    a = 360 * t / DUR
    return V @ (rot_z(25) @ rot_x(a) @ rot_y(a / 2 + 20)).T


svg = render(verts, F, C, Ortho(yaw=0, pitch=0, scale=78), samples=30, stable=True, prune=(0.5, 3), duration=DUR, size=(240, 240), res=1,
             title='A tumbling torus')
(HERE / 'torus.svg').write_text(svg, encoding='utf-8')
print('triangles', len(F), stats(svg))
