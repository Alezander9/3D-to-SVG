# The Stanford bunny, simplified to about 150 triangles, on a turntable (bunny.svg), and the README hero (bunny-hero.svg):
# three rows of static mesh with a selection -> the selected triangles animated on their own.
# Source: bun_zipper_res4.ply (948 triangles) from the Stanford 3D Scanning Repository, Stanford University Computer Graphics Laboratory,
# https://graphics.stanford.edu/data/3Dscanrep/
# Run from the repo root: uv run --no-project --with numpy --with fast-simplification examples/bunny/build.py
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, 'scripts')
import re

from mesh2svg import _hex, _path, load_ply, normalize, order_faces, render, rot_y, sample, simplify, stats, Ortho  # noqa: E402

HERE = Path(__file__).parent
TRIS = int(sys.argv[1]) if len(sys.argv) > 1 else 150
V, F = load_ply(HERE / 'bun_zipper_res4.ply')  # +Y up; the scan is open at the bottom, so keep the camera above it
V, F = simplify(V, F, TRIS)
V = normalize(V)
print('triangles', len(F))
DUR = 8.0


def verts(t):
    return V @ rot_y(360 * t / DUR).T


CLAY, RED, EDGE = (196, 140, 104), (222, 64, 52), '#3b2418'
CAM, SIZE, LIGHT = Ortho(yaw=0, pitch=18, scale=118), (320, 260), (-0.4, 0.7, 0.6)
svg = render(verts, F, [CLAY] * len(F), CAM, samples=32, stable=True, prune=(0.5, 3), duration=DUR, size=SIZE, res=1,
             title='The Stanford bunny, simplified to about 150 triangles, turning')
(HERE / 'bunny.svg').write_text(svg, encoding='utf-8')
print(stats(svg))


# ---------- README hero ----------
vis, Q, S, N, _ = sample(verts, F, [CLAY] * len(F), CAM, 0, SIZE, LIGHT)
order = order_faces(vis, Q, S, N, CAM)


def mesh_at_0(selected):
    """The bunny at t=0 with every edge stroked; selected faces in red."""
    cols = sample(verts, F, [RED if f in selected else CLAY for f in range(len(F))], CAM, 0, SIZE, LIGHT)[4]
    return (f'<g stroke="{EDGE}" stroke-width="0.9" stroke-linejoin="round">'
            + ''.join(f'<path fill="{_hex(cols[f])}" d="{_path(np.rint(S[f]).astype(int))}"/>' for f in order) + '</g>')


def cell(inner_svg_or_body, x, y, w):
    """Place a 320x260 drawing at (x, y), w wide, as a nested <svg>."""
    body = re.sub(r'^<svg[^>]*>(<title>.*?</title>)?|</svg>$', '', inner_svg_or_body)
    return f'<svg x="{x}" y="{y}" width="{w}" height="{w * SIZE[1] // SIZE[0]}" viewBox="0 0 {SIZE[0]} {SIZE[1]}">{body}</svg>'


# two large faces facing the camera at t=0, far apart on screen
area = {f: abs(np.linalg.det(np.stack([S[f][1] - S[f][0], S[f][2] - S[f][0]]))) for f in vis}
a = max(vis, key=area.get)
b = max((f for f in vis if np.linalg.norm(S[f].mean(0) - S[a].mean(0)) > 80), key=area.get)
rows = [({a}, 'one triangle', render(verts, F[[a]], [RED], CAM, samples=32, stable=True, prune=(0.5, 3), duration=DUR, size=SIZE, res=1, cull=False)),
        ({b}, 'another triangle', render(verts, F[[b]], [RED], CAM, samples=32, stable=True, prune=(0.5, 3), duration=DUR, size=SIZE, res=1, cull=False)),
        (set(range(len(F))), f'all {len(F)} triangles', render(verts, F, [RED] * len(F), CAM, samples=32, stable=True, prune=(0.5, 3), duration=DUR, size=SIZE, res=1))]
W, CW, RH = 640, 260, 222
out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {3 * RH}" width="{W}" height="{3 * RH}">'
       '<title>How it works: pick triangles of the Stanford bunny mesh; each one is animated on its own; all of them make the turning bunny</title>']
for i, (sel, label, anim) in enumerate(rows):
    y = i * RH
    out.append(cell(mesh_at_0(sel), 10, y, CW) + cell(anim, W - 10 - CW, y, CW))
    ay = y + RH // 2
    out.append(f'<path d="M292 {ay}H340" stroke="#8a8a8a" stroke-width="3"/><path d="M338 {ay - 8}l14 8l-14 8z" fill="#8a8a8a"/>'
               f'<text x="320" y="{ay - 14}" font-family="sans-serif" font-size="13" text-anchor="middle" fill="#8a8a8a">{label}</text>')
out.append('</svg>')
hero = ''.join(out)
(HERE / 'bunny-hero.svg').write_text(hero, encoding='utf-8')
print('hero', stats(hero))
