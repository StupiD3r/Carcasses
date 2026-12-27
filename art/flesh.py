"""High-detail bodies: the same building blocks as build_characters.py, made of far finer and rounder pieces.

install(bc) swaps them in, so a cast written with loft(), box(), hands(), head()... comes out in high detail
on the same skeleton. STEP is the size of a triangle's side in metres; tuned() picks it to hit a triangle count.
Cloth creases where a body bends, skin gets muscle, bone and veins, and metal gets dents.
"""
import math, random
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix, noise
from mathutils.kdtree import KDTree

STEP = .009
SKINS = []            # the bare bodies made so far, for things that lie on them
NOSE = False          # while on, cloth is lifted over the nose
RAW = False           # while on, parts are left smooth, to be melted together and finished afterwards
SMALLEST = 5          # fewest pieces round or along anything
bc = None
PLAIN = {"ribs": 0.0, "muscle": 0.0, "hidden": False, "wear": 1.0, "calm": False}
BODY = dict(PLAIN)    # how starved or strong the bare skin looks, whether the whole head is covered, how beaten the metal is, and whether the eyes are calm
KEEP = ("bake_ao", "loft", "box", "rod", "ball", "ribbon", "extrude_x", "finish", "hands", "boots", "head", "hair", "trousers", "hring", "hshell", "mask")


def install(module):
    global bc
    bc = module
    for n in KEEP:
        setattr(module, n, globals()[n])
    # Shoulders that slope down from the neck, and a hem that clears the trousers.
    module.TORSO = [(.885, .184, .137), (.93, .177, .130), (1.0, .166, .118), *module.TORSO[3:8], (1.455, .172, .110, 0, .006), (1.485, .136, .096, 0, .008), (1.507, .092, .080, 0, .008), (1.522, .066, .068, 0, .008)]


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def rgb(color): return np.array([bc.srgb(int(color[i:i + 2], 16) / 255) for i in (0, 2, 4)])


# --- Noise -----------------------------------------------------------------

WAYS = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if abs(x) + abs(y) + abs(z) == 2], float)


def hashed(i, seed):
    n = (i[..., 0] * 73856093) ^ (i[..., 1] * 19349663) ^ (i[..., 2] * 83492791) ^ (seed * 7919 + 17)
    n = (n ^ (n >> 13)) * 1274126177 & 0x7fffffff
    return WAYS[((n ^ (n >> 16)) & 0xffff) % 12]


def cloud(p, seed=0):
    """Smooth noise from -1 to 1 at each point."""
    lo = np.floor(p).astype(np.int64)
    r = p - lo
    f = r * r * r * (r * (r * 6 - 15) + 10)
    out = 0
    for k in range(8):
        c = np.array([k & 1, k >> 1 & 1, k >> 2])
        out = out + np.prod(np.where(c, f, 1 - f), axis=1) * (hashed(lo + c, seed) * (r - c)).sum(1)
    return np.clip(out * 1.5, -1, 1)


def ridges(p, seed=0): return 1 - 2.2 * np.abs(cloud(p, seed))


# --- What the surface does -------------------------------------------------

def bump(p, at, r):
    """1 at `at`, fading out by about `r` (one number, or one for each direction)."""
    return np.exp(-(((p - np.array(at)) / np.array(r)) ** 2).sum(1))


def creases(p):
    """How far cloth sinks in at each point. It goes by place only, so layers worn over each other move together."""
    x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
    arm = ease((x - .19) / .04) * (z > .9)
    bend = (np.exp(-((z - 1.17) / .075) ** 2) * arm + .8 * np.exp(-((z - .96) / .05) ** 2) * arm          # elbows and cuffs
            + (1 - arm) * (np.exp(-((z - .50) / .075) ** 2) + .8 * np.exp(-((z - .86) / .06) ** 2)          # knees and hips
                           + .9 * np.exp(-((z - .27) / .06) ** 2) + .6 * np.exp(-((z - 1.03) / .06) ** 2))
            + .7 * bump(np.stack([x, y, z], 1), (.17, 0, 1.36), (.05, .12, .09)))                            # armpits
    lean = p + np.stack([0 * x, 0 * x, .55 * np.abs(p[:, 0]) + .4 * y + .03 * cloud(p * 7, 9)], 1)
    big = ridges(lean * (8, 8, 20), 1)
    fine = ridges(lean * (20, 20, 46) + 5, 2)
    long = ridges(p * (20, 20, 4) + .5 * cloud(p * 6, 10)[:, None], 3)
    return -(.0008 + .0046 * bend) * (1 - big) * .8 - .0011 * (.3 + bend) * (1 - fine) - .0024 * (1 - np.clip(bend, 0, 1)) * (1 - long)


def anatomy(p):
    """How far bare skin on the torso and arms rises or sinks."""
    x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
    q = np.stack([x, y, z], 1)
    front, back = ease((-y - .01) / .05), ease((y - .01) / .05)
    d = np.zeros(len(p))
    torso = ease((.215 - x) / .03) * (z > .88) * (z < 1.53)
    r, m = BODY["ribs"], BODY["muscle"]
    # Ribs slope down towards the front; they stop at the breastbone and the spine.
    slope = z + .22 * np.clip(y + .02, -.12, .12) + .10 * x
    cage = ease((z - 1.13) / .05) * ease((1.40 - z) / .05) * ease((x - .022) / .03)
    d += torso * r * cage * (.0042 * np.sin(slope * math.tau / .036) - .002)
    d -= torso * (.4 + r) * .005 * front * np.exp(-(x / .012) ** 2) * ease((z - 1.0) / .1) * ease((1.45 - z) / .06)
    d += torso * (.5 + r) * .0060 * np.exp(-((z - 1.452 - .10 * x) / .009) ** 2) * front * ease((x - .02) / .02)                  # collarbones
    d -= torso * (.4 + r) * .0050 * np.exp(-((z - 1.478 - .10 * x) / .013) ** 2) * front * ease((x - .03) / .02)
    d -= torso * r * .016 * bump(q, (0, -.11, 1.06), (.10, .10, .075))                                      # hollow belly
    d -= torso * (.3 + r) * .005 * back * np.exp(-(x / .020) ** 2)
    d += torso * (.2 + r) * .0060 * back * np.exp(-(x / .010) ** 2) * (.5 + .5 * np.sin(z * math.tau / .034))   # spine
    d += torso * (.5 + .7 * r) * .009 * back * bump(q, (.085, .10, 1.36), (.035, .1, .060))                   # shoulder blades
    d += torso * m * front * .012 * bump(q, (.070, -.10, 1.345), (.050, .1, .045))
    d -= torso * m * front * .006 * np.exp(-((z - 1.292) / .010) ** 2) * ease((.13 - x) / .04)
    for k in range(3):
        d += torso * m * front * .008 * bump(q, (.034, -.10, 1.225 - .062 * k), (.024, .1, .023))
    d -= torso * .006 * bump(q, (0, -.11, 1.03), (.008, .05, .010))
    # Arms: the bulge of the muscles, elbow, wrist bones and cords.
    arm = 1 - ease((.225 - x) / .03) * (z > .97)
    ax = np.interp(z, (.935, 1.17, 1.445), (.318, .262, .188))
    ay = np.interp(z, (.935, 1.17, 1.445), (-.03, .02, .005))
    side = np.arctan2(x - ax, -(y - ay))                                                                      # 0 is the front
    a = arm * (z < 1.5) * (z > .88)
    d += a * (.004 + .008 * m) * np.exp(-((z - 1.30) / .045) ** 2) * np.cos(side) ** 2
    d += a * (.002 + .006 * m) * np.exp(-((z - 1.40) / .045) ** 2) * ease(np.sin(side) + .4)
    d += a * .005 * np.exp(-((z - 1.17) / .016) ** 2) * ease(-np.cos(side))
    d -= a * (.4 + r) * .004 * np.exp(-((z - 1.12) / .05) ** 2) * np.cos(side * 1.5) ** 2
    d += a * .004 * np.exp(-((z - .955) / .012) ** 2) * ease(np.sin(side))
    cords = ridges(np.stack([side * 1.6, z * 5, 0 * z], 1) + 3, 8)
    d += a * (.0014 + .0012 * r) * ease((cords - .35) / .5) * ease((1.15 - z) / .1)
    return d


