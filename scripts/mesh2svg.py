"""Turn a triangle mesh and a motion into one self-contained animated SVG (SMIL, no script) for a GitHub README.

Import it from a build script (see examples/*/build.py):
    import sys; sys.path.insert(0, 'scripts'); from mesh2svg import *
    V, F, mats = load_obj('model.obj')
    svg = render(lambda t: V @ rot_y(t * 360).T, F, colors, Ortho(yaw=30, pitch=20, scale=150),
                 samples=36, duration=6, size=(480, 320))

Animated characters: Glb('char.glb') loads a binary glTF with its rig; verts = lambda t: np.concatenate(g.pose('Walk', t)).
Pass occlude=True to render() for models whose parts hide each other.

Model space: +Y up. A camera returns view-space points: x right, y up, z = depth away from the eye.
Encodings (mode=):
  'slots'    one <path> per paint-order slot; its d and color are keyframed (linear between samples) and jump
             where the face in that slot changes. Default.
  'flipbook' one pre-sorted <g> per sample, shown one at a time. No interpolation. Simple and exact, steppy.
"""
import gzip
import math
import re

import numpy as np


# ---------- mesh input ----------

def load_obj(path):
    """Vertices (N,3), triangles (M,3), and the material and object name of each triangle (polygons are fanned)."""
    V, F, mats, objs, mat, obj = [], [], [], [], '', ''
    for line in open(path, encoding='utf-8'):
        p = line.split()
        if not p: continue
        if p[0] == 'v': V.append([float(x) for x in p[1:4]])
        elif p[0] == 'usemtl': mat = p[1]
        elif p[0] == 'o': obj = p[1]
        elif p[0] == 'f':
            idx = [int(x.split('/')[0]) for x in p[1:]]
            idx = [i - 1 if i > 0 else len(V) + i for i in idx]
            for k in range(1, len(idx) - 1):
                F.append([idx[0], idx[k], idx[k + 1]]); mats.append(mat); objs.append(obj)
    return np.array(V, float), np.array(F, int), mats, objs


def load_ply(path):
    """ASCII PLY with vertex x y z first and faces as lists."""
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    nv = nf = 0
    i = 0
    while lines[i].strip() != 'end_header':
        p = lines[i].split()
        if p[:2] == ['element', 'vertex']: nv = int(p[2])
        if p[:2] == ['element', 'face']: nf = int(p[2])
        i += 1
    V = np.array([[float(x) for x in lines[i + 1 + k].split()[:3]] for k in range(nv)])
    F = []
    for k in range(nf):
        p = [int(x) for x in lines[i + 1 + nv + k].split()]
        F += [[p[1], p[1 + j], p[2 + j]] for j in range(1, p[0] - 1)]
    return V, np.array(F, int)


