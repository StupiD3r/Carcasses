"""High-detail building blocks for things held up close: guns, tools and gloved hands.

Most parts are drawn from the side as an outline with holes, then given thickness: rounded edges, slots cut in,
ribs and screws raised. plate() does that. turned() is a lathe, sweep() a bar along a path, block() a rounded
box, and melt() runs lumps together into one skin. Everything is modelled finer than needed, and close()
thins it to the number of triangles asked for, which takes them from the flat stretches first.

Colours come out as a shade on the material's own colour: bare metal on the edges, dirt in the corners.
Materials are made lighter than they look by LIFT, since a shade can only darken.
"""
import bpy, bmesh, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from build_rocks import layers, scatter, facing

STEP = .0010        # how far apart corners are to begin with
LIFT = {"steel": 6, "black": 6, "worn": 2.6, "iron": 3, "rusty": 2, "gold": 1.7, "brass": 1.5, "copper": 1.5, "tan": 1.7, "tan_d": 1.8, "olive": 2, "olive_d": 2,
        "slate": 2, "rust": 2, "card": 1.4, "wood": 2, "wood_d": 2, "haft": 1.9, "haft_d": 2.1, "bark": 1.8, "cut": 1.4, "glove": 3, "glove_d": 2.6,
        "leather": 1.9, "leather_d": 2.2, "rope": 1.4, "stone": 1.6, "stone_d": 1.7, "bone": 1.2, "feather": 1.2, "red": 1.5}
METAL = {"steel", "black", "worn", "iron", "gold", "brass", "copper", "rusty", "olive", "olive_d", "slate", "rust", "tan", "tan_d"}
WOODY = {"wood", "wood_d", "haft", "haft_d", "bark", "cut"}

parts = []          # (corners, triangles, normals, shade, material, weights)
mats = {}
marked = 0


def begin():
    parts.clear()


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, k): return a + (b - a) * k


# --- Outlines ----------------------------------------------------------------

class Shape:
    """An outline: how far each point is outside it (less than nothing inside), and the box round it."""
    def __init__(self, f, lo, hi):
        self.f, self.lo, self.hi = f, np.array(lo, float), np.array(hi, float)

    def __call__(self, p): return self.f(p)
    def __or__(self, o): return Shape(lambda p: np.minimum(self.f(p), o.f(p)), np.minimum(self.lo, o.lo), np.maximum(self.hi, o.hi))
    def __sub__(self, o): return Shape(lambda p: np.maximum(self.f(p), -o.f(p)), self.lo, self.hi)
    def __and__(self, o): return Shape(lambda p: np.maximum(self.f(p), o.f(p)), np.maximum(self.lo, o.lo), np.minimum(self.hi, o.hi))
    def grown(self, r): return Shape(lambda p: self.f(p) - r, self.lo - r, self.hi + r)


def rounded(pts, r):
    """Take the corners off an outline."""
    out = []
    n = len(pts)
    for i in range(n):
        a, b, c = (np.array(pts[(i + k) % n], float) for k in (-1, 0, 1))
        la, lc = np.linalg.norm(a - b), np.linalg.norm(c - b)
        e = min(r, la * .45, lc * .45)
        p, q = b + (a - b) / la * e, b + (c - b) / lc * e
        out += [(1 - t) ** 2 * p + 2 * t * (1 - t) * b + t * t * q for t in (0, .25, .5, .75, 1)] if r else [b]
    return out