def veins(p): return ease((ridges(p * (17, 17, 12), 11) - .80) / .18) * ease((cloud(p * 5, 12) + .15) / .3)


# --- Turning points into parts ---------------------------------------------

def emit(p, faces, color, w, kind, how=1.0, tone=None, paint=None, tidy=False, facing=None, trim=False):
    """how: how much creasing or denting to give it. tone: light and dark, paint: its own colours, for each point."""
    p = np.asarray(p, float)
    how = 0.0 if RAW else how
    me = bpy.data.meshes.new("part")
    me.from_pydata(p.tolist(), [], faces)
    if tidy:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
    me.update()
    n = np.zeros(len(p) * 3)
    me.vertex_normals.foreach_get("vector", n)
    n = n.reshape(-1, 3)
    if facing is not None and (n[:len(facing)] * facing).sum() < 0:   # an open sheet can come out inside out
        me.flip_normals()
    if facing is not None:
        n = facing                                                       # the turned-in edge moves with the outside
    d = np.zeros(len(p))
    if kind == "cloth":
        d = how * creases(p) * (1 - .7 * ease((p[:, 2] - 1.46) / .05))
    elif kind == "skin":
        d = how * (anatomy(p) + .0007 * cloud(p * 70, 4) + .0009 * veins(p))
    elif kind == "hard":
        dent = np.clip(-cloud(p * 9, 5) - .25, 0, 1)
        d = -how * BODY["wear"] * (.010 * dent ** 1.5 + .0006 * (1 + cloud(p * 45, 6)))
    p = p + n * d[:, None]
    me.vertices.foreach_set("co", p.ravel())
    me.update()
    ob = bpy.data.objects.new("part", me)
    bpy.context.collection.objects.link(ob)
    me.materials.append(bc.MATS[kind])
    base = np.repeat(rgb(color)[None], len(p), 0) if paint is None else paint
    k = (.95 if kind == "skin" else .84) * (1 + .09 * cloud(p * 24, 21) + .06 * cloud(p * 75, 22))
    if tone is not None:
        k = k * tone
    c = base * k[:, None]
    if kind == "skin" and how:
        c *= 1 + how * veins(p)[:, None] * np.array([-.34, -.26, -.10])
        c *= 1 + how * .20 * ease((cloud(p * 11, 13) - .1) / .5)[:, None] * np.array([.10, -.7, -.35])
    elif kind == "cloth" and how:
        c *= (1 + np.clip(14 * d, -.16, 0))[:, None]
        worn = ease((cloud(p * 13, 14) + .5 * cloud(p * 60, 15) - .35) / .4)[:, None] * .16
        c = c * (1 - worn) + worn * (c.mean(1, keepdims=True) * 1.5 + .02)
    elif kind == "hard" and how and base.max() > .01:
        rub = ease((cloud(p * 16, 16) + .6 * cloud(p * 90, 17) - .55) / .3)[:, None]
        rust = ease((cloud(p * 8, 18) + .5 * cloud(p * 34, 19) - .30) / .35)[:, None] * .7 * BODY["wear"]
        c = c * (1 + .45 * rub)
        c = c * (1 - .55 * rust) + .55 * rust * rgb("6B4229") * (.7 + .3 * cloud(p * 60, 20)[:, None])
    at = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
    at.data.foreach_set("color", np.concatenate([np.clip(c, 0, 1), np.ones((len(p), 1))], 1).ravel())
    me.attributes.new("trim", 'FLOAT', 'POINT').data.foreach_set("value", np.full(len(p), float(trim)))   # too thin to matter to its shadow
    bc.parts.append((ob, w, bc.group))
    return ob


def finish(bm, color, w, kind="cloth", how=.3):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.index_update()
    p = [v.co[:] for v in bm.verts]
    f = [[v.index for v in q.verts] for q in bm.faces]
    bm.free()
    return emit(p, f, color, w, kind, how)


def curve(t, keys, values):
    """A smooth line through the values that never swings past them."""
    keys, values = np.asarray(keys, float), np.asarray(values, float)
    if len(keys) < 3:
        return np.stack([np.interp(t, keys, v) for v in values.T], 1)
    h = np.maximum(np.diff(keys), 1e-9)[:, None]
    s = np.diff(values, axis=0) / h
    m = np.zeros_like(values)
    m[0], m[-1] = s[0], s[-1]
    same = s[:-1] * s[1:] > 0
    m[1:-1] = np.where(same, 2 * s[:-1] * s[1:] / np.where(same, s[:-1] + s[1:], 1), 0)
    i = np.clip(np.searchsorted(keys, t, side="right") - 1, 0, len(keys) - 2)
    u = ((t - keys[i]) / h[i, 0])[:, None]
    return ((1 + 2 * u) * (1 - u) ** 2 * values[i] + u * (1 - u) ** 2 * h[i] * m[i] + u * u * (3 - 2 * u) * values[i + 1] + u * u * (u - 1) * h[i] * m[i + 1])


def pieces(length, step=None, least=SMALLEST): return int(max(least, round(length / (step or STEP))))


def sheet(rows, cols, closed, flip=False):
    i, j = np.meshgrid(np.arange(rows - 1), np.arange(cols if closed else cols - 1), indexing="ij")
    k = (j + 1) % cols
    f = np.stack([i * cols + j, i * cols + k, (i + 1) * cols + k, (i + 1) * cols + j], -1).reshape(-1, 4)
    return (f[:, ::-1] if flip else f).tolist()


