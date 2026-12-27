"""Builds Carcasses' scenery: trees, rocks, plants, camp props and loot containers.

Run:  blender --background --factory-startup --python build_island.py -- <glb output folder>
Writes island.blend and preview_island.png next to this file, and one .glb per model.

No textures: colour and soft shading are vertex colours. Two materials matter to the game:
"leaf" (swapped for a swaying shader) and "solid". Models stand on z = 0, in metres.
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix, noise
import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import surfaces

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[sys.argv.index("--") + 1]
MATS = {}

BARK, BARK_D, BARK_GREY = "5E4E3E", "3A3028", "77706A"
LEAF, LEAF_D, LEAF_L = "556B35", "2C3D22", "7F8F48"
PINE, PINE_D, PINE_L = "40543A", "23311F", "5E6F48"
STONE, STONE_D, MOSS = "75736C", "4D4C49", "59633A"
OLIVE, OLIVE_D, TAN, WOOD, WOOD_D = "5A5D43", "42452F", "8C7B66", "74604A", "4E4134"
SLATE, RUST, RED, RED_D, STEEL, BLACK = "4B5662", "74452F", "8A3A2C", "642A20", "6A6E73", "2A2A2C"


def srgb(c): return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
def col(h): return Vector([srgb(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)])
def mix(a, b, t):
    t = max(0, min(1, t))
    return a * (1 - t) + b * t
def rnd(a, b): return random.uniform(a, b)


def material(name):
    if name not in MATS:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes["Principled BSDF"]
        a = nt.nodes.new("ShaderNodeVertexColor")
        a.layer_name = "Col"
        nt.links.new(a.outputs[0], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = .35 if name == "gold" else .95
        b.inputs["Metallic"].default_value = .7 if name == "gold" else 0
        MATS[name] = m
    return MATS[name]


class Shape:
    """A mesh with explicit normals and colours for every vertex."""
    def __init__(self):
        self.v, self.n, self.c, self.f, self.m, self.mats = [], [], [], [], [], []

    def vert(self, p, n, c):
        self.v.append(Vector(p))
        self.n.append(Vector(n).normalized() if Vector(n).length > 0 else Vector((0, 0, 1)))
        self.c.append(c)
        return len(self.v) - 1

    def face(self, idx, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        self.f.append(idx)
        self.m.append(self.mats.index(mat))

    def flat(self, pts, c, mat, n=None):
        n = n or (pts[1] - pts[0]).cross(pts[2] - pts[0])
        self.face([self.vert(p, n, c) for p in pts], mat)

    def bmesh(self, bm, colour, mat, xf=Matrix(), smooth=30):
        """Add a bmesh, flat or smooth by angle. colour(point, normal) -> Vector."""
        bm.transform(xf)
        bm.normal_update()
        lim = math.radians(smooth)
        for f in bm.faces:
            idx = []
            for v in f.verts:
                n = Vector((0, 0, 0))
                for g in v.link_faces:
                    if f.normal.length and g.normal.length and f.normal.angle(g.normal) <= lim:
                        n += g.normal * g.calc_area()
                idx.append(self.vert(v.co, n if n.length else f.normal, colour(v.co, f.normal)))
            self.face(idx, mat)
        bm.free()

    def build(self, name):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        for m in self.mats:
            me.materials.append(material(m))
        me.polygons.foreach_set("material_index", self.m)
        me.polygons.foreach_set("use_smooth", [True] * len(self.f))
        at = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
        for i, c in enumerate(self.c):
            at.data[i].color = (max(c[0], 0), max(c[1], 0), max(c[2], 0), 1)
        me.color_attributes.active_color = at
        me.normals_split_custom_set_from_vertices(self.n)
        ob = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(ob)
        return ob


def tube(s, pts, radii, c0, c1, n=8, mat="solid", rough=.12):
    """Bark-like tube along a path."""
    rings = []
    for i, (p, r) in enumerate(zip(pts, radii)):
        p = Vector(p)
        d = (Vector(pts[min(i + 1, len(pts) - 1)]) - Vector(pts[max(i - 1, 0)])).normalized()
        a = d.orthogonal().normalized() if abs(d.z) < .9 else (Vector((1, 0, 0)) - d * d.x).normalized()
        b = d.cross(a)
        ring = []
        for k in range(n):
            t = math.tau * k / n
            o = a * math.cos(t) + b * math.sin(t)
            w = 1 + rough * noise.noise(Vector((k * 1.7, p.z * 1.3, r * 9)))
            ring.append(s.vert(p + o * r * w, o, mix(c0, c1, i / max(1, len(pts) - 1)) * (.82 + .3 * ((k * 7) % 3) / 2)))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(n):
            s.face([a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]], mat)
    s.face(rings[-1], mat)


# --- Trees -----------------------------------------------------------------

def leaf_clump(s, c, r, cards, lo, hi, tone=1.0):
    """A dark ragged core with leaf sprays standing off it."""
    c = Vector(c)
    d0, d1, d2 = col(LEAF_D), col(LEAF), col(LEAF_L)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r * .66)
    seed = Vector((rnd(0, 99), rnd(0, 99), 0))
    for v in bm.verts:
        v.co *= 1 + .55 * noise.noise(v.co * 2.0 / r + seed)
        v.co.z *= .82
    for f in bm.faces:
        idx = []
        for v in f.verts:
            up = v.co.z / r
            h = (c.z + v.co.z - lo) / (hi - lo)
            idx.append(s.vert(c + v.co, v.co, mix(d0, d1, .05 + .35 * up + .30 * h) * tone * .9))
        s.face(idx, "leaf")
    bm.free()
    for _ in range(cards):
        d = Vector((rnd(-1, 1), rnd(-1, 1), rnd(-.75, 1)))
        if d.length < .1:
            continue
        d.normalize()
        p = c + Vector((d.x, d.y, d.z * .82)) * r * rnd(.58, 1.02)
        side = d.cross(Vector((rnd(-1, 1), rnd(-1, 1), rnd(-1, 1)))).normalized()
        h = (p.z - lo) / (hi - lo)
        shade = mix(mix(d0, d1, .35 + .5 * h + .3 * d.z), d2, max(0, d.z) * .55 + (h - .6) * .5 + rnd(-.15, .15)) * tone * rnd(.85, 1.12)
        size = r * rnd(.34, .52)
        for a in (-52, 0, 52):  # three leaves from one stem
            out = (Matrix.Rotation(math.radians(a + rnd(-10, 10)), 3, d.cross(side)) @ side + d * rnd(.25, .7)).normalized()
            w = out.cross(d).normalized() * size * .30
            q = [p, p + out * size * .5 + w, p + out * size, p + out * size * .5 - w]
            n = (d + Vector((0, 0, .35))).normalized()
            s.face([s.vert(q[0], n, shade * .72), s.vert(q[1], n, shade), s.vert(q[2], n, shade * 1.12), s.vert(q[3], n, shade)], "leaf")


def oak(seed, height=8.0, spread=2.6, clumps=10, tone=1.0):
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    b0, b1 = col(BARK_D), col(BARK)
    lean = Vector((rnd(-.4, .4), rnd(-.4, .4), 0))
    fork = height * .42
    pts = [Vector((0, 0, -.3)), Vector((0, 0, .15)), Vector((0, 0, .7)) + lean * .1, Vector((0, 0, fork * .6)) + lean * .45, Vector((0, 0, fork)) + lean, Vector((0, 0, height * .7)) + lean * 1.3]
    k = height / 8.0
    tube(s, pts, [.50 * k, .36 * k, .26 * k, .22 * k, .19 * k, .08 * k], b0, b1, 9)
    top = height - 1.1 * k
    lo, hi = fork, height
    spots = [Vector((0, 0, top)) + lean * 1.4]
    for i in range(clumps - 1):
        a = i * 2.4 + rnd(-.3, .3)
        t = (i + .5) / (clumps - 1)
        z = (fork + .5 * k) * (1 - t) + (top - .3 * k) * t
        spots.append(Vector((math.cos(a), math.sin(a), 0)) * spread * k * (1.0 - .55 * t * t) * rnd(.72, 1.05) + Vector((0, 0, z)) + lean)
    for i, p in enumerate(spots):
        r = rnd(1.15, 1.55) * k
        base = pts[3].lerp(pts[5], min(1, .25 + .5 * i / len(spots)))
        mid = base.lerp(p, .5) + Vector((0, 0, -.15))
        tube(s, [base, mid, p], [.10 * k, .07 * k, .03], b1 * .8, b0, 5)
        leaf_clump(s, p, r, 74, lo, hi, tone)
    return s.build("tree")


def pine(seed, height=11.0, width=2.5, tiers=17, tone=1.0):
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    d0, d1, d2 = col(PINE_D) * tone, col(PINE) * tone, col(PINE_L) * tone
    lean = Vector((rnd(-.25, .25), rnd(-.25, .25), 0))
    tube(s, [Vector((0, 0, -.3)), Vector((0, 0, .3)), Vector((0, 0, height * .5)) + lean * .5, Vector((0, 0, height * .97)) + lean], [.36, .25, .15, .03], col(BARK_D), col(BARK), 8)
    z0 = height * .31
    for i in range(tiers):
        t = i / (tiers - 1)
        z = z0 + (height * .97 - z0) * t ** .92
        reach = width * (1 - t) ** .8 + .22
        n = 12 if t < .55 else 8
        off = rnd(0, 6)
        root = lean * (z / height)
        for j in range(n):
            a = off + math.tau * j / n + rnd(-.16, .16)
            d = Vector((math.cos(a), math.sin(a), 0))
            side = Vector((-d.y, d.x, 0))
            L = reach * rnd(.78, 1.1)
            droop = .30 + .16 * (1 - t)
            seg = 6
            shade = mix(d1, d2, .5 * t + rnd(-.1, .35)) * rnd(.86, 1.1)
            spine = [root + d * L * u + Vector((0, 0, z + .12 * L * u - droop * L * u * u)) for u in [q / seg for q in range(seg + 1)]]
            nrm = (d * .55 + Vector((0, 0, 1))).normalized()
            for q in range(seg):
                u, u2 = q / seg, (q + 1) / seg
                w = L * .27 * (1 - u * .66)
                back = d * L * .10
                m0 = s.vert(spine[q], nrm, mix(d0, shade, u * 1.3))
                m1 = s.vert(spine[q + 1], nrm, mix(d0, shade, u2 * 1.3) * 1.05)
                for sg in (-1, 1):  # drooping needle fringe either side
                    tip = s.vert(spine[q + 1] + side * sg * w - back * .2 + Vector((0, 0, -.12 * L * (1 - u * .5))), nrm + side * sg * .5, mix(d0, shade, .5 + u) * .92)
                    s.face([m0, m1, tip] if sg > 0 else [m0, tip, m1], "leaf")
        # dark heart so you can't see through the tree
        if i < tiers - 1:
            r0 = reach * .42
            ring = [s.vert(root + Vector((math.cos(math.tau * k / 7) * r0, math.sin(math.tau * k / 7) * r0, z - .15)), (math.cos(math.tau * k / 7), math.sin(math.tau * k / 7), .3), d0 * .8) for k in range(7)]
            tip = s.vert(root + Vector((0, 0, z + (height - z0) / tiers * 1.5)), (0, 0, 1), d0)
            for k in range(7):
                s.face([ring[k], ring[(k + 1) % 7], tip], "leaf")
    return s.build("tree")


def dead_tree(seed):
    random.seed(seed)
    s = Shape()
    g0, g1 = col(BARK_D), col(BARK_GREY)
    trunk = [Vector((0, 0, -.3)), Vector((0, 0, .2)), Vector((.05, .1, 2)), Vector((.2, .05, 4)), Vector((.15, -.1, 6.2))]
    tube(s, trunk, [.40, .27, .20, .13, .03], g0, g1, 8)
    for i in range(9):
        t = rnd(.35, .95)
        k = t * 4
        base = trunk[int(k)].lerp(trunk[min(int(k) + 1, 4)], k % 1)
        a = i * 2.4
        d = Vector((math.cos(a), math.sin(a), rnd(.4, .9)))
        L = rnd(.9, 1.9) * (1.25 - t * .6)
        mid = base + d * L * .55
        end = base + d * L + Vector((rnd(-.2, .2), rnd(-.2, .2), .25))
        tube(s, [base, mid, end], [.07, .045, .012], g1 * .85, g1, 5)
        tube(s, [mid, mid + Vector((rnd(-.4, .4), rnd(-.4, .4), .5))], [.03, .008], g1 * .85, g1, 4)
    return s.build("tree")


# --- Rocks and plants ------------------------------------------------------

def boulder(s, c, r, squash=.7, moss=True, cuts=11, sub=3, c0=STONE, c1=STONE_D, mat="solid"):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1)
    planes = []
    for _ in range(cuts):
        d = Vector((rnd(-1, 1), rnd(-1, 1), rnd(-.5, 1)))
        planes.append((d.normalized(), rnd(.55, .85)))
    off = Vector((rnd(0, 50), rnd(0, 50), rnd(0, 50)))
    for v in bm.verts:
        for d, lim in planes:
            over = v.co.dot(d) - lim
            if over > 0:
                v.co -= d * over
        v.co *= 1 + .07 * noise.noise(v.co * 2.6 + off)
    a, b, g = col(c0), col(c1), col(MOSS)
    def paint(p, n):
        k = noise.noise(p * 1.4 / r + off)
        c_ = mix(b, a, .55 + .45 * n.z + .3 * k)
        if moss and n.z > .45:
            c_ = mix(c_, g, (n.z - .45) * 1.5 + k * .9)
        return c_ * (.75 + .25 * min(1, max(0, (p.z) / (r * .5))))
    s.bmesh(bm, paint, mat, Matrix.Translation(c) @ Matrix.Diagonal((r * rnd(.85, 1.15), r * rnd(.8, 1.05), r * squash, 1)), 16)


def rock(seed, extra=2):
    random.seed(seed)
    s = Shape()
    boulder(s, (0, 0, .45), 1.0, rnd(.65, .85))
    for i in range(extra):
        a = rnd(0, 6.28)
        boulder(s, (math.cos(a) * 1.0, math.sin(a) * .9, .12), rnd(.28, .5), .7, sub=2)
    return s.build("rock")


def ore(seed):
    random.seed(seed)
    s = Shape()
    boulder(s, (0, 0, .5), 1.0, .85, moss=False, c0="6A645C", c1="423F3B")
    for i in range(11):
        a, e = rnd(0, 6.28), rnd(.15, 1.35)
        d = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
        p = Vector((0, 0, .5)) + Vector((d.x * .70, d.y * .66, d.z * .60))
        boulder(s, p, rnd(.10, .19), .8, False, 7, 1, "D9A93A", "9A6E1E", "gold")
    return s.build("rock")


def bush(seed):
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    for p, r in (((0, 0, .50), .55), ((.45, .1, .38), .42), ((-.40, .22, .36), .42), ((.02, -.42, .34), .40), ((-.1, .45, .34), .36)):
        leaf_clump(s, p, r, 46, -.1, 1.1, .95)
    return s.build("bush")


def fern(seed):
    random.seed(seed)
    s = Shape()
    c0, c1 = col(PINE), col(LEAF_L)
    for i in range(9):
        a = i * math.tau / 9 + rnd(-.2, .2)
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0))
        L = rnd(.45, .65)
        for q in range(5):
            u, u2 = q / 5, (q + 1) / 5
            f = lambda u: d * L * u + Vector((0, 0, L * (1.25 * u - 1.05 * u * u)))
            w = L * .24 * math.sin(math.pi * (.18 + .8 * u2))
            n = d * .3 + Vector((0, 0, 1))
            m0, m1 = s.vert(f(u), n, mix(c0, c1, u) * .8), s.vert(f(u2), n, mix(c0, c1, u2))
            for sg in (-1, 1):
                t = s.vert(f(u2) + side * sg * w + Vector((0, 0, -.02)), n, mix(c0, c1, u2) * .95)
                s.face([m0, m1, t], "leaf")
    return s.build("fern")


def flowers(seed, petal):
    random.seed(seed)
    s = Shape()
    st, pc, mid = col(LEAF), col(petal), col("A88A3A")
    for i in range(6):
        p = Vector((rnd(-.28, .28), rnd(-.28, .28), 0))
        h = rnd(.28, .48)
        top = p + Vector((rnd(-.06, .06), rnd(-.06, .06), h))
        w = Vector((.008, .006, 0))
        s.flat([p - w, p + w, top + w * .5, top - w * .5], st, "leaf", Vector((0, 0, 1)))
        r = rnd(.035, .05)
        for k in range(5):
            a = math.tau * k / 5
            o = Vector((math.cos(a), math.sin(a), .25))
            b = Vector((-math.sin(a), math.cos(a), 0))
            s.flat([top, top + o * r * .7 + b * r * .38, top + o * r * 1.15, top + o * r * .7 - b * r * .38], pc * rnd(.85, 1.05), "leaf", Vector((0, 0, 1)))
        s.flat([top + Vector((math.cos(k * 2.094) * .012, math.sin(k * 2.094) * .012, .010)) for k in range(3)], mid, "leaf", Vector((0, 0, 1)))
    return s.build("flowers")


def mushrooms(seed):
    random.seed(seed)
    s = Shape()
    for x, y, h in ((0, 0, .16), (.10, .05, .11), (-.06, .09, .09)):
        tube(s, [Vector((x, y, -.02)), Vector((x, y, h))], [.018, .014], col("A89C86"), col("C2B8A2"), 6)
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=h * .42)
        for v in bm.verts:
            v.co.z = max(v.co.z, -.004) * .7
        s.bmesh(bm, lambda p, n: mix(col("5B4332"), col("8A6A4C"), n.z), "solid", Matrix.Translation((x, y, h)), 60)
    return s.build("mushrooms")


# --- Props -----------------------------------------------------------------

def worn(c, amount=.18, ground=.35):
    """Flat colour with blotches, and grime near the ground."""
    c = col(c)
    off = Vector((rnd(0, 50), rnd(0, 50), rnd(0, 50)))
    k0 = rnd(.93, 1.06)
    return lambda p, n: c * k0 * (1 + amount * noise.noise(p * 3 + off)) * (1 - ground * max(0, 1 - max(p.z, 0) / .35))


def box(s, size, at, c, rot=(0, 0, 0), bevel=.012, paint=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, min(size) * .4), segments=1, affect='EDGES')
    r = Matrix.Rotation(rot[2], 4, 'Z') @ Matrix.Rotation(rot[1], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X')
    s.bmesh(bm, paint or worn(c), "solid", Matrix.Translation(at) @ r, 20)


def beam(s, a, b, w, c, w2=None):
    a, b = Vector(a), Vector(b)
    d = b - a
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * w, v.co.y * (w2 or w), v.co.z * d.length))
    s.bmesh(bm, worn(c), "solid", Matrix.Translation((a + b) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4(), 20)


def drum(s, at, r, h, c, n=20):
    prof = [(r * .97, 0), (r, .02), (r, h * .32), (r * 1.035, h * .335), (r * 1.035, h * .355), (r, h * .37), (r, h * .64), (r * 1.035, h * .655), (r * 1.035, h * .675), (r, h * .69),
            (r, h - .03), (r * 1.03, h - .02), (r * 1.03, h), (r * .95, h), (r * .95, h - .025), (0.001, h - .025)]
    bm = bmesh.new()
    rings = [[bm.verts.new((math.cos(math.tau * k / n) * q, math.sin(math.tau * k / n) * q, z)) for k in range(n)] for q, z in prof]
    for a, b in zip(rings, rings[1:]):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    base, rust = col(c), col(RUST)
    off = Vector((rnd(0, 50), rnd(0, 50), 0))
    def paint(p, nn):
        k = noise.noise(p * 2.2 + off) + .6 * noise.noise(p * 6 + off)
        return mix(base, rust, (k - .15) * 2.2 + .35 * max(0, 1 - p.z / .25)) * (.9 + .15 * k)
    s.bmesh(bm, paint, "solid", Matrix.Translation(at), 35)


def crate():
    random.seed(3)
    s = Shape()
    box(s, (.94, .64, .56), (0, 0, .32), OLIVE_D)
    for y in (-.335, .335):
        for z in (.12, .30, .48):
            box(s, (.98, .03, .155), (0, y, z), OLIVE)
        for x in (-.40, .40):
            box(s, (.09, .035, .56), (x, y * 1.05, .32), OLIVE_D)
    for x in (-.485, .485):
        for z in (.12, .30, .48):
            box(s, (.03, .64, .155), (x, 0, z), OLIVE)
        box(s, (.04, .26, .05), (x * 1.05, 0, .40), WOOD_D)
    for i in range(4):
        box(s, (1.02, .168, .04), (0, -.258 + i * .172, .62), OLIVE)
    for x in (-.28, .28):
        box(s, (.07, .02, .13), (x, .365, .57), STEEL, bevel=.004)
    for x in (-.36, .36):
        box(s, (.10, .60, .05), (x, 0, .02), WOOD_D)
    return [s.build("body")]


def barrel():
    random.seed(5)
    s = Shape()
    drum(s, (0, 0, 0), .30, .90, SLATE)
    drum(s, (.17, 0, .872), .035, .03, STEEL, 8)
    return [s.build("body")]


def case():
    """Red supply case; the lid turns on the back edge."""
    random.seed(8)
    s = Shape()
    box(s, (.96, .60, .40), (0, 0, .23), RED, bevel=.035)
    for x in (-.30, .30):
        box(s, (.07, .63, .36), (x, 0, .23), RED_D, bevel=.01)
    box(s, (.99, .63, .035), (0, 0, .425), BLACK, bevel=.008)
    for x in (-.495, .495):
        box(s, (.03, .22, .05), (x, 0, .28), BLACK)
    box(s, (.86, .50, .01), (0, 0, .437), BLACK, bevel=0)
    body = s.build("body")
    s = Shape()  # built round its hinge
    box(s, (.98, .62, .17), (0, -.31, .085), RED, bevel=.035)
    for x in (-.30, .30):
        box(s, (.07, .65, .15), (x, -.31, .092), RED_D, bevel=.01)
        box(s, (.08, .03, .12), (x, -.63, .0), STEEL, bevel=.004)
    box(s, (.26, .05, .04), (0, -.64, .07), BLACK)
    white = col("C9C4B8")
    for sz in ((.20, .06, .004), (.06, .20, .004)):
        box(s, sz, (0, -.31, .172), "C9C4B8", bevel=0, paint=lambda p, n: white)
    lid = s.build("lid")
    lid.location = (0, .31, .44)
    return [body, lid]


def sack():
    random.seed(4)
    s = Shape()
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=1)
    for v in bm.verts:
        v.co.x = math.copysign(abs(v.co.x) ** .6, v.co.x)
        v.co *= 1 + .06 * noise.noise(v.co * 2.4)
    c = worn(OLIVE, .25)
    s.bmesh(bm, c, "solid", Matrix.Translation((0, 0, .15)) @ Matrix.Diagonal((.36, .17, .16, 1)), 60)
    for x in (-.17, .17):
        box(s, (.045, .37, .34), (x, 0, .15), TAN, bevel=.10)
    beam(s, (-.17, 0, .33), (.17, 0, .33), .03, WOOD_D)
    return [s.build("body")]


def watchtower():
    random.seed(11)
    s = Shape()
    top, half, splay = 6.2, 1.35, .55
    legs = [(x, y) for x in (-1, 1) for y in (-1, 1)]
    at = lambda x, y, z: Vector((x * (half + splay * (1 - z / top)), y * (half + splay * (1 - z / top)), z))
    for x, y in legs:
        beam(s, at(x, y, -.6), at(x, y, top), .20, WOOD_D)
        beam(s, (x * half, y * half, top), (x * half, y * half, top + 2.3), .15, WOOD_D)
    for z0, z1 in ((.3, 2.2), (2.2, 4.1), (4.1, 6.0)):
        for a, b in ((legs[0], legs[1]), (legs[2], legs[3]), (legs[0], legs[2]), (legs[1], legs[3])):
            beam(s, at(*a, z1), at(*b, z1), .12, WOOD)
            beam(s, at(*a, z0), at(*b, z1), .08, WOOD)
            beam(s, at(*b, z0), at(*a, z1), .08, WOOD)
    for i in range(12):
        box(s, (.255, 3.2, .06), (-1.46 + i * .265, 0, top + .03 + rnd(-.01, .01)), WOOD if i % 3 else TAN)
    for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1)):  # walls, one board missing
        for j in range(4):
            if (sx, j) == (1, 2):
                continue
            size = (.05, 2.85, .20) if sx else (2.85, .05, .20)
            box(s, size, (sx * 1.44, sy * 1.44, top + .22 + j * .235), WOOD if (j + sx) % 2 else WOOD_D, (0, 0, rnd(-.015, .015)))
    for sg in (-1, 1):  # tin roof
        for i in range(7):
            box(s, (.52, 2.15, .035), (-1.56 + i * .52, sg * .92, top + 2.62 + (.02 if i % 2 else 0)), RUST if i in (1, 4) else STEEL, (-sg * .36, 0, 0), .006)
    for i in range(15):  # ladder, broken off above head height
        if i > 4:
            box(s, (.05, .5, .05), (half + splay * (1 - i * .42 / top) + .16, 0, i * .42), WOOD)
    for y in (-.25, .25):
        beam(s, (half + splay * .68 + .16, y, 2.0), (half + .10, y, top), .07, WOOD_D)
    return [s.build("body")]


def tent():
    random.seed(12)
    s = Shape()
    w, L, h = 1.35, 1.7, 1.75
    c, off = col(OLIVE), Vector((4, 7, 1))
    n = 8
    for sg in (-1, 1):
        grid = []
        for i in range(n + 1):
            row = []
            for j in range(n + 1):
                u, v = i / n, j / n
                sag = .10 * math.sin(math.pi * u) * math.sin(math.pi * v) + .03 * noise.noise(Vector((u * 4, v * 6, sg)) + off)
                p = Vector((sg * w * u, -L + 2 * L * v, h * (1 - u))) - Vector((sg * h, 0, w)).normalized() * sag
                row.append(s.vert(p, (sg * h, 0, w), c * (.85 + .35 * noise.noise(p * 1.5 + off)) * (.7 + .3 * min(1, p.z / .5))))
            grid.append(row)
        for i in range(n):
            for j in range(n):
                s.face([grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]], "leaf_still")
    s.flat([Vector((-w, L, 0)), Vector((w, L, 0)), Vector((0, L, h))], col(OLIVE_D) * .8, "leaf_still", Vector((0, 1, 0)))
    for y in (-L, L):
        beam(s, (0, y, 0), (0, y, h + .12), .05, WOOD_D)
    for x in (-1, 1):
        for y in (-L, 0, L):
            beam(s, (x * w, y, .02), (x * (w + .35), y * 1.08, -.05), .02, TAN)
    box(s, (.7, 1.7, .10), (-.35, .3, .06), TAN, bevel=.04)
    return [s.build("body")]


def sandbags():
    random.seed(13)
    s = Shape()
    for row in range(4):
        n = 6 - row % 2
        for i in range(n):
            x = (i - (n - 1) / 2) * .52
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=1)
            for v in bm.verts:
                v.co.x = math.copysign(abs(v.co.x) ** .55, v.co.x)
                v.co.y = math.copysign(abs(v.co.y) ** .75, v.co.y)
                v.co *= 1 + .05 * noise.noise(v.co * 3 + Vector((i, row, 0)))
            y = -.28 * (x / 1.5) ** 2
            s.bmesh(bm, worn(TAN if (i + row) % 4 else "7A705C", .2), "solid", Matrix.Translation((x, y + rnd(-.02, .02), .12 + row * .205)) @ Matrix.Rotation(rnd(-.08, .08) - x * .2, 4, 'Z') @ Matrix.Diagonal((.28, .19, .13, 1)), 60)
    return [s.build("body")]


def campfire():
    random.seed(14)
    s = Shape()
    for i in range(9):
        a = math.tau * i / 9
        boulder(s, (math.cos(a) * .52, math.sin(a) * .52, .05), rnd(.13, .18), .75, False, 6, 2)
    for i in range(5):
        a = math.tau * i / 5
        d = Vector((math.cos(a), math.sin(a), 0))
        tube(s, [d * .36 + Vector((0, 0, .03)), -d * .05 + Vector((0, 0, .26))], [.05, .045], col(BARK_D), col(BLACK), 6)
    return [s.build("body")]


def log():
    random.seed(15)
    s = Shape()
    tube(s, [Vector((-1.5, 0, .24)), Vector((-.5, .06, .25)), Vector((.6, -.04, .24)), Vector((1.45, .05, .22))], [.27, .26, .24, .21], col(BARK_D), col(BARK), 10)
    s.flat([Vector((-1.505, math.cos(k * math.tau / 10) * .25, .24 + math.sin(k * math.tau / 10) * .25)) for k in range(10)][::-1], col(TAN), "solid", Vector((-1, 0, 0)))
    tube(s, [Vector((.3, 0, .4)), Vector((.5, .3, .8))], [.07, .03], col(BARK), col(BARK_GREY), 5)
    boulder(s, (-.5, 0, .44), .24, .3, True, 5, 2, MOSS, MOSS)
    return [s.build("body")]


def totem():
    """Old carved standing stone."""
    random.seed(16)
    s = Shape()
    boulder(s, (0, 0, .15), .95, .38, cuts=8)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=5, use_grid_fill=True)
    for v in bm.verts:
        t = v.co.z + .5
        k = 1 - .38 * t
        v.co = Vector((v.co.x * .85 * k, v.co.y * .62 * k, t * 3.0))
        v.co += Vector((noise.noise(v.co * 1.7), noise.noise(v.co * 1.7 + Vector((9, 0, 0))), 0)) * .07
    a, b, g = col(STONE), col(STONE_D), col(MOSS)
    s.bmesh(bm, lambda p, n: mix(mix(b, a, .5 + noise.noise(p * 2)), g, noise.noise(p * 1.3) * 1.3 + .45 - p.z * .22 + max(0, n.z) * .4), "solid", Matrix(), 14)
    glow = col("6B4C86")
    for z, w in ((1.0, .30), (1.45, .22), (1.9, .28), (2.35, .16)):
        for sg in (-1, 1):
            box(s, (w, .05, .06), (0, sg * (.31 * (1 - .38 * z / 3) + .005), z), "6B4C86", (0, rnd(-.3, .3), 0), 0, lambda p, n: glow)
    return [s.build("body")]


# The game uses newer ones of these, from build_trees.py, build_props.py and build_rocks.py. Still built here as the
# originals, but not exported.
MOVED = ["oak_a", "oak_b", "oak_c", "pine_a", "pine_b", "dead", "log", "crate", "barrel", "case", "sack",
    "watchtower", "tent", "sandbags", "campfire", "totem", "rock_a", "rock_b", "rock_c", "rock_d", "ore_a", "ore_b", "bush", "mushrooms"]

MODELS = [
    ("oak_a", lambda: [oak(1)]), ("oak_b", lambda: [oak(2, 8.6, 2.9, 11, .92)]), ("oak_c", lambda: [oak(5, 7.0, 2.3, 8, 1.1)]),
    ("pine_a", lambda: [pine(3)]), ("pine_b", lambda: [pine(4, 9.0, 2.2, 14, 1.12)]), ("dead", lambda: [dead_tree(6)]),
    ("rock_a", lambda: [rock(1)]), ("rock_b", lambda: [rock(2, 3)]), ("rock_c", lambda: [rock(7, 1)]), ("rock_d", lambda: [rock(9, 0)]),
    ("ore_a", lambda: [ore(1)]), ("ore_b", lambda: [ore(4)]),
    ("bush", lambda: [bush(1)]), ("fern", lambda: [fern(1)]), ("flowers_white", lambda: [flowers(1, "C9C4B0")]), ("flowers_yellow", lambda: [flowers(2, "B79B45")]),
    ("mushrooms", lambda: [mushrooms(1)]),
    ("crate", crate), ("barrel", barrel), ("case", case), ("sack", sack), ("watchtower", watchtower), ("tent", tent), ("sandbags", sandbags),
    ("campfire", campfire), ("log", log), ("totem", totem),
]


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(OUT, exist_ok=True)
    x, y, row_h = 0, 0, 0
    for name, build in MODELS:
        obs = build()
        bpy.ops.object.select_all(action='DESELECT')
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        if name not in MOVED:
            bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE')
            surfaces.finish(os.path.join(OUT, name + ".glb"), "island")
        tris = sum(len(p.vertices) - 2 for o in obs for p in o.data.polygons)
        print("BUILT %-14s %5d tris" % (name, tris))
        big = name.split("_")[0] in ("oak", "pine", "dead", "watchtower")
        if name == "rock_a":
            x, y = 0, -7
        if name == "bush":
            x, y = 0, -10
        if name == "watchtower":
            x, y = 30, 0
        if name == "crate":
            x, y = 13, -10
        for o in obs:
            o.location += Vector((x, y, 0))
            o.name = name + "_" + o.name.split(".")[0]
        x += 6 if big else 2.6
        if name == "watchtower":
            x, y = 15, -7
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 16
    sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y = 1800, 820
    sc.view_settings.view_transform = 'Standard'
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (.55, .58, .62, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = .8
    l = bpy.data.lights.new("sun", 'SUN')
    l.energy, l.color, l.angle = 3.2, (1, .92, .78), .05
    o = bpy.data.objects.new("sun", l)
    o.rotation_euler = (math.radians(48), 0, math.radians(35))
    bpy.context.collection.objects.link(o)
    me = bpy.data.meshes.new("ground")
    me.from_pydata([(-60, -60, 0), (90, -60, 0), (90, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
    gm = bpy.data.materials.new("ground")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*col("6B7040"), 1)
    me.materials.append(gm)
    bpy.context.collection.objects.link(bpy.data.objects.new("ground", me))
    c = bpy.data.cameras.new("c")
    c.lens = 36
    cam = bpy.data.objects.new("c", c)
    cam.location = (15, -34, 8)
    cam.rotation_euler = (Vector((15, 0, 2.6)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "island.blend"))
    sc.render.filepath = os.path.join(HERE, "preview_island.png")
    bpy.ops.render.render(write_still=True)
    print("DONE")


if __name__ == "__main__":
    main()
