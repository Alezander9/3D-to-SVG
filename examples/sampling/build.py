# The same turning cube from only 8 samples per loop, in the two encodings: flipbook (steps) and keyframed slots (the browser
# interpolates vertices between samples). Shows why keyframing needs far fewer samples for smooth motion.
# Run from the repo root: uv run --with numpy examples/sampling/build.py
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, 'scripts')
from mesh2svg import render, rot_x, rot_y, stats, Ortho  # noqa: E402

HERE = Path(__file__).parent
V = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) * 0.62
F = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
DUR, K = 4.0, 8


def verts(t):
    return V @ (rot_x(20) @ rot_y(360 * t / DUR)).T


for mode in ('flipbook', 'slots'):
    svg = render(verts, F, [(0, 135, 164)] * len(F), Ortho(yaw=0, pitch=10, scale=70), samples=K, duration=DUR, size=(200, 200),
                 mode=mode, title=f'A cube from 8 samples per turn, {mode} encoding')
    (HERE / f'cube-8-{mode}.svg').write_text(svg, encoding='utf-8')
    print(mode, stats(svg))
