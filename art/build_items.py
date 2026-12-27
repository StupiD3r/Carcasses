"""Builds Carcasses' tools, bow, supplies, clothing and bags, plus the hands that hold the tools.

Run:  blender --background --factory-startup --python build_items.py -- <glb output folder>
Writes items.blend next to this file and one .glb per model. The game's icons are renders of these models.

Tools use the gun builder (plain materials): the haft runs up +Z, the working edge faces +Y (forward in
Godot) and the origin is the middle of the fist. Clothing and bags use the character builder (vertex colours).
"""
import os, sys, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector, Matrix
import build_guns as g
import build_characters as bc
import keen as k
import numpy as np
from build_rocks import layers, scatter
from build_guns import begin, end, box, rod, ball, side, finger, forearm, add
import surfaces

g.PALETTE.update({
    "bark": ("46382B", 0, .95), "cut": ("9A7B54", 0, .85), "haft": ("6B4A30", 0, .75), "haft_d": ("4A3424", 0, .8),
    "stone": ("6C6A64", 0, .9), "stone_d": ("4E4D49", 0, .9), "gold": ("B5852F", .55, .42), "rope": ("8A7855", 0, .95),
    "leather": ("553C2B", 0, .8), "leather_d": ("38291F", 0, .85), "iron": ("63656A", .4, .5), "rusty": ("6E4630", .1, .85),
    "red": ("7E2A20", 0, .6), "berry": ("7D1A20", 0, .4), "greens": ("4C5C34", 0, .85), "fish": ("5F7078", .1, .45),
    "fish_d": ("3C4A50", .1, .5), "fish_b": ("A5A594", .05, .5), "glass": ("4B2D16", 0, .18), "label": ("B3A583", 0, .9),
    "enamel": ("73807A", .05, .4), "enamel_d": ("2F3638", .05, .4), "drink": ("3A2010", 0, .2), "bone": ("B0A587", 0, .7), "feather": ("8C8778", 0, .95),
})
PI = math.pi


# --- Shapes ----------------------------------------------------------------

