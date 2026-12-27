"""Builds the rocks, gold ore, bushes and small ground plants.

Run:  blender --background --factory-startup --python build_rocks.py -- <glb output folder>
Writes rocks.blend and preview_rocks.png next to this file, and one .glb per model. The ones these took
over from are kept in rocks.blend, in the hidden collection "_Backup" (taken from island.blend).

Rocks run to 50-100 thousand triangles: a block broken along flat planes, then worn, cracked and pitted.
Godot thins them out by itself with distance. The lighter ones they replaced are in archive-rocks.

The game sizes rocks by their width, and gives them a box four fifths as wide to bump into, so they
should fill their outline. The berries on a bush are a second object, "berries", hidden once picked.
"""
import bpy, bmesh, math, os, sys, random
import numpy as np
from mathutils import Vector, Matrix, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_landmarks as L
from build_island import Shape, col, mix, rnd, material, OUT, HERE, MOSS, LEAF, LEAF_D, LEAF_L
import surfaces

STONE, STONE_D, STONE_L, WARM = "72706A", "45443F", "8C8981", "7A6F62"
ORE, ORE_D, GOLD, GOLD_D = "5C5650", "35322F", "D9A93A", "9A6E1E"
HEATH, HEATH_D, HEATH_L, TWIG = "6B6A42", "37381F", "8F8455", "5A4634"
UP = Vector((0, 0, 1))


# --- Stone -----------------------------------------------------------------

def lattice(p, seed):
    """Smooth noise, about -1 to 1, at each row of p."""
    i = np.floor(p).astype(np.int64)
    f = p - i
    u = f * f * f * (f * (f * 6 - 15) + 10)
    out = np.zeros(len(p))
    for c in range(8):
        o = np.array([c & 1, c >> 1 & 1, c >> 2 & 1])
        g = scatter(i + o, seed) * 2 - 1
        w = np.prod(np.where(o, u, 1 - u), axis=1)
        out += w * ((f - o) * g).sum(1)
    return out * 1.6


def scatter(i, seed):
    """Three random numbers for each whole-numbered point."""
    h = (i[:, 0] * 73856093 ^ i[:, 1] * 19349663 ^ i[:, 2] * 83492791 ^ seed * 2654435761) & 0xffffffff
    out = []
    for _ in range(3):
        h = (h ^ h >> 15) * 2246822519 & 0xffffffff
        h = (h ^ h >> 13) * 3266489917 & 0xffffffff
        out.append((h ^ h >> 16) & 0xffffff)
    return np.stack(out, 1) / 0xffffff


def layers(p, seed, octaves, gain=.5):
    return sum(gain ** k * lattice(p * 2 ** k, seed + k) for k in range(octaves))


def cracks(p, seed):
    """0 along the walls between scattered cells, rising inside them."""
    i = np.floor(p).astype(np.int64)
    one, two = np.full(len(p), 9.0), np.full(len(p), 9.0)
    for o in np.ndindex(3, 3, 3):
        c = i + np.array(o) - 1
        d = np.linalg.norm(c + scatter(c, seed) - p, axis=1)
        two = np.minimum(two, np.maximum(one, d))
        one = np.minimum(one, d)
    return two - one


BALLS = {}

def ball(n):
    """Directions spread over a sphere, and the 20 n^2 triangles between them."""
    if n not in BALLS:
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1)
        bm.verts.ensure_lookup_table()
        corners = np.array([v.co for v in bm.verts])
        pts, tris = [], []
        for face in bm.faces:
            a, b, c = (corners[v.index] for v in face.verts)
            at = {}
            for i in range(n + 1):
                for j in range(n + 1 - i):
                    at[i, j] = len(pts)
                    pts.append((a * (n - i - j) + b * i + c * j) / n)
            for i in range(n):
                for j in range(n - i):
                    tris.append((at[i, j], at[i + 1, j], at[i, j + 1]))
                    if i + j < n - 1:
                        tris.append((at[i + 1, j], at[i + 1, j + 1], at[i, j + 1]))
        bm.free()
        pts = np.array(pts)
        _, first, same = np.unique(np.round(pts * 1e5).astype(np.int64), axis=0, return_index=True, return_inverse=True)
        pts = pts[first]
        BALLS[n] = pts / np.linalg.norm(pts, axis=1)[:, None], same.reshape(-1)[np.array(tris)]
    return BALLS[n]