class Glb:
    """Binary glTF (.glb) with its node tree, skins and animations, for animated characters.
    .prims: one dict per mesh primitive: V (N,3) bind-pose positions, F (M,3), color (sRGB 0-255), node, skin, and for skinned
    ones J/W (N,4) joints and weights. Edit V/F/J/W in place to decimate. .anims: name -> duration in seconds.
    .pose(anim, t) -> world positions of every primitive at time t: rigid primitives follow their node, skinned ones are
    linear-blend skinned (v = sum_k W_k * G[joint_k] @ IBM[joint_k] @ v). Morph targets are ignored."""
    def __init__(self, path):
        import json, struct
        b = open(path, 'rb').read()
        n = struct.unpack('<I', b[12:16])[0]
        self.j = j = json.loads(b[20:20 + n])
        self.bin = b[28 + n:]
        self.parent = {c: i for i, nd in enumerate(j['nodes']) for c in nd.get('children', [])}
        srgb = lambda c: 255 * np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)
        self.prims = []
        for i, nd in enumerate(j['nodes']):
            for p in j['meshes'][nd['mesh']]['primitives'] if 'mesh' in nd else []:
                a = p['attributes']
                mat = j['materials'][p['material']].get('pbrMetallicRoughness', {}) if 'material' in p else {}
                d = dict(V=self.acc(a['POSITION']).astype(float), F=self.acc(p['indices']).reshape(-1, 3).astype(int), node=i,
                         skin=nd.get('skin'), color=srgb(np.array(mat.get('baseColorFactor', [0.8] * 4)[:3])))
                if 'JOINTS_0' in a: d.update(J=self.acc(a['JOINTS_0']).astype(int), W=self.acc(a['WEIGHTS_0']).astype(float))
                self.prims.append(d)
        self.anims = {a['name']: max(j['accessors'][s['input']]['max'][0] for s in a['samplers']) for a in j.get('animations', [])}

    def acc(self, i):
        a = self.j['accessors'][i]; v = self.j['bufferViews'][a['bufferView']]
        dt = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a['componentType']]
        w = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[a['type']]
        isz = np.dtype(dt).itemsize
        stride = v.get('byteStride', w * isz)
        raw = np.frombuffer(self.bin, np.uint8, (a['count'] - 1) * stride + w * isz, v.get('byteOffset', 0) + a.get('byteOffset', 0))
        out = np.lib.stride_tricks.as_strided(raw, (a['count'], w * isz), (stride, 1)).copy().view(dt)
        if a.get('normalized'): out = out / np.iinfo(dt).max
        return out if w > 1 else out[:, 0]

    def _local(self, anim, t):
        trs = [[np.array(nd.get(k, d), float) for k, d in (('translation', [0, 0, 0]), ('rotation', [0, 0, 0, 1]), ('scale', [1, 1, 1]))]
               for nd in self.j['nodes']]
        for a in self.j.get('animations', []):
            if a['name'] != anim: continue
            for ch in a['channels']:
                s, tg = a['samplers'][ch['sampler']], ch['target']
                if tg['path'] not in ('translation', 'rotation', 'scale'): continue
                ts, vs = self.acc(s['input']), self.acc(s['output'])
                if s.get('interpolation') == 'CUBICSPLINE': vs = vs[1::3]
                k = int(np.clip(np.searchsorted(ts, t, 'right') - 1, 0, len(ts) - 1)); k2 = min(k + 1, len(ts) - 1)
                u = 0.0 if k2 == k or s.get('interpolation') == 'STEP' else float(np.clip((t - ts[k]) / (ts[k2] - ts[k]), 0, 1))
                a0, a1 = vs[k].astype(float), vs[k2].astype(float)
                if tg['path'] == 'rotation':
                    if a0 @ a1 < 0: a1 = -a1
                    v = a0 * (1 - u) + a1 * u; v /= np.linalg.norm(v)   # nlerp: close to slerp for keys a frame apart
                else: v = a0 * (1 - u) + a1 * u
                trs[tg['node']][('translation', 'rotation', 'scale').index(tg['path'])] = v
        mats = []
        for i, nd in enumerate(self.j['nodes']):
            if 'matrix' in nd: mats.append(np.array(nd['matrix'], float).reshape(4, 4).T); continue
            (tx, ty, tz), (x, y, z, w), sc = trs[i]
            R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            M = np.eye(4); M[:3, :3] = R * sc; M[:3, 3] = (tx, ty, tz)
            mats.append(M)
        return mats

    def pose(self, anim, t):
        L = self._local(anim, t)
        G = {}
        def world(i):
            if i not in G: G[i] = world(self.parent[i]) @ L[i] if i in self.parent else L[i]
            return G[i]
        out = []
        for p in self.prims:
            Vh = np.c_[p['V'], np.ones(len(p['V']))]
            if p['skin'] is None:
                out.append(Vh @ world(p['node']).T[:, :3]); continue
            sk = self.j['skins'][p['skin']]
            ibm = self.acc(sk['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)
            M = np.stack([world(jn) for jn in sk['joints']]) @ ibm          # (joints,4,4)
            out.append(np.einsum('nk,nkij,nj->ni', p['W'], M[p['J']], Vh)[:, :3])
        return out


def weld(V, F):
    V, inv = np.unique(np.round(V, 9), axis=0, return_inverse=True)
    F = inv.reshape(-1)[F]
    keep = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    return V, F[keep]


def simplify(V, F, target):
    """Quadric decimation to about `target` triangles (pip fast-simplification)."""
    import fast_simplification
    V2, F2 = fast_simplification.simplify(V.astype(np.float32), F.astype(np.int32), target_count=target)
    return weld(V2.astype(float), F2.astype(int))


def normalize(V, radius=1.0):
    """Center the bounding box at the origin and scale so the farthest vertex is at `radius`."""
    V = V - (V.min(0) + V.max(0)) / 2
    return V * radius / np.linalg.norm(V, axis=1).max()


def box(center, size, color, F_out, V_out, C_out):
    """Append an axis-aligned box (12 triangles, outward winding) to growing lists."""
    c, s = np.array(center, float), np.array(size, float) / 2
    base = len(V_out)
    V_out += [c + s * np.array(p) for p in [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]]
    for q in [(0,3,2,1),(4,5,6,7),(0,1,5,4),(3,7,6,2),(0,4,7,3),(1,2,6,5)]:
        F_out += [[base+q[0], base+q[1], base+q[2]], [base+q[0], base+q[2], base+q[3]]]
        C_out += [color, color]


# ---------- motion ----------

def rot_x(deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_y(deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_z(deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


# ---------- cameras ----------

class Ortho:
    """Orthographic camera looking at the origin from yaw (around +Y) and pitch (above the horizon), in degrees.
    scale = pixels per model unit; center = screen point of the origin (default: middle of the image)."""
    def __init__(self, yaw=30, pitch=20, scale=100, center=None):
        self.R = rot_x(pitch) @ rot_y(-yaw)
        self.scale, self.center = scale, center

    def view(self, P):
        Q = P @ self.R.T
        return np.stack([Q[:, 0], Q[:, 1], -Q[:, 2]], 1)

    def project(self, Q, size):
        cx, cy = self.center or (size[0] / 2, size[1] / 2)
        return np.stack([cx + Q[:, 0] * self.scale, cy - Q[:, 1] * self.scale], 1)

    def to_eye(self, Q):  # direction from points toward the eye, view space
        return np.tile([0, 0, -1.0], (len(Q), 1))


class Persp:
    """Perspective camera at `eye` looking at `target`, vertical field of view `fov` degrees."""
    def __init__(self, eye, target, fov=50, up=(0, 1, 0)):
        self.eye = np.array(eye, float)
        f = np.array(target, float) - self.eye; f /= np.linalg.norm(f)
        r = np.cross(f, up); r /= np.linalg.norm(r)
        self.R = np.stack([r, np.cross(r, f), f])
        self.k = 1 / math.tan(math.radians(fov) / 2)

    def view(self, P):
        return (P - self.eye) @ self.R.T

    def project(self, Q, size):
        z = np.maximum(Q[:, 2], 1e-6)
        h = size[1] / 2
        return np.stack([size[0] / 2 + Q[:, 0] / z * self.k * h, h - Q[:, 1] / z * self.k * h], 1)

    def to_eye(self, Q):
        return -Q


# ---------- per-sample work: cull, order, shade ----------

def _overlap(a, b):
    """Strict 2D overlap of two triangles (separating axis test); touching counts as apart."""
    for tri in (a, b):
        for i in range(3):
            e = tri[(i + 1) % 3] - tri[i]
            n = np.array([-e[1], e[0]])
            pa, pb = a @ n, b @ n
            if pa.max() <= pb.min() + 1e-6 or pb.max() <= pa.min() + 1e-6: return False
    return True


def _in_front(Qa, na, Qb, eye_b):
    """+1 if triangle b is surely in front of a, -1 if surely behind, 0 if unknown (plane tests, view space)."""
    d = (Qb - Qa[0]) @ na  # signed distance of b's vertices from a's plane; na points toward the eye side
    if (d >= -1e-7).all() and (d > 1e-7).any(): return 1
    if (d <= 1e-7).all() and (d < -1e-7).any(): return -1
    return 0


_BARY = np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4], [4.5, 4.5, 1], [4.5, 1, 4.5], [1, 4.5, 4.5]]) / [[3], [6], [6], [6], [10], [10], [10]]


def _depth_vote(Sa, za, Sb, zb):
    """+1 if b is nearer than a where their screen triangles overlap, -1 if farther, 0 if no sample point falls in both.
    For pairs the plane tests cannot settle (they cut through each other's planes): depth of each face at points of the overlap."""
    P = np.concatenate([_BARY @ Sa, _BARY @ Sb])
    def bary(T):
        (ax, ay), (bx, by), (cx, cy) = T
        d = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(d) < 1e-12: return None
        u = ((P[:, 0] - ax) * (cy - ay) - (P[:, 1] - ay) * (cx - ax)) / d; v = ((bx - ax) * (P[:, 1] - ay) - (by - ay) * (P[:, 0] - ax)) / d
        return np.stack([1 - u - v, u, v], 1)
    ba, bb = bary(Sa), bary(Sb)
    if ba is None or bb is None: return 0
    m = (ba >= -1e-9).all(1) & (bb >= -1e-9).all(1)
    return int(np.sign(np.sign(ba[m] @ za - bb[m] @ zb).sum()))


def order_faces(vis, Q, S, N, cam, prio=None, S2=None):
    """Painter's order (far to near) of the visible faces: depth sort, then fix overlapping pairs with plane tests.
    prio: face -> sort key for faces no overlap orders (default: depth), so orders at nearby times can agree.
    S2: screen points at the next sample; pairs that overlap there too get a plane test (with prio, a pair that overlaps only
    mid-interval would otherwise keep its prio order, which can be wrong: a far roof edge drawn over a near roof)."""
    cen = Q[vis].mean(1)
    depth = np.linalg.norm(cen, axis=1) if isinstance(cam, Persp) else cen[:, 2]
    idx = list(np.array(vis)[np.argsort(-depth, kind='stable')])
    pos = {f: i for i, f in enumerate(idx)}
    lo, hi = S[idx].min(1), S[idx].max(1)
    if S2 is not None: lo, hi = np.minimum(lo, S2[idx].min(1)), np.maximum(hi, S2[idx].max(1))
    after = {f: set() for f in idx}  # after[a] = faces that must be drawn after a
    later = []   # (a, b) from pairs that overlap only at the next sample
    n = len(idx)
    for i in range(n):
        a = idx[i]
        cand = np.nonzero((lo[:, 0] < hi[i, 0]) & (hi[:, 0] > lo[i, 0]) & (lo[:, 1] < hi[i, 1]) & (hi[:, 1] > lo[i, 1]))[0]
        for j in cand[cand > i]:
            b = idx[j]
            here = _overlap(S[a], S[b])
            if not here and (S2 is None or not _overlap(S2[a], S2[b])): continue
            r = _in_front(Q[a], N[a], Q[b], None)
            if r == 0: r = -_in_front(Q[b], N[b], Q[a], None)
            if r == 0 and here: r = _depth_vote(S[a], Q[a][:, 2], S[b], Q[b][:, 2])
            if r == 0: continue
            a2, b2 = (a, b) if r == 1 else (b, a)
            if here: after[a2].add(b2)
            else: later.append((a2, b2))
    def reaches(x, y):
        seen, todo = {x}, [x]
        while todo:
            for z in after[todo.pop()]:
                if z == y: return True
                if z not in seen: seen.add(z); todo.append(z)
        return False
    for a2, b2 in later:   # added only where they make no cycle: the overlaps at this sample decide
        if not reaches(b2, a2): after[a2].add(b2)
    # Kahn's algorithm; ready faces leave in depth order; a cycle is broken by the farthest face.
    indeg = {f: 0 for f in idx}
    for a in idx:
        for b in after[a]: indeg[b] += 1
    import heapq
    far = pos   # a cycle is broken by the farthest face, also with prio (breaking it by prio drew a far face over a near one)
    if prio is not None: pos = {f: prio[f] for f in idx}
    ready = [(pos[f], f) for f in idx if indeg[f] == 0]
    heapq.heapify(ready)
    out, done = [], set()
    while len(out) < n:
        if not ready:
            f = min((f for f in idx if f not in done), key=far.get)
            indeg[f] = 0; heapq.heappush(ready, (pos[f], f))
        _, f = heapq.heappop(ready)
        if f in done: continue
        done.add(f); out.append(f)
        for b in after[f]:
            indeg[b] -= 1
            if indeg[b] == 0 and b not in done: heapq.heappush(ready, (pos[b], b))
    return out


def shade(base, n_world, light=(-0.4, 0.7, 0.6), ambient=0.42, diffuse=0.58, spec=0.12):
    L = np.array(light, float); L /= np.linalg.norm(L)
    d = np.clip(n_world @ L, 0, None)
    h = L + [0, 0, 1.0]; h /= np.linalg.norm(h)
    s = np.clip(n_world @ h, 0, None) ** 24 * spec
    return np.clip(base * (ambient + diffuse * d)[:, None] + 255 * s[:, None], 0, 255)


def sample(verts, F, colors, cam, t, size, light, cull=True):
    W = verts(t)
    c = cam(t) if callable(cam) else cam
    Q = c.view(W)[F]                       # (M,3,3) view space
    S = c.project(c.view(W), size)[F]      # (M,3,2) pixels
    Nv = -np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0])  # minus: view space (x right, y up, z away) is left-handed
    Nv /= np.linalg.norm(Nv, axis=1, keepdims=True) + 1e-12
    Nw = np.cross(W[F][:, 1] - W[F][:, 0], W[F][:, 2] - W[F][:, 0])
    Nw /= np.linalg.norm(Nw, axis=1, keepdims=True) + 1e-12
    to_eye = c.to_eye(Q.mean(1))
    front = (Nv * to_eye).sum(1) > 0
    if isinstance(c, Persp): front &= (Q[:, :, 2] > 0.05).all(1)   # drop faces that reach behind the eye
    vis = np.nonzero(front if cull else np.ones(len(F), bool))[0]
    # flip normals of back faces when not culling, so lighting and plane tests see the side we look at
    Nv2 = np.where(front[:, None], Nv, -Nv); Nw2 = np.where(front[:, None], Nw, -Nw)
    col = shade(np.asarray(colors, float), Nw2, light)
    return vis, Q, S, Nv2, col