def loft(rings, color, w, n=16, a0=0, a1=360, sq=1.0, grow=0.0, fold=0.0, step=.035, cap=(False, False), thick=0.0, zfn=None, kind="cloth", seed=0):
    """Skin a stack of ellipses, as in build_characters, but smooth. A thick one gets a rim, and no hidden inside."""
    r = np.array([tuple(q) + (0,) * (5 - len(q)) for q in rings], float)
    along = np.concatenate([[0], np.cumsum(np.maximum(1e-6, np.linalg.norm(np.diff(r[:, [0, 1, 4]], axis=0), axis=1)))])
    small = float(r[:, 1:3].max())
    fine = min(STEP, max(.0035, small * .28))
    rows = pieces(along[-1], fine, 2) + 1
    t = np.linspace(0, along[-1], rows)
    if kind == "hard" or step == 0:
        t = np.unique(np.concatenate([t, along]).round(6))     # keep its corners
        kept = [t[0]]
        for v in t[1:]:
            if v - kept[-1] > fine * .3:
                kept.append(v)
        t = np.array(kept if len(kept) > 1 else [t[0], t[-1]])
        t[-1] = along[-1]
        q = np.stack([np.interp(t, along, v) for v in r.T], 1)
    else:
        q = curve(t, along, r)
    rows = len(q)
    full = abs(a1 - a0) >= 360
    cap = tuple(c or (full and not thick and max(r[i, 1:3]) < .021) for c, i in zip(cap, (0, -1)))   # no pinholes
    cols = pieces(math.tau * small * abs(a1 - a0) / 360, fine, 8) + (0 if full else 1)
    deg = a0 + (a1 - a0) * np.arange(cols) / (cols if full else cols - 1)
    rad = np.radians(deg)
    ex, ey = np.copysign(np.abs(np.sin(rad)) ** sq, np.sin(rad)), np.copysign(np.abs(np.cos(rad)) ** sq, np.cos(rad))
    if n <= 10 and (full or n < 0) and kind == "hard":          # beaten out of flat plates; less than 0 for a strip along such a thing
        side = np.arange(-abs(n), 2 * abs(n) + 1) * 360 / abs(n)
        ex, ey = np.interp(deg, side, np.sin(np.radians(side))), np.interp(deg, side, np.cos(np.radians(side)))
    f = 0
    fold *= .3 if step else 1        # the creases do most of it
    if fold and not RAW:
        z = q[:, :1]
        f = fold * (np.sin(z * 88 + rad * 2 + seed) + .6 * np.sin(z * 47 - rad * 3 + seed * 2.3)) * (q[:, 1:2] + q[:, 2:3]) / 2
    x = q[:, 3:4] + ex * (q[:, 1:2] + grow + f)
    y = q[:, 4:5] - ey * (q[:, 2:3] + grow + f)
    z = np.repeat(q[:, :1], cols, 1)
    if zfn:
        z = z + np.array([[zfn(float(d), i / (rows - 1)) for d in deg] for i in range(rows)])
    p = np.stack([x, y, z], -1).reshape(-1, 3)
    down = q[-1, 0] < q[0, 0]
    faces = sheet(rows, cols, full, down != (a1 < a0))
    grid = np.arange(rows * cols).reshape(rows, cols)
    for which, row in ((cap[0], grid[0]), (cap[1], grid[-1])):
        if not which:
            continue
        ring, mid = p[row], p[row].mean(0)                      # close it with shrinking rings, not one big face
        last, up = row, which and row is not None and row[0] != 0
        for k in np.linspace(1, 0, max(2, pieces(small, fine * 1.4, 2)))[1:]:
            if k > 0:
                new = np.arange(len(p), len(p) + cols)
                p = np.concatenate([p, mid + (ring - mid) * k])
                for i in range(cols if full else cols - 1):
                    j = (i + 1) % cols
                    faces.append([int(v) for v in ((last[i], last[j], new[j], new[i]) if up != down else (last[j], last[i], new[i], new[j]))])
                last = new
            else:
                p = np.concatenate([p, mid[None]])
                for i in range(cols if full else cols - 1):
                    j = (i + 1) % cols
                    faces.append([int(v) for v in ((last[i], last[j], len(p) - 1) if up != down else (last[j], last[i], len(p) - 1))])
    if NOSE:
        up = p[:, 2] - 1.654
        p[:, 1] -= .017 * np.exp(-(p[:, 0] / .0165) ** 2 - (up / np.where(up > 0, .013, .021)) ** 2) * (p[:, 1] < -.05)
    facing = None
    if thick:
        me = bpy.data.meshes.new("n")
        me.from_pydata(p.tolist(), [], faces)
        normal = np.zeros(len(p) * 3)
        me.vertex_normals.foreach_get("vector", normal)
        normal = normal.reshape(-1, 3)
        bpy.data.meshes.remove(me)

        loops = ([] if cap[0] else [(grid[0], grid[min(rows - 1, 3)], full)]) + ([] if cap[1] else [(grid[-1], grid[max(0, rows - 4)], full)])
        if not full:
            loops += [(grid[:, 0], grid[:, min(cols - 1, 3)], False), (grid[:, -1], grid[:, max(0, cols - 4)], False)]
        for ring, inner, round_ in loops:
            m, at = len(ring), len(p)
            mid = p[ring] - normal[ring] * thick * .5 + (p[ring] - p[inner]) / np.maximum(1e-6, np.linalg.norm(p[ring] - p[inner], axis=1, keepdims=True)) * min(thick * .3, .003)
            p = np.concatenate([p, mid, p[ring] - normal[ring] * thick, p[inner] - normal[inner] * thick])
            normal = np.concatenate([normal, normal[ring], normal[ring], normal[inner]])
            strip = [ring, np.arange(at, at + m), np.arange(at + m, at + 2 * m), np.arange(at + 2 * m, at + 3 * m)]
            for a, b in zip(strip, strip[1:]):
                for i in range(m if round_ else m - 1):
                    j = (i + 1) % m
                    faces.append([int(v) for v in (a[i], a[j], b[j], b[i])])
        facing = normal
    return emit(p, faces, color, w, kind, .4 if small < .03 or w == "head" else 1.0, tidy=bool(thick), facing=facing,
                trim=bool(thick) and kind == "cloth" and np.ptp(q[:, 0]) < .17)


def box(size, loc, color, w, top=(1, 1), bevel=.008, rot=(0, 0, 0), shift=(0, 0), kind="cloth", segs=1):
    """A block with properly rounded edges."""
    size = np.array(size, float)
    r = min(bevel or .0008, size.min() * .45)
    fine = min(STEP * 1.4, max(.0030, size.max() / 5))
    lines = []
    for s in size:
        flat = np.linspace(-s / 2 + r, s / 2 - r, pieces(s - 2 * r, fine, 1) + 1)
        turn = r * (1 - np.cos(np.linspace(0, math.pi / 2, 4 if r > .004 else 3)[:-1]))
        lines.append(np.concatenate([-s / 2 + turn, flat, (s / 2 - turn)[::-1]]))
    p, faces = [], []
    for ax in range(3):
        u, v = (ax + 1) % 3, (ax + 2) % 3
        for sign in (-1, 1):
            gu, gv = np.meshgrid(lines[u], lines[v], indexing="ij")
            q = np.zeros(gu.shape + (3,))
            q[..., ax], q[..., u], q[..., v] = sign * size[ax] / 2, gu, gv

            at = sum(len(x) for x in p)
            f = np.array(sheet(gu.shape[0], gu.shape[1], False, sign > 0)) + at
            faces += f[:, ::-1].tolist()
            p.append(q.reshape(-1, 3))
    p = np.concatenate(p)
    core = np.clip(p, -size / 2 + r, size / 2 - r)
    away = p - core
    p = core + away / np.maximum(1e-9, np.linalg.norm(away, axis=1, keepdims=True)) * r
    up = p[:, 2] / size[2] + .5
    p[:, 0] = p[:, 0] * (1 + (top[0] - 1) * up) + shift[0] * up
    p[:, 1] = p[:, 1] * (1 + (top[1] - 1) * up) + shift[1] * up
    _, first, back = np.unique(p.round(6), axis=0, return_index=True, return_inverse=True)
    back = back.reshape(-1)
    p, faces = p[first], [f for f in ([*dict.fromkeys(back[f].tolist())] for f in faces) if len(f) > 2]
    m = np.array(Matrix.Translation(loc) @ Matrix.Rotation(math.radians(rot[2]), 4, 'Z') @
                 Matrix.Rotation(math.radians(rot[1]), 4, 'Y') @ Matrix.Rotation(math.radians(rot[0]), 4, 'X'))
    big = size.max() > .08
    return emit(p @ m[:3, :3].T + m[:3, 3], faces, color, w, kind, (.45 if kind != "hard" else .5) if big else 0.0, tidy=True)


def tube(pts, radii, color, w, kind="cloth", least=8, squash=1.0, up=None, caps=True, how=0.0, tone=None, step=None):
    """Something round along a line. squash flattens it, across the direction `up`."""
    pts = np.array([tuple(p) for p in pts], float)
    radii = np.array(radii, float)
    tan = np.gradient(pts, axis=0)
    tan[np.linalg.norm(tan, axis=1) < 1e-7] = pts[-1] - pts[0]     # two rings in one place make a flat end
    tan /= np.maximum(1e-9, np.linalg.norm(tan, axis=1, keepdims=True))
    side = np.cross(tan[0], up if up is not None else ((0, 0, 1) if abs(tan[0][2]) < .8 else (0, 1, 0)))
    n = pieces(math.tau * radii.max(), step or min(STEP, max(.0025, radii.max() * .5)), least)
    a = np.arange(n) * math.tau / n
    rows = []
    for c, t, r in zip(pts, tan, radii):
        side = side - t * (side @ t)
        side /= np.linalg.norm(side)
        rows.append(c + r * (np.cos(a)[:, None] * side + squash * np.sin(a)[:, None] * np.cross(t, side)))
    p = np.concatenate(rows)
    faces = sheet(len(rows), n, True)
    if caps:
        for row, c, turn in ((0, pts[0], True), (len(rows) - 1, pts[-1], False)):
            p = np.concatenate([p, c[None]])
            for i in range(n):
                j = (i + 1) % n
                faces.append([len(p) - 1, row * n + (j if turn else i), row * n + (i if turn else j)])
        if tone is not None:
            tone = np.concatenate([np.repeat(tone, n), [tone[0], tone[-1]]])
    return emit(p, faces, color, w, kind, how, tone, trim=radii.max() < .006)


