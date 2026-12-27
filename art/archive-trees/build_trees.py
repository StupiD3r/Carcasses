"""Builds the forest: trees, dead trees, stumps, fallen wood and driftwood.

Run:  blender --background --factory-startup --python build_trees.py -- <glb output folder>
Writes trees.blend and preview_trees.png next to this file, and one .glb per model. The trees these
took over from are kept in trees.blend, in the hidden collection "_Backup" (taken from island.blend).

The game thins these out for distance by keeping one loose leaf spray in three, so every spray or bough
is a separate piece. Names matter too: anything called "pine" becomes cones on the horizon, which suits
only the spruces.
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_landmarks as L
from build_island import (Shape, col, mix, rnd, OUT, HERE, BARK, BARK_D, BARK_GREY, LEAF, LEAF_D, LEAF_L, PINE, PINE_D, PINE_L, MOSS, TAN)

SCOTS, DRIFT, DRIFT_D, CUT, CUT_D, FUNGUS = "7D5A40", "A39C8B", "6F685C", "A58A63", "7C6244", "B39A72"
UP = Vector((0, 0, 1))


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


def flat(s, pts, c, mat, out):
    """A flat face, turned so its front looks along `out`: the game doesn't draw backs."""
    if (pts[1] - pts[0]).cross(pts[2] - pts[0]).dot(out) < 0:
        pts = pts[::-1]
    s.flat(pts, c, mat, out)


def bend(points, steps):
    """A smooth line through a few points."""
    p = [Vector(q) for q in points]
    out = []
    for i in range(len(p) - 1):
        a, b, c, d = p[max(i - 1, 0)], p[i], p[i + 1], p[min(i + 2, len(p) - 1)]
        for k in range(steps):
            t = k / steps
            out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return out + [p[-1]]


def along(pts, t):
    t = max(0, min(.9999, t)) * (len(pts) - 1)
    return pts[int(t)].lerp(pts[int(t) + 1], t % 1)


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


# --- Broadleaf -------------------------------------------------------------

def oak(seed, height=8.0, spread=2.6, clumps=9, tone=1.0, sprays=54, low=.42):
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    k = height / 8.0
    lean = Vector((rnd(-.45, .45), rnd(-.45, .45), 0))
    fork = height * low
    top = height - 1.1 * k
    path = bend([(0, 0, -.3), lean * .12 + UP * .7, lean * .75 + Vector((rnd(-.1, .1), rnd(-.1, .1), fork * .62)), lean + UP * fork, lean * 1.3 + UP * height * .72], 3)
    radii = [(.40 - .30 * (i / (len(path) - 1)) ** .7) * k for i in range(len(path))]
    wood(s, path, radii, BARK_D, BARK, 11, 5, 1.0, .55)
    # A knot where a limb came off, and a stub of another.
    a = rnd(0, 6)
    at, d = along(path, .42), Vector((math.cos(a), math.sin(a), .25))
    wood(s, [at + d * .10 * k, at + d * .46 * k], [.11 * k, .075 * k], BARK_D, BARK, 6)
    tints = (col(LEAF_D), col(LEAF), col(LEAF_L))
    spots = [lean * 1.4 + UP * top]
    for i in range(clumps - 1):
        a = i * 2.4 + rnd(-.3, .3)
        t = (i + .5) / (clumps - 1)
        z = (fork + .5 * k) * (1 - t) + (top - .3 * k) * t
        spots.append(Vector((math.cos(a), math.sin(a), 0)) * spread * k * (1.0 - .55 * t * t) * rnd(.75, 1.08) + UP * z + lean)
    for i, p in enumerate(spots):
        base = along(path, .60 + .34 * i / len(spots)) if i else path[-1]
        reach = (p - base)
        mid = base + reach * .5 + Vector((rnd(-.15, .15), rnd(-.15, .15), -.10 * reach.length))
        if i:
            wood(s, bend([base, mid, p], 2), [.125 * k, .10 * k, .075 * k, .05 * k, .02], BARK, BARK_D, 5, end=False)
        foliage(s, p, rnd(1.22, 1.62) * k, sprays, fork, height, tints, tone=tone)
    return s


# --- Conifers --------------------------------------------------------------