class Hewn:
    """A block broken along flat planes, its edges worn round and its faces weathered."""
    def __init__(self, size, cuts, up=.0, flat_top=0.0, halves=None, bands=0.0, rough=1.0):
        self.size, self.bands, self.rough = np.array(size, float), bands, rough
        self.seed = random.getrandbits(20)
        planes = []
        for i in range(cuts):  # spread evenly, then jostled
            z = 1 - 2 * (i + .5) / cuts
            a = i * 2.39996 + rnd(-.45, .45)
            q = math.sqrt(1 - z * z)
            planes.append((Vector((math.cos(a) * q, math.sin(a) * q, z + up)).normalized(), rnd(.80, 1.0)))
        if flat_top:
            planes.append((Vector((rnd(-.12, .12), rnd(-.12, .12), 1)).normalized(), flat_top))
        for k in range(6):  # never longer than this any way, however few the cuts
            planes.append((Vector([(1 if k % 2 else -1) * (i == k // 2) for i in range(3)]), 1.12))
        self.heart = np.zeros(3)
        if halves:  # keep one side of a split
            side, gap = halves
            n = Vector((-side / size[0], .18 * side / size[1], .12 * side / size[2]))
            n = Vector((n.x * size[0] ** 2, n.y * size[1] ** 2, n.z * size[2] ** 2))
            planes.append((n.normalized(), n.normalized().x * side * gap / size[0]))
            self.heart = np.array([side * .45, 0, 0])
        self.n = np.array([p for p, _ in planes])
        self.far = np.array([f for _, f in planes]) - self.n @ self.heart

    def out(self, d):
        """The surface in each direction, and how deep in a hollow it lies."""
        lean = np.maximum(d @ self.n.T, 1e-9) / self.far
        r = (lean ** 34).sum(1) ** (-1 / 34)      # like the nearest plane, but rounded where they meet
        p = (d * r[:, None] + self.heart) * self.size
        away = d / self.size
        away /= np.linalg.norm(away, axis=1)[:, None]
        big = min(1.0, float(self.size.min()))    # small stones have small marks
        q = p / big
        lumps = .045 * layers(q * 1.5, self.seed, 3)
        grit = .017 * layers(q * 6.5, self.seed + 9, 3, .55)
        bent = q + .16 * np.stack([lattice(q * 2.6, self.seed + 20 + k) for k in range(3)], 1)
        wall = cracks(bent * 1.25, self.seed + 30)
        split = -.050 * np.exp(-(wall / .045) ** 2) * np.clip(.35 + 1.6 * lattice(q * 1.1, self.seed + 40), 0, 1)
        chip = -.030 * np.clip(layers(q * 3.1, self.seed + 50, 2) - .22, 0, .5) * 2
        h = lumps + grit + split + chip
        if self.bands:      # beds of harder and softer stone
            z = p[:, 2] * 9 + 1.6 * lattice(q * 1.1, self.seed + 60) + .5 * lattice(q * 4, self.seed + 61)
            step = z - np.floor(z)
            h = h - self.bands * .16 * np.exp(-((step - .5) / .17) ** 2) * (1 - np.abs(away[:, 2]))
        h = h * self.rough
        return p + away * (h * big)[:, None], h - lumps * self.rough


class Stone:
    """Collects blocks into one mesh, smooth all over: the edges are really there."""
    def __init__(self):
        self.p, self.c, self.t, self.m, self.count, self.mats = [], [], [], [], 0, []

    def add(self, pts, tris, colours, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        self.p.append(pts)
        self.c.append(colours)
        self.t.append(tris + self.count)
        self.m.append(np.full(len(tris), self.mats.index(mat)))
        self.count += len(pts)

    def build(self, name):
        p, c, t, m = (np.concatenate(x) for x in (self.p, self.c, self.t, self.m))
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(p))
        me.vertices.foreach_set("co", p.astype(np.float32).ravel())
        me.loops.add(t.size)
        me.loops.foreach_set("vertex_index", t.astype(np.int32).ravel())
        me.polygons.add(len(t))
        me.polygons.foreach_set("loop_start", np.arange(0, t.size, 3, dtype=np.int32))
        me.polygons.foreach_set("material_index", m.astype(np.int32))
        me.polygons.foreach_set("use_smooth", np.ones(len(t), bool))
        for k in self.mats:
            me.materials.append(material(k))
        a = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
        a.data.foreach_set("color", np.concatenate([np.clip(c, 0, 1), np.ones((len(c), 1))], 1).astype(np.float32).ravel())
        me.color_attributes.active_color = a
        me.update()
        me.validate()
        o = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(o)
        return o


def facing(p, t):
    n = np.zeros_like(p)
    f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    for k in range(3):
        np.add.at(n, t[:, k], f)
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


def rock_paint(c0, c1, c2, moss, ground=0.0, bands=0.0):
    """Lighter on top, dirtier low down and in the cracks, moss where rain settles."""
    base, dark, light, green = (np.array(col(c)) for c in (c0, c1, c2, MOSS))
    seed, tone = random.getrandbits(20), rnd(.93, 1.06)

    def blend(a, b, k):
        k = np.clip(k, 0, 1)[:, None]
        return a * (1 - k) + b * k

    def paint(p, n, deep):
        up = n[:, 2]
        k2, k3 = layers(p * 1.7, seed, 3), layers(p * 7, seed + 5, 2)
        c = blend(dark, base, .66 + .40 * up + .45 * k2 + .25 * k3)
        c = blend(c, light, np.maximum(0, up - .3) * .5 + np.maximum(0, k3 - .2) * .8 + np.clip(deep * 14, 0, .5))
        c = blend(c, light * .9 + base * .2, (layers(p * 3.3, seed + 11, 2) - .42) * 5 * (up > -.2))   # pale lichen
        if bands:
            c = c * (1 - bands * np.maximum(0, np.sin(p[:, 2] * 21 + 2 * k2)))[:, None]
        if moss:
            c = blend(c, green * (.8 + .5 * k3)[:, None], moss * ((up - .45) * 2.2 + 1.1 * k2 + .5 * k3 + .25 * n[:, 1]) + np.clip(-deep * 9, 0, .35) * moss * (up > 0))
        c = c * (1 + np.clip(deep * 16, -.62, .12))[:, None]
        return c * tone * (.62 + .38 * np.clip((p[:, 2] - ground) / .28, 0, 1))[:, None]
    return paint


def block(s, at, size, cuts=13, turn=0.0, tilt=(0, 0), paint=None, mat="solid", n=12, up=.0, flat_top=0.0, halves=None, bands=0.0, rough=1.0):
    """`n` sets the detail: 20 n^2 triangles. Returns the block and where it went, to find its surface again."""
    b = Hewn(size, cuts, up, flat_top, halves, bands, rough)
    d, t = ball(n)
    p, deep = b.out(d)
    m = Matrix.Translation(at) @ Matrix.Rotation(turn, 4, 'Z') @ Matrix.Rotation(tilt[0], 4, 'X') @ Matrix.Rotation(tilt[1], 4, 'Y')
    r = np.array(m)
    p = p @ r[:3, :3].T + r[:3, 3]
    s.add(p, t, (paint or rock_paint(STONE, STONE_D, STONE_L, 0))(p, facing(p, t), deep), mat)
    return b


def rubble(s, count, r, small, big, moss=.5, c=STONE, start=0.0, sweep=math.tau):
    for i in range(count):
        a = start + sweep * (i + rnd(.1, .9)) / count
        k = rnd(small, big)
        block(s, (math.cos(a) * r[0], math.sin(a) * r[1], k * .25), (k * rnd(.9, 1.25), k, k * rnd(.6, .85)), 9, rnd(0, 6), (rnd(-.2, .2), rnd(-.2, .2)),
            rock_paint(c, STONE_D, STONE_L, moss))


def rock_a():
    """A big mossy boulder, half sunk."""
    random.seed(91)
    s = Stone()
    block(s, (0, 0, .42), (1.02, .92, .80), 17, .3, (.06, -.05), rock_paint(STONE, STONE_D, STONE_L, 1.0), n=62)
    rubble(s, 5, (1.0, .92), .16, .30, .8, start=-.6, sweep=3.6)
    return [s.build("rock")]


def rock_b():
    """One that frost has split in two."""
    random.seed(92)
    s = Stone()
    for side, tilt in ((-1, -.05), (1, .15)):
        random.seed(921)  # the same block both times
        block(s, (side * .11, side * .03, .42), (1.12, .84, .88), 17, 0, (0, tilt), rock_paint(WARM, STONE_D, STONE_L, .7), halves=(side, .03), n=44)
    random.seed(922)
    for i in range(4):  # chips in the gap
        k = rnd(.07, .13)
        block(s, (rnd(-.06, .10), -.66 + i * .40, .06), (k, k, k * .8), 8, rnd(0, 6), n=8, paint=rock_paint(WARM, STONE_D, STONE_L, .3))
    rubble(s, 3, (1.12, .90), .15, .24, .5, WARM, 2.2, 2.4)
    return [s.build("rock")]


def rock_c():
    """Slabs lying in layers."""
    random.seed(93)
    s = Stone()
    z = -.06
    for i, (w, d, h, x, y) in enumerate(((1.12, .92, .24, 0, 0), (1.02, .86, .17, -.05, .06), (.88, .70, .22, .10, .02), (.60, .50, .14, -.02, .08))):
        block(s, (x, y, z + h), (w, d, h * 1.25), 13, .25 * i - .2, (rnd(-.04, .04), .07), rock_paint(WARM if i % 2 else STONE, STONE_D, STONE_L, .9 if i > 1 else .4, bands=.12), flat_top=.8, bands=.35, n=(36, 34, 32, 28)[i])
        z += h * 1.75
    rubble(s, 3, (1.14, .94), .13, .22, .4, WARM, .4, 2.0)
    return [s.build("rock")]


def rock_d():
    """A leaning tooth of bare rock."""
    random.seed(94)
    s = Stone()
    block(s, (0, .05, .50), (.80, .70, 1.02), 16, .2, (.13, .16), rock_paint(STONE, STONE_D, STONE_L, .45, bands=.08), up=.12, bands=.16, n=54)
    block(s, (-.52, -.30, .22), (.46, .44, .52), 12, 1.0, (-.1, -.25), rock_paint(STONE, STONE_D, STONE_L, .7), n=30)
    rubble(s, 4, (.86, .78), .13, .24, .6, start=-1.0, sweep=2.8)
    return [s.build("rock")]


def rock_e():
    """A huddle of smaller boulders."""
    random.seed(95)
    s = Stone()
    for x, y, w, h, c in ((-.42, .10, .62, .62, STONE), (.48, .22, .54, .50, WARM), (.10, -.44, .48, .40, STONE), (.74, -.36, .26, .24, STONE)):
        block(s, (x, y, h * .32), (w, w * .9, h * 1.18), 14, rnd(0, 6), (rnd(-.12, .12), rnd(-.12, .12)), rock_paint(c, STONE_D, STONE_L, .95), n=round(56 * w))
    rubble(s, 3, (.98, .74), .10, .17, .6, start=2.4, sweep=2.2)
    return [s.build("rock")]


def rock_f():
    """Low and broad, worn smooth on top and thick with moss."""
    random.seed(96)
    s = Stone()
    block(s, (0, 0, .24), (1.10, .86, .56), 18, 0, (.05, .09), rock_paint(STONE, STONE_D, STONE_L, 1.35), flat_top=.86, n=56, rough=.8)
    block(s, (.62, .52, .16), (.40, .36, .34), 12, .7, (0, -.1), rock_paint(WARM, STONE_D, STONE_L, .9), n=24)
    rubble(s, 3, (1.08, .84), .12, .22, .9, start=3.2, sweep=2.4)
    return [s.build("rock")]


def nugget(s, at, r, d):
    """A lump of gold standing out of the stone along d."""
    a, b = np.array(col(GOLD)), np.array(col(GOLD_D))
    k = rnd(.88, 1.08)
    h = Hewn((r, r, r * 1.1), 12, rough=1.3)
    way, t = ball(8)
    p, deep = h.out(way)
    m = np.array(Matrix.Translation(at) @ Vector(d).to_track_quat('Z', 'Y').to_matrix().to_4x4() @ Matrix.Rotation(rnd(0, 6), 4, 'Z'))
    p = p @ m[:3, :3].T + m[:3, 3]
    n = facing(p, t)
    s.add(p, t, (b + (a - b) * np.clip(.60 + .5 * n[:, 2:3] + 8 * deep[:, None], 0, 1)) * k, "gold")


def ore(seed, size, veins, extra):
    """Dark rock with gold running through it in seams."""
    random.seed(seed)
    s = Stone()
    at = np.array((0, 0, size[2] * .52))
    rock = block(s, at, size, 16, 0, (0, 0), rock_paint(ORE, ORE_D, STONE, .12), n=48)

    def surface(d):
        p, _ = rock.out(d / np.linalg.norm(d, axis=1)[:, None])
        return p + at
    gold, dull = np.array(col(GOLD)), np.array(col(GOLD_D))
    for axis, a0, a1, count in veins:
        axis = Vector(axis).normalized()
        u = np.array(axis.orthogonal().normalized())
        v = np.cross(np.array(axis), u)
        axis = np.array(axis)
        along = np.linspace(a0, a1, count * 32 + 1)
        mark = random.getrandbits(20)
        wander = np.stack([along * 3, np.zeros_like(along), np.zeros_like(along)], 1)
        mid = .10 * np.sin(along * 5) + .05 * lattice(wander * 1.7, mark)
        wide = .050 + .045 * lattice(wander * 2.3, mark + 1) + .022 * lattice(wander * 9, mark + 2)
        wide = np.maximum(wide, .012)
        wide *= np.clip(np.minimum(along - a0, a1 - along) * 6, 0, 1) if a1 - a0 < 6.2 else 1
        rows = []
        for k in np.linspace(-1, 1, 9):     # across the seam: a low rounded ridge, sunk at the sides
            d = u * np.cos(along)[:, None] + v * np.sin(along)[:, None] + axis * (mid + k * wide)[:, None]
            p = surface(d)
            out = d / np.linalg.norm(d, axis=1)[:, None]
            rise = .020 * (1 - k * k) ** .6 * (1 + .9 * lattice(wander * 11 + k * 3, mark + 3)) - .008
            rows.append(p + out * rise[:, None])
        p = np.stack(rows, 1)               # along, across
        long, across = p.shape[:2]
        i, j = np.meshgrid(np.arange(long - 1), np.arange(across - 1), indexing="ij")
        q = (i * across + j).ravel()
        t = np.concatenate([np.stack([q, q + across, q + across + 1], 1), np.stack([q, q + across + 1, q + 1], 1)])
        p = p.reshape(-1, 3)
        if (facing(p, t) * (p - at)).sum() < 0:
            t = t[:, ::-1]
        shade = np.clip(.62 + .6 * lattice(p * 9, mark + 4), 0, 1)[:, None]
        s.add(p, t, dull + (gold - dull) * shade, "gold")
        for i in range(count):
            a = i * 32 + 11
            d = u * math.cos(along[a]) + v * math.sin(along[a]) + axis * mid[a]
            spot = surface(d[None])[0]
            if spot[2] > .06:
                out = Vector(d).normalized()
                nugget(s, spot, rnd(.045, .085), (out + Vector((rnd(-.4, .4), rnd(-.4, .4), rnd(-.1, .4)))).normalized())
                near = surface((d + np.array([rnd(-.09, .09) for _ in range(3)]))[None])[0]   # and a smaller one by it
                nugget(s, near, rnd(.025, .045), out)
    for i in range(extra):
        a = rnd(0, 6.28)
        k = rnd(.10, .20)
        block(s, (math.cos(a) * size[0] * .98, math.sin(a) * size[1] * .98, k * .3), (k * 1.2, k, k * .8), 9, rnd(0, 6), paint=rock_paint(ORE, ORE_D, STONE, .1))
        if i % 2 == 0:
            nugget(s, (math.cos(a) * size[0] * .98, math.sin(a) * size[1] * .98, k * .95), .05, UP)
    return [s.build("rock")]


def pebbles():
    """A scatter of loose stones."""
    random.seed(97)
    s = Stone()
    for i in range(8):
        a, r = i * 2.4, .12 * math.sqrt(i) * 1.3
        k = rnd(.05, .13) if i else .15
        block(s, (math.cos(a) * r, math.sin(a) * r, k * .28), (k * rnd(1, 1.3), k, k * .7), 8, rnd(0, 6), n=5, paint=rock_paint(WARM if i % 3 == 0 else STONE, STONE_D, STONE_L, .3))
    return [s.build("stones")]


# --- Plants ----------------------------------------------------------------

def wood(s, pts, radii, c0, c1, n=8, roots=0, spread=1.0, moss=0.0, rough=.14, end=True, start=False):
    """A trunk or branch. `roots` ridges flare out near the ground; moss creeps up one side. `start`
    and `end` close it off."""
    pts = [Vector(p) for p in pts]
    c0, c1, green = col(c0), col(c1), col(MOSS)
    phase, off = rnd(0, 6), Vector((rnd(0, 50), rnd(0, 50), 0))
    tones = [rnd(.78, 1.12) for _ in range(n)]
    rings = []
    for i, (p, r) in enumerate(zip(pts, radii)):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = d.orthogonal().normalized() if abs(d.z) < .9 else (Vector((1, 0, 0)) - d * d.x).normalized()
        b = d.cross(a)
        flare = max(0, 1 - max(p.z, 0) / .85) ** 2 if roots else 0
        ring = []
        for k in range(n):
            t = math.tau * k / n
            o = a * math.cos(t) + b * math.sin(t)
            ridge = max(0, math.cos(roots * t + phase)) if roots else 0
            w = 1 + rough * noise.noise(Vector((k * 1.7, p.z * 1.3, r * 9)) + off) + flare * ridge * spread
            c = mix(c0, c1, i / max(1, len(pts) - 1)) * tones[k] * (1 - .35 * flare * (1 - ridge))
            if moss:
                c = mix(c, green, moss * (o.y * .5 + .5) * max(0, 1 - max(p.z, 0) / 1.8) + .5 * moss * noise.noise(p * 2 + o + off))
            ring.append(s.vert(p + o * r * w, o + d * .001 + UP * .35 * flare, c))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(n):
            s.face([a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]], "solid")
    if end:
        s.face(rings[-1], "solid")
    if start:
        s.face(rings[0][::-1], "solid")
    return rings


def foliage(s, c, r, sprays, lo, hi, tints, flat=.82, size=(.38, .56), narrow=.30, lift=.35, tone=1.0):
    """A dark ragged heart with leaf sprays standing off it."""
    c = Vector(c)
    d0, d1, d2 = tints
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r * .64)
    seed = Vector((rnd(0, 99), rnd(0, 99), 0))
    for v in bm.verts:
        v.co *= 1 + .55 * noise.noise(v.co * 2.0 / r + seed)
        v.co.z *= flat
    for f in bm.faces:
        s.face([s.vert(c + v.co, v.co, mix(d0, d1, .05 + .35 * v.co.z / r + .30 * (c.z + v.co.z - lo) / (hi - lo)) * tone * .9) for v in f.verts], "leaf")
    bm.free()
    for i in range(sprays):
        # Spread evenly over the ball, rather than by chance, so fewer do the job.
        z = 1 - 1.72 * (i + .5) / sprays
        a = i * 2.39996 + rnd(-.3, .3)
        q = math.sqrt(max(0, 1 - z * z))
        d = Vector((math.cos(a) * q, math.sin(a) * q, z))
        p = c + Vector((d.x, d.y, d.z * flat)) * r * rnd(.60, .98)
        side = d.cross(Vector((rnd(-1, 1), rnd(-1, 1), rnd(-1, 1)))).normalized()
        h = (p.z - lo) / (hi - lo)
        shade = mix(mix(d0, d1, .35 + .5 * h + .3 * d.z), d2, max(0, d.z) * .55 + (h - .6) * .5 + rnd(-.15, .15)) * tone * rnd(.85, 1.12)
        ln = r * rnd(*size)
        n = (d + UP * .35).normalized()
        for a in (-52, 0, 52):  # three leaves from one stem
            out = (Matrix.Rotation(math.radians(a + rnd(-10, 10)), 3, d.cross(side)) @ side + d * rnd(.25, .7) + UP * (lift - .35)).normalized()
            w = out.cross(d).normalized() * ln * narrow
            s.face([s.vert(p, n, shade * .72), s.vert(p + out * ln * .5 + w, n, shade), s.vert(p + out * ln, n, shade * 1.12), s.vert(p + out * ln * .5 - w, n, shade)], "leaf")


def bush():
    """Berry bush. The berries sit on the outside, where you can see them."""
    random.seed(98)
    noise.seed_set(98)
    s, b = Shape(), Shape()
    tints = (col(LEAF_D), col(LEAF) * .96, col(LEAF_L) * .92)
    lumps = (((-.05, .05, .56), .56), ((.46, .12, .40), .42), ((-.40, -.26, .38), .42), ((.12, -.44, .34), .38), ((-.22, .46, .34), .36))
    for i, (p, r) in enumerate(lumps):
        foliage(s, p, r, 24 if i == 0 else 17, -.05, 1.1, tints, .80, (.42, .62), .30, .40)
    for i in range(6):
        a = i * 1.05
        wood(s, [(math.cos(a) * .05, math.sin(a) * .05, -.05), (math.cos(a) * .30, math.sin(a) * .30, .38)], [.025, .012], TWIG, TWIG, 4, end=False)
    red, deep = col("A3262A"), col("5E1418")
    for i in range(15):
        p, r = lumps[(i * 2) % 5]
        a, z = i * 2.39996, rnd(.05, .95)
        q = math.sqrt(1 - z * z)
        d = Vector((math.cos(a) * q, math.sin(a) * q, z * .80))
        out = Vector(p) + d * r * 1.03
        for j in range(3):  # they hang in threes
            c = out + Vector((rnd(-.05, .05), rnd(-.05, .05), -.045 * j))
            k = rnd(.036, .048)
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=5, v_segments=2, radius=k)
            b.bmesh(bm, lambda p, n: mix(deep, red, .55 + .6 * n.z), "solid", Matrix.Translation(c), 180)
    return [s.build("bush"), b.build("berries")]


def shrub():
    """Dry heath: thin, wiry and bare of anything to eat."""
    random.seed(99)
    s = Shape()
    c0, c1, c2 = col(HEATH_D), col(HEATH), col(HEATH_L)
    for i in range(17):
        a = i * 2.39996
        lean = .20 + .55 * math.sqrt(i / 17)
        d = Vector((math.cos(a) * lean, math.sin(a) * lean, 1)).normalized()
        h = rnd(.42, .72) * (1.1 - .35 * lean)
        side = d.cross(Vector((math.sin(a), -math.cos(a), .3))).normalized()
        root = Vector((math.cos(a), math.sin(a), 0)) * .07
        n = (d + UP * .6).normalized()
        tip = root + d * h
        s.face([s.vert(root - side * .010, n, c0), s.vert(root + side * .010, n, c0), s.vert(tip, n, c1)], "leaf")
        for j in range(4):
            t = .38 + j * .19
            sg = 1 if j % 2 else -1
            p = root + d * h * t
            e = p + (d * .75 + side * sg * .8).normalized() * h * .30 * (1.25 - t * .6)
            w = d.cross(side) * .012 + d * .020
            tone = mix(c1, c2, t * .9 + rnd(-.25, .2)) * rnd(.85, 1.1)
            s.face([s.vert(p, n, tone * .7), s.vert(p.lerp(e, .55) + w, n, tone), s.vert(e, n, tone * 1.12), s.vert(p.lerp(e, .55) - w, n, tone)], "leaf")
    return [s.build("shrub")]


def mushrooms():
    random.seed(100)
    s = Shape()
    for x, y, h, r, tip in ((0, 0, .15, .072, .15), (.10, .04, .105, .055, -.3), (-.07, .085, .085, .050, .3), (.03, -.095, .06, .038, 0)):
        stem = [s.vert((x + math.cos(k * math.tau / 5) * q, y + math.sin(k * math.tau / 5) * q, z), (math.cos(k * math.tau / 5), math.sin(k * math.tau / 5), 0), col(c)) for q, z, c in ((.017, -.02, "8F846F"), (.012, h, "C2B8A2")) for k in range(5)]
        for k in range(5):
            s.face([stem[k], stem[(k + 1) % 5], stem[5 + (k + 1) % 5], stem[5 + k]], "solid")
        n, rings = 7, []
        for q, z, c in ((.25, -.10, "A89C86"), (1.0, -.16, "7A5A40"), (.86, .28, "8A6A4C"), (.45, .60, "9C7A58")):
            rings.append([s.vert((x + math.cos(k * math.tau / n) * r * q, y + math.sin(k * math.tau / n) * r * q, h + r * z + math.cos(k * math.tau / n) * r * q * tip), (math.cos(k * math.tau / n), math.sin(k * math.tau / n), -1 if z == -.10 else .3 + z * 2), col(c)) for k in range(n)])
        for a, b in zip(rings, rings[1:]):
            for k in range(n):
                s.face([a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]], "solid")
        s.face(rings[-1], "solid")
    return [s.build("mushrooms")]


MODELS = [
    ("rock_a", rock_a), ("rock_b", rock_b), ("rock_c", rock_c), ("rock_d", rock_d), ("rock_e", rock_e), ("rock_f", rock_f),
    ("ore_a", lambda: ore(101, (.92, .84, .90), [((.3, .2, 1), 0, 6.28, 10), ((1, -.4, .5), .6, 3.4, 5)], 4)),
    ("ore_b", lambda: ore(102, (.84, .80, 1.0), [((-.5, .5, 1), 0, 6.28, 10), ((.9, .6, .2), .2, 3.0, 5)], 3)),
    ("bush", bush), ("shrub", shrub), ("pebbles", pebbles), ("mushrooms", mushrooms),
]


def keep_old():
    """The originals, out of sight."""
    home = bpy.data.collections.new("_Backup")
    bpy.context.scene.collection.children.link(home)
    with bpy.data.libraries.load(os.path.join(HERE, "island.blend")) as (src, dst):
        dst.objects = [n for n in src.objects if n.split("_")[0] in ("rock", "ore", "bush", "mushrooms")]
    for o in dst.objects:
        home.objects.link(o)
    home.hide_render = True
    bpy.context.view_layer.layer_collection.children["_Backup"].hide_viewport = True
    print("KEPT", len(dst.objects), "originals")


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(OUT, exist_ok=True)
    home = bpy.data.collections.new("Nature")
    bpy.context.scene.collection.children.link(home)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children["Nature"]
    x, y = 0, 0
    for name, build in MODELS:
        obs = build()
        bpy.ops.object.select_all(action='DESELECT')
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE')
        surfaces.finish(os.path.join(OUT, name + ".glb"), "island")
        lo = [min(v.co[i] for o in obs for v in o.data.vertices) for i in range(3)]
        hi = [max(v.co[i] for o in obs for v in o.data.vertices) for i in range(3)]
        print("BUILT %-10s %5d tris  %.2f wide %.2f high %.2f deep  middle %.2f %.2f" % (name, sum(len(p.vertices) - 2 for o in obs for p in o.data.polygons), hi[0] - lo[0], hi[2], hi[1] - lo[1], (hi[0] + lo[0]) / 2, (hi[1] + lo[1]) / 2))
        if name == "ore_a":
            x, y = 0, -3.2
        for o in obs:
            o.location += Vector((x, y, 0))
            o.name = name if o is obs[0] else name + "_" + o.name.split(".")[0]
        x += 2.9 if y == 0 or name.startswith("ore") else 2.0
    keep_old()
    look = L.studio()
    extra = os.environ.get("CLOSEUPS")
    if extra:
        for name, at, to, lens in (("rocks", (2.9, 1.7, 4.6), (2.9, .4, 0), 27), ("rocks2", (11.6, 1.7, 4.6), (11.6, .4, 0), 27), ("ore", (1.4, 1.7, 8.2), (1.4, .6, 3.2), 26), ("plants", (8.3, 1.4, 6.4), (8.3, .3, 3.2), 30)):
            look(at, to, lens, (1000, 520), os.path.join(extra, "rk_%s.png" % name))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "rocks.blend"))
    look((7.2, 3.6, 11.5), (7.2, .4, 1.2), 27, (1800, 720), os.path.join(HERE, "preview_rocks.png"))
    print("DONE")


if __name__ == "__main__":
    main()