def rod(a, b, ra, rb, color, w, n=8, kind="cloth"):
    a, b = np.array(tuple(a), float), np.array(tuple(b), float)
    long = np.linalg.norm(b - a)
    lip = min(max(ra, rb) * .22, long * .2, .004)
    k = pieces(long, max(STEP * 2, .012), 1)
    t = np.concatenate([[0, 0, lip / long], np.linspace(0, 1, k + 1)[1:-1], [1 - lip / long, 1, 1]])
    r = ra + (rb - ra) * t
    r[0], r[1], r[-2], r[-1] = ra * .5, max(ra * .5, ra - lip), max(rb * .4, rb - lip), rb * .4
    return tube(a + (b - a) * t[:, None], r, color, w, kind, 10 if max(ra, rb) > .012 else 7, how=.25 if max(ra, rb) > .03 else 0.0)


def ball(r, loc, color, w, scale=(1, 1, 1), kind="cloth", sub=2):
    size = r * max(scale)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2 if size < .0055 else 3 if size < max(.03, STEP * 5) else 4, radius=r)
    bm.transform(Matrix.Translation(loc) @ Matrix.Diagonal((*scale, 1)))
    return finish(bm, color, w, kind, .3 if size > .03 else 0.0)


def ribbon(pts, width, thick, color, w):
    """Webbing that curves smoothly, with a stitched, slightly raised edge."""
    P = np.array([tuple(p) for p, _ in pts], float)
    N = np.array([tuple(Vector(n).normalized()) for _, n in pts], float)
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    t = np.linspace(0, along[-1], pieces(along[-1], STEP * .9, 6) + 1)
    p, n = curve(t, along, P), curve(t, along, N)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    if SKINS and w is bc.w_torso:                                 # lay it over the muscles
        for _ in range(2):
            for i, (q, m) in enumerate(zip(p, n)):
                hits = [h[3] for h in (t.ray_cast(Vector(q + m * .10), Vector(-m), .16) for t in SKINS) if h[0] is not None]
                if hits and .10 - min(hits) + .005 > 0:
                    p[i] = q + m * (.10 - min(hits) + .005)
            p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
        p += n * .003
    elif w is bc.w_torso:                                         # keep it on top of the clothes
        for i, q in enumerate(p):
            r = bc.tring(q[2])
            k = abs(q[0]) / r[1]
            if q[2] < 1.47 and k < .97 and abs(q[1]) > .04:
                least = r[2] * (1 - k ** (2 / bc.SQ)) ** (bc.SQ / 2) + .007
                if abs(q[1] - r[4]) < least:
                    p[i, 1] = r[4] + math.copysign(least, q[1])
    tan = np.gradient(p, axis=0)
    side = np.cross(tan, n)
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    #          across, out
    shape = [(-.5, 0), (-.5, .7), (-.46, 1), (-.36, 1.05), (-.30, .82), (0, .86), (.30, .82), (.36, 1.05), (.46, 1), (.5, .7), (.5, 0)]
    q = np.stack([p + side * width * a + n * thick * b for a, b in shape], 1)
    tone = np.tile([.8, .9, 1.06, 1.1, .82, 1, .82, 1.1, 1.06, .9, .8], len(p))
    return emit(q.reshape(-1, 3), sheet(len(p), len(shape), False), color, w, "cloth", 0.0, tone, tidy=True)


def extrude_x(profile, x, width, color, w, bevel=.01, yaw=0, kind="cloth"):
    bm = bmesh.new()
    f = bm.faces.new([bm.verts.new((-width / 2, y, z)) for y, z in profile])
    for v in bmesh.ops.extrude_face_region(bm, geom=[f])["geom"]:
        if isinstance(v, bmesh.types.BMVert):
            v.co.x += width
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=4, affect='EDGES', profile=.5)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    for _ in range(4):
        long = [e for e in bm.edges if e.calc_length() > STEP * 2]
        if not long:
            break
        bmesh.ops.subdivide_edges(bm, edges=long, cuts=1)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.transform(Matrix.Translation((x, 0, 0)) @ Matrix.Rotation(math.radians(yaw), 4, 'Z'))
    return finish(bm, color, w, kind)


def fuse(build, color, kind, size=None, rounds=5):
    """Melt the parts `build` makes into one skin, so limbs and muscles grow out of a body instead of sitting on it."""
    global RAW
    size = size or max(.0055, min(.0135, STEP * .85))
    start = len(bc.parts)
    RAW = True
    build()
    RAW = False
    old = bc.parts[start:]
    del bc.parts[start:]
    group, pts, cols, whose = old[0][2], [], [], []
    for i, (ob, _, _) in enumerate(old):
        pts += [v.co.copy() for v in ob.data.vertices]
        cols += [c.color[:] for c in ob.data.color_attributes["Col"].data]
        whose += [i] * len(ob.data.vertices)
    tree = KDTree(len(pts))
    for i, p in enumerate(pts):
        tree.insert(p, i)
    tree.balance()
    bpy.ops.object.select_all(action='DESELECT')
    for ob, _, _ in old:
        ob.select_set(True)
    ob = old[0][0]
    weights = [w for _, w, _ in old]
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.join()
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
    bm.to_mesh(ob.data)
    bm.free()
    m = ob.modifiers.new("r", 'REMESH')
    m.mode, m.voxel_size, m.use_smooth_shade = 'VOXEL', size, True
    bpy.ops.object.modifier_apply(modifier="r")
    m = ob.modifiers.new("s", 'SMOOTH')
    m.factor, m.iterations = .5, rounds
    bpy.ops.object.modifier_apply(modifier="s")
    p, faces, paint = [v.co[:] for v in ob.data.vertices], [list(f.vertices) for f in ob.data.polygons], []
    bpy.data.objects.remove(ob)
    for q in p:
        near = [(i, 1 / (d + .002)) for _, i, d in tree.find_n(q, 4)]
        tot = sum(k for _, k in near)
        paint.append([sum(cols[i][c] * k for i, k in near) / tot for c in range(3)])
    def weigh(co):
        out, tot = {}, 0
        for _, i, d in tree.find_n(co, 10):
            w, k = weights[whose[i]], 1 / (d + .004)
            for b, x in (w(co) if callable(w) else {w: 1.0}).items():
                out[b] = out.get(b, 0) + x * k
            tot += k
        return {b: x / tot for b, x in out.items()}
    bc.group, keep = group, bc.group
    ob = emit(p, faces, color, weigh, kind, 1.0, paint=np.array(paint) * 1.1)
    bc.group = keep
    return ob


