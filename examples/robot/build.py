# A skinned, animated glTF character dancing: pose the rig at each sample time, then the usual render().
# Model: RobotExpressive by Tomas Laulhe (Quaternius), modified by Don McCurdy, CC0 1.0 (three.js examples/models/gltf/RobotExpressive).
# Run from the repo root: uv run --no-project --with numpy --with pyfqmr examples/robot/build.py
import sys
from pathlib import Path

import numpy as np
import pyfqmr

sys.path.insert(0, 'scripts')
from mesh2svg import Glb, render, weld, stats, Ortho, adaptive_times  # noqa: E402

HERE = Path(__file__).parent
ANIM, K, W, H, SCALE = 'Dance', 16, 320, 320, 52   # SCALE: pixels per model unit
TOL_SHAPE = 3      # decimation: largest gap between the original and decimated surfaces, in pixels
TOL_MOTION = 10    # sampling: largest miss of straight-line motion between samples, in pixels (adaptive_times)
MIN_TRIS, MIN_PIECE = 6, 0.2                     # smallest decimated piece; drop pieces smaller than this share of their primitive
g = Glb(HERE / 'RobotExpressive.glb')


def pieces(F, n):
    """Connected pieces of a welded mesh, as lists of triangles."""
    root = list(range(n))
    def find(x):
        while root[x] != x: root[x] = root[root[x]]; x = root[x]
        return x
    for a, b, c in F: root[find(b)] = root[find(c)] = find(a)
    lab = np.array([find(a) for a in F[:, 0]])
    return [F[lab == k] for k in np.unique(lab)]


def gap(P, V, F):
    """Distance from each point of P to the surface (V, F): to the nearest triangle's plane if P falls inside it, else to its edges."""
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    n = np.cross(B - A, C - A); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    d = P[:, None] - A[None]                                   # (p, t, 3)
    h = (d * n).sum(2); Q = P[:, None] - h[..., None] * n       # projection onto each plane
    inside = np.ones(h.shape, bool)
    for X, Y in ((A, B), (B, C), (C, A)): inside &= (np.cross(Y - X, Q - X) * n).sum(2) >= -1e-12
    def seg(X, Y):
        e = Y - X; u = np.clip(((P[:, None] - X) * e).sum(2) / ((e * e).sum(1) + 1e-12), 0, 1)
        return np.linalg.norm(P[:, None] - (X + u[..., None] * e), axis=2)
    return np.where(inside, np.abs(h), np.minimum(np.minimum(seg(A, B), seg(B, C)), seg(C, A))).min(1)


def decimate(v, f, tol):
    """Fewest triangles (binary search on the pyfqmr target) whose surface stays within tol of the original, both ways.
    A fixed share of triangles was wrong for this model: it turned thin rods, knee balls and feet into spikes and tore the torso."""
    def run(n):
        s = pyfqmr.Simplify(); s.setMesh(v, f); s.simplify_mesh(target_count=n, aggressiveness=2, max_iterations=400, preserve_border=True, verbose=False)
        v2, f2, _ = s.getMesh()
        return weld(v2.astype(float), f2.astype(int))
    P = np.concatenate([v, v[f].mean(1)])
    ok = lambda m: len(m[1]) and max(gap(P, *m).max(), gap(np.concatenate([m[0], m[0][m[1]].mean(1)]), v, f).max()) <= tol
    lo, hi = MIN_TRIS, len(f)
    while lo < hi:
        mid = (lo + hi) // 2
        if ok(run(mid)): hi = mid
        else: lo = mid + 1
    return run(lo) if lo < len(f) else (v, f)


# 1. simplify in the bind pose: 3,385 -> 946 triangles. glTF splits vertices at hard edges: weld first, or every triangle is
#    its own piece and decimates to nothing. Per connected piece: drop the small ones (rivets, about 550 triangles), decimate the
#    rest on its own to TOL_SHAPE so no piece vanishes or turns to spikes. A skinned vertex takes the joints and weights of the nearest original vertex.
for p, rest in zip(g.prims, g.pose(None, 0)):
    unit = np.ptp(rest, 0).max() / np.ptp(p['V'], 0).max()   # model units per unit of this primitive (the rig scales by 100)
    V, F0 = weld(p['V'], p['F'])
    Vs, Fs = [], []
    for f in pieces(F0, len(V)):
        used = np.unique(f); v, f = V[used], np.searchsorted(used, f)
        if np.ptp(v, 0).max() < MIN_PIECE * np.ptp(V, 0).max(): continue
        if len(f) > MIN_TRIS: v, f = decimate(v, f, TOL_SHAPE / SCALE / unit)
        Fs += list(f + len(Vs)); Vs += list(v)
    v = np.array(Vs)
    if 'J' in p:
        near = np.argmin(((v[:, None] - p['V'][None]) ** 2).sum(2), 1)
        p['J'], p['W'] = p['J'][near], p['W'][near] / p['W'][near].sum(1, keepdims=True)   # some weights sum to 1.7: normalize, as three.js does
    p['V'], p['F'] = v, np.array(Fs)
off = np.cumsum([0] + [len(p['V']) for p in g.prims])
F = np.concatenate([p['F'] + o for p, o in zip(g.prims, off)])
C = np.concatenate([np.tile(p['color'], (len(p['F']), 1)) for p in g.prims])
print('triangles', len(F))

# 2. motion: the clip's own pose at each sample. Its last pose is about 2% off its first, so spread that gap over the loop.
DUR = g.anims[ANIM]
drift = np.concatenate(g.pose(ANIM, 0)) - np.concatenate(g.pose(ANIM, DUR))


def verts(t):
    return np.concatenate(g.pose(ANIM, t)) + drift * t / DUR


# 3. render at K even samples plus extra ones where the dance moves fast (the head spins half a turn in 1/16 of the loop; 16 even
#    samples squashed it flat and folded the arms mid-swing). occlude drops faces hidden behind other parts. stable keeps each face
#    in one slot while it shows (a slot per paint rank switched faces at almost every sample), and prune drops keyframes that
#    straight-line motion meets within 0.5 px and 3 color levels: 178 -> 99 KB gzip, Firefox 34 -> 68 fps, same frames.
CAM = Ortho(yaw=28, pitch=8, scale=SCALE, center=(W / 2, H - 20))
TIMES = adaptive_times(verts, CAM, DUR, (W, H), base=K, tol=TOL_MOTION)
print('samples', len(TIMES))
svg = render(verts, F, C, CAM, samples=TIMES, duration=DUR, size=(W, H), res=1,
             occlude=True, stable=True, prune=(0.5, 3), title='A low-poly robot dancing')
(HERE / 'robot-dance.svg').write_text(svg, encoding='utf-8')
print('robot-dance', stats(svg))