def bough(s, root, d, length, tints, shade, droop, seg=5, wide=.29):
    """One spruce branch: a drooping spine with a toothed fringe, its tip turning up again."""
    side = Vector((-d.y, d.x, 0))
    spine = [root + d * length * u + UP * length * (.14 * u - droop * u * u + .16 * u ** 4) for u in [q / seg for q in range(seg + 1)]]
    n = (d * .55 + UP).normalized()
    for q in range(seg):
        u, u2 = q / seg, (q + 1) / seg
        w = length * wide * (1 - u * .68) * rnd(.85, 1.15)
        m0, m1 = s.vert(spine[q], n, mix(tints[0], shade, u * 1.25)), s.vert(spine[q + 1], n, mix(tints[0], shade, u2 * 1.25) * 1.05)
        for sg in (-1, 1):
            tip = s.vert(spine[q + 1] + side * sg * w + d * length * .05 + UP * -.13 * length * (1 - u * .5), n + side * sg * .5, mix(tints[0], shade, .5 + u) * .95)
            s.face([m0, m1, tip] if sg > 0 else [m0, tip, m1], "leaf")


def twigs(s, path, z0, z1, count, reach, c0=BARK_GREY, c1=BARK_D, droop=-.15):
    """Bare dead branches low on the trunk, where the light never gets."""
    high = path[-1].z
    for i in range(count):
        z = z0 + (z1 - z0) * (i + rnd(.1, .9)) / count
        base = min(path, key=lambda p: abs(p.z - z))
        base = Vector((base.x, base.y, z))
        a = i * 2.4 + rnd(-.4, .4)
        d = Vector((math.cos(a), math.sin(a), droop + rnd(-.1, .2)))
        ln = reach * rnd(.45, 1.1)
        wood(s, [base, base + d * ln * .55, base + d * ln + UP * rnd(-.05, .18)], [.035, .024, .006], c0, c1, 4, end=False)


def spruce(seed, height=11.0, width=2.5, tiers=16, tone=1.0, skirt=.27, gaps=.06):
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    tints = [col(c) * tone for c in (PINE_D, PINE, PINE_L)]
    lean = Vector((rnd(-.3, .3), rnd(-.3, .3), 0))
    path = bend([(0, 0, -.3), lean * .1 + UP * height * .2, lean * .4 + UP * height * .55, lean + UP * height * .97], 3)
    wood(s, path, [.27 - .25 * i / (len(path) - 1) for i in range(len(path))], BARK_D, BARK, 9, 5, .9, .5)
    z0 = height * skirt
    twigs(s, path, height * .10, z0 + .2, 7, 1.0)
    for i in range(tiers):
        t = i / (tiers - 1)
        z = z0 + (height * .975 - z0) * t ** .92
        reach = (width * (1 - t) ** .82 + .22) * rnd(.90, 1.10)
        root = lean * (z / height)
        n = 11 if t < .5 else 8 if t < .85 else 5
        off = rnd(0, 6)
        for j in range(n):
            if rnd(0, 1) < gaps and t < .8:
                continue
            a = off + math.tau * j / n + rnd(-.18, .18)
            shade = mix(tints[1], tints[2], .5 * t + rnd(-.1, .4)) * rnd(.86, 1.1)
            bough(s, root + UP * (z + rnd(-.12, .12)), Vector((math.cos(a), math.sin(a), 0)), reach * rnd(.78, 1.12), tints, shade, .40 + .14 * (1 - t))
        if i < tiers - 1:  # a dark heart, so you can't see through it
            r = reach * .42
            ring = [s.vert(root + Vector((math.cos(math.tau * q / 7) * r, math.sin(math.tau * q / 7) * r, z - .15)), (math.cos(math.tau * q / 7), math.sin(math.tau * q / 7), .3), tints[0] * .8) for q in range(7)]
            tip = s.vert(root + UP * (z + (height - z0) / tiers * 1.5), UP, tints[0])
            for q in range(7):
                s.face([ring[q], ring[(q + 1) % 7], tip], "leaf")
    for j in range(3):  # a leader on top
        a = math.tau * j / 3
        d = Vector((math.cos(a), math.sin(a), 0)) * .07
        base = lean + UP * height * .94
        s.face([s.vert(base + d, d, tints[1]), s.vert(base + Vector((-d.y, d.x, 0)), d, tints[1]), s.vert(lean + UP * height * 1.01, UP, tints[2])], "leaf")
    return s


