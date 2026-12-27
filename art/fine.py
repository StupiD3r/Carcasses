"""High-detail versions of the pieces things are put together from: boards, rods, ropes, sacks, sheets.

They take the same arguments as the plain ones in pieces.py, so a model keeps its layout, and wear
only ever cuts inwards, so it keeps its size and nothing pokes through what's painted on it. STEP is how far
apart the corners are; tuned() picks it to reach a number of triangles.
"""
import bpy, math, random
import numpy as np
from mathutils import Vector, Matrix, noise
import pieces as L
from pieces import g
from build_island import Shape, col, mix, rnd, worn, material, MOSS
from build_rocks import lattice, layers, cracks, ball, facing, Hewn, rock_paint

WOOD = {"8A7252", "5F4C37", "65503A", "4A3B2C"}
BARE = {"5B5A55", "33343A", "7A3F30"}
SOFT = {"93805A", "7A6C4C", "9A875C", "565B43", "6B6350"}
STONY = set()
STEP, TOTAL, DRY = .01, 0, False

# What a piece is made of goes out in the colours' fourth number, for surfaces.py to read and wipe.
KINDS = {"plain": 0, "bark": 1, "wood": 2, "stone": 3, "metal": 4, "cloth": 5, "skin": 6, "leather": 7, "ground": 8}


class Fine(Shape):
    """Collects pieces. `painted` is what lies under a painted colour: "wood" or "metal"."""
    def __init__(self, painted="metal"):
        super().__init__()
        self.painted, self.parts, self.marks = painted, [], 0
        self.mottle = .07            # how blotchy its colours are
        self.simple = False          # for things made of very many thin bars: boards get far fewer corners

    def mark(self):
        """A number for the next piece's wear. Kept off the shared dice, so layouts don't move."""
        self.marks += 1
        return self.marks * 101 + 7

    def under(self, c):
        return "wood" if c in WOOD else "metal" if c in BARE else "cloth" if c in SOFT else "stone" if c in STONY else self.painted

    def mesh(self, p, t, paint, tone=None, bare=None, mat="solid", kind="metal", n=None):
        """paint: a function of place and direction, or a colour for each corner. tone: a shade for each corner. bare: (colour, how much of it shows through) where paint is gone."""
        global TOTAL
        TOTAL += len(t)
        if DRY:
            return
        n = facing(p, t) if n is None else n
        c = paint if isinstance(paint, np.ndarray) else np.array([paint(Vector(a), Vector(b)) for a, b in zip(p.tolist(), n.tolist())], float).reshape(-1, 3)
        if bare is not None:
            k = np.clip(bare[1], 0, 1)[:, None]
            c = c * (1 - k) + np.array(col(bare[0])) * k
        c *= 1 + self.mottle * layers(p * 9, 77, 2)[:, None]
        if tone is not None:
            c *= tone[:, None]
        self.parts.append((p, n, np.concatenate([np.clip(c, 0, 1), np.full((len(c), 1), (KINDS[kind] + 1) / 20)], 1), t, mat))

    def build(self, name):
        rest = (np.array(self.v, float).reshape(-1, 3), np.array(self.n, float).reshape(-1, 3), np.concatenate([np.array(self.c, float).reshape(-1, 3), np.full((len(self.c), 1), (KINDS[self.painted] + 1) / 20)], 1))
        ps, ns, cs, loops, sizes, slots, mats, at = [rest[0]], [rest[1]], [rest[2]], [], [], [], list(self.mats), len(rest[0])
        for f, m in zip(self.f, self.m):
            loops.append(np.array(f)), sizes.append(np.array([len(f)])), slots.append(np.array([m]))
        for p, n, c, t, mat in self.parts:
            if mat not in mats:
                mats.append(mat)
            ps.append(p), ns.append(n), cs.append(c)
            loops.append((t + at).ravel()), sizes.append(np.full(len(t), 3)), slots.append(np.full(len(t), mats.index(mat)))
            at += len(p)
        me = bpy.data.meshes.new(name)
        if loops:
            p, n, c, loops, sizes, slots = (np.concatenate(x) for x in (ps, ns, cs, loops, sizes, slots))
            me.vertices.add(len(p))
            me.vertices.foreach_set("co", p.astype(np.float32).ravel())
            me.loops.add(len(loops))
            me.loops.foreach_set("vertex_index", loops.astype(np.int32))
            me.polygons.add(len(sizes))
            me.polygons.foreach_set("loop_start", (np.cumsum(sizes) - sizes).astype(np.int32))
            me.polygons.foreach_set("material_index", slots.astype(np.int32))
            me.polygons.foreach_set("use_smooth", np.ones(len(sizes), bool))
            for m in mats:
                me.materials.append(material(m))
            a = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
            a.data.foreach_set("color", np.clip(c, 0, 1).astype(np.float32).ravel())
            me.color_attributes.active_color = a
            me.update()
            me.normals_split_custom_set_from_vertices(n)
        o = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(o)
        return o


