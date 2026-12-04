# The Mainplane biplane, simplified, doing a barrel roll; and one of its triangles alone with the same motion.
# Run from the repo root: uv run --no-project --with numpy --with fast-simplification examples/plane/build.py
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, 'scripts')
from mesh2svg import load_obj, normalize, render, rot_x, rot_y, rot_z, simplify, stats, Ortho  # noqa: E402

HERE = Path(__file__).parent
V, F, mats, objs = load_obj(HERE / 'mainplane-biplane.obj')  # +X nose, +Y up, metres
COLORS = {'paint': (79, 133, 163), 'dark': (40, 52, 60), 'metal': (184, 196, 196)}

# 1. simplify: drop small engine and gear parts, decimate round parts. 1,528 -> about 370 triangles.
DROP = ('radial-cylinder', 'crankcase', 'axle', 'hub-', 'tailwheel', 'propeller-hub', 'interplane-diagonal', 'gear-rear')
BUDGET = {'cowling': 24, 'fuselage': 48, 'upper-wing': 40, 'lower-wing-port': 24, 'lower-wing-starboard': 24, 'tire-port': 12, 'tire-starboard': 12,
          'engine-back': 10, 'horizontal-tail': 24, 'vertical-tail': 20, 'propeller-blade-a': 12, 'propeller-blade-b': 12}
Vs, Fs, Cs = [], [], []
for part in dict.fromkeys(objs):
    if part.startswith(DROP): continue
    sel = [i for i, o in enumerate(objs) if o == part]
    f = F[sel]
    used = np.unique(f)
    v, f = V[used], np.searchsorted(used, f)
    if part in BUDGET: v, f = simplify(v, f, BUDGET[part])
    Fs += list(f + len(Vs)); Vs += list(v); Cs += [COLORS[mats[sel[0]]]] * len(f)
V0 = normalize(np.array(Vs))
F0 = np.array(Fs)
print('triangles', len(F0))

# 2. motion: a barrel roll, one full turn about the nose axis while the nose traces a small circle
DUR, K = 4.0, 24


def verts(t):
    a = 360 * t / DUR
    r = np.radians(a)
    offset = np.array([0, 0.10 * (1 - np.cos(r)), 0.10 * np.sin(r)])
    return V0 @ (rot_y(-8) @ rot_x(a)).T + offset


cam = Ortho(yaw=-38, pitch=14, scale=92, center=(240, 120))
svg = render(verts, F0, Cs, cam, samples=K, stable=True, prune=(0.5, 3), duration=DUR, size=(480, 240), res=1, title='The Mainplane biplane doing a barrel roll')
(HERE / 'plane-roll.svg').write_text(svg, encoding='utf-8')
print('plane-roll', stats(svg))

# 3. one triangle of the plane on its own: a big face of the upper wing, same motion and camera
areas = np.linalg.norm(np.cross(V0[F0[:, 1]] - V0[F0[:, 0]], V0[F0[:, 2]] - V0[F0[:, 0]]), axis=1)
one = int(np.argmax(areas))
svg1 = render(verts, F0[[one]], [Cs[one]], cam, samples=K, duration=DUR, size=(480, 240), res=1, cull=False,
              title='One triangle of the biplane, with the same barrel roll')
(HERE / 'plane-triangle.svg').write_text(svg1, encoding='utf-8')
print('plane-triangle', stats(svg1))