def scots(seed, height=12.0):
    """A tall bare trunk, reddening as it climbs, with flat plates of needles at the top."""
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    path = bend([(0, 0, -.3), (.08, .05, height * .18), (.42, -.12, height * .45), (.25, .2, height * .7), (.55, .3, height * .93)], 3)
    wood(s, path, [.30 - .22 * i / (len(path) - 1) for i in range(len(path))], BARK_D, SCOTS, 10, 5, .8, .4)
    twigs(s, path, height * .28, height * .56, 6, 1.1, SCOTS)
    tints = (col(PINE_D) * 1.05, col(PINE) * 1.12, col(PINE_L) * 1.08)
    for i in range(9):
        t = i / 8
        a = i * 2.4 + rnd(-.3, .3)
        base = along(path, .60 + .39 * t)
        p = base + Vector((math.cos(a), math.sin(a), 0)) * (2.3 - 1.5 * t) * rnd(.8, 1.15) + UP * rnd(.35, .75)
        if i == 8:
            p = path[-1] + UP * .35
        wood(s, bend([base, base.lerp(p, .55) - UP * .12, p], 2), [.09, .075, .06, .04, .02], SCOTS, BARK_D, 5, end=False)
        foliage(s, p, rnd(1.05, 1.45) * (1.05 - .15 * t), 34, height * .55, height, tints, .42, (.40, .60), .17, .75)
    return s


def windswept(seed, height=7.0):
    """Grown on the shore with the wind always on one side."""
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    path = bend([(0, 0, -.3), (.05, 0, 1.0), (.42, .12, 2.7), (1.35, .05, 4.4), (2.5, -.1, 5.7)], 3)
    wood(s, path, [.34 - .26 * i / (len(path) - 1) for i in range(len(path))], BARK_D, BARK, 10, 5, 1.1, .45)
    twigs(s, path, 1.5, 3.4, 5, .9, BARK_GREY)
    tints = (col(PINE_D) * 1.1, col(PINE) * 1.1, col(PINE_L) * 1.1)
    for i, (t, x, y, z) in enumerate(((.52, 1.6, 1.0, .6), (.60, 1.7, -1.1, .7), (.70, 1.9, .9, .75), (.80, 1.9, -.8, .8), (.86, .3, .6, .9), (.92, 1.9, .4, .6), (1.0, .5, -.1, .55))):
        base = along(path, t)
        p = base + Vector((x * rnd(.85, 1.1), y, z))
        wood(s, bend([base, base.lerp(p, .5) - UP * .10, p], 2), [.09, .075, .06, .04, .02], BARK, BARK_D, 5, end=False)
        foliage(s, p, rnd(1.0, 1.25), 34, 3.2, height, tints, .40, (.42, .62), .18, .7)
    return s


# --- Dead ------------------------------------------------------------------

def limbs(s, path, count, lo, hi, reach, c0, c1):
    for i in range(count):
        t = lo + (hi - lo) * (i + rnd(.1, .8)) / count
        base = along(path, t)
        a = i * 2.4 + rnd(-.4, .4)
        d = Vector((math.cos(a), math.sin(a), rnd(.35, .85))).normalized()
        ln = reach * rnd(.6, 1.1) * (1.2 - t * .6)
        r = .085 * (1.25 - t * .7)
        arm = bend([base, base + d * ln * .5 + Vector((rnd(-.1, .1), rnd(-.1, .1), -.05)), base + d * ln + UP * rnd(.1, .4)], 2)
        snapped = rnd(0, 1) < .35
        wood(s, arm[:4] if snapped else arm, [r, r * .85, r * .65, r * .5, .008][:4 if snapped else 5], c0, c1, 5)
        for j in range(1 if snapped else 2):
            q = arm[2 + j % 2]
            wood(s, [q, q + d * ln * .22 + Vector((rnd(-.35, .35), rnd(-.35, .35), rnd(.1, .4)))], [r * .42, .006], c0, c1, 4, end=False)