def tube(rings, mat, n=12):
    """Rings of (centre, rx, rz) across the Y axis: fish, horn-like spikes."""
    bm = bmesh.new()
    rows = [[bm.verts.new((c[0] + rx * math.sin(i * math.tau / n), c[1], c[2] + rz * math.cos(i * math.tau / n))) for i in range(n)] for c, rx, rz in rings]
    for a, b in zip(rows, rows[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(rows[0]), bm.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    add(bm, mat)


def path(pts, r0, r1, mat, n=10):
    k = len(pts) - 1
    for i in range(k):
        a, b = r0 + (r1 - r0) * i / k, r0 + (r1 - r0) * (i + 1) / k
        rod(pts[i], pts[i + 1], a, b, mat, n)
        if i:
            ball(pts[i], a, mat, n=2)


def chunk(p, r, mat, seed, scale=(1, 1, 1), rough=.22, sub=2):
    rnd = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    cuts = [(Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized(), r * rnd.uniform(1 - rough * 1.7, 1 - rough * .3)) for _ in range(11)]
    for v in bm.verts:   # slice flat faces, like broken stone
        for d, k in cuts:
            over = v.co.dot(d) - k
            if over > 0:
                v.co -= d * over
    add(bm, mat, Matrix.Translation(p) @ g.turn(rnd.uniform(0, 360), rnd.uniform(0, 360), 0) @ Matrix.Diagonal((*scale, 1)))


# --- Tools, by tier: rough wood, knapped stone, fine brass -------------------

def handle(lo, hi, mat="haft", r=.0155, crooked=0.0, swell=0.0, knots=0):
    """A wooden haft, whittled by hand: slightly flat-sided, with its grain and a few knots showing."""
    n = round((hi - lo) / .0022)
    z = np.linspace(lo, hi, n)
    line = np.column_stack([crooked * np.sin(z * 26), crooked * np.cos(z * 19 + 1) - crooked * .54, z])
    t = (z - lo) / (hi - lo)
    radii = r * (1.08 - .12 * t + swell * np.exp(-(t / .07) ** 2)) * np.sqrt(np.clip(1 - (1 - np.minimum(np.minimum(z - lo, hi - z) / (r * .45), 1)) ** 2 * .9, .05, 1))
    seed = int(r * 1e5 + knots)
    spots = [((lo + (hi - lo) * (.24 + .61 * ((i * .618) % 1))), i * 2.4) for i in range(knots)]
    def carve(S, H):
        q = np.stack([S * 9, np.cos(H) * 2.4, np.sin(H) * 2.4], -1).reshape(-1, 3)
        fibre = layers(q * (1, 3.2, 3.2), seed, 2).reshape(S.shape)
        h = .00045 * fibre + .0006 * layers(q * (2.2, .7, .7), seed + 5, 1).reshape(S.shape) - .0007 * np.clip(np.cos(H * 5 + S * 3) - .55, 0, 1)
        split = np.exp(-(layers(q * (.5, 2.6, 2.6), seed + 9, 1).reshape(S.shape) / .035) ** 2)
        h -= .0011 * split * k.ease((layers(q * (.8, .6, .6), seed + 12, 1).reshape(S.shape) - .05) / .2)
        for s, a in spots:
            d = np.hypot((S + lo - s) / .009, (np.mod(H - a + PI, math.tau) - PI) * r / .007)
            h += .0022 * np.exp(-d ** 2) - .0014 * np.exp(-((d - .75) / .16) ** 2)
        return h
    def tone(S, H):
        q = np.stack([S * 6, np.cos(H) * 5, np.sin(H) * 5], -1).reshape(-1, 3)
        return 1 - .28 * np.clip(layers(q, seed + 2, 2).reshape(S.shape), -.5, 1)
    k.sweep(line, radii, mat, 56, (0, 1, 0), carve, edge=lambda S, H: k.ease(1 - np.minimum(S, hi - lo - S) / .004), tone=tone)


def coil(lo, hi, r, mat="rope", turns=5, thick=None, y=0.0, ry=None, tail=True, square=2):
    """Cord wound round something, laid from three strands. ry: how far it is from the middle fore and aft. square: 2 is round, more hugs a plank."""
    thick = thick or (hi - lo) / turns * .54
    n = round(turns * 44)
    a = np.linspace(0, turns * math.tau, n)
    ry = ry or r
    z = np.linspace(lo + thick, hi - thick, n) + .0008 * np.sin(a * 1.7 + r * 900)
    hug = lambda v: np.sign(v) * np.abs(v) ** (2 / square)
    line = np.column_stack([hug(np.cos(a)) * (r + thick * .45), y + hug(np.sin(a)) * (ry + thick * .45), z])
    if square > 2:
        line = k.bend(line, .0016)
    if tail:
        line = np.concatenate([line, line[-1] + np.array([[-.25, .6, .25], [-.6, 1.2, -.1], [-1.1, 1.7, -.9]]) * thick * 1.6])
        line = k.bend(line[::2], .0018)
    k.sweep(line, thick, mat, 14, None, lambda S, H: -thick * .30 * (1 - np.abs(np.cos(1.5 * H - S / thick * .75))) + .0002 * np.sin(S * 3000 + H * 5))


def wrap(lo, hi, r, mat="leather", wide=.017, y=0.0):
    """A leather strip wound round a grip, each turn overlapping the last, stitched off with cord."""
    turns = (hi - lo - wide) / (wide * .80)
    n = round(turns * 50)
    a = np.linspace(0, turns * math.tau, n)
    lap = lambda S, H: .0005 * layers(np.stack([S * 90, np.cos(H) * 2, np.sin(H) * 2], -1).reshape(-1, 3), 5, 2).reshape(S.shape)
    z = np.linspace(lo + wide / 2, hi - wide / 2, n)
    way = np.column_stack([np.cos(a), np.sin(a), np.zeros(n)])
    k.sweep(way * (r + .0011) + np.column_stack([np.zeros(n), np.full(n, y), z]), 1, mat, 26, way + np.array([0, 0, .11]), lap, flat=(wide / 2, .0014, 4))
    for q in (lo + wide * .95, hi - wide * .95):
        coil(q - .0030, q + .0030, r + .0026, "rope", 3, .0011, y, tail=False)


def cross(z, x, y, h, r=.0024, turns=3):
    """Cord crossed over a head on both sides, several strands lying together."""
    for s in (-1, 1):
        for way in (1, -1):
            for i in range(turns):
                o = (i - (turns - 1) / 2) * r * 1.9
                pts = [(s * .006, -.0150 * way + o * .4, z - h * 1.25), (s * x, -y * way * .72 + o, z - h * .72), (s * (x + r * (1.1 if way > 0 else 2.0)), o, z), (s * x, y * way * .72 + o, z + h * .72), (s * .006, .0150 * way + o * .4, z + h * 1.25)]
                k.sweep(k.bend(pts, .0015), r, "rope", 12, None, lambda S, H: -r * .30 * (1 - np.abs(np.cos(1.5 * H - S / r * .75))))


def knapped(shape, back, edge, half, mat, seed, thin=.0010, size=62, deep=.0034, r=.0045, **more):
    """Stone struck to shape: hollow scars running in from the edge, sharp along the front."""
    def thick(p):
        rough = .0024 * layers(np.column_stack([p * 95, np.full(len(p), seed)]), seed, 2)
        d = np.maximum(-shape(p), 0)
        return np.minimum(thin + (half - thin) * np.clip((edge - p[:, 0]) / (edge - back), 0, 1) ** .8, .0016 + d * .85) * (1 + rough * 40)
    def scars(p, side):
        q = np.column_stack([p * size, np.full(len(p), side * 7.3 + seed)])
        i = np.floor(q[:, :2]).astype(np.int64)
        low = np.full(len(p), 9.0)
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                c = i + (a, b)
                j = scatter(np.column_stack([c, np.full(len(p), side)]), seed)
                off = q[:, :2] - c - j[:, :2]
                d = (off[:, 0] * (.55 + .5 * j[:, 2])) ** 2 + off[:, 1] ** 2
                low = np.minimum(low, d * 1.5 + .55 * j[:, 2] + .012 * np.sin(np.sqrt(d) * 24))       # each scar is a shallow bowl; where two meet stands a ridge
        return deep * (np.minimum(low, 1.1) - .75) * np.clip(thick(p) / half, 0, 1)
    k.plate(shape, thick, mat, r, bump=scars, **more)


def struck(rows, mat, seed, tone=None, wear=1.0, deep=.0010):
    """A metal or wooden blade standing up: rows of (z, back, front, half thickness), diamond in section with a spine."""
    zs, y0, y1, h = np.array(rows).T
    f = lambda q, v: np.interp(q, zs, v)
    n = 90
    z = np.linspace(zs[0], zs[-1], n)
    shape = k.poly([(b, a) for a, b in zip(z, f(z, y1))] + [(b, a) for a, b in zip(z[::-1], f(z[::-1], y0))])
    def thick(p):
        lo, hi, t = f(p[:, 1], y0), f(p[:, 1], y1), f(p[:, 1], h)
        u = np.clip(np.abs(p[:, 0] - (lo + hi) / 2) / np.maximum((hi - lo) / 2, 1e-5), 0, 1)
        return np.maximum(t * (1 - u), .0005)
    bump = lambda p, s: -deep * np.clip(layers(np.column_stack([p * (70, 40), np.full(len(p), s * 4.0)]), seed, 2) - .2, 0, 1) - deep * .4 * np.clip(layers(np.column_stack([p * (420, 30), np.full(len(p), s * 4.0)]), seed + 3, 1) - .2, 0, 1)
    k.plate(shape, thick, mat, .0006, bump=bump, step=.0009, tone=tone, wear=wear)


def grain_up(seed): return g.grained(seed, (0, 1))


def one(wanted): return [g.shut("body", wanted, reach=.04)]


def ringed(z, r, h, mat="gold", y=0.0):
    k.turned([(0, r * .90), (h * .12, r), (h * .30, r), (h * .38, r * .93), (h * .62, r * .93), (h * .70, r), (h * .88, r), (h, r * .90)], (0, y, z), (0, 0, 1), mat)


def sword(t):
    def f():
        g.begin(), k.begin()
        if t == 1:
            handle(-.078, .074, "haft", .0140, .0, .25)
            coil(-.055, .055, .0142, "rope", 13)
            struck([(.060, -.017, .017, .0110), (.10, -.027, .027, .0120), (.36, -.029, .029, .0100), (.47, -.024, .024, .0080), (.545, -.003, .003, .0024)], "cut", 5, grain_up(6), deep=.0022)
            for x in (-1, 1):        # the dark heartwood along its spine
                k.plate(k.poly([(-.0075, .085), (.0075, .085), (.0060, .34), (.0010, .45), (-.0010, .45), (-.0060, .34)], .003), lambda p: np.interp(p[:, 1], (.08, .36, .45), (.0024, .0022, .0012)), "haft", .0016, x * .0092, tone=grain_up(8), bump=g.dents(5, .0007, 70))
            k.lump((0, 0, .071), .0245, "haft_d", (.58, 1, .52))
            coil(.058, .096, .0140, "rope", 6, ry=.0245, square=2.6)
            return one(42000)
        if t == 2:
            handle(-.082, .085, "haft_d", .0145)
            wrap(-.055, .055, .0150)
            core = k.poly([(-.022, .068), (.022, .068), (.026, .10), (.026, .50), (.012, .528), (-.012, .528), (-.026, .50), (-.026, .10)], .010)
            k.plate(core, .0088, "haft", .0070, 0, [(k.slot((0, .115), (0, .49), .0042), .0020, 0, .0030)], g.dents(11, .0009, 60), tone=grain_up(12))
            for s in (1, -1):
                for i in range(7):
                    z = .125 + i * .060
                    tooth = k.poly([(s * .014, z - .027), (s * .046, z - .019), (s * .0505, z + .003), (s * .043, z + .0245), (s * .014, z + .027)], .004)
                    mirrored = k.Shape(lambda q, T=tooth, S=s: T(q * (S, 1)), (.014, z - .029), (.052, z + .029))
                    knapped(mirrored, .016, .0505, .0070, "stone" if i % 2 else "stone_d", 20 + i * 2 + s, .0007, 85, .0036, .0020, xf=Matrix.Diagonal((1, s, 1, 1)))
            for z in (.155, .215, .275, .335, .395, .455):
                coil(z - .0055, z + .0055, .0092, "rope", 3, .0018, ry=.0266, square=6)
            k.lump((0, 0, .078), .0265, "haft_d", (.54, 1, .46))
            coil(.066, .100, .0140, "rope", 5, ry=.0262, square=3.4)
            k.lump((0, 0, -.086), .0205, "haft_d", (1, 1, .82), lambda d: 1 + .03 * layers(d * 3, 4, 3))
            return one(72000)
        handle(-.072, .064, "haft_d", .0132)
        wrap(-.056, .054, .0136, "leather_d", .0135)
        guard = k.poly([(-.042, .062), (-.036, .058), (.044, .058), (.054, .066), (.052, .073), (.040, .0745), (-.034, .0745), (-.042, .071)], .003)
        k.plate(guard, .0122, "gold", .0045, 0, [(k.slot((-.030, .0665), (.040, .0665), .0016), .0010, 0)], g.dents(3, .0003))
        ringed(.0545, .0168, .0060)
        ringed(-.0720, .0180, .0090)
        k.lump((0, 0, -.0835), .0205, "gold", (.85, 1.1, .9), lambda d: 1 - .03 * k.ease((np.cos(np.arctan2(d[:, 1], d[:, 0]) * 8) - .3) / .4) * (np.abs(d[:, 2]) < .85))
        # A curved blade, sharp along the front, with a fuller and brass laid along its back.
        zs, y0, y1, h = np.array([(.072, -.018, .020, .0050), (.20, -.018, .021, .0047), (.38, -.016, .026, .0043), (.50, -.010, .029, .0037), (.565, .004, .026, .0028), (.605, .021, .023, .0010)]).T
        z = np.linspace(.072, .605, 80)
        curve = lambda v: np.polyval(np.polyfit(zs, v, 4), z)
        a, b = curve(y0), curve(y1)
        shape = k.poly([(q, w) for q, w in zip(b, z)] + [(q, w) for q, w in zip(a[::-1], z[::-1])])
        def thick(p):
            lo, hi, t_ = np.interp(p[:, 1], z, a), np.interp(p[:, 1], z, b), np.interp(p[:, 1], zs, h)
            u = np.clip((p[:, 0] - lo) / np.maximum(hi - lo, 1e-5), 0, 1)
            return np.maximum(t_ * np.where(u < .62, 1, np.where(u < .9, 1 - .55 * (u - .62) / .28, .45 * (1 - u) / .1)), .0004)
        groove = k.many([k.slot((np.interp(q, z, a) + .0125, q), (np.interp(q + .03, z, a) + .0125, q + .03), .0032) for q in np.arange(.095, .40, .03)])
        fine = lambda p, s: -.00025 * np.clip(layers(np.column_stack([p * (40, 900), np.full(len(p), s * 3.0)]), 4, 1), 0, 1) - .0010 * np.exp(-((p[:, 0] - np.interp(p[:, 1], z, b) + .0012) / .0014) ** 2) * k.ease((layers(np.column_stack([p * 130, np.full(len(p), 2.0)]), 8, 1) - .25) / .2)
        k.plate(shape, thick, "worn", .0005, 0, [(groove, .0014, 0, .0022)], fine, step=.0008, wear=.8)
        inlay = k.poly([(q - .0012, w) for q, w in zip(a[1:50], z[1:50])] + [(q + .0042, w) for q, w in zip(a[1:50][::-1], z[1:50][::-1])], .001)
        k.plate(inlay, .0058, "gold", .0014, 0, [(k.slot((-.030, .10 + i * .022), (0, .108 + i * .022), .0009), .0007, 0) for i in range(13)])
        k.plate(k.poly([(-.0195, .070), (.0215, .070), (.0215, .082), (.0020, .0980), (-.0195, .088)], .003), .0068, "gold", .0014, 0, [(k.slot((-.016, .0765), (.018, .0765), .0008), .0007, 0)])
        return one(60000)
    return f


def axe(t):
    def f():
        g.begin(), k.begin()
        top = .36
        if t == 1:
            handle(-.13, top + .040, "bark", .0155, .003, .1, 4)
            coil(-.055, .055, .0165, "rope", 12)
            head = k.poly([(-.050, top - .012), (.020, top - .026), (.092, top - .038), (.104, top - .004), (.090, top + .030), (.020, top + .022), (-.050, top + .012)], .010)
            knapped(head, -.05, .104, .0165, "bone", 31, .0010, 48, .0030)
            coil(top - .050, top - .018, .0170, "rope", 5)
            coil(top + .016, top + .044, .0165, "rope", 4)
            cross(top, .0195, .021, .026)
            return one(56000)
        if t == 2:
            handle(-.14, top + .046, "haft", .0155, .0, .2, 3)
            wrap(-.056, .056, .0162)
            head = k.poly([(-.062, top - .020), (-.030, top - .032), (.040, top - .036), (.094, top - .062), (.116, top - .030), (.120, top + .012), (.104, top + .046), (.040, top + .030), (-.030, top + .030), (-.062, top + .016)], .012)
            ground = lambda p, s: np.where(p[:, 0] > .080, .80 + .10 * layers(np.column_stack([p * (60, 500), np.full(len(p), 1.0 * s)]), 3, 1), 1.0)
            knapped(head, -.062, .120, .0225, "stone", 41, .0007, 42, .0042, tone=ground)
            coil(top - .072, top - .034, .0168, "rope", 6)
            coil(top + .032, top + .050, .0162, "rope", 3)
            cross(top, .0225, .026, .036, .0027)
            return one(70000)
        handle(-.15, top + .034, "haft_d", .0150, .0, .15, 2)
        wrap(-.056, .056, .0156, "leather_d")
        eye = k.poly([(-.048, top - .024), (-.040, top - .029), (.020, top - .024), (.026, top - .022), (.026, top + .021), (.020, top + .023), (-.040, top + .027), (-.048, top + .022)], .004)
        k.plate(eye, .0170, "iron", .0050, 0, [(k.rect((-.036, .014), (top - .017, top + .015), .004), -.0008, 0, .0020)], g.dents(5, .0008, 70))
        blade_ = k.poly([(.016, top - .022), (.060, top - .030), (.100, top - .076), (.118, top - .058), (.1275, top - .030), (.131, top), (.1285, top + .024), (.122, top + .040), (.060, top + .024), (.016, top + .020)], .004)
        def thin(p): return .0008 + .0130 * np.clip((.131 - np.hypot(p[:, 0] + .10, (p[:, 1] - top) * .8) + .10) / .115, 0, 1) ** .85
        k.plate(blade_, thin, "iron", .0012, 0, [], g.dents(9, .0009, 60))
        # Brass bit let into the front, and bands.
        rim = k.poly([(.0990, top - .074), (.118, top - .0585), (.1282, top - .030), (.1318, top), (.1292, top + .024), (.1225, top + .0405), (.107, top + .0355), (.1125, top + .012), (.1140, top - .012), (.108, top - .042)], .003)
        k.plate(rim, lambda p: thin(p) + .0011, "gold", .0010, 0, [], lambda p, s: -.0005 * k.ease((layers(np.column_stack([p * 150, np.full(len(p), 1.0 * s)]), 6, 1) - .3) / .2))
        k.plate(k.rect((-.0500, -.034), (top - .0295, top + .0275), .003), .0182, "gold", .0035, 0, [(k.slot((-.0420, top - .020), (-.0420, top + .018), .0010), .0008, 0)])
        for s in (-1, 1):
            for z in (-.012, .010):
                k.lump((s * .0172, -.006, top + z), .0036, "gold", (.55, 1, 1))
        ringed(top + .0225, .0170, .0130)
        ringed(-.160, .0195, .0200)
        return one(62000)
    return f


def pickaxe(t):
    def f():
        g.begin(), k.begin()
        top = .38
        def spike(s, mat, tip, r, reach=.185, drop=.052, tipk=.34):
            n = 70
            u = np.linspace(0, 1, n)
            line = np.column_stack([np.zeros(n), s * (.004 + (reach + .008) * u), top - drop * u * u])
            rad = r * (1 - u ** 1.5 * .93)
            cut = int(n * (1 - tipk))
            edge = lambda S, H: k.ease(np.abs(np.cos(H * 2)) ** 6 * .8) if mat == "iron" else np.zeros_like(S)
            k.sweep(line[:cut + 1], rad[:cut + 1], mat, 44, (1, 0, 0), lambda S, H: hewn(S, H, rad[:cut + 1]), edge=edge)
            k.sweep(line[cut - 1:], rad[cut - 1:] * (1.05 if tip == "gold" else 1.0), tip, 44, (1, 0, 0), lambda S, H: hewn(S + cut * (reach / n), H, rad[cut - 1:]), edge=lambda S, H: edge(S, H) + k.ease(1 - S / .003) * (tip == "gold"))
        def hewn(S, H, radii):
            q = np.stack([S * 52, np.cos(H) * 1.7, np.sin(H) * 1.7], -1).reshape(-1, 3)
            big = radii[:, None] * np.ones_like(H)
            if t == 2:
                d = np.abs(layers(q, 7, 1).reshape(S.shape))
                return big * (.16 * layers(q * .8, 9, 2).reshape(S.shape) - .16 * np.exp(-(d / .10) ** 2))
            if t == 3:
                return big * (.12 * np.abs(np.cos(H * 2)) ** 3 - .05) - .0008 * np.clip(layers(q, 5, 2).reshape(S.shape) - .2, 0, 1)
            return .0007 * layers(q * (.3, 4, 4), 5, 2).reshape(S.shape) + big * .08 * layers(q * .5, 8, 1).reshape(S.shape)
        if t == 1:
            handle(-.14, top + .044, "bark", .0160, .003, .1, 4)
            coil(-.055, .055, .0170, "rope", 12)
            spike(1, "haft", "bone", .021), spike(-1, "haft", "haft_d", .021, .10, .012)
            coil(top - .046, top - .017, .0178, "rope", 5)
            coil(top + .017, top + .046, .0170, "rope", 4)
            cross(top, .0195, .024, .024)
            return one(56000)
        if t == 2:
            handle(-.15, top + .046, "haft", .0160, .0, .2, 3)
            wrap(-.056, .056, .0167)
            spike(1, "stone", "stone_d", .027), spike(-1, "stone", "stone_d", .027, .125, .024)
            k.lump((0, 0, top), .0345, "stone", (.85, 1.1, .85), lambda d: 1 + .08 * layers(d * 2.2, 3, 2) - .06 * np.exp(-(layers(d * 2.6, 9, 1) / .10) ** 2))
            coil(top - .074, top - .036, .0172, "rope", 6)
            coil(top + .034, top + .050, .0168, "rope", 3)
            cross(top, .0290, .030, .034, .0028)
            return one(72000)
        handle(-.16, top + .034, "haft_d", .0155, .0, .15, 2)
        wrap(-.056, .056, .0161, "leather_d")
        spike(1, "iron", "gold", .023, .20, .056), spike(-1, "iron", "gold", .023, .165, .040, .30)
        k.block((-.0255, .0255), (-.032, .032), (top - .030, top + .028), "iron", .0065, step=.0012)
        k.block((-.0270, .0270), (-.020, .020), (top - .0320, top - .019), "gold", .0030, step=.0010)
        for s in (-1, 1):
            for y in (-.019, .019):
                k.lump((s * .0257, y, top + .004), .0040, "gold", (.55, 1, 1))
            k.plate(k.poly([(-.010, top - .008), (.010, top - .008), (.013, top + .004), (0, top + .017), (-.013, top + .004)], .002), .0012, "gold", .0008, s * .0257, [(k.disc((0, top + .003), .0040), .0008, 0)])
        ringed(top + .0245, .0175, .0130)
        ringed(-.170, .0200, .0200)
        return one(62000)
    return f


def mallet():
    """The builder's hammer. Haft up +Z, origin in the fist, like the other tools."""
    g.begin(), k.begin()
    handle(-.14, .312, "haft", .0160, .0, .15, 2)
    wrap(-.050, .050, .0166)
    def worn_(w, h):
        q = np.stack([w * 30, np.cos(h) * 2, np.sin(h) * 2], -1).reshape(-1, 3)
        end = k.ease(1 - np.minimum(w, .160 - w) / .007)
        return .0010 * layers(q * (.4, 2.5, 2.5), 4, 2).reshape(w.shape) - .0030 * end * np.clip(layers(q * 1.6, 7, 2).reshape(w.shape) + .2, 0, 1)
    k.turned([(0, .0335), (.004, .0365), (.050, .0372), (.110, .0372), (.156, .0365), (.160, .0335)], (0, -.080, .27), (0, 1, 0), "cut", worn_, 110, .002,
             tone=lambda w, h: 1 - .30 * np.clip(layers(np.stack([w * 9, np.cos(h) * 6, np.sin(h) * 6], -1).reshape(-1, 3), 2, 2).reshape(w.shape), -.4, 1))
    for y in (-.080, .080):         # rings of the end grain, and the dents of its work
        s = 1 if y > 0 else -1
        k.turned([(0, .0325), (.0012, .0318)], (0, y - s * .0004, .27), (0, s, 0), "cut", tone=lambda w, h: np.full(w.shape, .82))
        for r in (.008, .014, .020, .026):
            k.sweep([(math.cos(a) * r * (1 + .03 * math.sin(3 * a)), y + s * .0007, .27 + math.sin(a) * r) for a in np.linspace(0, math.tau, 60)], .0007, "haft", 6)
    for y in (-.056, .056):
        ry = Matrix.Translation((0, y, .27)) @ k.turn(rx=90)
        since = len(k.parts)
        coil(-.010, .010, .0372, "rope", 4)
        for i in range(since, len(k.parts)):
            p, t, n, c, m, w = k.parts.pop(since)
            k.put(p, t, n, m, c, ry, w)
    k.block((-.0040, .0040), (-.012, .012), (.300, .3155), "haft_d", .0015)       # wedge that holds the head on
    return one(48000)


TIP = (-.15, .48)   # string ends (y, z); the game draws the string itself

def bow(t):
    def f():
        g.begin(), k.begin()
        flip = (0, .5, .8)[t - 1]
        n = 130
        u = np.linspace(0, 1, n)
        body = ("haft", "haft_d", "leather_d")[t - 1]
        r0 = (.0135, .0140, .0135)[t - 1]
        def limb(s): return np.column_stack([np.zeros(n), -.15 * u ** 2 * (1 + flip * np.sin(u * PI)), s * (.03 + .45 * u)])
        for s in (1, -1):
            line = limb(s)
            way = np.gradient(line, axis=0)
            out = np.cross(way, (1, 0, 0))
            rad = r0 + (.0055 - r0) * u
            def carve(S, H):
                q = np.stack([S * 10, np.cos(H) * 2.2, np.sin(H) * 2.2], -1).reshape(-1, 3)
                h = .0005 * layers(q * (1, 3, 3), t + 3, 2).reshape(S.shape) * (t < 3) - rad[:, None] * .16 * k.ease((np.cos(H * 2) - .1) / .6) * k.ease(S / .05)       # flattened back and belly
                if t == 1:
                    for at, a in ((.12, 1.0), (.26, 4.1), (.37, 2.2)):
                        d = np.hypot((S - at) / .010, (np.mod(H - a + PI, math.tau) - PI) * .009 / .006)
                        h = h + .0020 * np.exp(-d ** 2) - .0011 * np.exp(-((d - .8) / .18) ** 2)
                return h
            k.sweep(line, rad, body, 40, out, carve, edge=lambda S, H: k.ease(np.abs(np.sin(H * 2)) ** 5) * .35,
                    tone=lambda S, H: 1 - .28 * np.clip(layers(np.stack([S * 7, np.cos(H) * 5, np.sin(H) * 5], -1).reshape(-1, 3), t, 2).reshape(S.shape), -.5, 1))
            def along(at, wide, thick, mat, turns):          # bound round the limb, following it
                i = int(at * (n - 1))
                c, d, r = line[i], Vector(way[i]).normalized(), rad[i]
                m = Matrix.Translation(c) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
                since = len(k.parts)
                if mat == "gold":
                    ringed(-wide / 2, r + .0022, wide, "gold")
                else:
                    coil(-wide / 2, wide / 2, r - .0004, mat, turns, thick, tail=False)
                for _ in range(since, len(k.parts)):
                    p, tri, nn, c_, mt, w = k.parts.pop(since)
                    k.put(p, tri, nn, mt, c_, m, w)
            if t == 1:
                along(.90, .016, .0013, "rope", 6), along(.45, .012, .0014, "rope", 4)
            if t == 2:
                for q in (.24, .54, .84):
                    along(q, .027, .0016, "rope", 8)
                k.lump((0, .0165, s * .085), .0155, "stone", (.62, .50, 1.35), lambda d: 1 - .10 * np.exp(-(layers(d * 2.4, 6, 1) / .10) ** 2) + .05 * layers(d * 3, 2, 2))
                along(.10, .006, .0014, "rope", 2), along(.155, .006, .0014, "rope", 2)
            if t == 3:
                for q in (.045, .45, .93):
                    along(q, .020, 0, "gold", 0)
                belly = line[12:-14] + np.array((0, 1, 0)) * rad[12:-14, None] * .86
                k.sweep(belly, 1 * np.linspace(1, .55, len(belly)), "cut", 24, out[12:-14], flat=(.0066, .0040, 4), tone=lambda S, H: 1 - .2 * np.clip(layers(np.stack([S * 9, np.cos(H) * 5, np.sin(H) * 5], -1).reshape(-1, 3), 5, 2).reshape(S.shape), -.5, 1))
            horn = "gold" if t == 3 else "bone"
            k.turned([(0, .0056), (.003, .0068), (.007, .0066), (.0085, .0048), (.0105, .0048), (.012, .0062), (.017, .0058), (.0215, .0034), (.0225, .0012)], (0, TIP[0] - .002, s * (TIP[1] - .010)), (0, .006, s * .022), horn)
        if t == 3:
            k.turned([(0, .0140), (.03, .0168), (.06, .0168), (.09, .0140)], (0, 0, -.045), (0, 0, 1), body)
            wrap(-.050, .050, .0166, "leather", .0145)
        elif t == 2:
            k.turned([(0, .0140), (.02, .0164), (.07, .0164), (.09, .0140)], (0, 0, -.045), (0, 0, 1), body)
            wrap(-.050, .050, .0163)
        else:
            k.turned([(0, .0136), (.02, .0160), (.07, .0160), (.09, .0136)], (0, 0, -.045), (0, 0, 1), body)
            coil(-.050, .050, .0160, "rope", 13)
        body_ob = g.shut("body", 52000)
        k.begin()
        z = np.linspace(-TIP[1], TIP[1], 220)
        k.sweep(np.column_stack([np.zeros(220), np.full(220, TIP[0]), z]), .0016, "rope", 10, (1, 0, 0), lambda S, H: -.0004 * (1 - np.abs(np.cos(1.5 * H - S * 900))))
        return [body_ob, g.shut("string", 3000)]
    return f


def arrow():
    g.begin(), k.begin()
    k.turned([(0, .0050), (.004, .0055), (.644, .0055), (.65, .0050)], (0, -.34, 0), (0, 1, 0), "cut", lambda w, h: .00025 * layers(np.stack([w * 40, np.cos(h) * 4, np.sin(h) * 4], -1).reshape(-1, 3), 3, 2).reshape(w.shape), 24)
    k.turned([(0, .0050), (.002, .0068), (.014, .0068), (.017, .0058)], (0, -.352, 0), (0, 1, 0), "leather_d", lambda w, h: -.0035 * (np.abs(np.cos(h)) < .30) * (w < .008))
    for i in range(3):          # feathers, ragged along the edge
        a = i * math.tau / 3 + PI / 2
        vane = k.poly([(-.322, .004), (-.330, .024), (-.318, .029), (-.262, .0255), (-.232, .0140), (-.212, .004)], .003)
        barbs = lambda p, s: .0004 * np.sin((p[:, 0] - p[:, 1] * .9) * 2600)
        notches = k.many([k.poly([(-.300 + j * .031, .040), (-.2935 + j * .031, .040), (-.3065 + j * .031, .0135)], .0) for j in range(2)])
        k.plate(vane, lambda p: .0011 - .0005 * np.clip(p[:, 1] / .03, 0, 1), "feather" if i else "red", .0004, bump=barbs, holes=notches, step=.0007, xf=Matrix.Rotation(a - PI / 2, 4, 'Y').inverted(), tone=lambda p, s: 1 - .28 * k.ease((p[:, 1] - .018) / .008))
    since = len(k.parts)
    coil(-.004, .004, .0055, "rope", 6, .0007, tail=False), coil(.112, .118, .0055, "rope", 5, .0007, tail=False), coil(.610, .642, .0055, "rope", 18, .0010, tail=False)
    for _ in range(since, len(k.parts)):
        p, t, n, c, m, w = k.parts.pop(since)
        k.put(p, t, n, m, c, Matrix.Translation((0, -.326, 0)) @ k.turn(rx=-90), w)
    body = g.shut("body", 14000)
    k.begin()
    point = k.poly([(.300, -.0035), (.312, -.006), (.320, -.0160), (.345, -.0105), (.385, 0), (.345, .0105), (.320, .0160), (.312, .006), (.300, .0035)], .001)
    k.plate(point, lambda p: .0007 + .0030 * np.clip(1 - np.abs(p[:, 1]) / np.maximum(.017 * (.388 - p[:, 0]) / .068, .0035), 0, 1), "iron", .0004, 0, [], g.dents(4, .0004, 160), step=.0005)
    return [body, g.shut("head", 5000)]


# --- Hands -----------------------------------------------------------------

def fist(s=1, r=.0165):
    """Closed round an upright haft. s = 1 is the right hand."""
    h = r + .009
    g.palm([((h - .002, h + .021), (-.050, .010), (-.043, .043), (0, 0, 0)), ((-r - .004, h + .018), (-.052, -.020), (-.040, .040), (0, 0, 0))], [((h, -.010, .0295 - i * .0195), .0104) for i in range(4)])
    g.pad((h + .0175, h + .0242), (-.041, .003), (-.033, .033), (0, 0, 0))
    for i in range(4):
        z = .0295 - i * .0195
        finger([(h, -.010, z), (h, .016, z - .001), (.002, .0285, z - .002), (-h + .001, .010, z - .002), (-h + .004, -.006, z - .001)], .0095, name="f%d" % i)
    finger([(-r + .006, -.040, .020), (-h - .002, -.014, .030), (-h - .001, .012, .026)], .0100, name="t")
    forearm((.022, -.066, -.030), (.120, -.40, -.235))
    if s < 0:
        for i, (p, t, n, c, m, w) in enumerate(k.parts):
            k.parts[i] = (p * (-1, 1, 1), t[:, ::-1], n * (-1, 1, 1), c, m, w)
        for b in g.bones:
            for q in (1, 2):
                b[q] = Vector((-b[q][0], b[q][1], b[q][2]))
            b[4] = Vector((b[4][0], -b[4][1], -b[4][2]))    # the way a joint turns is mirrored the other way about


def arm_tool():
    begin(), k.begin()
    fist()
    return [g.shut("arm_r", 48000)]


def arms_bow():
    begin(), k.begin()
    fist(-1, .018)
    left = g.shut("arm_l", 45000)
    # Right hand hooked on the string; its origin is the nock.
    begin(), k.begin()
    g.palm([((.012, .036), (-.075, -.012), (-.040, .036), (0, 0, 0))], [((.020, -.020, z), .0104) for z in (.022, -.012, -.031)])
    g.pad((.0335, .0402), (-.067, -.021), (-.031, .027), (0, 0, 0))
    for i, z in enumerate((.022, -.012, -.031)):
        finger([(.020, -.020, z), (.016, .010, z), (-.004, .012, z), (-.012, -.008, z)], .0092, name="f%d" % i)
    finger([(.010, -.050, .022), (-.008, -.028, .026), (-.012, -.008, .020)], .0098, name="t")
    forearm((.026, -.095, -.010), (.150, -.42, -.150))
    return [left, g.shut("arm_r", 45000)]


def arm_fist():
    begin(), k.begin()
    fist(1, .008)
    return [g.shut("arm_r", 48000)]


# --- Supplies --------------------------------------------------------------

def wood():
    begin()
    for i, (x, z, r) in enumerate(((-.075, 0, .068), (.072, .004, .064), (.0, .112, .066))):
        L = .30 - i * .012
        rod((x, -L, z), (x, L, z), r, r * .96, "bark", 11)
        for s in (1, -1):
            rod((x, s * L, z), (x, s * (L + .004), z), r * .88, r * .87, "cut", 11)
            rod((x, s * (L + .004), z), (x, s * (L + .006), z), r * .45, r * .43, "haft", 11)
        rod((x + r * .6, .05 - i * .1, z + r * .6), (x + r * 1.2, .08 - i * .1, z + r * 1.1), .016, .013, "bark", 7)
    for y in (-.15, .15):
        pts = [(-.155, y, -.01), (-.12, y, -.066), (.115, y, -.066), (.150, y, .01), (.055, y, .160), (0, y, .184), (-.055, y, .160), (-.155, y, -.01)]
        path(pts, .0095, .0095, "rope", 7)
    return [end("body")]


def stone():
    begin()
    chunk((-.05, 0, .055), .085, "stone", 2, (1.1, .9, .85), .2)
    chunk((.075, -.03, .040), .062, "stone_d", 8, (1.1, 1, .8), .2)
    chunk((.02, .03, .135), .058, "stone", 14, (1.15, 1, .75), .2)
    return [end("body")]


def gold():
    begin()
    for i, (x, y, z, r) in enumerate(((-.045, 0, .036, .046), (.042, -.012, .032, .040), (.004, .010, .088, .037), (.010, -.060, .024, .028), (.070, -.055, .016, .018))):
        chunk((x, y, z), r, "gold", 20 + i, (1.15, .95, .85), .24)
    return [end("body")]


def drop_gold():
    begin()
    chunk((0, 0, 0), .10, "gold", 41, (1.2, .95, .8), .26)
    chunk((.075, -.03, -.03), .050, "gold", 42, (1.1, 1, .9), .24)
    return [end("body")]


def drop_health():
    """A rolled field dressing: cloth pack, tied, with a green pharmacy cross on both sides."""
    begin()
    box((-.15, .15), (-.055, .055), (-.10, .10), "label", .022)
    box((-.155, .155), (-.060, .060), (-.012, .012), "leather", .004)
    for x in (-.105, .105):
        box((x - .011, x + .011), (-.060, .060), (-.105, .105), "leather", .004)
    for y in (-.064, .064):
        box((-.048, .048), (y - .004, y + .004), (-.048, .048), "bone", .003)
        box((-.012, .012), (y - .007, y + .007), (-.038, .038), "greens", .002)
        box((-.038, .038), (y - .007, y + .007), (-.012, .012), "greens", .002)
    return [end("body")]


def scrap():
    begin()
    box((-.11, .10), (-.012, -.004), (-.07, .08), "iron", .003, (-14, 8, 18))
    box((-.05, .12), (.012, .020), (-.09, .05), "rusty", .003, (10, -20, -12))
    for x, z in ((-.08, .05), (.06, .06), (-.08, -.04)):
        ball((x, -.022, z), .008, "steel", n=1)
    rod((-.13, -.045, -.085), (.07, -.055, -.055), .012, .012, "worn", 10)      # bolt, nut and a cog
    rod((-.150, -.044, -.088), (-.128, -.045, -.085), .021, .021, "iron", 6)
    rod((.030, -.053, -.061), (.048, -.054, -.058), .020, .020, "rusty", 6)
    rod((.085, -.050, -.030), (.085, -.030, -.030), .044, .044, "rusty", 18)
    rod((.085, -.053, -.030), (.085, -.049, -.030), .017, .017, "black", 14)
    for k in range(9):
        a = k * math.tau / 9
        box((.085 + math.cos(a) * .048 - .009, .085 + math.cos(a) * .048 + .009), (-.049, -.031), (-.030 + math.sin(a) * .048 - .009, -.030 + math.sin(a) * .048 + .009), "rusty", .002, (0, -math.degrees(a), 0))
    return [end("body")]


def berry():
    begin()
    path([(0, 0, .12), (.004, 0, .08), (-.004, 0, .03)], .005, .003, "haft_d", 6)
    rnd = random.Random(3)
    for i, (x, y, z) in enumerate(((-.035, 0, .03), (.032, -.008, .035), (0, -.032, .018), (-.018, -.020, -.018), (.024, -.018, -.016), (.002, .02, .0), (.0, -.03, -.050))):
        ball((x, y, z), .0245, "berry", n=3)
        ball((x * 1.05, y - .0225, z - .006), .0045, "leather_d", n=1)
    for a, L in ((35, .085), (150, .075), (80, .06)):
        d = Vector((math.cos(math.radians(a)), -.35, math.sin(math.radians(a)))).normalized()
        w = Vector((-d.z, 0, d.x)) * L * .30
        o = Vector((0, 0, .085))
        bm = bmesh.new()
        c = [bm.verts.new(o + d * L * u + w * k + Vector((0, -.008 * abs(k), 0))) for u, k in ((0, 0), (.35, 1), (.7, .75), (1, 0), (.7, -.75), (.35, -1))]
        m = bm.verts.new(o + d * L * .5 + Vector((0, .008, 0)))
        for i in range(6):
            bm.faces.new((c[i], c[(i + 1) % 6], m))
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=.002)
        add(bm, "greens")
    return [end("body")]


def fish():
    begin()
    prof = [(-.150, .010, .011, .016), (-.125, .009, .013, .020), (-.07, .004, .022, .036), (0, 0, .031, .053), (.06, -.001, .033, .056), (.11, -.004, .028, .046), (.145, -.009, .019, .029), (.168, -.013, .009, .012)]
    tube([((0, y, z), a, b) for y, z, a, b in prof], "fish", 16)
    tube([((0, y, z - b * .33), a * 1.0, b * .70) for y, z, a, b in prof[1:-1]], "fish_b", 16)
    side([(-.145, .024), (-.215, .066), (-.196, .008), (-.215, -.044), (-.145, -.004)], .003, "fish_d", .001)
    side([(.045, .050), (.015, .092), (-.055, .070), (-.075, .034)], .003, "fish_d", .001)
    side([(-.035, -.040), (-.072, -.070), (-.092, -.022)], .003, "fish_d", .001)
    for s in (1, -1):
        rod((.0225 * s, .126, .006), (.0265 * s, .126, .006), .0105, .0095, "label", 12)
        rod((.026 * s, .126, .006), (.0275 * s, .126, .006), .0060, .0055, "black", 10)
        box((.0270 * s - .004, .0270 * s + .004), (.086, .090), (-.030, .026), "fish_d", .001, (12, 0, 0))
        box((.0335 * s - .002, .0335 * s + .002), (.030, .072), (-.022, -.008), "fish_d", .001, (28, 0, 0))
    return [end("body")]


def tonic():
    begin()
    rod((0, 0, 0), (0, 0, .135), .045, .045, "glass", 22)
    rod((0, 0, .135), (0, 0, .175), .045, .018, "glass", 22)
    rod((0, 0, .175), (0, 0, .215), .017, .017, "glass", 18)
    rod((0, 0, .206), (0, 0, .218), .021, .021, "glass", 18)
    rod((0, 0, .216), (0, 0, .240), .0145, .0165, "cut", 14)
    rod((0, 0, .030), (0, 0, .115), .0462, .0462, "label", 22)
    box((-.0055, .0055), (-.0475, -.044), (.045, .100), "greens", .001)   # a green pharmacy cross
    box((-.0220, .0220), (-.0475, -.041), (.067, .078), "greens", .001)
    return [end("body")]


def grog():
    begin()
    rod((0, 0, 0), (0, 0, .090), .043, .046, "enamel", 24)
    rod((0, 0, .086), (0, 0, .094), .0480, .0480, "enamel_d", 24)
    rod((0, 0, .0935), (0, 0, .0950), .0425, .0425, "drink", 24)
    path([(.043, 0, .076), (.066, 0, .078), (.078, 0, .060), (.076, 0, .036), (.062, 0, .018), (.042, 0, .016)], .0062, .0062, "enamel", 8)
    for x, z in ((-.022, .024), (.012, .012)):
        ball((x, -.041, z), .008, "enamel_d", (1.3, .35, .8), 1)
    return [end("body")]


# --- Clothing, armour and bags (character builder) ---------------------------

def cap():
    fur, hide = "6A543E", "4A3A2C"
    bc.hshell([1.70, 1.735, 1.765, 1.79, 1.805], [.014, .020, .026, .030, .030], hide, n=22, thick=.008, cap=(False, True), zfn=lambda d, t: .022 * t)
    rnd = random.Random(2)
    def tufts(points, r):
        for p in points:
            for _ in range(3):   # short overlapping locks rather than one bead
                q = Vector(p) + Vector((rnd.gauss(0, .007), rnd.gauss(0, .007), rnd.gauss(0, .008)))
                d = Vector((q.x, q.y, 0)).normalized() * r * .9 + Vector((rnd.gauss(0, .008), rnd.gauss(0, .008), -r * rnd.uniform(.7, 1.5)))
                bc.rod(q - d * .4, q + d, r * .62, r * .12, rnd.choice([fur, "705A44", "5E4A37"]), "head", 5)
    ring = lambda z, e, a: tuple(bc.ring_pt(bc.hring(z), a, 1, e))
    tufts([ring(1.725 + dz, .032, a) for a in range(0, 360, 14) for dz in (0, .024)], .021)
    tufts([ring(1.752, .038, a) for a in range(-48, 50, 12)], .021)
    for s in (1, -1):    # ear flaps
        bc.box((.022, .080, .115), (.098 * s, .010, 1.655), hide, "head", top=(1, 1.15), bevel=.010, rot=(0, -7 * s, 0))
        tufts([(.088 * s, .010 + dy, z) for z in (1.61, 1.64, 1.67, 1.70) for dy in (-.030, -.008, .015, .036)], .019)
        bc.rod((.100 * s, .0, 1.600), (.080 * s, -.022, 1.530), .005, .004, "2E241C", "head", 6)


def helmet():
    steel, dark = "55584F", "3B3E38"
    bc.hshell([1.700, 1.722, 1.750, 1.775, 1.795, 1.805], [.046, .036, .036, .040, .044, .040], steel, n=28, thick=.007, cap=(False, True), zfn=lambda d, t: .030 * t, kind="hard")
    bc.hshell([1.694, 1.704], .046, dark, n=28, thick=.009, kind="hard")
    bc.hshell([1.728, 1.744], .041, "4A4436", n=28, thick=.006, fold=.02)
    for a in (60, 120, 240, 300):
        bc.ball(.006, bc.ring_pt(bc.hring(1.716), a, 1, .044), dark, "head", kind="hard", sub=1)
    for s in (1, -1):
        bc.ribbon([((.104 * s, -.005, 1.700), (s, 0, 0)), ((.094 * s, -.022, 1.645), (s, 0, 0)), ((.066 * s, -.052, 1.588), (s, -.6, 0)), ((.0, -.072, 1.562), (0, -1, -.3))], .018, .004, "3A2F28", "head")
    bc.box((.020, .010, .024), (.074, -.050, 1.600), "6A6E73", "head", bevel=.003, rot=(0, 20, 40), kind="hard")
    bc.box((.030, .010, .034), (-.050, -.122, 1.760), "6B4632", "head", bevel=.004, rot=(-16, 0, -18), kind="hard")


def shoulders(color, x=.105, width=.06, lo=1.37):
    for s in (1, -1):
        bc.ribbon([((x * s, -.124, lo), (0, -1, 0)), ((x * s, -.118, 1.38), (0, -1, .3)), ((x * s, -.085, 1.46), (0, -.8, .8)), ((x * s, .0, 1.505), (0, 0, 1)), ((x * s, .085, 1.465), (0, .8, .8)), ((x * s, .120, 1.38), (0, 1, .3)), ((x * s, .124, lo), (0, 1, 0))], width, .014, color, "spine")


def hide_armor():
    bc.set_torso(1.04)
    hide, dark, fur = "6A4F39", "443325", "7A664E"
    bc.shell(.94, 1.40, .010, hide, a0=7, a1=353, n=30, thick=.014, fold=.015)
    shoulders(hide, .110, .085)
    bc.shell(.93, .965, .016, dark, a0=7, a1=353, n=30, thick=.012)
    rnd = random.Random(5)
    for k in range(64):
        a = 18 + 324 * k / 63
        p = bc.ring_pt((1.43, .172, .122, 0, .006), a)
        bc.ball(rnd.uniform(.022, .032), (p.x, p.y, 1.445 + .035 * bc.smooth((abs(180 - a) < 90) * 1.0) + rnd.uniform(-.012, .012)), rnd.choice([fur, "88735A", "655240"]), "spine", sub=1)
    for i in range(6):   # lacing down the front
        z = 1.02 + i * .062
        p, _ = bc.on_torso(0, z, .022)
        for s in (1, -1):
            bc.rod((-.026 * s, p.y, z), (.026 * s, p.y - .002, z + .040), .0042, .0042, "B0A07A", "spine", 6)
    for a in (44, -44):
        bc.box((.110, .012, .130), bc.on_torso(a, 1.27, .026)[0], dark, "spine", bevel=.010, rot=(0, 0, bc.on_torso(a, 1.27, .026)[1]))
    bc.belt("3A2F28", 1.0, "6A6E73", grow=.026)


def plate_armor():
    bc.set_torso(1.05)
    iron, dark, cloth, rust = "5E6164", "3F4245", "3B3A34", "6B4A36"
    bc.shell(1.00, 1.385, .014, cloth, n=28, thick=.014)
    shoulders(cloth, .108, .070)
    def plate(deg, z, size, col, grow, tilt=0):
        p, yaw = bc.on_torso(deg, z, grow)
        bc.box(size, p, col, "spine", top=(.88, 1) if size[2] > .18 else (1, 1), bevel=.012, segs=2, rot=(tilt, 0, yaw), kind="hard")
        for sx in (-1, 1):
            for sz in (-1, 1):
                o = Matrix.Rotation(math.radians(yaw), 3, 'Z') @ Vector((sx * size[0] * .38, -size[1] * .5, sz * size[2] * .40))
                bc.ball(.008, p + o, dark, "spine", sub=1, kind="hard")
    plate(0, 1.275, (.285, .026, .225), iron, .040)
    plate(0, 1.105, (.260, .024, .105), rust, .040)
    plate(180, 1.24, (.285, .026, .290), iron, .040)
    for a in (72, -72):
        plate(a, 1.20, (.130, .018, .190), dark, .034)
    for s in (1, -1):   # shoulder plates
        bc.loft([(1.525, .046, .070, .165 * s, .004), (1.505, .075, .092, .180 * s, .004), (1.455, .094, .102, .200 * s, .004)], iron, "spine", n=12, step=0, thick=.012, kind="hard")
        bc.loft([(1.462, .092, .100, .206 * s, .004), (1.400, .100, .106, .218 * s, .004)], dark, "spine", n=12, step=0, thick=.012, kind="hard")
    bc.belt("26262A", 1.005, "6A6E73", grow=.026)


def rig_vest():
    bc.set_torso(1.0)
    base, dark = "5A5843", "424131"
    bc.shell(1.09, 1.31, .010, base, n=28, thick=.012)
    shoulders(base, .098, .055, 1.27)
    for a in (-46, -16, 16, 46):
        bc.pouch(a, 1.175, (.074, .044, .145), dark, grow=.022, flap=base, w="spine", button="8C7B66")
    for a in (36, -36):
        bc.pouch(a, 1.315, (.080, .026, .065), dark, grow=.020, flap=base, w="spine")
    bc.ribbon([(bc.on_torso(a, 1.10, .016)[0], (math.sin(math.radians(a)), -math.cos(math.radians(a)), 0)) for a in range(-60, 61, 15)], .026, .008, "26262A", "spine")
    p, _ = bc.on_torso(0, 1.27, .026)
    bc.box((.040, .014, .030), p, "3A3A3E", "spine", bevel=.004, kind="hard")


def satchel():
    c, d = "7B6A4E", "57483A"
    bc.box((.300, .110, .215), (0, 0, .11), c, "spine", top=(.94, .82), bevel=.022, segs=3)
    bc.box((.312, .128, .130), (0, -.004, .172), d, "spine", top=(.95, .86), bevel=.020, segs=3)
    for s in (1, -1):
        bc.box((.026, .014, .120), (.078 * s, -.072, .125), "3A2F28", "spine", bevel=.004)
        bc.box((.034, .014, .028), (.078 * s, -.078, .092), "9A7B45", "spine", bevel=.004, kind="hard")
        bc.box((.050, .090, .120), (.160 * s, 0, .095), c, "spine", bevel=.014, segs=2)
    bc.ribbon([((.158, 0, .17), (1, 0, 0)), ((.150, .01, .27), (1, 0, .2)), ((.095, .02, .355), (.6, 0, 1)), ((0, .02, .385), (0, 0, 1)), ((-.095, .02, .355), (-.6, 0, 1)), ((-.150, .01, .27), (-1, 0, .2)), ((-.158, 0, .17), (-1, 0, 0))], .034, .008, "3A2F28", "spine")


def hiker():
    bc.backpack("5B614A", "42463A", roll="8A7B60")


def expedition():
    bc.backpack("6B6250", "3E3A33", size=1.12, tall=True, roll="5F4A3A")
    y, w = .205, "spine"
    for s in (1, -1):    # side bags, rope and a hatchet-sized tool loop
        bc.box((.085, .130, .200), (.232 * s, y, 1.375), "5A5243", w, top=(.9, .9), bevel=.020, segs=2)
        bc.box((.092, .138, .050), (.232 * s, y, 1.462), "3E3A33", w, bevel=.014, segs=2)
    bc.rod((-.17, y, 1.590), (.17, y, 1.590), .058, .058, "74342B", w, 14)
    for x in (-.10, .10):
        bc.rod((x - .012, y, 1.590), (x + .012, y, 1.590), .062, .062, "26262A", w, 14)
    bc.rod((-.13, y + .04, 1.60), (-.13, y + .04, 1.83), .004, .002, "26262A", w, 6)


# --- Build -----------------------------------------------------------------

def gear(fn):
    def f():
        bc.parts.clear()
        random.seed(11)
        fn()
        bc.group = "body"
        bpy.ops.object.select_all(action='DESELECT')
        obs = [p[0] for p in bc.parts]
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.object.join()
        me = obs[0]
        me.name = "body"
        for p in me.data.polygons:
            p.use_smooth = True
        me.data.set_sharp_from_angle(angle=math.radians(38))
        bc.bake_ao([me])
        return [me]
    return f


MODELS = [("%s_%d" % (n, t), f(t)) for n, f in (("sword", sword), ("axe", axe), ("pickaxe", pickaxe), ("bow", bow)) for t in (1, 2, 3)] + [
    ("mallet", mallet), ("arrow", arrow), ("arm_tool", arm_tool), ("arms_bow", arms_bow), ("arm_fist", arm_fist),
    ("drop_gold", drop_gold), ("drop_health", drop_health),
    ("wood", wood), ("stone", stone), ("gold", gold), ("scrap", scrap), ("berry", berry), ("fish", fish), ("tonic", tonic), ("grog", grog),
    ("cap", gear(cap)), ("helmet", gear(helmet)), ("hide", gear(hide_armor)), ("plate", gear(plate_armor)), ("rig", gear(rig_vest)),
    ("satchel", gear(satchel)), ("hiker", gear(hiker)), ("expedition", gear(expedition))]


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(g.OUT, exist_ok=True)
    bc.make_materials()
    only = [x for x in os.environ.get("ONLY", "").split(",") if x]
    for i, (name, build) in enumerate(MODELS):
        if only and name not in only:
            continue
        obs = build()
        g.save(name, obs, "items")
        g.file_away(name, obs, (i % 8 * .9, 0, -(i // 8) * 1.1))
        k.done(name)
    if "QUICK" in os.environ:       # just the models
        return
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "items.blend"))
    print("DONE")


HERE = os.path.dirname(os.path.abspath(__file__))
main()