def seen_faces(vis, Q, S, size, ss=2):
    """Faces of `vis` that win at least one pixel of a z-buffer at `ss` x the image resolution (view depth interpolated across each face;
    one depth per face let a big face hide a small part in front of it, such as the robot's eye on its head)."""
    zb = np.full((size[1] * ss, size[0] * ss), np.inf); idb = np.full(zb.shape, -1)
    for f in vis:
        P = S[f] * ss; za, zb_, zc = Q[f][:, 2]
        x0, y0 = np.maximum(np.floor(P.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(P.max(0)).astype(int), (zb.shape[1], zb.shape[0]))
        if x1 <= x0 or y1 <= y0: continue
        X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        (ax, ay), (bx, by), (cx, cy) = P
        d = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(d) < 1e-9: continue
        w1 = ((X - ax) * (cy - ay) - (Y - ay) * (cx - ax)) / d; w2 = ((bx - ax) * (Y - ay) - (by - ay) * (X - ax)) / d
        z = za + w1 * (zb_ - za) + w2 * (zc - za)
        m = (w1 >= 0) & (w2 >= 0) & (w1 + w2 <= 1) & (z < zb[y0:y1, x0:x1])
        zb[y0:y1, x0:x1][m] = z[m]; idb[y0:y1, x0:x1][m] = f
    return set(np.unique(idb[idb >= 0]).tolist())


# ---------- output ----------

def _hex(c):
    return '#%02x%02x%02x' % tuple(int(round(x)) for x in c)


def _path(pts):
    # relative after the first point: shorter numbers, and linear interpolation of deltas equals that of absolute points
    s = f'M{pts[0][0]} {pts[0][1]}' + ''.join(f'l{x} {y}' for x, y in np.diff(pts, axis=0)) + 'z'
    return s.replace(' -', '-')


def adaptive_times(verts, cam, duration, size, base=16, tol=2.0, depth=4):
    """Sample times for render(samples=...): `base` even samples, then each interval is halved (up to `depth` times) while straight-line
    motion between its ends misses some vertex's true screen position at 1/4, 1/2 or 3/4 of it by more than `tol` pixels.
    Fast turns (a head spinning, an arm swinging) get dense samples; slow stretches stay sparse."""
    def P(t):
        c = cam(t) if callable(cam) else cam
        return c.project(c.view(verts(t)), size)
    def split(a, b, Pa, Pb, d):
        err = max(np.linalg.norm(P(a + u * (b - a)) - (Pa * (1 - u) + Pb * u), axis=1).max() for u in (0.25, 0.5, 0.75))
        if err <= tol or d == 0: return []
        m = (a + b) / 2; Pm = P(m)
        return split(a, m, Pa, Pm, d - 1) + [m] + split(m, b, Pm, Pb, d - 1)
    T = [duration * k / base for k in range(base + 1)]
    out = []
    for a, b in zip(T, T[1:]): out += [a] + split(a, b, P(a), P(b), depth)
    return out


def _merged_slots(orders, boxes):
    """Slots that keep their face from one interval to the next: one paint sequence that holds every interval's order as a subsequence,
    built by merging the orders one at a time along their longest common subsequence. Returns per slot the face it holds per interval."""
    seq, held = [], []
    for k, o in enumerate(orders):
        a, b = np.array(seq or [-1]), np.array(o or [-2])
        L = np.zeros((len(a) + 1, len(b) + 1), np.int32)
        for i in range(len(a)):
            c = np.where(a[i] == b, L[i, :-1] + 1, L[i, 1:])
            L[i + 1, 1:] = np.maximum.accumulate(c)
        i, j, pairs = len(a), len(b), []
        while i and j:
            if a[i - 1] == b[j - 1] and L[i, j] == L[i - 1, j - 1] + 1: pairs.append((i - 1, j - 1)); i -= 1; j -= 1
            elif L[i - 1, j] >= L[i, j - 1]: i -= 1
            else: j -= 1
        pairs.reverse()
        ns, nh, i, j = [], [], 0, 0
        for pi, pj in pairs + [(len(seq), len(o))]:
            while i < pi: ns.append(seq[i]); nh.append(held[i] + [None]); i += 1
            while j < pj: ns.append(o[j]); nh.append([None] * k + [o[j]]); j += 1
            if pi < len(seq): ns.append(seq[pi]); nh.append(held[pi] + [o[pj]]); i += 1; j += 1
        seq, held = ns, nh
    # pack: each run of intervals of an entry goes into the lowest slot that is free in those intervals and above every face painted
    # before it there whose box over the interval (both ends: vertices move in straight lines) touches its own. Faces that cannot
    # meet need no order, so slots pack close to the most faces seen at once. A slot that held the same face next to the run wins (no jump).
    K = len(orders); out = []; busy = np.zeros((0, K), bool); nF = len(boxes[0][0])
    slot_at = np.full((K, nF), -1); rank = np.full((K, nF), -1)
    for k, o in enumerate(orders): rank[k, o] = np.arange(len(o))
    oa = [np.array(o, int) for o in orders]
    for h in held:
        m = np.array([f is not None for f in h]); f = next(x for x in h if x is not None)
        for a in (np.nonzero(m & ~np.roll(m, 1))[0] if not m.all() else [None]):
            if a is None: r = m
            else:
                r = np.zeros(K, bool); k = a
                while m[k] and not r[k]: r[k] = True; k = (k + 1) % K
            low = -1
            for k in np.nonzero(r)[0]:
                lo, hi = boxes[k]; g = oa[k][:rank[k, f]]
                g = g[(lo[g] < hi[f]).all(1) & (hi[g] > lo[f]).all(1)]
                if len(g): low = max(low, slot_at[k, g].max())
            ok = ~busy[:, r].any(1); ok[:low + 1] = False
            cand = np.nonzero(ok)[0]; nb = np.roll(r, 1) | np.roll(r, -1)
            same = [c for c in cand if any(out[c][k] == f for k in np.nonzero(nb)[0])]
            s_ = same[0] if same else cand[0] if len(cand) else len(out)
            if s_ == len(out): out.append([None] * K); busy = np.vstack([busy, np.zeros(K, bool)])
            for k in np.nonzero(r)[0]: out[s_][k] = f; slot_at[k, f] = s_
            busy[s_] |= r
    return out


def _keep(times, X, tol):
    """Keyframes to keep: drop each one that straight-line interpolation between the kept ones around it misses by at most tol in every
    value. A jump (two keyframes at one time) is kept whole. Fewer values make the file smaller and Firefox faster (its frame cost grows with them)."""
    X = np.asarray(X, float); n = len(times); out = [0]; a = 0
    def ok(a, b):
        if any(times[i + 1] <= times[i] for i in range(a, b)): return False
        u = (np.array(times[a + 1:b]) - times[a]) / (times[b] - times[a])
        return np.abs(X[a] + u[:, None] * (X[b] - X[a]) - X[a + 1:b]).max() <= tol
    while a < n - 1:
        b = a + 1
        while b + 1 < n and ok(a, b + 1): b += 1
        out.append(b); a = b
    return out


def render(verts, F, colors, cam, *, samples=36, duration=6.0, size=(480, 320), res=2, light=(-0.4, 0.7, 0.6),
           mode='slots', stable=False, prune=None, stroke=0.6, background=None, cull=True, occlude=False, title='', extra_defs='', under='', over=''):
    """verts(t) -> (N,3) world vertices at time t seconds; cam is a camera or a function t -> camera.
    samples: count of evenly spaced sample times, or a list of sample times in seconds from 0 (see adaptive_times).
    res: path units per pixel (2 = half-pixel precision). occlude: drop faces hidden behind others (z-buffer) at a sample and at
    both neighbours, for many-part models such as characters. stable: a face keeps its slot while it shows (_merged_slots), instead of
    slot s = s-th face in paint order. prune=(px, levels): drop keyframes that straight-line interpolation meets within px and color levels.
    Returns the SVG text."""
    F = np.asarray(F)
    T = [duration * k / samples for k in range(samples)] if isinstance(samples, int) else [float(t) for t in samples]
    K = len(T); T.append(duration)
    frames = [sample(verts, F, colors, cam, T[k], size, light, cull) for k in range(K)]
    if occlude:
        seen = [seen_faces(fr[0], fr[1], fr[2], size) for fr in frames]
        frames = [(np.array([f for f in fr[0] if f in seen[k - 1] | seen[k] | seen[(k + 1) % K]], int),) + fr[1:]
                  for k, fr in enumerate(frames)]
    orders = [order_faces(vis, Q, S, N, cam(T[k]) if callable(cam) else cam) for k, (vis, Q, S, N, col) in enumerate(frames)]
    prio = None
    sweep = stable and isinstance(cam(0) if callable(cam) else cam, Persp)   # a moving eye brings pairs into overlap mid-interval
    if stable:   # one far-to-near rank of all faces (mean place in the depth orders); every order then breaks its free ties by it
        r = np.zeros(len(F)); c = np.zeros(len(F))
        for o in orders: r[o] += np.arange(len(o)) / max(1, len(o)); c[o] += 1
        prio = dict(enumerate((r / np.maximum(c, 1)).tolist()))
        orders = [order_faces(vis, Q, S, N, cam(T[k]) if callable(cam) else cam, prio, frames[(k + 1) % K][2] if sweep else None) for k, (vis, Q, S, N, col) in enumerate(frames)]
    pts = [np.rint(fr[2] * res).astype(int) for fr in frames]
    W, H = size
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W * res} {H * res}" width="{W}" height="{H}">'
            + (f'<title>{title}</title>' if title else ''))
    bg = f'<rect width="100%" height="100%" fill="{background}"/>' if background else ''
    g = f'<g fill="currentColor" stroke="currentColor" stroke-width="{stroke * res:g}" stroke-linejoin="round">'
    dur = f'dur="{duration:g}s" repeatCount="indefinite"'
    if mode == 'flipbook':
        assert isinstance(samples, int), 'flipbook takes a sample count'
        body = []
        for k in range(K):
            vis_anim = ('' if K == 1 else
                        f'<animate attributeName="visibility" calcMode="discrete" values="{";".join("visible" if j == k else "hidden" for j in range(K))}" {dur}/>')
            paths = ''.join(f'<path color="{_hex(frames[k][4][f])}" d="{_path(pts[k][f])}"/>' for f in orders[k])
            body.append(f'<g visibility="{"visible" if k == 0 else "hidden"}">{vis_anim}{paths}</g>')
        return head + extra_defs + bg + under + g + ''.join(body) + '</g>' + over + '</svg>'
    # slots: slot s is the s-th face in paint order. It is a <path> whose d and color are keyframed: between samples k and k+1 it
    # follows the face it holds at k; where the slot's face changes, two keyframes at the same keyTime jump to the new face.
    # (No <use>: WebKit draws a <use> whose href switches with the referenced path's base d, not its animated d.)
    # Paint order per interval k -> k+1: faces seen at both ends keep their order at k. Faces seen at only one end (turning toward or
    # away from the camera) are painted first, under the rest, so a face that appears mid-interval is not missing until the next sample.
    # Each group is ordered where its faces face the camera: leaving faces at k, arriving faces at k+1. (Ordered at k, an arriving wall
    # and the window on it are both back-facing, so the window sorted under the wall and popped in one sample late.)
    def order_at(fs, j, o):
        j %= K
        return order_faces(fs, frames[j][1], frames[j][2], frames[j][3], cam(T[j]) if callable(cam) else cam, prio,
                           frames[o % K][2] if sweep else None) if fs else []
    for k in range(K):
        here, nxt = set(frames[k][0].tolist()), set(frames[(k + 1) % K][0].tolist())
        orders[k] = order_at(sorted(here - nxt), k, k + 1) + order_at(sorted(nxt - here), k + 1, k) + [f for f in orders[k] if f in nxt]
    empty = 'M0 0l0 0l0 0z'
    if stable:   # per interval k, each face's screen box over k -> k+1, 1 px wider for the stroke
        boxes = [(np.minimum(pts[k].min(1), pts[(k + 1) % K].min(1)) - res, np.maximum(pts[k].max(1), pts[(k + 1) % K].max(1)) + res) for k in range(K)]
    pos = lambda f, k: (_path(pts[k % K][f]), _hex(frames[k % K][4][f]), pts[k % K][f].ravel(), np.rint(frames[k % K][4][f])) if f is not None \
        else (empty, '#000', np.zeros(6), None)
    slots = []
    for held in (_merged_slots(orders, boxes) if stable else [[o[s] if s < len(o) else None for o in orders] for s in range(max(map(len, orders)))]):
        times, vals = [], []
        for k in range(K + 1):
            if 0 < k < K and held[k - 1] != held[k]:   # end of the previous face's interval, then jump (equal keyTimes)
                times.append(T[k] / duration); vals.append(pos(held[k - 1], k))
            times.append(T[k] / duration); vals.append(pos(held[k - 1] if k == K else held[k], k))
        ds, cs = [v[0] for v in vals], [v[1] for v in vals]
        xd, xc = [v[2] for v in vals], [v[3] for v in vals]
        fill = [i for i, d in enumerate(ds) if d != empty]
        for i in range(len(cs) if stable else 0):   # an empty slot keeps the color it had (or gets the next one): no color animation just for hiding
            if ds[i] == empty: j = i - 1 if i else fill[0]; cs[i], xc[i] = cs[j], xc[j]
        kd = kc = list(range(len(times)))
        if prune: kd, kc = _keep(times, xd, prune[0] * res), _keep(times, xc, prune[1])
        uniform = lambda ks: len(ks) == K + 1 and np.allclose([times[i] for i in ks], np.arange(K + 1) / K)   # pruning can keep K + 1 of a slot's jumps
        kt = lambda ks: '' if isinstance(samples, int) and uniform(ks) else f' keyTimes="{";".join(f"{times[i]:.4f}".rstrip("0").rstrip(".") for i in ks)}"'  # uniform needs none
        anim = ''
        if len(set(ds)) > 1: anim += f'<animate attributeName="d" values="{";".join(ds[i] for i in kd)}"{kt(kd)} {dur}/>'
        if len(set(cs)) > 1: anim += f'<animate attributeName="color" values="{";".join(cs[i] for i in kc)}"{kt(kc)} {dur}/>'
        slots.append(f'<path d="{ds[0]}" color="{cs[0]}">{anim}</path>' if anim else f'<path d="{ds[0]}" color="{cs[0]}"/>')
    return head + (f'<defs>{extra_defs}</defs>' if extra_defs else '') + bg + under + g + ''.join(slots) + '</g>' + over + '</svg>'

def stats(svg):
    raw = len(svg.encode())
    return dict(raw=raw, gzip=len(gzip.compress(svg.encode(), 9, mtime=0)),
                elements=len(re.findall(r'<(?:path|use|g|rect|circle|ellipse)\b', svg)),
                animations=len(re.findall(r'<animate', svg)))