def dead(seed):
    """Bleached, forked and still standing."""
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    path = bend([(0, 0, -.3), (.03, .05, 1.1), (.12, .1, 2.6), (.34, .02, 4.3), (.22, -.12, 6.3)], 2)
    wood(s, path, [.30, .235, .20, .17, .14, .11, .08, .05, .015], BARK_D, BARK_GREY, 9, 5, 1.1, .35)
    fork = path[4]
    arm = bend([fork, fork + Vector((-.45, .3, .7)), fork + Vector((-.7, .55, 1.9))], 2)
    wood(s, arm, [.13, .11, .085, .05, .012], BARK, BARK_GREY, 7)
    limbs(s, path, 9, .42, .94, 1.6, BARK, BARK_GREY)
    limbs(s, arm, 3, .4, .9, .9, BARK, BARK_GREY)
    return s


def splinters(s, ring, at, high, c):
    """Torn wood standing up round a break, tallest on the side it tore from last."""
    mid = sum((s.v[i] for i in ring), Vector()) / len(ring)
    last = rnd(0, 6)
    for k in range(len(ring)):
        a, b = s.v[ring[k]].copy(), s.v[ring[(k + 1) % len(ring)]].copy()
        tall = .10 + .90 * max(0, math.cos(math.tau * k / len(ring) - last)) ** 1.5
        tip = a.lerp(b, rnd(.1, .9)).lerp(mid, rnd(.1, .35)) + UP * high * tall * rnd(.7, 1.1)
        inner = a.lerp(b, .5).lerp(mid, .45) - UP * .08
        flat(s, [a, b, tip], c * rnd(.7, 1.0), "solid", (a + b) / 2 - mid)
        flat(s, [b, a, inner], c * .55, "solid", UP)
        flat(s, [a, inner, tip], c * rnd(.9, 1.15), "solid", mid - a + UP * .3)
        flat(s, [inner, b, tip], c * rnd(.9, 1.15), "solid", mid - b + UP * .3)


def fungi(s, path, spots):
    """Shelves of bracket fungus."""
    for t, a, r in spots:
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0))
        base = along(path, t) + d * r
        w = rnd(.09, .15)
        rim = [base + side * math.cos(math.pi * i / 5) * w + d * math.sin(math.pi * i / 5) * w * .9 for i in range(6)]
        top = base + UP * .07
        for p, q in zip(rim, rim[1:]):
            flat(s, [p, q, top], col(FUNGUS) * rnd(.85, 1.1), "solid", UP + d * .4)
            flat(s, [q, p, base - UP * .03], col(TAN) * .6, "solid", -UP)


def snag(seed):
    """What's left of a big tree that snapped."""
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    path = bend([(0, 0, -.3), (.04, 0, 1.2), (.14, .08, 2.8), (.20, .12, 4.3)], 3)
    rings = wood(s, path, [.42, .34, .31, .295, .285, .275, .265, .26, .25, .24], BARK_D, BARK_GREY, 10, 5, 1.2, .7, end=False)
    splinters(s, rings[-1], path[-1], 1.3, col(CUT_D))
    limbs(s, path, 4, .45, .88, 1.0, BARK, BARK_GREY)
    fungi(s, path, [(.36, .6, .27), (.42, .8, .27), (.49, .5, .26), (.60, 3.6, .25)])
    for t, a in ((.72, 1.9), (.80, 2.1), (.66, 4.6)):  # woodpecker holes
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0))
        p = along(path, t) + d * .272
        flat(s, [p + side * math.cos(q * math.tau / 7) * .05 + UP * math.sin(q * math.tau / 7) * .07 for q in range(7)], col(BARK_D) * .25, "solid", d)
    return s


def dead_spruce(seed, height=9.0):
    """A bare pole bristling with broken twigs, tilting over."""
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    path = bend([(0, 0, -.3), (.14, .03, height * .2), (.75, .08, height * .55), (1.75, .05, height * .96)], 3)
    wood(s, path, [.25 - .24 * i / (len(path) - 1) for i in range(len(path))], BARK_D, BARK_GREY, 8, 5, .9, .4)
    for i in range(58):
        t = .20 + .77 * i / 57
        base = along(path, t)
        a = i * 2.4 + rnd(-.3, .3)
        d = Vector((math.cos(a), math.sin(a), -.32 + rnd(-.12, .12)))
        ln = 1.9 * (1.14 - t) * (rnd(.7, 1.1) if i % 3 else rnd(.2, .4))
        wood(s, [base, base + d * ln * .6, base + d * ln + UP * ln * .12], [.040, .028, .007], BARK, BARK_GREY, 3, end=False)
    return s