def poly(pts, r=0.0):
    v = np.array(rounded(pts, r), float)
    w = np.roll(v, -1, 0)
    e = w - v
    size = np.maximum((e ** 2).sum(1), 1e-18)

    def f(p):
        out = np.empty(len(p))
        for at in range(0, len(p), 40000):
            q = p[at:at + 40000]
            d = q[:, None] - v[None]
            t = np.clip((d * e[None]).sum(2) / size, 0, 1)
            near = np.sqrt(((d - e[None] * t[..., None]) ** 2).sum(2).min(1))
            cross = ((v[None, :, 1] > q[:, None, 1]) != (w[None, :, 1] > q[:, None, 1])) & (
                q[:, None, 0] < (w - v)[None, :, 0] * (q[:, None, 1] - v[None, :, 1]) / np.where(np.abs(e[None, :, 1]) < 1e-12, 1e-12, e[None, :, 1]) + v[None, :, 0])
            out[at:at + 40000] = np.where(cross.sum(1) % 2 == 1, -near, near)
        return out
    return Shape(f, v.min(0), v.max(0))


def rect(y, z, r=0.0):
    c, h = np.array([(y[0] + y[1]) / 2, (z[0] + z[1]) / 2]), np.array([(y[1] - y[0]) / 2, (z[1] - z[0]) / 2])
    r = min(r, h.min())

    def f(p):
        q = np.abs(p - c) - h + r
        return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - r
    return Shape(f, c - h, c + h)


def disc(at, r): return Shape(lambda p: np.linalg.norm(p - np.array(at), axis=1) - r, np.array(at) - r, np.array(at) + r)


def slot(a, b, r):
    a, b = np.array(a, float), np.array(b, float)
    d = b - a

    def f(p):
        t = np.clip((p - a) @ d / max(d @ d, 1e-18), 0, 1)
        return np.linalg.norm(p - a - t[:, None] * d, axis=1) - r
    return Shape(f, np.minimum(a, b) - r, np.maximum(a, b) + r)


def many(shapes):
    out = shapes[0]
    for s in shapes[1:]:
        out = out | s
    return out


# --- Colour ------------------------------------------------------------------

def shaded(mat, p, edge, deep=None, how=1.0):
    """A shade for each corner: rubbed bare on edges, blotched, darker where it's cut in."""
    global marked
    marked += 1
    seed = 7 + marked * 13
    lift = LIFT.get(mat, 1.0)
    blot = layers(p * 38, seed, 3)
    k = np.clip(edge, 0, 1) * how
    if mat in METAL:
        rub = ease((k * 1.15 + .55 * layers(p * 120, seed + 5, 2) + .35 * layers(p * 30, seed + 9, 2) - .42) / .45) * (k > .02)
        nick = ease((layers(p * (260, 60, 260), seed + 21, 2) - .62) / .15) * .28 * how
        c = 1 + .20 * blot
        c = mix(c, lift * (.62 + .3 * layers(p * 200, seed + 2, 1)), np.maximum(rub * .8, nick))
    elif mat in WOODY:
        rub = ease((k + .5 * layers(p * 70, seed + 5, 2) - .35) / .5)
        c = (1 + .28 * blot) * mix(1, lift * .80, rub * .55) - .35 * ease((layers(p * (90, 90, 90), seed + 3, 2) - .5) / .2)
    else:
        rub = ease((k + .5 * layers(p * 90, seed + 5, 2) - .30) / .6)
        c = (1 + .22 * blot) * mix(1, lift * .7, rub * (.35 if lift > 1 else 0))
    if deep is not None:
        c = c * (1 - .55 * np.clip(deep, 0, 1))
    return np.clip(c, .05, None) / lift


def put(p, t, n, mat, shade, xf=None, weights=None):
    if xf is not None:
        m = np.array(xf)
        p = p @ m[:3, :3].T + m[:3, 3]
        n = n @ np.linalg.inv(m[:3, :3])
        n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        if np.linalg.det(m[:3, :3]) < 0:
            t = t[:, ::-1]
    parts.append((p, t, n, shade, mat, weights))


# --- Building blocks ---------------------------------------------------------