def bare_body(skin, bulk=1.0, extra=None):
    """Bare chest, shoulders and arms in one piece."""
    tuck = lambda r: (r[0], r[1] * .80, r[2] * .76, *r[3:]) if r[0] < .96 else r   # inside the trousers
    def build():
        loft([tuck(bc.tring(z)) for z in (.90, .945, .985, 1.04, 1.11, 1.18, 1.25, 1.32, 1.38, 1.42, 1.455, 1.485, 1.507, 1.522)], skin, bc.w_torso, sq=bc.SQ, kind="skin")
        for s in (1, -1):
            arm = [(1.500, .018, .160), (1.490, .042, .164), (1.468, .058, .172), (1.44, .066, None), (1.39, .063, None), (1.33, .057, None), (1.28, .056, None), (1.22, .049, None),
                   (1.17, .045, None), (1.12, .049, None), (1.07, .046, None), (1.0, .036, None), (.95, .030, None), (.905, .028, None)]
            loft([(z, r * bulk, r * bulk * 1.05, x * s if x else bc.arm_at(s, z)[0], bc.arm_at(s, z)[1]) for z, r, x in arm], skin, bc.w_arm(s), step=.03, kind="skin")
        if extra:
            extra()
    from mathutils.bvhtree import BVHTree
    ob = fuse(build, skin, "skin")
    SKINS.append(BVHTree.FromPolygons([v.co[:] for v in ob.data.vertices], [list(f.vertices) for f in ob.data.polygons]))
    return ob


def trousers(color, dark, bulk=1.0, cargo=True, pads=None, tuck=True):
    """Trousers in one piece, with patches that wrap round the knee."""
    legs = [(.90, .080, .100), (.83, .090, .103), (.74, .086, .094), (.65, .077, .084), (.57, .072, .078), (.50, .071, .077), (.43, .069, .076),
            (.34, .068, .075), (.285, .069, .075), (.25, .066, .071), (.215, .054, .058), (.17, .045, .050)]
    def build():
        loft([(.835, .118, .088), (.86, .152, .106), (.90, .163, .114), (.97, .160, .113), (1.03, .158, .112)], color, bc.w_torso, sq=.88, step=.03)
        for s in (1, -1):
            loft([(z, rx * bulk, ry * bulk, *bc.leg_at(s, z)) for z, rx, ry in legs], color, bc.w_leg(s), step=.025)
    fuse(build, color, "cloth", rounds=4)
    for s in (1, -1):
        w = bc.w_leg(s)
        wrap = lambda z0, z1, a, out, c, thick: loft([(z, float(np.interp(-z, [-k[0] for k in legs], [k[1] for k in legs])) * bulk + out, float(np.interp(-z, [-k[0] for k in legs], [k[2] for k in legs])) * bulk + out,
                                                       *bc.leg_at(s, z)) for z in np.linspace(z0, z1, 6)], c, w, a0=-a, a1=a, step=.03, thick=thick)
        if cargo:
            x, y = bc.leg_at(s, .69)
            box((.032, .115, .135), (x + .083 * bulk * s, y, .69), color, "leg" + bc.sd(s), bevel=.011, rot=(0, -5 * s, 0))
            box((.038, .122, .042), (x + .088 * bulk * s, y, .748), dark, "leg" + bc.sd(s), bevel=.008, rot=(0, -5 * s, 0))
            ball(.007, (x + .108 * bulk * s, y, .742), bc.BLACK, "leg" + bc.sd(s), (.5, 1, 1), "hard")
        if pads:
            wrap(.580, .430, 62, .012, pads, .010)
            wrap(.552, .458, 40, .022, pads, .010)
            for z in (.560, .450):
                loft([(z + .012, .080 * bulk, .086 * bulk, *bc.leg_at(s, z)), (z - .012, .079 * bulk, .085 * bulk, *bc.leg_at(s, z))], bc.BLACK, w, step=0, thick=.006)
        else:
            wrap(.572, .436, 46, .011, dark, .006)


# --- Hands and feet --------------------------------------------------------

def hands(glove, fingers=None, sides=(1, -1), skin=None, cuff=True):
    """Hands with a real palm, knuckles, jointed fingers and nails."""
    skin = skin or bc.SKIN
    fingers = fingers or glove
    for s in sides:
        d = bc.sd(s)
        x, y = bc.arm_at(s, .935)
        kg = "skin" if glove == skin else "cloth"
        kf = "skin" if fingers == skin or kg == "skin" else kg
        if cuff:
            loft([(.965, .042, .045, *bc.arm_at(s, .965)), (.93, .038, .043, x, y), (.905, .034, .042, x + .004 * s, y - .004)], glove, "forearm" + d, n=12, step=0, cap=(True, True), kind=kg)
        cx, cy = x + .010 * s, y - .010
        lean = lambda z: (cx - .10 * s * (z - .868) * 0 + .004 * s * (.868 - z) / .04, cy + .003 * (.868 - z) / .04)
        rows = [(.930, .021, .027), (.915, .021, .030), (.895, .020, .036), (.870, .019, .041), (.848, .0175, .043), (.834, .0150, .043), (.824, .010, .041), (.820, .003, .034)]
        loft([(z, rx, ry, *lean(z)) for z, rx, ry in rows], glove, "hand" + d, sq=.86, step=.01, cap=(True, True), kind=kg)
        for k in range(4):
            fy = cy - .034 + k * .0218
            ln, thin = (.030, .036, .034, .026)[k], (1, 1.04, 1, .88)[k]
            p0 = Vector((cx + .004 * s, fy, .836))
            p1 = p0 + Vector((-.004 * s, -.004, -ln))
            p2 = p1 + Vector((-.018 * s, -.004, -.026))
            pm = p1 + (p2 - p1) * .52
            t = np.linspace(0, 1, 17)
            path = curve(t, [0, .2, .55, .78, 1], [p0 + Vector((-.002 * s, 0, .012)), p0, p1, pm, p2])
            size = np.interp(t, [0, .16, .24, .40, .54, .60, .76, .88, .95, 1], [.0098, .0106, .0100, .0091, .0099, .0088, .0085, .0080, .0062, .0026]) * thin
            if kg == "cloth":
                size = size * 1.10
            turn = p1.z
            def bend(co, turn=turn, d=d):
                q = bc.smooth((turn + .005 - co.z) / .010)
                return {"fingers" + d: 1 - q, "tips" + d: q}
            if kf == kg:
                tube(path, size, glove if kf == "cloth" else skin, bend, kg, 10, step=.0055)
            else:                                                   # fingerless gloves
                tube(path[:11], size[:11], glove, bend, kg, 10, step=.0055)
                tube(path[9:], size[9:] * .90, fingers, bend, kf, 10, step=.0055)
            if kf == "skin":
                out = Vector((1 * s, 0, .55)).normalized()
                tip = Vector(path[14]) + out * float(size[14]) * .72
                ball(.0050, tip, "4A4436" if BODY["ribs"] or BODY["muscle"] else "B49A86", "tips" + d, (.45, .85, 1.25), "skin")
            else:
                ball(.0085, p0 + Vector((.010 * s, 0, .004)), glove, "hand" + d, (.7, .95, 1), kg)
        t0 = Vector((cx - .008 * s, cy - .026, .900))
        t1 = Vector((cx - .014 * s, cy - .046, .868))
        t2 = Vector((cx - .021 * s, cy - .058, .842))
        t3 = Vector((cx - .025 * s, cy - .063, .822))
        t = np.linspace(0, 1, 15)
        path = curve(t, [0, .40, .72, 1], [t0, t1, t2, t3])
        size = np.interp(t, [0, .2, .42, .58, .72, .88, .95, 1], [.013, .0150, .0128, .0112, .0120, .0098, .0076, .0030])
        cut = 15 if kf == kg else 10
        tube(path[:cut], size[:cut], glove, "thumb" + d, kg, 11, step=.0055)
        if cut < 15:
            tube(path[8:], size[8:] * .92, fingers, "thumb" + d, kf, 11, step=.0055)
        if kg == "cloth":
            box((.010, .070, .022), (cx + .017 * s, cy, .846), bc.BLACK, "hand" + d, bevel=.004, rot=(8, -8 * s, 0))


