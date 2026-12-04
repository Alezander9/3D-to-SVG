# Hoover Tower (Stanford), a simple procedural model built from boxes, with a perspective camera flying around it.
# Sizes are rough guesses in metres from photos, not survey data. Run from the repo root: uv run --with numpy examples/hoover-tower/build.py
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, 'scripts')
from mesh2svg import box, render, stats, Persp  # noqa: E402

HERE = Path(__file__).parent
STONE, DARK, RED, PALE, GOLD = (226, 206, 168), (64, 58, 56), (186, 74, 52), (206, 200, 186), (214, 180, 90)
V, F, C = [], [], []


def quad(a, b, c, d, color):
    """One flat quad, counter-clockwise seen from its front."""
    i = len(V); V.extend(np.array(p, float) for p in (a, b, c, d))
    F.extend([[i, i + 1, i + 2], [i, i + 2, i + 3]]); C.extend([color, color])


def ring_roof(y0, rings, apex, color, sides=8):
    """Dome or hip roof: rings [(r, y)] of a regular polygon from the base up, closed by an apex point."""
    ang = [2 * math.pi * (k + 0.5) / sides for k in range(sides)]
    pts = [[(r * math.cos(a), y, r * math.sin(a)) for a in ang] for r, y in rings]
    for lo, hi in zip(pts, pts[1:]):
        for k in range(sides):
            quad(lo[k], hi[k], hi[(k + 1) % sides], lo[(k + 1) % sides], color)
    top = pts[-1]
    for k in range(sides):
        i = len(V); V.extend(np.array(p, float) for p in (top[k], apex, top[(k + 1) % sides]))
        F.append([i, i + 1, i + 2]); C.append(color)


# plaza, split into tiles so no single face spans far toward the camera
for i in range(4):
    for j in range(4):
        x0, z0 = -32 + 16 * i, -32 + 16 * j
        quad((x0, 0, z0), (x0, 0, z0 + 16), (x0 + 16, 0, z0 + 16), (x0 + 16, 0, z0), PALE)
box((0, 3, 0), (20, 6, 20), STONE, F, V, C)                        # podium
for sx in (-1, 1):                                                  # low wings with red roofs
    box((sx * 21, 5, 0), (22, 10, 12), STONE, F, V, C)
    box((sx * 21, 10.6, 0), (22.6, 1.2, 12.6), RED, F, V, C)
box((0, 32, 0), (10, 52, 10), STONE, F, V, C)                       # shaft, 6 to 58 m
for (ax, az) in ((1, 0), (-1, 0), (0, 1), (0, -1)):                 # three tall window strips per side, just proud of the wall
    for u in (-3, 0, 3):
        n, t = np.array([ax, 0, az], float), np.array([az, 0, -ax], float)
        p = n * 5.06 + t * u
        a, b = p - t * 0.6, p + t * 0.6
        quad(a + [0, 16, 0], b + [0, 16, 0], b + [0, 54, 0], a + [0, 54, 0], DARK)
box((0, 58.6, 0), (11.4, 1.2, 11.4), STONE, F, V, C)               # belfry floor
box((0, 64, 0), (7, 9.6, 7), DARK, F, V, C)                         # dark interior behind the openings
for sx in (-1, 1):                                                  # corner piers and a middle pier per side
    for sz in (-1, 1):
        box((sx * 4.4, 64, sz * 4.4), (2.4, 9.6, 2.4), STONE, F, V, C)
for (x, z, w, d) in ((5, 0, 1.2, 1.4), (-5, 0, 1.2, 1.4), (0, 5, 1.4, 1.2), (0, -5, 1.4, 1.2)):
    box((x, 64, z), (w, 9.6, d), STONE, F, V, C)
box((0, 69.6, 0), (12.4, 1.6, 12.4), STONE, F, V, C)               # cornice
box((0, 72, 0), (9, 3.2, 9), STONE, F, V, C)                        # attic
ring_roof(73.6, [(5.4, 73.6), (4.9, 76.6), (3.7, 79.2), (2.0, 81.0)], (0, 82.2, 0), RED)  # red dome
box((0, 83.6, 0), (0.5, 2.8, 0.5), GOLD, F, V, C)                  # finial
V, F = np.array(V), np.array(F)
print('triangles', len(F))

DUR = 12.0


def cam(t):
    a = 2 * math.pi * t / DUR
    r = 78 - 30 * math.cos(a)                  # swoop close on the far side of the loop
    eye = (r * math.cos(a + 0.6), 34 + 26 * math.sin(a), r * math.sin(a + 0.6))
    return Persp(eye, (0, 48 + 10 * math.sin(a), 0), fov=60)


svg = render(lambda t: V, F, C, cam, samples=32, stable=True, prune=(0.5, 3), duration=DUR, size=(400, 400), res=1, light=(-0.5, 0.8, 0.3),
             title='Hoover Tower at Stanford, a box model, camera flying around it')
(HERE / 'hoover-tower.svg').write_text(svg, encoding='utf-8')
print(stats(svg))