def filled(shape, s):
    """Triangles filling an outline, and its rim as pairs of corners."""
    lo, hi = shape.lo - s, shape.hi + s
    a, b = np.arange(lo[0], hi[0] + s, s), np.arange(lo[1], hi[1] + s, s)
    g = np.stack(np.meshgrid(a, b, indexing="ij"), -1).reshape(-1, 2)
    f = shape(g)
    i, j = np.meshgrid(np.arange(len(a) - 1), np.arange(len(b) - 1), indexing="ij")
    q, w = (i * len(b) + j).ravel(), len(b)
    odd = ((i + j) % 2).ravel().astype(bool)
    t = np.concatenate([np.stack([q, q + w, q + w + 1], 1)[~odd], np.stack([q, q + w + 1, q + 1], 1)[~odd], np.stack([q, q + w, q + 1], 1)[odd], np.stack([q + w, q + w + 1, q + 1], 1)[odd]])
    inside = f < 0
    k = inside[t].sum(1)
    out, new, count = [t[k == 3]], [g], len(g)
    keys, spots = [], []

    def cut(u, v):       # where the rim crosses from corner u, inside, to corner v
        keys.append(u * len(g) + v)
        return None
    one, two = t[k == 1], t[k == 2]
    one = np.stack([one[np.arange(len(one)), (inside[one].argmax(1) + d) % 3] for d in range(3)], 1) if len(one) else one
    two = np.stack([two[np.arange(len(two)), ((~inside[two]).argmax(1) + d) % 3] for d in range(3)], 1) if len(two) else two
    pairs = np.concatenate([one[:, [0, 1]], one[:, [0, 2]], two[:, [1, 0]], two[:, [2, 0]]])
    if len(pairs):
        code, back = np.unique(pairs[:, 0].astype(np.int64) * len(g) + pairs[:, 1], return_inverse=True)
        back = back.reshape(-1)
        u, v = code // len(g), code % len(g)
        r = np.clip(f[u] / (f[u] - f[v]), .02, 1)[:, None]
        new.append(g[u] * (1 - r) + g[v] * r)
        x = np.split(back + count, [len(one), 2 * len(one), 2 * len(one) + len(two)])
        out += [np.stack([one[:, 0], x[0], x[1]], 1), np.stack([two[:, 1], two[:, 2], x[3]], 1), np.stack([two[:, 1], x[3], x[2]], 1)]
    p, t = np.concatenate(new), np.concatenate(out)
    used, t = np.unique(t, return_inverse=True)
    p, t = p[used], t.reshape(-1, 3)
    e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    code = np.minimum(e[:, 0], e[:, 1]).astype(np.int64) * len(p) + np.maximum(e[:, 0], e[:, 1])
    _, first, times = np.unique(code, return_index=True, return_counts=True)
    return p, t, e[first[times == 1]]