def boots(color=None, sole=None, high=.250):
    """Boots shaped round a foot, with a treaded sole, a toe cap and laces."""
    color, sole = color or bc.BOOT, sole or bc.SOLE
    for s in (1, -1):
        b = "shin" + bc.sd(s)
        x, _ = bc.leg_at(s, .10)
        yaw = math.radians(7 * s)
        spin = lambda q: np.stack([x + q[:, 0] * math.cos(yaw) - q[:, 1] * math.sin(yaw), q[:, 0] * math.sin(yaw) + q[:, 1] * math.cos(yaw), q[:, 2]], 1)
        loft([(.075, .044, .054, x, .012), (.12, .048, .056, x, .012), (.17, .054, .061, x, .010), (.21, .060, .065, *bc.leg_at(s, .21)), (high, .063, .068, *bc.leg_at(s, high))], color, b, step=.03)
        loft([(high - .022, .066, .071, *bc.leg_at(s, high)), (high - .010, .072, .077, *bc.leg_at(s, high)), (high + .006, .068, .073, *bc.leg_at(s, high))], sole, b, thick=.008, step=.01)
        #        y, half width, top
        shape = [(.084, .008, .060), (.080, .026, .085), (.066, .038, .110), (.040, .043, .132), (.005, .045, .142), (-.030, .044, .140), (-.060, .044, .120), (-.090, .047, .101),
                 (-.125, .050, .086), (-.155, .049, .076), (-.180, .042, .066), (-.196, .028, .054), (-.203, .008, .040)]
        k = np.array(shape)
        t = np.linspace(0, 1, pieces(.29, STEP, 16) + 1)
        q = curve(t, np.linspace(0, 1, len(k)), k)
        n = pieces(.26, STEP, 18)
        a = np.arange(n) * math.tau / n
        def body(q, bottom, square, extra=0.0, top=None):
            hi = q[:, 2] if top is None else np.full(len(q), top)
            mid, half = (hi + bottom) / 2, (hi - bottom) / 2
            cx = (q[:, 1] + extra)[:, None] * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** square
            cz = mid[:, None] + half[:, None] * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** square
            return np.stack([cx, np.repeat(q[:, :1], n, 1), cz], -1).reshape(-1, 3)
        p = body(q, .016, .72)
        ends = lambda p: (np.concatenate([p, p[:n].mean(0)[None], p[-n:].mean(0)[None]]),
                          sheet(len(p) // n, n, True) + [[len(p), (i + 1) % n, i] for i in range(n)] + [[len(p) + 1, len(p) - n + i, len(p) - n + (i + 1) % n] for i in range(n)])
        p, f = ends(p)
        toe = np.exp(-((p[:, 1] + .150) / .004) ** 2) * (p[:, 2] > .03)
        crease = sum(np.exp(-((p[:, 1] + c) / .0045) ** 2) for c in (.078, .096, .064)) * (p[:, 2] > .055)
        p[:, 2] -= .003 * toe + .0035 * crease
        emit(spin(p), f, color, b, "cloth", .25, 1 - .45 * toe - .25 * crease, tidy=True)
        q2 = q.copy()
        q2[:, 0] = q[:, 0] * 1.03
        p = body(q2, 0, .35, .005, .032)
        tread = (np.sin(p[:, 1] * math.tau / .022) > 0) * (p[:, 2] < .016)
        p[:, 2] += .0045 * tread * (p[:, 2] < .004)
        p[:, 0] *= 1 - .05 * tread
        p, f = ends(p)
        emit(spin(p), f, sole, b, "cloth", 0.0, tidy=True)
        rows = [(-.092, .103), (-.076, .114), (-.062, .124), (-.052, .142), (-.050, .162), (-.052, .184), (-.054, .206)]
        for i, (ly, lz) in enumerate(rows):
            for m in (1, -1):
                near = rows[min(i + 1, len(rows) - 1)]
                line = np.array([(-.024 * m, ly + .012, lz - .002), (-.010 * m, ly - .001, lz + .003), (.010 * m, (ly + near[0]) / 2 - .002, (lz + near[1]) / 2 + .003), (.024 * m, near[0] + .012, near[1])])
                tube(spin(curve(np.linspace(0, 1, 7), np.linspace(0, 1, 4), line)), [.0024] * 7, sole, b, "cloth", 5)


# --- Heads -----------------------------------------------------------------

def skull():
    k = np.array(bc.HEAD)
    k = np.concatenate([[(1.541, .012, .015, 0, -.030)], k, [(1.803, .004, .005, 0, .006)]])
    return k, np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(k[:, [0, 1, 4]], axis=0), axis=1))])


def hring(z):
    """The head's outline at a height, as smooth as the head itself."""
    k, long = skull()
    t = np.linspace(0, long[-1], 500)
    q = curve(t, long, k)
    i = min(int(np.searchsorted(q[:, 0], min(max(z, bc.HEAD[0][0]), bc.HEAD[-1][0]))), len(q) - 1)
    return tuple(q[i])