# --- On the ground ---------------------------------------------------------

def rings_on(s, edge, d):
    """A sawn end: pale wood with its growth rings, fitted to the edge of the trunk."""
    d = Vector(d).normalized()
    edge = [s.v[i].copy() for i in edge]
    n = len(edge)
    at = sum(edge, Vector()) / n
    prev = None
    for k, c in ((1.0, CUT_D), (.82, CUT), (.52, CUT_D), (.44, CUT)):
        ring = [at.lerp(p, k) for p in edge]
        if prev:
            for i in range(n):
                flat(s, [prev[0][i], prev[0][(i + 1) % n], ring[(i + 1) % n], ring[i]], col(prev[1]) * rnd(.92, 1.05), "solid", d)
        prev = (ring, c)
    flat(s, prev[0], col(prev[1]), "solid", d)


def stump_a():
    random.seed(41)
    noise.seed_set(41)
    s = Shape()
    edges = wood(s, [(0, 0, -.25), (0, 0, .02), (0, 0, .18), (.01, 0, .40)], [.36, .31, .27, .25], BARK_D, BARK, 10, 5, .8, .5, .06, False)
    rings_on(s, edges[-1], UP)
    for i in range(3):  # chips from the axe
        p = Vector((rnd(-.6, .6), rnd(-.6, .6), .05))
        d = Vector((rnd(-1, 1), rnd(-1, 1), .1)).normalized() * .07
        flat(s, [p - d, p + UP.cross(d) * .5, p + d + UP * .03], col(CUT), "solid", UP)
    return s


def stump_b():
    """Rotten and mossy, broken rather than cut."""
    random.seed(42)
    noise.seed_set(42)
    s = Shape()
    path = [(0, 0, -.25), (0, 0, .02), (.02, 0, .22), (.05, .02, .42)]
    rings = wood(s, path, [.42, .36, .31, .29], BARK_D, BARK, 9, 4, 1.0, 1.0, .12, False)
    splinters(s, rings[-1], path[-1], .42, col(CUT_D) * .8)
    fungi(s, [Vector(p) for p in path], [(.72, .5, .31), (.85, .8, .30)])
    return s


def branch():
    random.seed(43)
    s = Shape()
    main = bend([(-.8, 0, .05), (-.1, .10, .09), (.75, -.06, .06)], 2)
    wood(s, main, [.055, .05, .04, .03, .012], BARK_D, BARK_GREY, 5, start=True)
    for t, x, y, z in ((.35, .30, .38, .10), (.55, .35, -.36, .13), (.72, .28, .25, .05)):
        b = along(main, t)
        wood(s, [b, b + Vector((x, y, z))], [.028, .006], BARK, BARK_GREY, 4, end=False)
    return s


def driftwood_a():
    """A whole trunk the sea has stripped, roots and all."""
    random.seed(44)
    noise.seed_set(44)
    s = Shape()
    path = bend([(-1.45, 0, .16), (-.4, .10, .14), (.6, -.02, .16), (1.35, .05, .20)], 2)
    wood(s, path, [.05, .10, .13, .16, .17, .18, .21], DRIFT, DRIFT_D, 8, rough=.22, start=True)
    for i in range(7):
        a = math.tau * i / 7 + .3
        d = Vector((.35, math.cos(a), math.sin(a) * .8 + .15))
        b = path[-1] - Vector((.05, 0, 0))
        knee = b + d * rnd(.22, .30)
        wood(s, [b, knee, knee + d * .16 + Vector((-.10, rnd(-.12, .12), rnd(-.08, .10))), knee + d * rnd(.22, .36) + Vector((rnd(-.28, -.05), rnd(-.2, .2), rnd(-.12, .12)))], [.10, .06, .035, .008], DRIFT_D, DRIFT, 5, end=False)
    b = along(path, .4)
    wood(s, [b, b + Vector((-.12, .26, .26)), b + Vector((-.30, .38, .46))], [.06, .045, .012], DRIFT_D, DRIFT, 5)
    return s