def plate(shape, half, mat, r=.002, x=0.0, marks=(), bump=None, xf=None, step=None, wear=1.0, tone=None, holes=None):
    """An outline given thickness. half: half as thick as it is, or a function of place. r: how round its edges are;
    make it large for a stock or a grip. marks: (outline, how deep, which side: 1, -1 or 0 for both[, softness]),
    where less than nothing stands proud. bump(points, side): any other relief. tone(points, side): shading.
    holes: outlines cut right through, with just their rims taken off."""
    size = shape.hi - shape.lo
    s = step or float(np.clip(max(size.min() / 55, math.sqrt(size[0] * size[1] / 12000)), .0004, STEP))
    whole = shape
    if holes:
        shape = shape - holes
    p, t, rim = filled(shape, s)
    thick = half if callable(half) else lambda q: np.full(len(q), float(half))

    def high(q, side, d=None):
        d = np.maximum(-whole(q), 0) if d is None else d
        h = thick(q)
        rr = np.minimum(r, h * .96)
        h = h - (rr - np.sqrt(np.maximum(rr * rr - (rr - np.minimum(d, rr)) ** 2, 0)))
        deep = np.zeros(len(q))
        if holes:
            h = h - .0010 * (1 - np.sqrt(np.clip(1 - (1 - np.clip(holes(q) / .0010, 0, 1)) ** 2, 0, 1)))
        for m in marks:
            if m[2] in (0, side):
                soft = max(m[3] if len(m) > 3 else min(.0007, abs(m[1])), 1.4 * s)
                near = np.all((q > m[0].lo - soft) & (q < m[0].hi + soft), axis=1)
                if near.any():
                    k = ease(.5 - m[0](q[near]) / soft)
                    h[near] -= m[1] * k
                    deep[near] = np.maximum(deep[near], k * np.clip(m[1] / .002, 0, 1))
        if bump:
            h = h + bump(q, side) * ease(d / max(r, .0008))
        return h, deep
    e = s * .15
    flat = np.stack([shape(p + (e, 0)) - shape(p - (e, 0)), shape(p + (0, e)) - shape(p - (0, e))], 1)
    flat /= np.maximum(np.linalg.norm(flat, axis=1), 1e-12)[:, None]
    ring = np.unique(rim)
    ps, ns, deeps, edges, heights = [], [], [], [], []
    for side in (1, -1):
        h, deep = high(p, side)
        dy = (high(p + (e, 0), side)[0] - high(p - (e, 0), side)[0]) / (2 * e)
        dz = (high(p + (0, e), side)[0] - high(p - (0, e), side)[0]) / (2 * e)
        n = np.stack([np.full(len(p), side), -dy, -dz], 1)
        n /= np.linalg.norm(n, axis=1)[:, None]
        n[ring] = np.concatenate([np.zeros((len(ring), 1)), flat[ring]], 1)
        ps.append(np.column_stack([x + side * h, p])), ns.append(n), deeps.append(deep), heights.append(h)
        edges.append(4 * n[:, 0] ** 2 * (1 - n[:, 0] ** 2) * (1 if r < .006 else .45))
    count = len(p)
    tris = [t, t[:, ::-1] + count]
    rows = max(1, round(float(np.median(heights[0][ring])) * 2 / (s * 3)))
    spot = np.full(count, -1)
    spot[ring] = np.arange(len(ring))
    level = [ring] + [2 * count + (k - 1) * len(ring) + np.arange(len(ring)) for k in range(1, rows)] + [ring + count]
    for k in range(1, rows):
        w = k / rows
        ps.append(ps[0][ring] * (1 - w) + ps[1][ring] * w), ns.append(ns[0][ring]), deeps.append(np.zeros(len(ring))), edges.append(np.zeros(len(ring)))
    i, j = spot[rim[:, 0]], spot[rim[:, 1]]
    for a, b in zip(level, level[1:]):
        tris += [np.stack([a[j], a[i], b[i]], 1), np.stack([a[j], b[i], b[j]], 1)]
    q, n = np.concatenate(ps), np.concatenate(ns)
    c = shaded(mat, q, np.concatenate(edges), np.concatenate(deeps), wear)
    if tone:
        c = c * np.concatenate([tone(p, 1), tone(p, -1)] + [np.ones(len(ring))] * (rows - 1))
    put(q, np.concatenate(tris), n, mat, c, xf)


def ends(k, n, at, flip):
    i = np.arange(n)
    return np.stack([k + i, k + (i + 1) % n, np.full(n, at)], 1)[:, ::-1 if flip else 1]