def hshell(zs, grow, color, a0=0, a1=360, n=20, thick=.006, zfn=None, kind="cloth", fold=0.0, cap=(False, False)):
    """Something worn on the head, following its curve."""
    g = grow if isinstance(grow, (list, tuple)) else [grow] * len(zs)
    k, long = skull()
    q = curve(np.linspace(0, long[-1], 500), long, k)
    lo, hi = sorted((zs[0], zs[-1]))
    q = q[(q[:, 0] > lo) & (q[:, 0] < hi)]
    q = q[::max(1, len(q) // 14)] if len(q) > 4 else q
    rows = [(lo, *hring(lo)[1:])] + [tuple(r) for r in q[1:-1]] + [(hi, *hring(hi)[1:])]
    order = np.argsort(zs)
    out = np.interp([r[0] for r in rows], np.array(zs)[order], np.array(g, float)[order])
    global NOSE
    NOSE = kind == "cloth" and max(g) < .025           # not for slits and trim on top of a hard mask
    ob = loft([(r[0], r[1] + e, r[2] + e, r[3], r[4]) for r, e in zip(rows, out)], color, "head", a0=a0, a1=a1, step=0, thick=thick, zfn=zfn, kind=kind, fold=fold, cap=cap)
    NOSE = False
    return ob


def mask(color, neck=True, full=False, fold=.012):
    """Face covering from the nose down; `full` adds the balaclava over the skull."""
    def rise(deg, t):
        d = min(deg % 360, 360 - deg % 360)
        return t ** 3 * (.012 * max(0, 1 - d / 28) - .012 * bc.smooth((d - 40) / 60) * (0 if full else 1))
    hshell([1.546, 1.566, 1.592, 1.62, 1.642, 1.660], [.007, .008, .008, .007, .007, .007], color, thick=.005, zfn=rise, fold=fold)
    if neck:
        loft([(1.475, .068, .070, 0, .006), (1.51, .062, .064, 0, .004), (1.555, .060, .068, 0, -.004)], color, "head", fold=.03, step=.018)
    if full:
        hshell([1.655, 1.68, 1.708], .006, color, a0=52, a1=308, thick=.005)
        hshell([1.708, 1.73, 1.755, 1.782, 1.798], .006, color, thick=.004, cap=(False, True))


def head(skin=None, brow="33261E", iris="4A5A4C", sick=False, jaw=0.0, gore="3C1210"):
    """A sculpted face. `sick` is for the infected, whose faces show: a slack open mouth, hollow cheeks and sores."""
    skin = skin or bc.SKIN
    loft([(1.47, .056, .058, 0, .008), (1.52, .053, .055, 0, .004), (1.58, .053, .056, 0, .002)], skin, "head", kind="skin")
    fine = .0034 if sick else .0050 if BODY["calm"] else .0042
    k, long = skull()
    t = np.linspace(0, long[-1], 400)                            # rows lie closer where the face is
    thick = np.cumsum(1 + 1.1 * np.exp(-((curve(t, long, k)[:, 0] - 1.655) / .045) ** 2))
    q = curve(np.interp(np.linspace(0, 1, pieces(long[-1], fine)), (thick - thick[0]) / (thick[-1] - thick[0]), t), long, k)
    n = pieces(.50, fine)
    u = np.arange(n) / n * math.tau
    a = u - .50 * np.sin(u)                                      # more of them at the front, where the face is
    p = np.stack([q[:, 3:4] + np.sin(a) * q[:, 1:2], q[:, 4:5] - np.cos(a) * q[:, 2:3], np.repeat(q[:, :1], n, 1)], -1).reshape(-1, 3)
    x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
    face = ease((-y - .02) / .04)
    g = lambda cx, cz, rx, rz: np.exp(-((x - cx) / rx) ** 2 - ((z - cz) / rz) ** 2) * face
    f = 1.0 if sick else .4
    d = -.0075 * g(.031, 1.692, .020, .014) - .004 * f * g(.030, 1.672, .018, .008)                          # sockets, bags
    d += .0062 * g(.026, 1.712, .026, .008) + .003 * g(0, 1.708, .012, .010)                                  # brow
    d += .0055 * g(.056, 1.668, .018, .010) - .0095 * f * g(.053, 1.632, .016, .020) - .004 * g(.066, 1.722, .016, .022)   # cheekbones, cheeks, temples
    d += .004 * g(.044, 1.578, .020, .014) + .0055 * f * g(0, 1.573, .018, .012) - .003 * g(0, 1.590, .022, .006)  # jaw, chin
    tall = np.interp(z, [1.644, 1.650, 1.658, 1.672, 1.694, 1.706], [0, .011, .0225, .0165, .0065, .001]) * (.8 if sick else .9)
    wide = np.interp(z, [1.645, 1.656, 1.668, 1.70], [.013, .0125, .0085, .0065])
    if not sick:
        tall = tall * ease((z - 1.650) / .012)                    # it stays under the mask
    d += tall * np.exp(-(x / wide) ** 2) * face + .004 * g(.012, 1.654, .005, .006) - .007 * g(.0062, 1.6485, .0032, .0030)
    d -= .003 * f * np.exp(-((x - .018 - (1.655 - z) * .55) / .0045) ** 2) * (z < 1.657) * (z > 1.612) * face       # from nose to mouth
    ex, ez = (x - .031) / .0135, (z - 1.687 - .06 * (x - .031)) / (.0047 if BODY["calm"] else .0062)
    e = np.sqrt(ex ** 2 + ez ** 2)
    d += .0042 * np.exp(-((e - 1.40) / .45) ** 2) * face - .0095 * ease(((1.20 if sick else 1.02) - e) / .45) * face
    c = np.repeat(rgb(skin)[None], len(p), 0)
    def dye(k, color):
        nonlocal c
        c = c * (1 - k[:, None]) + rgb(color) * k[:, None]
    dye(.55 * f * g(.031, 1.684, .021, .013), "4A3034")
    mz = 1.622 - jaw * .6
    if sick:
        m = np.sqrt((x / .0265) ** 2 + ((z - mz) / (.0115 + jaw * .75)) ** 2 + 1e-9)
        d += .0040 * np.exp(-((m - 1.25) / .24) ** 2) * face - .019 * ease((1.12 - m) / .40) * face
        for k_ in range(4):                                       # furrows in the forehead
            d -= .0014 * np.exp(-((z - 1.726 - .008 * k_ - .003 * np.cos(x * 60)) / .0018) ** 2) * ease((.05 - x) / .02) * face
        lip = np.exp(-((m - 1.18) / .22) ** 2) * face
        dye(.6 * lip, "4B2A28")
        dye(ease((1.15 - m) / .34) * face, "160706")
        sore = ease((cloud(p * 30, 31) + .5 * cloud(p * 80, 32) - .66) / .30)
        d -= .0026 * sore
        dye(.8 * sore, "5A211C")
        torn = np.exp(-((p[:, 0] - .050) / .017) ** 2 - ((z - 1.628) / .017) ** 2) * face + .22 * cloud(p * 130, 33)
        torn = ease((torn - .42) / .16)                           # one cheek is torn open
        d -= .0065 * torn
        dye(.92 * torn, "3A0F0D")
        drip = ease((1.2 - np.abs(p[:, 0] + .004) / .019 + .5 * cloud(p * (120, 120, 18), 34)) / .5) * ease((mz - .006 - z) / .008) * face
        dye(.8 * np.clip(drip, 0, 1), gore)
    else:
        d -= .003 * np.exp(-((z - 1.622) / .0025) ** 2) * ease((.026 - x) / .006) * face
        d += .0025 * (g(0, 1.628, .018, .004) + g(0, 1.615, .016, .004))
        if BODY["hidden"]:
            d *= .3
    faces = sheet(len(q), n, True)
    ob = emit(p, faces, skin, "head", "skin", 0.0)
    normal = np.zeros(len(p) * 3)
    ob.data.vertex_normals.foreach_get("vector", normal)
    normal = normal.reshape(-1, 3) * (1, 1, .55)
    v = veins(p * 1.6) * (.0008 if sick else 0)
    p = p + normal * (d + v + .0005 * cloud(p * 160, 35))[:, None]
    ob.data.vertices.foreach_set("co", p.ravel())
    ob.data.update()
    k = .95 * (1 + .08 * cloud(p * 26, 21) + .05 * cloud(p * 120, 22))
    c = c * k[:, None] * (1 + (veins(p * 1.6) * (.9 if sick else 0))[:, None] * np.array([-.34, -.26, -.08]))
    ob.data.color_attributes["Col"].data.foreach_set("color", np.concatenate([np.clip(c, 0, 1), np.ones((len(p), 1))], 1).ravel())
    for s in (1, -1):
        eye = Vector((.0312 * s, -.0752 if sick else -.0770, 1.6868))
        ball(.0132, eye, "9A8468" if sick else "D8D2C8", "head", (1.0, 1, 1), "skin", 3)
        look = Vector((.10 * s, -1, -.04)).normalized()           # milky, with a dark edge
        for r, out, c in ((.0068, .0098, "3A332A"), (.0060, .0105, iris), (.0026, .0125, "14100E")):
            ball(r, eye + look * out, c, "head", (1, .55, 1), "skin")
        if BODY["calm"]:                                          # lids that lie on the eye, almond-shaped
            side, rise = np.radians(np.linspace(-98, 98, 27)), np.linspace(0, 1, 9)
            slit = np.maximum(0, np.cos(side * 1.25)) ** .8
            for top in (1, -1):
                edge = np.radians(17 if top > 0 else -21) * slit + math.radians(3) * np.sin(side) * s
                up = edge + (top * math.radians(88) - edge) * rise[:, None] ** 1.3
                r = .0146 + .0008 * np.exp(-(rise[:, None] / .16) ** 2)
                q = np.stack([r * np.cos(up) * np.sin(side), -r * np.cos(up) * np.cos(side), r * np.sin(up)], -1).reshape(-1, 3) + np.array(eye)
                rim = 1 - (.45 if top > 0 else .22) * np.repeat(np.exp(-(rise / .10) ** 2), len(side))
                emit(q, sheet(len(rise), len(side), False, top < 0), skin, "head", "skin", 0.0, .90 * rim)
        if brow and not BODY["hidden"]:
            rnd = random.Random(7 + s)
            for i in range(46):                                   # eyebrows, hair by hair
                t = i / 45
                at = Vector(((.013 + .036 * t) * s, 0, 1.7115 + .0065 * math.sin(t * 2.4) + rnd.uniform(-.0022, .0022)))
                r = bc.hring(at.z)
                at.y = r[4] - r[2] * math.sqrt(1 - (at.x / r[1]) ** 2) - .0052
                tip = at + Vector((.0085 * s, .0012 + .003 * t, .0022 * (1 - 1.6 * t)))
                tube([at + Vector((0, .003, 0)), (at + tip) / 2 + Vector((0, -.0014, 0)), tip], [.0010, .0009, .0003], brow, "head", "cloth", 3, caps=False)
        if BODY["hidden"]:
            continue
        # Ears: a flat shell with a rolled rim and a hollow.
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1)
        q = np.array([v.co[:] for v in bm.verts])
        f_ = [[v.index for v in t.verts] for t in bm.faces]
        bm.free()
        r = np.sqrt(q[:, 1] ** 2 + q[:, 2] ** 2)
        out = q[:, 0] * .0060
        hollow = np.where(q[:, 0] > 0, ease((.88 - r) / .45) * .0062, 0)
        ridge = np.where(q[:, 0] > 0, .0024 * np.exp(-((np.hypot((q[:, 1] - .1) * 1.4, q[:, 2] - .12) - .42) / .16) ** 2), 0)
        yy, zz = q[:, 1] * .0165 * (1 - .22 * (q[:, 2] < 0) * -q[:, 2]), q[:, 2] * .0290
        e = np.stack([(.0790 + (out - hollow + ridge) + .28 * np.clip(yy + .01, 0, 1)) * s, .014 + yy + .10 * zz, 1.674 + zz], 1)
        if sick and s < 0:
            e = e[:] - np.stack([0 * r, 0 * r, .014 * ease((q[:, 2] - .2) / .3)], 1)   # one is chewed
        emit(e, f_, skin, "head", "skin", 0.0, 1 - .35 * ease(hollow / .004), tidy=True)


def hair(color, z1=1.722, wild=False):
    """Short back and sides showing under a hat; `wild` is a whole head of matted locks."""
    bc.hshell([1.622, 1.645, 1.675, 1.705, z1], [.001, .003, .004, .004, .003], color, a0=104, a1=256, thick=.003, fold=.02)
    rnd = random.Random(12)
    for i in range(460 if wild else 480):
        a = rnd.uniform(38, 322) if wild else rnd.uniform(78, 282)
        z = rnd.uniform(1.640, 1.797) if wild else rnd.uniform(1.655, z1 + .004)
        if wild and (min(a, 360 - a) < 75 and z < 1.735 or min(a, 360 - a) < 58 or noise.noise(Vector((a * .03, z * 22, 4))) < -.22):
            continue                                              # it has come out in patches
        r = bc.hring(z)
        p = bc.ring_pt(r, a, 1, .003)
        out = Vector((p.x, (p.y - r[4]) * .8, max(0, z - 1.72) * 1.6)).normalized()
        fall = Vector((rnd.uniform(-.3, .3), .55, -1)).normalized()
        fall = (fall - out * fall.dot(out)).normalized()
        n = rnd.uniform(.022, .050) if wild else rnd.uniform(.016, .026)
        pts = [p, p + out * .006 + fall * n * .35, p + out * .007 + fall * n * .7, p + out * rnd.uniform(.001, .007) + fall * n]
        tube(pts, [.0010, .0030, .0023, .0004] if wild else [.0006, .0015, .0012, .0003], color, "head", "cloth", 4, .45, out, False, tone=None)


# --- Shading ---------------------------------------------------------------

def bake_ao(meshes, rays=18, dist=.22):
    """As in build_characters: darken creases and layered gear. Reads and writes everything in one go."""
    from mathutils.bvhtree import BVHTree
    pts, normals, polys, at = [], [], [], 0
    for m in meshes:
        n = len(m.data.vertices)
        p, q = np.zeros(n * 3), np.zeros(n * 3)
        m.data.vertices.foreach_get("co", p)
        m.data.vertex_normals.foreach_get("vector", q)
        pts.append(p.reshape(-1, 3))
        normals.append(q.reshape(-1, 3))
        polys += [[i + at for i in f.vertices] for f in m.data.polygons]
        at += n
    tree = BVHTree.FromPolygons(np.concatenate(pts).tolist(), polys)
    z = (np.arange(rays) + .5) / rays
    r, a = np.sqrt(1 - z * z), np.arange(rays) * 2.39996
    dirs = np.stack([r * np.cos(a), r * np.sin(a), z], 1)
    for m, p, n in zip(meshes, pts, normals):
        side = np.cross(n, np.where(np.abs(n[:, 2:]) < .9, [[0, 0, 1.]], [[1., 0, 0]]))
        side /= np.maximum(1e-9, np.linalg.norm(side, axis=1, keepdims=True))
        up = np.cross(n, side)
        start = [Vector(q) for q in (p + n * .003).tolist()]
        occ = np.zeros(len(p))
        for d in dirs:
            ways = (side * d[0] + up * d[1] + n * d[2]).tolist()
            hit = [tree.ray_cast(s, w, dist)[3] for s, w in zip(start, ways)]
            occ += d[2] * np.array([0 if h is None else (1 - h / dist) ** .7 for h in hit])
        k = (1.08 + (.34 - 1.08) * np.minimum(1, occ / dirs[:, 2].sum() * 1.25)) * (.86 + .18 * (n[:, 2] * .5 + .5))
        c = np.zeros(len(p) * 4)
        col = m.data.color_attributes["Col"].data
        col.foreach_get("color", c)
        c = c.reshape(-1, 4)
        c[:, :3] *= k[:, None]
        col.foreach_set("color", c.ravel())


# --- Getting the size right -------------------------------------------------

def count(meshes): return sum(len(p.vertices) - 2 for m in meshes for p in m.data.polygons)


def tuned(name, build, wanted):
    """Build it at whatever fineness gives the triangles wanted. Returns what build() does."""
    global STEP
    STEP = .011
    for _ in range(3):
        for ob, _, _ in bc.parts:
            bpy.data.objects.remove(ob)
        bc.parts.clear()
        SKINS.clear()
        random.seed(sum(map(ord, name)))
        BODY.update(PLAIN)
        st = build()
        n = count([ob for ob, _, _ in bc.parts])
        if abs(n / wanted - 1) < .06:
            break
        STEP = max(.004, min(.028, STEP * (n / wanted) ** .62))
    return st


def trimmed(meshes, wanted):
    """Bring them down to `wanted` triangles between them. Flat stretches give theirs up first."""
    ratio = wanted / count(meshes)
    for m in meshes if ratio < 1 else []:
        d = m.modifiers.new("Trim", 'DECIMATE')
        d.ratio = ratio
        bpy.context.view_layer.objects.active = m
        bpy.ops.object.modifier_move_to_index(modifier="Trim", index=0)
        bpy.ops.object.modifier_apply(modifier="Trim")


def soften(me):
    """Skin has no hard edges, and cloth only where it's cut."""
    me.set_sharp_from_angle(angle=math.radians(60))
    skin = {i for i, m in enumerate(me.materials) if m.name == "t_skin"}
    smooth = {k for p in me.polygons if p.material_index in skin for k in p.edge_keys}
    for e in me.edges:
        if e.use_edge_sharp and e.key in smooth:
            e.use_edge_sharp = False


def thinner(meshes, name, wanted):
    """One copy of it all, with about `wanted` triangles, on the same bones."""
    copies = []
    for part in meshes:
        m = part.copy()
        m.data = part.data.copy()
        bpy.context.collection.objects.link(m)
        copies.append(m)
    m = copies[0]
    if len(copies) > 1:
        bpy.ops.object.select_all(action='DESELECT')
        for c in copies:
            c.select_set(True)
        bpy.context.view_layer.objects.active = m
        bpy.ops.object.join()
    m.name = m.data.name = name
    if name == "far":
        bm = bmesh.new()
        bm.from_mesh(m.data)
        trim = bm.verts.layers.float["trim"]
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v[trim] > .5], context='VERTS')
        bm.to_mesh(m.data)
        bm.free()
    d = m.modifiers.new("Slim", 'DECIMATE')
    d.ratio = wanted / count([m])
    bpy.context.view_layer.objects.active = m
    bpy.ops.object.modifier_move_to_index(modifier="Slim", index=0)
    bpy.ops.object.modifier_apply(modifier="Slim")
    soften(m.data)
    if name == "far":          # just inside the body, or its shadow would fall on the body itself
        n = [v.normal.copy() for v in m.data.vertices]
        for v, q in zip(m.data.vertices, n):
            v.co -= q * .012
    return m