def driftwood_b():
    random.seed(45)
    noise.seed_set(45)
    s = Shape()
    main = bend([(-.7, .05, .06), (0, -.08, .10), (.65, .12, .07)], 2)
    wood(s, main, [.03, .06, .07, .06, .02], DRIFT, DRIFT_D, 6, rough=.2, start=True)
    b = along(main, .55)
    wood(s, [b, b + Vector((.25, -.30, .16)), b + Vector((.42, -.52, .20))], [.05, .035, .008], DRIFT_D, DRIFT, 5)
    wood(s, [Vector((-.35, .42, .04)), Vector((.30, .50, .05))], [.035, .02], DRIFT, DRIFT_D, 5, start=True)
    return s


def log():
    """The seat by each camp's fire. Same size as before: it's solid."""
    random.seed(46)
    noise.seed_set(46)
    s = Shape()
    path = bend([(-1.5, 0, .24), (-.5, .06, .25), (.6, -.04, .24), (1.45, .05, .22)], 2)
    edges = wood(s, path, [.262, .265, .26, .255, .245, .23, .215], BARK_D, BARK, 11, rough=.10, moss=.45, end=False)
    rings_on(s, edges[0], (-1, 0, 0))
    rings_on(s, edges[-1], (1, 0, 0))
    b = Vector((.35, .04, .42))
    wood(s, [b - UP * .05, b + Vector((.10, .18, .22)), b + Vector((.18, .28, .40))], [.075, .055, .03], BARK, BARK_GREY, 6)
    wood(s, [Vector((-.7, -.20, .32)), Vector((-.78, -.42, .42))], [.06, .045], BARK_D, BARK, 6)
    fungi(s, path, [(.80, -1.4, .20), (.72, -1.5, .21)])
    return s


MODELS = [
    ("oak_a", lambda: oak(1)), ("oak_b", lambda: oak(2, 8.6, 3.1, 10, .94, 52, .38)), ("oak_c", lambda: oak(5, 7.4, 2.1, 7, 1.08, 54, .46)),
    ("pine_a", lambda: spruce(3, skirt=.33)), ("pine_b", lambda: spruce(4, 9.0, 2.2, 12, 1.12, .36, .10)), ("scots", lambda: scots(8)), ("windswept", lambda: windswept(9)),
    ("dead", lambda: dead(6)), ("dead_b", lambda: snag(7)), ("dead_c", lambda: dead_spruce(10)),
    ("stump_a", stump_a), ("stump_b", stump_b), ("branch", branch), ("driftwood_a", driftwood_a), ("driftwood_b", driftwood_b), ("log", log),
]


def keep_old():
    """The originals, out of sight."""
    home = bpy.data.collections.new("_Backup")
    bpy.context.scene.collection.children.link(home)
    with bpy.data.libraries.load(os.path.join(HERE, "island.blend")) as (src, dst):
        dst.objects = [n for n in src.objects if n.split("_")[0] in ("oak", "pine", "dead", "log")]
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
    x, small = 0, 0
    for name, build in MODELS:
        o = build().build(name)
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE')
        print("BUILT %-12s %5d tris" % (name, sum(len(p.vertices) - 2 for p in o.data.polygons)))
        turned = sum(1 for p in o.data.polygons if o.data.materials[p.material_index].name == "solid" and sum((o.data.corner_normals[i].vector for i in p.loop_indices), Vector()).dot(p.normal) < 0)
        if turned:
            print("INSIDE OUT", name, turned)
        if name.startswith(("oak", "pine", "scots", "wind", "dead")):
            o.location = (x, 0, 0)
            x += 6.4
        else:
            o.location = (12 + small * 3.2, -9, 0)
            small += 1
    keep_old()
    look = L.studio()
    extra = os.environ.get("CLOSEUPS")
    if extra:
        for name, at, to, lens in (("oaks", (5, 1.7, 13), (7.5, 4.2, 0), 24), ("pines", (28, 1.7, 14), (29, 5.4, 0), 22), ("dead", (51, 1.7, 9), (51, 3, 0), 22), ("trunk", (1.5, 1.6, 3.4), (0, 1.3, 0), 26), ("ground", (18.5, 1.9, 14.5), (18.5, .1, 9), 22), ("ground2", (26, 1.9, 13.5), (25.5, .1, 9), 24)):
            look(at, to, lens, (960, 600), os.path.join(extra, "tr_%s.png" % name))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "trees.blend"))
    look((28.5, 6, 45), (28.5, 5.2, 0), 26, (1800, 640), os.path.join(HERE, "preview_trees.png"))
    print("DONE")


if __name__ == "__main__":
    main()