def rings(p, n):
    """Triangles between rows of n corners."""
    i, k = np.meshgrid(np.arange(len(p) // n - 1), np.arange(n), indexing="ij")
    a, b = (i * n + k).ravel(), (i * n + (k + 1) % n).ravel()
    return np.concatenate([np.stack([a, b, b + n], 1), np.stack([a, b + n, a + n], 1)])


def turned(prof, at, along, mat, detail=None, sides=None, soft=.0005, wear=1.0, xf=None, tone=None):
    """Turned on a lathe. prof: (how far along, how thick) from one end to the other; `detail`(along, angle) adds to it."""
    prof = [np.array(q, float) for q in prof]
    if prof[0][1] > 0:
        prof.insert(0, np.array([prof[0][0], 0.0]))
    if prof[-1][1] > 0:
        prof.append(np.array([prof[-1][0], 0.0]))
    pts, edge = [prof[0]], [0]
    gap = STEP * (1.1 if detail else 3)
    for a, b, c in zip(prof, prof[1:], prof[2:]):
        la, lc = max(np.linalg.norm(a - b), 1e-9), max(np.linalg.norm(c - b), 1e-9)
        e = min(soft, la * .4, lc * .4)
        u, v = b + (a - b) / la * e, b + (c - b) / lc * e
        sharp = 1 - abs(float((b - a) @ (c - b)) / (la * lc)) ** 2
        pts += [u, (u + v) / 4 + b / 2, v]
        edge += [.35 * sharp, sharp, .35 * sharp]
    pts.append(prof[-1]), edge.append(0)
    fine, rub = [pts[0]], [0]
    for a, b, ea, eb in zip(pts, pts[1:], edge, edge[1:]):
        k = max(1, round(np.linalg.norm(b - a) / gap))
        fine += [a + (b - a) * i / k for i in range(1, k + 1)]
        rub += [(ea if i == 0 else 0) if i < k else eb for i in range(1, k + 1)]
    w = np.array(fine)
    wide = w[:, 1].max()
    n = sides or int(np.clip(math.tau * wide / (STEP * 1.3), 16, 128))
    th = np.linspace(0, math.tau, n, endpoint=False)
    r = np.repeat(w[:, 1:], n, 1)
    deep = np.zeros_like(r)
    if detail:
        d = detail(np.repeat(w[:, :1], n, 1), np.repeat(th[None], len(w), 0)) * (r > .0004)
        r, deep = np.maximum(r + d, 0), np.clip(-d / .0015, 0, 1)
    axis = Vector(along).normalized()
    turn = np.array(axis.to_track_quat('Z', 'Y').to_matrix())
    keep = slice(1, len(w) - 1)
    ring = np.stack([np.cos(th) * r[keep], np.sin(th) * r[keep], np.repeat(w[keep, :1], n, 1)], -1).reshape(-1, 3)
    p = np.concatenate([ring, [[0, 0, w[0, 0]], [0, 0, w[-1, 0]]]])
    m = len(ring)
    t = np.concatenate([rings(ring, n), ends(0, n, m, True), ends(m - n, n, m + 1, False)])
    nrm = facing(p, t)
    p, nrm = p @ turn.T + np.array(at, float), nrm @ turn.T
    e = np.concatenate([np.repeat(np.array(rub)[keep], n), [0, 0]])
    c = shaded(mat, p, e, np.concatenate([deep[keep].ravel(), [0, 0]]), wear)
    if tone:
        c = c * np.concatenate([tone(np.repeat(w[keep, :1], n, 1), np.repeat(th[None], len(w) - 2, 0)).ravel(), [1, 1]])
    put(p, t, nrm, mat, c, xf)


def sweep(line, radii, mat, sides=16, out=None, detail=None, weights=None, flat=None, wear=1.0, edge=None, xf=None, tone=None):
    """A bar along a line of points. out: which way angle 0 faces, at each. detail(along, angle) adds to its thickness.
    flat: (half width, half thickness, squareness) for a strap, the width running along angle 90."""
    line = np.array([tuple(q) for q in line], float)
    radii = np.broadcast_to(np.array(radii, float), (len(line),))
    way = np.gradient(line, axis=0)
    way /= np.maximum(np.linalg.norm(way, axis=1), 1e-12)[:, None]
    if out is None:
        x = np.array(Vector(way[0]).orthogonal().normalized())
        xs = []
        for d in way:
            x = x - d * x.dot(d)
            x /= np.linalg.norm(x)
            xs.append(x)
        xs = np.array(xs)
    else:
        xs = np.broadcast_to(np.array(out, float), line.shape)
        xs = xs - way * (xs * way).sum(1)[:, None]
        xs = xs / np.maximum(np.linalg.norm(xs, axis=1), 1e-9)[:, None]
    ys = np.cross(way, xs)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    th = np.linspace(0, math.tau, sides, endpoint=False)
    S, H = np.repeat(s[:, None], sides, 1), np.repeat(th[None], len(line), 0)
    r = np.repeat(radii[:, None], sides, 1)
    if flat:
        w, h, sq = flat
        r = r * ((np.abs(np.cos(H)) / h) ** sq + (np.abs(np.sin(H)) / w) ** sq) ** (-1 / sq)
        edge = (lambda S, H: ease((np.hypot(np.cos(H) / h, np.sin(H) / w) * r * .72 - .86) / .15)) if edge is None else edge
    deep = np.zeros_like(r)
    if detail:
        d = detail(S, H)
        r, deep = np.maximum(r + d, 1e-5), np.clip(-d / .0015, 0, 1)
    p = (line[:, None] + (xs[:, None] * np.cos(H)[..., None] + ys[:, None] * np.sin(H)[..., None]) * r[..., None]).reshape(-1, 3)
    m = len(p)
    t = np.concatenate([rings(p, sides), ends(0, sides, m, True), ends(m - sides, sides, m + 1, False)])
    p = np.concatenate([p, line[[0, -1]]])
    e = np.zeros(len(p))
    if edge:
        e[:m] = edge(S, H).ravel()
    c = shaded(mat, p, e, np.concatenate([deep.ravel(), [0, 0]]), wear)
    if tone:
        c[:m] *= tone(S, H).ravel()
    if weights is not None:
        weights = [w for w in weights for _ in range(sides)] + [weights[0], weights[-1]]
    put(p, t, facing(p, t), mat, c, xf, weights)


def bend(pts, gap=None):
    """A smooth line through some points."""
    pts = np.array([tuple(q) for q in pts], float)
    ext = np.concatenate([[2 * pts[0] - pts[1]], pts, [2 * pts[-1] - pts[-2]]])
    out = []
    for i in range(len(pts) - 1):
        a, b, c, d = ext[i:i + 4]
        k = max(2, round(np.linalg.norm(c - b) / (gap or STEP * 1.5)))
        for f in np.arange(k) / k:
            out.append(.5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (3 * b - a - 3 * c + d) * f ** 3))
    return np.array(out + [pts[-1]])


def turn(rx=0, ry=0, rz=0):
    return Matrix.Rotation(math.radians(rz), 4, 'Z') @ Matrix.Rotation(math.radians(ry), 4, 'Y') @ Matrix.Rotation(math.radians(rx), 4, 'X')


def block(x, y, z, mat, bevel=.002, rot=(0, 0, 0), step=None, wear=1.0, warp=None):
    """A rounded box between (least, most) on each axis, turned about its middle."""
    s = step or STEP * 1.6
    size = np.array([x[1] - x[0], y[1] - y[0], z[1] - z[0]])
    mid = Vector(((x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2))
    r = min(bevel, size.min() * .49)
    ax = []
    for d in size:
        h, k = d / 2, max(1, round((d - 2 * r) / s))
        b = max(3, min(8, round(r / s) + 2))
        c = r * (1 - np.cos(np.linspace(0, math.pi / 2, b)))
        ax.append(np.concatenate([-h + c, np.linspace(-h + r, h - r, k + 1)[1:-1], (h - c)[::-1]]))
    ps, ts, count = [], [], 0
    for k in range(3):
        i, j = (k + 1) % 3, (k + 2) % 3
        u, v = np.meshgrid(ax[i], ax[j], indexing="ij")
        a, b = u.shape
        gx, gy = np.meshgrid(np.arange(a - 1), np.arange(b - 1), indexing="ij")
        q = (gx * b + gy).ravel()
        for side in (-1, 1):
            p = np.zeros((a * b, 3))
            p[:, i], p[:, j], p[:, k] = u.ravel(), v.ravel(), side * size[k] / 2
            t = np.concatenate([np.stack([q, q + b, q + b + 1], 1), np.stack([q, q + b + 1, q + 1], 1)])
            ps.append(p), ts.append((t if side > 0 else t[:, ::-1]) + count)
            count += a * b
    p, t = np.concatenate(ps), np.concatenate(ts)
    _, first, same = np.unique(np.round(p * 1e7).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    p, t = p[first], same.reshape(-1)[t]
    core = np.clip(p, -(size / 2 - r), size / 2 - r)
    n = p - core
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    p = core + n * r
    e = np.clip((1 - np.abs(n).max(1)) * 5, 0, 1)
    if warp:
        p = warp(p)
        n = facing(p, t)
    put(p, t, n, mat, shaded(mat, p + np.array(mid), e, None, wear), Matrix.Translation(mid) @ turn(*rot))


def lump(at, r, mat, scale=(1, 1, 1), detail=None, n=None, xf=None, wear=1.0, tone=None):
    """A ball. detail(directions) changes how far out each one is, times the radius."""
    n = n or int(np.clip(r / STEP, 6, 40))
    from build_rocks import ball
    d, t = ball(n)
    k = np.ones(len(d)) if detail is None else detail(d)
    p = d * k[:, None] * r * np.array(scale) + np.array(at)
    c = shaded(mat, p, np.zeros(len(p)), np.clip((1 - k) * 4, 0, 1) if detail else None, wear)
    put(p, t, facing(p, t), mat, c * (tone(d) if tone else 1), xf)


def melt(since, mat, size=.0022, rounds=6, relief=None, weights=None, tone=None):
    """Run everything added after `since` parts together into one skin. relief(points, normals) raises it."""
    global parts
    old = parts[since:]
    del parts[since:]
    v, t, at = [], [], 0
    for q in old:
        v.append(q[0]), t.append(q[1] + at)
        at += len(q[0])
    ob = made("melt", np.concatenate(v), np.concatenate(t))
    bpy.context.view_layer.objects.active = ob
    m = ob.modifiers.new("r", 'REMESH')
    m.mode, m.voxel_size = 'VOXEL', size
    bpy.ops.object.modifier_apply(modifier="r")
    m = ob.modifiers.new("s", 'SMOOTH')
    m.factor, m.iterations = .5, rounds
    bpy.ops.object.modifier_apply(modifier="s")
    m = ob.modifiers.new("t", 'TRIANGULATE')
    bpy.ops.object.modifier_apply(modifier="t")
    p, t = read(ob)
    bpy.data.objects.remove(ob)
    n = facing(p, t)
    deep = None
    if relief is not None:
        h = relief(p, n)
        p, deep = p + n * h[:, None], np.clip(-h / .0012, 0, 1)
        n = facing(p, t)
    c = shaded(mat, p, np.zeros(len(p)), deep)
    put(p, t, n, mat, c * (tone(p, n) if tone else 1), None, None if weights is None else [weights] * len(p))


# --- Finishing ---------------------------------------------------------------

def made(name, p, t):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(p))
    me.vertices.foreach_set("co", np.asarray(p, np.float32).ravel())
    me.loops.add(len(t) * 3)
    me.loops.foreach_set("vertex_index", np.asarray(t, np.int32).ravel())
    me.polygons.add(len(t))
    me.polygons.foreach_set("loop_start", np.arange(len(t), dtype=np.int32) * 3)
    me.polygons.foreach_set("use_smooth", np.ones(len(t), bool))
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def read(ob):
    me = ob.data
    p, t = np.empty(len(me.vertices) * 3, np.float32), np.empty(len(me.loops), np.int32)
    me.vertices.foreach_get("co", p)
    me.loops.foreach_get("vertex_index", t)
    return p.reshape(-1, 3).astype(float), t.reshape(-1, 3)


def stuff(name, palette):
    if name not in mats:
        from build_guns import srgb, material
        if name == "dot":
            return material(name)
        m = bpy.data.materials.new(name)
        h, metal, rough = palette[name]
        c = np.array([srgb(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)])
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*np.minimum(c * LIFT.get(name, 1), 1), 1)
        b.inputs["Metallic"].default_value, b.inputs["Roughness"].default_value = metal, rough
        mats[name] = m
    return mats[name]


def done(model):
    """Let go of the names, so the next model's materials don't get numbered."""
    for n, m in mats.items():
        m.name = model + "_" + n
    mats.clear()


def close(name, wanted, palette, reach=.03, rays=14, dark=.75):
    """Make an object of everything since begin(), with about `wanted` triangles. reach: how far off a neighbour still shades it."""
    p, t, n, c, m, w, at, names = [], [], [], [], [], [], 0, []
    for q, tri, nrm, shade, mat, weights in parts:
        if mat not in names:
            names.append(mat)
        p.append(q), t.append(tri + at), n.append(nrm), c.append(shade), m.append(np.full(len(tri), names.index(mat)))
        w += weights if weights is not None else [None] * len(q)
        at += len(q)
    p, t, n, c, m = (np.concatenate(k) for k in (p, t, n, c, m))
    parts.clear()
    a, b, d = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
    keep = np.linalg.norm(np.cross(b - a, d - a), axis=1) > 1e-12
    t, m = t[keep], m[keep]
    ob = made(name, p, t)
    me = ob.data
    me.polygons.foreach_set("material_index", m.astype(np.int32))
    for k in names:
        me.materials.append(stuff(k, palette))
    way = me.attributes.new("way", 'FLOAT_VECTOR', 'POINT')
    way.data.foreach_set("vector", n.astype(np.float32).ravel())
    col = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
    col.data.foreach_set("color", np.column_stack([c, c, c, np.ones(len(c))]).astype(np.float32).ravel())
    if any(k is not None for k in w):
        groups = {}
        for i, k in enumerate(w):
            for bone, much in (k or {"hand": 1}).items():
                if much > .001:
                    if bone not in groups:
                        groups[bone] = ob.vertex_groups.new(name=bone)
                    groups[bone].add([i], much, 'REPLACE')
    begun = len(t)
    if begun > wanted:
        bpy.context.view_layer.objects.active = ob
        d = ob.modifiers.new("thin", 'DECIMATE')
        d.ratio = wanted / begun
        bpy.ops.object.modifier_apply(modifier="thin")
    me = ob.data
    p, t = read(ob)
    n = np.empty(len(p) * 3, np.float32)
    me.attributes["way"].data.foreach_get("vector", n)
    n = n.reshape(-1, 3)
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
    # Dirt and shade where parts meet.
    tree = BVHTree.FromPolygons(p.tolist(), t.tolist())
    spin = np.random.default_rng(3).normal(size=(rays, 3))
    spin /= np.linalg.norm(spin, axis=1)[:, None]
    shut = np.zeros(len(p))
    for i, (q, k) in enumerate(zip(p, n)):
        start = Vector(q + k * .0004)
        for d in spin:
            d = d + k * 1.05
            hit = tree.ray_cast(start, Vector(d).normalized(), reach)
            if hit[3] is not None:
                shut[i] += 1 - .7 * hit[3] / reach
    colour = np.empty(len(p) * 4, np.float32)
    me.color_attributes["Col"].data.foreach_get("color", colour)
    colour = colour.reshape(-1, 4)
    colour[:, :3] = np.clip(colour[:, :3] * (1 - dark * shut / rays)[:, None], 0, 1)
    me.color_attributes["Col"].data.foreach_set("color", colour.ravel())
    me.color_attributes.active_color = me.color_attributes["Col"]
    me.attributes.remove(me.attributes["way"])
    me.normals_split_custom_set_from_vertices(n.tolist())
    print("   %s: %d thinned to %d" % (name, begun, len(t)))
    return ob