def tuned(make, target):
    """Try it for size, then build it with corners spaced to come out near `target` triangles."""
    global STEP, TOTAL, DRY
    STEP, DRY = .010, True
    for _ in range(3):
        TOTAL = 0
        for o in make():
            bpy.data.objects.remove(o)
        STEP = min(.09, max(.0022, STEP * math.sqrt(TOTAL / target)))
    DRY, TOTAL = False, 0
    return make()


# --- Wear ------------------------------------------------------------------

def carve(kind, q, seed, deep, edge):
    """How far in the surface goes at each corner, its shade, and where paint is gone.
    q runs along the grain in its third column. edge is 1 on corners and rims."""
    if kind == "wood":
        ribs = layers(q * (26, 26, .9), seed, 2)
        split = np.exp(-(lattice(q * (8, 8, .6), seed + 3) / .035) ** 2) * np.clip(lattice(q * (2, 2, 1.3), seed + 4) * 3 - .1, 0, 1)
        nick = edge * np.clip(layers(q * (3, 3, 9), seed + 5, 2) - .12, 0, 1)
        into = deep * (.35 + .35 * np.clip(ribs, -1, 1) + 1.6 * split + 2.6 * nick)
        gone = np.clip(edge * 1.1 * (layers(q * 7, seed + 6, 2) + .28), 0, 1) + np.clip((layers(q * (9, 9, 1.6), seed + 7, 2) - .55) * 4, 0, 1)
        return into, 1 - .22 * np.clip(ribs, -1, 1) - .55 * split, gone
    if kind == "metal":
        dent = np.clip(layers(q * 4.5, seed, 2) - .30, 0, 1)
        gone = np.clip(edge * 1.2 * (layers(q * 11, seed + 1, 2) + .15), 0, 1) + np.clip((layers(q * 8, seed + 2, 3) - .62) * 5, 0, 1)
        return deep * 1.4 * dent, 1 - .15 * dent, gone
    if kind == "stone":
        chip = edge * np.clip(layers(q * 5, seed, 3) + .05, 0, 1)
        pit = np.clip(layers(q * 13, seed + 1, 2) - .38, 0, 1)
        split = np.exp(-(cracks(q * 1.1 + .1 * layers(q * 6, seed + 2, 2)[:, None], seed + 3) / .012) ** 2) * np.clip(lattice(q * .9, seed + 4) * 3 - .3, 0, 1)
        return deep * (.4 + 4 * chip + 1.5 * pit + 1.2 * split), 1 + .12 * chip - .5 * np.clip(pit * 2, 0, 1) - .45 * split, np.zeros(len(q))
    fold = layers(q * (9, 9, 5), seed, 3)
    return deep * (.8 + .8 * np.clip(fold, -1, 1)), 1 - .20 * np.clip(fold, -1, 1), np.zeros(len(q))


def showing(s, c, kind, gone):
    """What's under the paint. Bare things have nothing under them."""
    if c in WOOD or c in BARE or kind in ("cloth", "stone"):
        return None
    return ("7A6548" if kind == "wood" else "54382B"), gone * .75


# --- Pieces ----------------------------------------------------------------

def lines(size, gap, r):
    """Where the grid lines go along an edge: close together round the corners."""
    h = size / 2
    n = max(1, round((size - 2 * r) / gap))
    return np.concatenate([[-h, -h + .35 * r], np.linspace(-h + r, h - r, n + 1), [h - .35 * r, h]])


