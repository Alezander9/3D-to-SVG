# Coin rain: many small meshes in one render(). Each coin is a 10-sided cylinder that falls and flips; near coins are bigger and faster.
# Run from the repo root: uv run --no-project --with numpy examples/coin-rain/build.py
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, 'scripts')
from mesh2svg import render, rot_x, rot_z, stats, Ortho  # noqa: E402

HERE = Path(__file__).parent
SIDES, K, DUR, W, H = 10, 24, 6.0, 400, 300
RIM, FIELD, EDGE = (226, 172, 52), (250, 210, 92), (190, 132, 36)

# one coin of radius 1 and thickness 0.2, axis along z: two caps (fans), the side band, and a raised inner field on each cap
ang = [2 * math.pi * k / SIDES for k in range(SIDES)]
coin_v = np.array([(r * math.cos(a), r * math.sin(a), z) for r, z in ((1, 0.1), (1, -0.1), (0.7, 0.13), (0.7, -0.13)) for a in ang])
coin_f, coin_c = [], []
for k in range(1, SIDES - 1):
    coin_f += [(0, k, k + 1), (SIDES, SIDES + k + 1, SIDES + k)]; coin_c += [RIM, RIM]
    coin_f += [(2 * SIDES, 2 * SIDES + k, 2 * SIDES + k + 1), (3 * SIDES, 3 * SIDES + k + 1, 3 * SIDES + k)]; coin_c += [FIELD, FIELD]
for k in range(SIDES):
    a, b = k, (k + 1) % SIDES
    coin_f += [(a, SIDES + a, SIDES + b), (a, SIDES + b, b)]; coin_c += [EDGE, EDGE]
coin_f = np.array(coin_f)

# (x, depth 0 far .. 1 near, phase in samples, spin turns per loop, tilt degrees); near coins are bigger and fall in 12 samples, far ones in 24
COINS = [(-150, 0.1, 0, 1, 20), (-60, 0.2, 9, -1, -30), (40, 0.05, 17, 1, 50), (130, 0.25, 5, -1, 10),
         (-120, 0.7, 3, 2, -25), (-20, 0.9, 8, -2, 35), (90, 0.75, 1, 2, 5), (-175, 0.6, 10, -2, 60), (10, 0.55, 6, 1, -50)]
F = np.concatenate([coin_f + i * len(coin_v) for i in range(len(COINS))])
C = coin_c * len(COINS)


def coin(x, depth, phase, spin, tilt, t):
    k = round(t / DUR * K)                      # render() samples only at k * DUR / K
    period = 12 if depth > 0.5 else 24
    r = 12 + 16 * depth
    j = (k + phase) % period
    if j >= period - 2:                         # two samples off screen with zero size: no faces, so nothing is drawn while it wraps
        return np.tile([x, -H / 2 - 2 * r if j == period - 2 else H / 2 + 2 * r, 0], (len(coin_v), 1))
    y = H / 2 + 1.5 * r - (H + 3 * r) * j / (period - 3)    # from above the frame to below it, one row per sample
    R = rot_z(tilt) @ rot_x(360 * spin * t / DUR + 40 * phase)
    return coin_v * [r, r, r] @ R.T + [x, y, 100 * depth]


def verts(t):
    return np.concatenate([coin(*c, t) for c in COINS])


svg = render(verts, F, C, Ortho(yaw=0, pitch=0, scale=1), samples=K, stable=True, prune=(0.5, 3), duration=DUR, size=(W, H), res=1, light=(-0.4, 0.6, 0.7),
             title='Gold coins falling and flipping')
(HERE / 'coin-rain.svg').write_text(svg, encoding='utf-8')
print('triangles', len(F), stats(svg))