def slab(s, dims, frame, c, paint, bevel=0.0, kind=None, warp=None):
    """A board: dims along the three axes of `frame`, a 4x4 matrix. warp(points) bends the result."""
    kind = kind or s.under(c)
    dims = np.array(dims, float)
    seed, thin = s.mark(), dims.min()
    flat = thin < .009                                   # painted on
    r = min(max(bevel, .0045), thin * .32)
    along = int(dims.argmax())
    small = dims.max() < .075
    gaps = [9.0 if small else STEP * (5 if kind == "wood" and i == along else 1 if kind == "wood" else 1.9) for i in range(3)]
    if s.simple:
        gaps[along] = max(STEP * 12, .5)
    if flat:
        gaps = [STEP * 2.5] * 3
    ax = [lines(d, k, r) for d, k in zip(dims, gaps)]
    if s.simple:
        ax = [np.delete(k, [1, len(k) - 2]) for k in ax]
    pts, tris, count = [], [], 0
    for k in range(3):
        i, j = (k + 1) % 3, (k + 2) % 3
        u, v = np.meshgrid(ax[i], ax[j], indexing="ij")
        a, b = u.shape
        x, y = np.meshgrid(np.arange(a - 1), np.arange(b - 1), indexing="ij")
        q = (x * b + y).ravel()
        for side in (-1, 1):
            p = np.zeros((a * b, 3))
            p[:, i], p[:, j], p[:, k] = u.ravel(), v.ravel(), side * dims[k] / 2
            t = np.concatenate([np.stack([q, q + b, q + b + 1], 1), np.stack([q, q + b + 1, q + 1], 1)])
            pts.append(p), tris.append((t if side > 0 else t[:, ::-1]) + count)
            count += a * b
    p, t = np.concatenate(pts), np.concatenate(tris)
    _, first, same = np.unique(np.round(p * 1e6).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    p, t = p[first], same.reshape(-1)[t]
    core = np.clip(p, -(dims / 2 - r), dims / 2 - r)
    d = p - core
    d /= np.linalg.norm(d, axis=1)[:, None]
    p = core + d * r
    order = [(along + 1) % 3, (along + 2) % 3, along]
    tone = bare = None
    if not flat and not DRY:
        edge = np.clip((1 - np.abs(d).max(1)) * 6, 0, 1)
        into, tone, gone = carve(kind, p[:, order] + seed % 13, seed, min(.0045, thin * .10), edge)
        p = p - d * np.minimum(into, thin * .22)[:, None]
        bare = showing(s, c, kind, gone)
    m = np.array(frame)
    p = p @ m[:3, :3].T + m[:3, 3]
    s.mesh(warp(p) if warp else p, t, paint, tone, bare, kind="metal" if flat else kind)


def box(s, size, at, c, rot=(0, 0, 0), bevel=.012, paint=None, kind=None):
    m = Matrix.Translation(g(at)) @ Matrix.Rotation(rot[1], 4, 'Z') @ Matrix.Rotation(-rot[2], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X')
    slab(s, (size[0], size[2], size[1]), m, c, paint or worn(c), bevel, kind)


def plate(s, a, b, wide, w, t, c, paint=None):
    a, b, u = g(a), g(b), g(wide)
    d = (b - a).normalized()
    u = (u - d * u.dot(d)).normalized()
    slab(s, (w, t, (b - a).length), Matrix.Translation((a + b) / 2) @ Matrix((u, d.cross(u), d)).transposed().to_4x4(), c, paint or worn(c))


def skin(rows, sides, closed=True):
    """Triangles between rings of corners."""
    i, k = np.meshgrid(np.arange(rows - 1), np.arange(sides if closed else sides - 1), indexing="ij")
    a, b = (i * sides + k).ravel(), (i * sides + (k + 1) % sides).ravel()
    return np.concatenate([np.stack([a, b, b + sides], 1), np.stack([a, b + sides, a + sides], 1)])


def sweep(s, pts, radii, c, paint, sides, caps=True, kind=None):
    """A round bar along a path, bending smoothly. Thin ones the colour of rope are laid from three strands."""
    kind = kind or s.under(c)
    pts = np.array([g(p) for p in pts], float)
    radii = np.array(radii, float)
    seed, big = s.mark(), radii.max()
    rope = kind == "cloth" and big < .024
    length = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    at = np.concatenate([[0], np.cumsum(length)])
    bent = len(pts) > 2
    gap = max(big * .8, STEP * .8) if rope else min(STEP * (4 if kind == "wood" else 7 if not bent else 2.5), .2)
    if bent:
        gap = min(gap, big * 1.5)
    rows = max(2, round(at[-1] / gap) + 1)
    sides = 9 if rope else int(np.clip(math.tau * big / (STEP * 1.3), max(6, sides), 72))
    w = np.linspace(0, at[-1], rows)
    if caps:                                             # closed off, with the rim worn round
        e = min(big * .22, at[-1] * .1, .012)
        w = np.unique(np.concatenate([[0, e * .3], np.clip(w, e, at[-1] - e), [at[-1] - e * .3, at[-1]]]))
    seg = np.clip(np.searchsorted(at, w, side="right") - 1, 0, len(length) - 1)
    f = ((w - at[seg]) / length[seg])[:, None]
    ext = np.concatenate([[2 * pts[0] - pts[1]], pts, [2 * pts[-1] - pts[-2]]])
    p0, p1, p2, p3 = (ext[seg + k] for k in range(4))
    mid = .5 * (2 * p1 + (p2 - p0) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f ** 2 + (3 * p1 - p0 - 3 * p2 + p3) * f ** 3)
    r = np.interp(w, at, radii)
    way = np.gradient(mid, axis=0)
    way /= np.linalg.norm(way, axis=1)[:, None]
    x = np.array(Vector(way[0]).orthogonal().normalized())
    xs = []
    for d in way:                                        # carried along without twisting
        x = x - d * x.dot(d)
        x /= np.linalg.norm(x)
        xs.append(x)
    xs = np.array(xs)
    ys = np.cross(way, xs)
    th = np.linspace(0, math.tau, sides, endpoint=False)
    ring = xs[:, None] * np.cos(th)[None, :, None] + ys[:, None] * np.sin(th)[None, :, None]
    rr = np.repeat(r[:, None], sides, 1)
    if caps:
        rr *= np.where(np.minimum(w, at[-1] - w) < e * .1, 1 - e / big, np.where(np.minimum(w, at[-1] - w) < e * .5, 1 - .3 * e / big, 1))[:, None]
    local = np.stack([np.cos(th)[None] * rr, np.sin(th)[None] * rr, np.repeat(w[:, None], sides, 1)], -1).reshape(-1, 3)
    tone = bare = None
    if rope:
        lay = np.abs(np.cos(1.5 * th[None] + w[:, None] * math.pi / (gap * 6)))
        rr = rr * (.80 + .26 * lay)
        tone = (.62 + .45 * lay).ravel()
    elif not DRY and big > .012:
        rim = np.repeat((np.minimum(w, at[-1] - w) < .012)[:, None], sides, 1).ravel() * (1.0 if caps else 0)
        into, tone, gone = carve(kind, local + seed % 13, seed, min(.007, big * .10), rim)
        rr = rr - into.reshape(rr.shape)
        bare = showing(s, c, kind, gone)
    p = (mid[:, None] + ring * rr[..., None]).reshape(-1, 3)
    t = skin(len(w), sides)
    if caps:
        n = len(p)
        p = np.concatenate([p, mid[[0, -1]]])
        k = np.arange(sides)
        t = np.concatenate([t, np.stack([(k + 1) % sides, k, np.full(sides, n)], 1), np.stack([n - sides + k, n - sides + (k + 1) % sides, np.full(sides, n + 1)], 1)])
        if tone is not None:
            tone = np.concatenate([tone, [.9, .9]])
        if bare is not None:
            bare = (bare[0], np.concatenate([bare[1], [0, 0]]))
    s.mesh(p, t, paint, tone, bare, kind=kind)


def rod(s, a, b, r, c, r2=None, n=8, caps=True, paint=None):
    sweep(s, [a, b], [r, r if r2 is None else r2], c, paint or worn(c), n, caps)


def pipe(s, pts, r, c, n=6):
    paint = [worn(c) for _ in pts[1:]][0]                # as many throws of the dice as the plain one
    sweep(s, pts, [r] * len(pts), c, paint, n, False)


def lathe(s, prof, at, facing_, paint, n=16, smooth=40, kind="metal", warp=None):
    """Spin a profile, its corners rounded off. warp(points) bends the result."""
    seed = s.mark()
    fold = {"cloth": .010, "glass": .030}.get(kind, .0035)
    pts = [Vector((r, z)) for r, z in prof]
    soft = [pts[0]]
    for a, b, d in zip(pts, pts[1:], pts[2:]):
        e = min(fold, (b - a).length * .45, (d - b).length * .45)
        p, q = b + (a - b).normalized() * e, b + (d - b).normalized() * e
        soft += [p, (p + q) / 4 + b / 2, q]
    soft.append(pts[-1])
    gap, fine = STEP * (1.6 if kind == "cloth" else 2.0), [soft[0]]
    for a, b in zip(soft, soft[1:]):
        k = max(1, round((b - a).length / gap))
        fine += [a.lerp(b, i / k) for i in range(1, k + 1)]
    prof = np.array(fine)
    wide = prof[:, 0].max()
    sides = int(np.clip(math.tau * wide / (STEP * 1.5), max(n, 12), 160))
    th = np.linspace(0, math.tau, sides, endpoint=False)
    r = np.maximum(prof[:, 0], 1e-4)[:, None]
    p = np.stack([np.cos(th)[None] * r, np.sin(th)[None] * r, np.repeat(prof[:, 1:], sides, 1)], -1).reshape(-1, 3)
    area = (prof[:-1, 0] * prof[1:, 1] - prof[1:, 0] * prof[:-1, 1]).sum()
    t = skin(len(prof), sides)
    if area < 0:
        t = t[:, ::-1]
    tone = None
    if not DRY:
        calm = 1 if kind != "metal" else min(1, .3 / wide)       # big smooth sheets show every dent
        into, tone, _ = carve("metal" if kind == "glass" else kind, p[:, [0, 1, 2]] * calm + seed % 13, seed, min(.006 if kind == "cloth" else .003, wide * .06), np.zeros(len(p)))
        out = p * (1, 1, 0)
        out /= np.maximum(np.linalg.norm(out, axis=1), 1e-6)[:, None]
        p = p - out * (into * np.clip(p[:, 0] ** 2 + p[:, 1] ** 2, 0, .0009) / .0009)[:, None]
    if warp:
        p = warp(p)
        if isinstance(p, tuple):     # it may shade them too
            p, shade = p
            tone = shade if tone is None else tone * shade
    m = np.array(Matrix.Translation(g(at)) @ g(facing_).to_track_quat('Z', 'Y').to_matrix().to_4x4())
    s.mesh(p @ m[:3, :3].T + m[:3, 3], t, paint, tone, kind="plain" if kind == "glass" else kind)


def bag(s, at, size, turn=0.0, c="93805A", tilt=0.0, seam=True):
    """A filled sack: plump, creased towards its ends, with a stitched seam round it and a tied ear."""
    cloth, mid, seed = worn(c, .15, .2), g(at).z, s.mark()
    area = 4 * math.pi * ((size[0] * size[2]) ** 1.6 / 3 + (size[0] * size[1]) ** 1.6 / 3 + (size[1] * size[2]) ** 1.6 / 3) ** (1 / 1.6)
    d, t = ball(int(np.clip(math.sqrt(area / (.43 * (STEP * 1.7) ** 2) / 20), 6, 60)))
    p = np.stack([np.copysign(np.abs(d[:, 0]) ** .62, d[:, 0]), np.copysign(np.abs(d[:, 1]) ** .72, d[:, 1]), np.copysign(np.abs(d[:, 2]) ** .78, d[:, 2])], 1)
    ends = np.abs(p[:, 0]) ** 3
    q = p * (size[0], size[2], size[1]) + np.array(at) * 3
    lumps = layers(q * 6, seed, 2)
    off = np.maximum(np.hypot(d[:, 1], d[:, 2]), 1e-6)
    pleat = lattice(np.stack([q[:, 0] * 3, d[:, 1] / off * 2.6, d[:, 2] / off * 2.6], 1), seed + 3) * np.clip(off / .4, 0, 1) ** 2
    crease = np.exp(-(lattice(q * (3.5, 9, 9), seed + 5) / .09) ** 2) * np.clip(.25 + lattice(q * 3, seed + 6), 0, 1)
    p = p * (1 - .045 * (1 + lumps) - .05 * ends * (1 + pleat) - .05 * crease)[:, None]
    ridge = np.exp(-(p[:, 2] / .045) ** 2) * (np.hypot(p[:, 0], p[:, 1]) > .5) if seam else np.zeros(len(p))
    p *= (1 + .035 * ridge)[:, None]
    stitch = ridge * (np.sin(np.arctan2(p[:, 1] * size[2], p[:, 0] * size[0]) * 70) > .2)
    p = p * (size[0], size[2], size[1])
    m = np.array(Matrix.Translation(g(at)) @ Matrix.Rotation(turn, 4, 'Z') @ Matrix.Rotation(tilt, 4, 'Y'))
    tone = 1 - .16 * np.clip(pleat, -1, 1) * ends - .38 * crease - .30 * stitch
    s.mesh(p @ m[:3, :3].T + m[:3, 3], t, lambda p, n: cloth(p, n) * (.74 + .32 * max(0, min(1, (p.z - mid) / size[1] * .5 + .5))), tone, kind="cloth")


def stone(s, at, size, c0="6F6D66", c1="4B4A46", points=13, moss=0.0):
    for _ in range(points * 4 + 1):                      # what the plain one throws
        rnd(0, 1)
    turn = rnd(0, 6)
    dice, seed = random.getstate(), s.mark()
    random.seed(seed)
    h = Hewn((size[0] * 1.05, size[2] * 1.05, size[1] * 1.05), 13)
    paint = rock_paint(c0, c1, "8C8981", moss)
    random.setstate(dice)
    way, t = ball(int(np.clip(math.sqrt(4 * math.pi * size[0] * size[2] / (.43 * (STEP * 1.6) ** 2) / 20), 6, 40)))
    p, deep = h.out(way)
    m = np.array(Matrix.Translation(g(at)) @ Matrix.Rotation(turn, 4, 'Z'))
    p = p @ m[:3, :3].T + m[:3, 3]
    if DRY:
        return s.mesh(p, t, None)
    colours = iter(paint(p, facing(p, t), deep))
    s.mesh(p, t, lambda *_: next(colours), kind="stone")


def canvas(s, corner, nx, ny, c, normal, dip=.10, holes=(), patches=(), seed=0):
    """A sheet through corner(u, v), sagging in the middle, hemmed, creased, and torn where the holes are."""
    c, off = col(c), Vector((seed * 3.1, 7, 1))
    normal = Vector(normal).normalized()
    n = np.array(g(normal))

    def sheet(u0, u1, v0, v1, lift, colour, torn):
        size = [(Vector(corner(*a)) - Vector(corner(*b))).length for a, b in (((u0, (v0 + v1) / 2), (u1, (v0 + v1) / 2)), (((u0 + u1) / 2, v0), ((u0 + u1) / 2, v1)))]
        a, b = (max(4, round(k / (STEP * 1.5))) + 1 for k in size)
        u, v = (k.ravel() for k in np.meshgrid(np.linspace(u0, u1, a), np.linspace(v0, v1, b), indexing="ij"))
        i, j = np.meshgrid(np.arange(a - 1), np.arange(b - 1), indexing="ij")
        q = (i * b + j).ravel()
        t = np.concatenate([np.stack([q, q + b, q + b + 1], 1), np.stack([q, q + b + 1, q + 1], 1)])
        if torn and holes and not DRY:
            ragged = .30 * layers(np.stack([u * nx * 2.2, v * ny * 2.2, np.full(len(u), seed)], 1), 5, 3)
            far = np.full(len(u), 9.0)
            for hi, hj in holes:
                far = np.minimum(far, np.hypot(u * nx - hi - .5, (v * ny - hj - .5) * .8) + ragged - .42)
            t = t[(far[t] > 0).any(1)]
            for k in range(3):                           # corners just inside slide out to the edge of the tear
                i, o = t[:, k], t[:, (k + 1) % 3]
                for i, o in ((i, o), (o, i)):
                    w = (far[i] <= 0) & (far[o] > 0)
                    i, o = i[w], o[w]
                    f = (far[i] / (far[i] - far[o]))
                    u[i], v[i], far[i] = u[i] + (u[o] - u[i]) * f, v[i] + (v[o] - v[i]) * f, 1e-9
            t = t[(far[t] > 0).all(1)]
        if DRY:
            return s.mesh(np.zeros((1, 3)), t, None)
        p = np.array([g(Vector(corner(x, y)) - normal * (dip * math.sin(math.pi * x) * math.sin(math.pi * y) + .03 * noise.noise(Vector((x * 4, y * 6, seed)) + off))) for x, y in zip(u.tolist(), v.tolist())])
        x, y = (u - u0) * size[0] / (u1 - u0), (v - v0) * size[1] / (v1 - v0)
        rim = np.minimum(np.minimum(x, size[0] - x), np.minimum(y, size[1] - y))
        flat = np.stack([x, y, np.full(len(x), seed * 1.7)], 1)
        pull = lattice(flat * (9, 2.0, 1), seed + 40) * np.exp(-y / .5) + lattice(flat * (2.0, 9, 1), seed + 41) * np.exp(-np.minimum(x, size[0] - x) / .4)
        crease = np.exp(-(lattice(flat * 2.2, seed + 42) / .05) ** 2) * np.clip(lattice(flat * 1.5, seed + 43) + .3, 0, 1)
        hem = np.exp(-((rim - .028) / .006) ** 2)
        p = p + n * (lift + .010 * layers(flat * 3.5, seed + 44, 3) + .013 * pull - .007 * crease - .004 * hem)[:, None]
        used = np.unique(t)                              # leave out corners the holes took
        back = np.full(len(p), -1)
        back[used] = np.arange(len(used))
        p, t, rim, x, y, crease = p[used], back[t], rim[used], x[used], y[used], crease[used]
        if (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) @ n).sum() < 0:
            t = t[:, ::-1]
        stitch = (np.abs(rim - .028) < STEP * .8) * (np.sin((x + y) * 160) > 0)
        tone = 1 - .10 * (rim < .028) - .25 * stitch - .16 * crease + .05 * lattice(np.stack([x, y, x], 1) * 5, seed + 45)

        def paint(at, _):
            k = noise.noise(Vector((at.x, at.z, -at.y)) * 1.5 + off)
            return mix(colour * (.88 + .34 * k) * (.66 + .34 * min(1, max(0, at.z) / .5)), col(MOSS), .25 * max(0, k))
        s.mesh(p, t, paint, tone, mat="leaf_still", kind="cloth")
    sheet(0, 1, 0, 1, 0, c, True)
    for i, j, colour in patches:
        sheet((i + .1) / nx, (i + .9) / nx, (j + .1) / ny, (j + .9) / ny, .016, col(colour), False)


def corrugated(s, wide, long, at, c, rot=(0, 0, 0), waves=12, amp=.03, paint=None):
    """Tin sheet, its ridges along `long`, bent about and eaten at the edges."""
    paint, seed = paint or L.rusty(c, .45, 1.1), s.mark()
    r = np.array(Matrix.Translation(g(at)) @ Matrix.Rotation(rot[1], 4, 'Z') @ Matrix.Rotation(-rot[2], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X'))
    a = int(np.clip(wide / (STEP * 1.1), waves * 8, waves * 24)) + 1
    b = max(6, round(long / (STEP * 4.5))) + 1
    x, y = (k.ravel() for k in np.meshgrid(np.linspace(-.5, .5, a), np.linspace(-.5, .5, b), indexing="ij"))
    p = np.stack([x * wide, y * long, -amp * np.cos((x + .5) * waves * math.tau)], 1)
    flat = p * (1, 1, 0) + seed % 17
    eaten = np.clip(layers(flat * 6, seed, 3), 0, 1) * .035
    ends = np.abs(y) > .499
    p[:, 1] -= np.sign(y) * eaten * ends
    p[:, 2] += .012 * layers(flat * 1.8, seed + 2, 2) - .012
    i, j = np.meshgrid(np.arange(a - 1), np.arange(b - 1), indexing="ij")
    q = (i * b + j).ravel()
    top = np.concatenate([np.stack([q, q + b, q + b + 1], 1), np.stack([q, q + b + 1, q + 1], 1)])
    n = a * b
    border = np.concatenate([np.arange(a) * b, (a - 1) * b + np.arange(1, b), np.arange(a - 2, -1, -1) * b + b - 1, np.arange(b - 2, 0, -1)])
    # The rim has corners of its own, so it isn't lit like the sunny top.
    e = len(border)
    i = np.arange(e)
    j = np.roll(i, -1)
    t = np.concatenate([top, top[:, ::-1] + n, 2 * n + np.stack([i, i + e, j + e], 1), 2 * n + np.stack([i, j + e, j], 1)])
    p = np.concatenate([p, p - (0, 0, .010), p[border], p[border] - (0, 0, .010)])
    spots = np.concatenate([flat, flat, flat[border], flat[border]])
    gone = np.clip((layers(spots * 3, seed + 4, 3) - .1) * 2.5, 0, 1) * .8
    tone = 1 + .12 * p[:, 2] / amp
    s.mesh(p @ r[:3, :3].T + r[:3, 3], t, paint, tone, ("54301F", gone))


def dish(s, r, at, facing_, c="A39C8B", n=20, ribs=0):
    """A bowl with a rolled rim, a feed on three arms and, if big, panels in front and ribs behind."""
    deep = r * .34
    curve = lambda k: deep * k * k
    ks = np.linspace(0, 1, 13)[1:]
    prof = [(0, 0)] + [(r * k, curve(k)) for k in ks] + [(r * 1.015, deep + .012), (r * 1.03, deep + .006), (r * 1.036, deep - .02), (r * 1.03, deep - .045), (r * 1.01, deep - .052)] + [(r * k, curve(k) - .05) for k in ks[::-1]] + [(0, -.05)]

    def seams(p):   # grooves between its panels
        k = np.hypot(p[:, 0], p[:, 1]) / r
        turn = np.arctan2(p[:, 1], p[:, 0]) / math.tau * ribs
        far = np.abs((turn + .5) % 1 - .5) / ribs * math.tau * k * r
        cut = np.maximum(np.exp(-(far / np.maximum(.012, k * r * .022)) ** 2) * (k > .15), np.exp(-((k - .55) * r / max(.012, STEP * 1.3)) ** 2)) * (k < .97)
        front = p[:, 2] > curve(k) - .025
        p[:, 2] -= .014 * cut * front
        return p, 1 - .35 * cut * front
    lathe(s, prof, at, facing_, L.rusty(c, .06, 1.4), n, 35, warp=seams if ribs else None)
    q = g(facing_).to_track_quat('Z', 'Y')
    back = lambda v: (lambda b: (b.x, b.z, -b.y))(g(at) + q @ Vector(v))   # local to the bowl -> game
    focus = (0, 0, r * .85)
    for k in range(3):
        a = math.tau * k / 3 + .5
        rod(s, back((math.cos(a) * r * .92, math.sin(a) * r * .92, curve(.92))), back(focus), .012 + r * .008, L.STEEL, n=8, caps=False)
    rod(s, back((0, 0, r * .72)), back((0, 0, r * .95)), r * .09, L.DARK, r * .05, 12)
    for k in range(ribs):
        a = math.tau * k / ribs
        c_, s_ = math.cos(a), math.sin(a)
        for k0, k1 in ((.08, .5), (.5, .97)):
            plate(s, back((c_ * r * k0, s_ * r * k0, curve(k0) - .13)), back((c_ * r * k1, s_ * r * k1, curve(k1) - .13)), facing_, .10, .03, L.STEEL)


def loft(s, sections, colour, n=20, square=2.6, sunk={}):
    """A smooth body through rounded sections (along, middle height, half width, half height).
    colour(i, turn) says what each of its n panels between two sections is; `sunk` ones sit that far in."""
    z, y, w, h = np.array(sections, float).T
    seed = s.mark()
    rows, part = [], []
    for i, (a, b) in enumerate(zip(z, z[1:])):
        k = max(2, round((b - a) / (STEP * 2)))
        rows += list(np.linspace(a, b, k, endpoint=False))
        part += [i] * k
    rows, part = np.array(rows + [z[-1]]), np.array(part)
    ease = [k * min(.16, .25 * (z[-1] - z[0]) / len(z)) for k in (-1, -.5, 0, .5, 1)]
    cy, cw, ch = (sum(np.interp(rows + d, z, k) for d in ease) / len(ease) for k in (y, w, h))
    # Rounded off at both ends.
    grow = np.concatenate([[.002, .45, .8, .96], np.ones(len(rows)), [.96, .8, .45, .002]])
    out = np.array([.30, .26, .16, .05])
    rows = np.concatenate([rows[0] - out * min(cw[0], ch[0]), rows, rows[-1] + out[::-1] * min(cw[-1], ch[-1])])
    cy, cw, ch = (np.concatenate([[k[0]] * 4, k, [k[-1]] * 4]) for k in (cy, cw, ch))
    part = np.concatenate([[0] * 4, part, [part[-1]] * 4])
    fine_ = max(1, round(math.tau * w.max() / n / (STEP * 2)))
    sides = n * fine_
    a = math.tau * (np.arange(sides) / fine_ + .5) / n
    ring = np.stack([np.copysign(np.abs(np.cos(a)) ** (2 / square), np.cos(a)), np.copysign(np.abs(np.sin(a)) ** (2 / square), np.sin(a))], 1)
    p = np.stack([ring[None, :, 0] * (cw * grow)[:, None], np.repeat(-rows[:, None], sides, 1), cy[:, None] + ring[None, :, 1] * (ch * grow)[:, None]], -1)
    t = skin(len(rows), sides)
    if DRY:
        return s.mesh(p.reshape(-1, 3), t, None)
    names = {}
    patch = np.array([[names.setdefault(colour(int(i), ((k // fine_ + 1) / n) % 1), len(names)) for k in range(sides)] for i in part])
    p = p.reshape(-1, 3)
    if (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) * (p[t].mean(1) - np.stack([0 * p[t[:, 0], 0], p[t[:, 0], 1], np.repeat(cy, sides)[t[:, 0]]], 1))).sum() < 0:
        t = t[:, ::-1]
    n0 = facing(p, t)
    of = np.concatenate([patch.ravel(), patch.ravel()])     # which panel each triangle belongs to
    whole = np.zeros((len(p), len(names)), bool)
    np.logical_or.at(whole, (t.ravel(), np.repeat(of, 3)), True)
    inner = whole.sum(1) == 1
    into = .004 * np.clip(layers(p * 3, seed, 3), 0, 1)
    edge = np.zeros(len(p))
    joint = np.isin(np.repeat(rows, sides), z[1:-1])         # seams between its plates
    into = into + .006 * joint
    for name, k in names.items():
        into = into + sunk.get(name, 0) * (inner & whole[:, k])
        edge = np.maximum(edge, (~inner & whole[:, k]) * (name in sunk))
    p = p - n0 * into[:, None]
    nn = facing(p, t)
    grime = layers(p * (2.2, 2.2, 4), seed + 1, 3)
    low = np.repeat(np.clip((ring[None, :, 1] + 1) / 2, 0, 1), len(rows), 0).ravel()
    tone = (1 + .16 * np.clip(grime, -1, 1)) * (.72 + .28 * low) * (1 - .35 * joint) * (1 - .3 * edge)
    chips = np.clip((layers(p * 6, seed + 2, 3) - .58) * 5, 0, 1)
    for name, k in names.items():
        mine = t[of == k]
        used = np.unique(mine)
        back = np.full(len(p), -1)
        back[used] = np.arange(len(used))
        bare = None if name in BARE or name in sunk else ("54382B", chips[used] * .7)
        s.mesh(p[used], back[mine], np.repeat(np.array(col(name))[None], len(used), 0), tone[used], bare, n=nn[used])
