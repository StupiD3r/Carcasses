"""Builds the forest: trees, dead trees, stumps, fallen wood and driftwood.

Run:  blender --background --factory-startup --python build_trees.py -- <glb output folder>
Writes trees.blend and preview_trees.png next to this file, and one .glb per model. The trees these
took over from are kept in trees.blend, in the hidden collection "_Backup" (taken from island.blend).

Everything is flat facets, to sit with the rocks and the cabin. A tree with leaves has a second object,
"far": the same tree in far fewer facets, a hair smaller. The game shows that one at a distance and uses
it for every shadow. The trees before these are in archive-trees/.
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_landmarks as L
from build_island import Shape, col, mix, rnd, OUT, HERE, BARK_D, BARK_GREY, MOSS, TAN

TRUNK, TRUNK_D = "6B5745", "483A2F"
CROWN, CROWN_D, CROWN_L, WARM = "5F7238", "34462A", "8A974C", "8C7C3A"
NEEDLE, NEEDLE_D, NEEDLE_L = "46603F", "263A2A", "68804C"
SCOTS, DRIFT, DRIFT_D, CUT, CUT_D, FUNGUS = "7D5A40", "A39C8B", "6F685C", "A58A63", "7C6244", "B39A72"
UP = Vector((0, 0, 1))


def wood(s, pts, radii, c0, c1, n=7, roots=0, spread=1.0, moss=0.0, rough=.10, end=True, start=False):
    """A trunk or branch in flat facets, like something carved. `roots` ridges flare out near the
    ground; moss creeps up one side. `start` and `end` close it off. Returns its rings of points."""
    pts = [Vector(p) for p in pts]
    c0, c1, green = col(c0), col(c1), col(MOSS)
    phase, off = rnd(0, 6), Vector((rnd(0, 50), rnd(0, 50), 0))
    tones = [rnd(.84, 1.14) for _ in range(n)]
    rings, flares = [], []
    for i, (p, r) in enumerate(zip(pts, radii)):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = d.orthogonal().normalized() if abs(d.z) < .9 else (Vector((1, 0, 0)) - d * d.x).normalized()
        b = d.cross(a)
        flare = max(0, 1 - max(p.z, 0) / .85) ** 2 if roots else 0
        flares.append(flare)
        ring = []
        for k in range(n):
            t = math.tau * k / n
            o = a * math.cos(t) + b * math.sin(t)
            ridge = max(0, math.cos(roots * t + phase)) if roots else 0
            ring.append(p + o * r * (1 + rough * noise.noise(Vector((k * 1.7, p.z * .9, r * 9)) + off) + flare * (.12 + ridge * spread)))
        rings.append(ring)
    for i, (a, b) in enumerate(zip(rings, rings[1:])):
        mid = (pts[i] + pts[i + 1]) / 2
        for k in range(n):
            j = (k + 1) % n
            at = (a[k] + a[j] + b[k] + b[j]) / 4
            out = (at - mid).normalized()
            c = mix(c0, c1, (i + .5) / max(1, len(pts) - 1)) * tones[k] * rnd(.94, 1.06) * (1 - .22 * flares[i])
            if moss:
                c = mix(c, green, moss * (.75 * max(0, out.y) * max(0, 1 - max(at.z, 0) / 1.9) + .5 * max(0, noise.noise(at * 1.6 + off))))
            for tri in ((a[k], a[j], b[j]), (a[k], b[j], b[k])):
                if (tri[1] - tri[0]).cross(tri[2] - tri[0]).length > 1e-7:
                    flat(s, list(tri), c, "solid", out)
    if end:
        flat(s, rings[-1], c1 * .95, "solid", (pts[-1] - pts[-2]).normalized())
    if start:
        flat(s, rings[0], c0 * .95, "solid", (pts[0] - pts[1]).normalized())
    return rings


def flat(s, pts, c, mat, out):
    """A flat face, turned so its front looks along `out`: the game doesn't draw backs."""
    if (pts[1] - pts[0]).cross(pts[2] - pts[0]).dot(out) < 0:
        pts = pts[::-1]
    s.flat(pts, c, mat, (pts[1] - pts[0]).cross(pts[2] - pts[0]))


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


class Clump:
    """One lump of leaves: a lopsided ball with a flattened underside."""
    def __init__(self, at, r, high=.85, under=.55, rough=.30, wide=(1, 1)):
        self.at, self.r, self.high, self.under, self.rough, self.wide = Vector(at), r, high, under, rough, wide
        self.seed = Vector((rnd(0, 99), rnd(0, 99), rnd(0, 99)))
        self.tone, self.warm = rnd(.93, 1.08), rnd(0, 1)

    def surface(self, d):
        """How far out the leaves reach in a direction."""
        return self.r * (1 + self.rough * (noise.noise(d * 1.5 + self.seed) + .55 * noise.noise(d * 3.3 + self.seed)))

    def point(self, d):
        p = d * self.surface(d)
        return self.at + Vector((p.x * self.wide[0], p.y * self.wide[1], p.z * self.high * (self.under if p.z < 0 else 1)))

    def holds(self, p, by=.94):
        q = p - self.at
        q = Vector((q.x / self.wide[0], q.y / self.wide[1], q.z / self.high / (self.under if q.z < 0 else 1)))
        return q.length < 1e-6 or q.length < self.surface(q.normalized()) * by


def leaves(s, clumps, tints, fine=2, ruffle=.13, lo=None, hi=None):
    """The clumps as one faceted crown: nothing hidden inside is kept. Light on top, dark beneath."""
    lo = min(c.at.z - c.r * .5 for c in clumps) if lo is None else lo
    hi = max(c.at.z + c.r * .8 for c in clumps) if hi is None else hi
    mid = sum((c.at for c in clumps), Vector()) / len(clumps)
    dark, base, light = tints
    warm = col(WARM)
    for c in clumps:
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=fine if c.r > .75 else max(1, fine - 1), radius=1)
        turn = Matrix.Rotation(c.seed.x, 3, 'Z')
        for v in bm.verts:
            v.co = c.at + (c.point((turn @ v.co).normalized()) - c.at) * (1 + rnd(-ruffle, ruffle))
        for f in bm.faces:
            pts = [v.co.copy() for v in f.verts]
            if any(all(o.holds(p) for p in pts) for o in clumps if o is not c):
                continue
            at = sum(pts, Vector()) / 3
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0]).normalized()
            if n.dot(at - c.at) < 0:
                n = -n
                pts.reverse()
            h = max(0, min(1, (at.z - lo) / (hi - lo)))
            up = .5 + .5 * n.z
            tint = mix(mix(dark, base, .05 + .70 * up + .40 * h), light, max(0, up - .55) * 1.2 + max(0, h - .5) * .5)
            tint = mix(tint, warm, .16 * c.warm) * c.tone * rnd(.89, 1.10)
            soft = (n + (at - mid).normalized() * .35 + UP * .25).normalized()
            s.face([s.vert(p, soft, tint) for p in pts], "leaf")
        bm.free()


# --- Broadleaf -------------------------------------------------------------

def oak(seed, height=8.0, spread=2.4, clumps=6, tone=1.0, low=.40, small=15):
    """A stout trunk that forks into limbs, each carrying its own lump of the crown."""
    random.seed(seed)
    noise.seed_set(seed)
    near, far = Shape(), Shape()
    k = height / 8.0
    lean = Vector((rnd(-.40, .40), rnd(-.40, .40), 0))
    fork = height * low
    path = bend([(0, 0, -.3), lean * .10 + UP * .65, lean * .9 + Vector((rnd(-.14, .14), rnd(-.14, .14), fork * .62)), lean * .8 + UP * fork, lean * 1.2 + UP * height * .66], 2)
    radii = [(.43 - .27 * (i / (len(path) - 1)) ** .8) * k for i in range(len(path))]
    wood(near, path, radii, TRUNK_D, TRUNK, 8, 4, .95, .6)
    wood(far, path[::2], radii[::2], TRUNK_D, TRUNK, 5, 0)
    tints = [col(c) * tone for c in (CROWN_D, CROWN, CROWN_L)]
    lumps = [Clump(lean * 1.3 + UP * (height - 1.55 * k), 1.75 * k)]
    turn = rnd(0, 6)
    for i in range(clumps):
        a = turn + math.tau * i / clumps + rnd(-.22, .22)
        up = (i % 2) * .85 + rnd(-.15, .25)
        p = lean + Vector((math.cos(a), math.sin(a), 0)) * spread * k * (1.0 - .22 * (i % 2)) * rnd(.90, 1.10) + UP * (fork + (1.35 + up) * k)
        lumps.append(Clump(p, rnd(1.25, 1.60) * k))
        base = along(path, .52 + .20 * (i / clumps))
        limb = bend([base, base.lerp(p, .5) - UP * .16 * k, p], 2)
        wood(near, limb, [.165 * k, .14 * k, .115 * k, .08 * k, .05 * k], TRUNK, TRUNK_D, 5, end=False)
    big = list(lumps)
    for i in range(small):      # little ones at the edge, so the outline isn't all one size
        o = big[i % len(big)]
        a = math.atan2(o.at.y - lean.y, o.at.x - lean.x) + rnd(-1.2, 1.2)
        p = o.point(Vector((math.cos(a), math.sin(a), rnd(-.45, 1.0))).normalized())
        lumps.append(Clump(o.at.lerp(p, .90), rnd(.50, .85) * k, .9, .7))
    leaves(near, lumps, tints)
    leaves(far, big, tints, 1, .08)
    # The stub of a lost limb.
    a = rnd(0, 6)
    at, d = along(path, .40), Vector((math.cos(a), math.sin(a), .35))
    wood(near, [at + d * .10 * k, at + d * .50 * k], [.12 * k, .085 * k], TRUNK_D, TRUNK, 5)
    return near, far


# --- Conifers --------------------------------------------------------------

def skirt(s, at, top, r, points, tints, shade, droop, off, folds=True):
    """One layer of a spruce: a pleated cone whose points hang down, dark underneath."""
    outer, inner = [], []
    for i in range(points * 2):
        a = off + math.tau * i / (points * 2) + rnd(-.07, .07)
        d = Vector((math.cos(a), math.sin(a), 0))
        if i % 2 == 0:
            outer.append(at + d * r * rnd(.88, 1.12) - UP * droop * rnd(.8, 1.25))
        else:
            outer.append(at + d * r * rnd(.62, .74) + UP * droop * rnd(-.05, .20))
        inner.append(at + d * r * .22 + UP * (top - at.z) * .22)
    m = len(outer)
    belly = [at + (p - at) * Vector((1, 1, 0)).length * 0 + Vector(((p.x - at.x) * .52, (p.y - at.y) * .52, (top - at.z) * (.40 if i % 2 == 0 else .52))) for i, p in enumerate(outer)]
    peak = Vector((at.x, at.y, top))
    for i in range(m):
        j = (i + 1) % m
        for tri, k in (((outer[i], outer[j], belly[j]), 1.10), ((outer[i], belly[j], belly[i]), 1.06), ((belly[i], belly[j], peak), .84)):
            c = mix(tints[0], shade, .72 * k) * rnd(.92, 1.08)
            n = (tri[1] - tri[0]).cross(tri[2] - tri[0]).normalized()
            if n.z < 0:
                n, tri = -n, tri[::-1]
            s.face([s.vert(p, (n + UP * .2).normalized(), c * (1.16 if p in outer and p.z < at.z else .96)) for p in tri], "leaf")
        if folds:
            n = Vector((outer[i].x - at.x, outer[i].y - at.y, 0)).normalized() * .8 - UP * .15
            s.face([s.vert(p, n, mix(tints[0], shade, .30 if p in outer else .10)) for p in (outer[j], outer[i], inner[i], inner[j])], "leaf")


def twigs(s, path, z0, z1, count, reach, c0=BARK_GREY, c1=TRUNK_D, droop=-.15):
    """Dead stubs low on the trunk, where the light never gets."""
    for i in range(count):
        z = z0 + (z1 - z0) * (i + rnd(.1, .9)) / count
        k = max(j for j, p in enumerate(path[:-1]) if p.z <= z or j == 0)
        base = path[k].lerp(path[k + 1], (z - path[k].z) / (path[k + 1].z - path[k].z))
        a = i * 2.4 + rnd(-.4, .4)
        d = Vector((math.cos(a), math.sin(a), droop + rnd(-.1, .25)))
        ln = reach * rnd(.55, 1.1)
        wood(s, [base, base + d * ln * .6, base + d * ln + UP * rnd(.0, .12)], [.055, .042, .022], c0, c1, 4)


def spruce(seed, height=11.0, width=2.3, tiers=8, tone=1.0, bare=.33):
    random.seed(seed)
    noise.seed_set(seed)
    near, far = Shape(), Shape()
    tints = [col(c) * tone for c in (NEEDLE_D, NEEDLE, NEEDLE_L)]
    lean = Vector((rnd(-.25, .25), rnd(-.25, .25), 0))
    path = bend([(0, 0, -.3), lean * .1 + UP * height * .2, lean * .45 + UP * height * .55, lean * .9 + UP * height * .88], 2)
    radii = [.30 - .24 * i / (len(path) - 1) for i in range(len(path))]
    wood(near, path, radii, TRUNK_D, TRUNK, 7, 4, .8, .5)
    wood(far, path[::3], radii[::3], TRUNK_D, TRUNK, 4)
    z0 = height * bare
    twigs(near, path, height * .12, z0 + .3, 5, .75)
    zs = [z0 + (height * .90 - z0) * (i / (tiers - 1)) ** .92 for i in range(tiers)]
    for i, z in enumerate(zs):
        t = i / (tiers - 1)
        r = (width * (1 - t) ** .85 + .38) * (rnd(.90, 1.08) if i % 2 else rnd(1.0, 1.14))
        at = lean * (z / height) + Vector((rnd(-.10, .10), rnd(-.10, .10), z))
        tall = (zs[i + 1] - z) * 1.75 if i < tiers - 1 else height - z
        top = min(z + tall, height * (1 if i > tiers - 3 else .97))
        shade = mix(tints[1], tints[2], .15 + .55 * t + rnd(-.12, .12))
        off = rnd(0, 6)
        points = 9 if t < .35 else 7 if t < .75 else 5
        skirt(near, at, top, r, points, tints, shade, .30 + .16 * (1 - t), off)
        if i % 2 == 0 or i == tiers - 1:
            n = 7
            a0 = [at + Vector((math.cos(math.tau * q / n + off) * r * .86, math.sin(math.tau * q / n + off) * r * .86, -.12)) for q in range(n)]
            up = Vector((at.x, at.y, min(top + (tall * .55 if i < tiers - 1 else 0), height)))
            for q in range(n):
                tri = [a0[q], a0[(q + 1) % n], up]
                nn = ((tri[1] - tri[0]).cross(tri[2] - tri[0]).normalized() + UP * .2).normalized()
                far.face([far.vert(p, nn, mix(tints[0], shade, .85) * .98) for p in tri], "leaf")
    return near, far


def pads(near, far, spots, tints, wide=(1, 1)):
    """Flat-bottomed cushions of needles."""
    lumps = [Clump(p, r, .52, .28, .30, wide) for p, r in spots]
    leaves(far, lumps, tints, 1, .06)
    extra = []
    for c in lumps:
        for _ in range(4):
            a = rnd(0, 6.28)
            p = c.point(Vector((math.cos(a), math.sin(a), rnd(.0, .35))).normalized())
            extra.append(Clump(c.at.lerp(p, .86), c.r * rnd(.34, .52), .66, .40))
    leaves(near, lumps + extra, tints)


def scots(seed, height=12.0):
    """A tall bare trunk, reddening as it climbs, with flat cushions of needles at the top."""
    random.seed(seed)
    noise.seed_set(seed)
    near, far = Shape(), Shape()
    path = bend([(0, 0, -.3), (.08, .05, height * .18), (.50, -.12, height * .45), (.22, .2, height * .70), (.55, .3, height * .92)], 2)
    radii = [.33 - .22 * i / (len(path) - 1) for i in range(len(path))]
    wood(near, path, radii, TRUNK_D, SCOTS, 7, 4, .7, .4)
    wood(far, path[::2], radii[::2], TRUNK_D, SCOTS, 4)
    twigs(near, path, height * .28, height * .52, 4, .9, SCOTS)
    tints = [col(c) * 1.06 for c in (NEEDLE_D, NEEDLE, NEEDLE_L)]
    spots = []
    for i, (t, out, r) in enumerate(((.60, 1.9, 1.15), (.68, 2.0, 1.35), (.76, 1.75, 1.30), (.84, 1.6, 1.35), (.92, 1.1, 1.25))):
        a = .8 + i * 2.4 + rnd(-.25, .25)
        base = along(path, t)
        p = base + Vector((math.cos(a), math.sin(a), 0)) * out * rnd(.92, 1.10) + UP * rnd(.35, .60)
        wood(near, bend([base, base.lerp(p, .55) - UP * .10, p], 2), [.12, .10, .085, .06, .04], SCOTS, TRUNK_D, 5, end=False)
        spots.append((p, r))
    spots.append((path[-1] + UP * .25, 1.55))
    pads(near, far, spots, tints)
    return near, far


def windswept(seed, height=7.0):
    """Grown on the shore with the wind always on one side."""
    random.seed(seed)
    noise.seed_set(seed)
    near, far = Shape(), Shape()
    path = bend([(0, 0, -.3), (.05, 0, 1.0), (.45, .14, 2.7), (1.35, .05, 4.4), (2.4, -.1, 5.6)], 2)
    radii = [.37 - .26 * i / (len(path) - 1) for i in range(len(path))]
    wood(near, path, radii, TRUNK_D, TRUNK, 7, 4, 1.0, .5)
    wood(far, path[::2], radii[::2], TRUNK_D, TRUNK, 4)
    twigs(near, path, 1.5, 3.2, 3, .8, BARK_GREY)
    tints = [col(c) * 1.10 for c in (NEEDLE_D, NEEDLE, NEEDLE_L)]
    spots = []
    for t, x, y, z, r in ((.56, 1.7, 1.0, .55, 1.05), (.66, 1.8, -1.1, .65, 1.15), (.80, 1.7, .8, .75, 1.20), (.86, .2, -.4, .95, 1.10), (1.0, .9, -.2, .50, 1.35)):
        base = along(path, t)
        p = base + Vector((x * rnd(.9, 1.1), y, z))
        wood(near, bend([base, base.lerp(p, .5) - UP * .10, p], 2), [.12, .10, .085, .06, .04], TRUNK, TRUNK_D, 5, end=False)
        spots.append((p, r))
    pads(near, far, spots, tints, (1.35, .95))
    return near, far


# --- Dead ------------------------------------------------------------------

def limbs(s, path, count, lo, hi, reach, c0, c1):
    """Heavy broken arms, most of them snapped off short."""
    for i in range(count):
        t = lo + (hi - lo) * (i + rnd(.1, .8)) / count
        base = along(path, t)
        a = i * 2.4 + rnd(-.4, .4)
        d = Vector((math.cos(a), math.sin(a), rnd(.35, .85))).normalized()
        ln = reach * rnd(.6, 1.1) * (1.25 - t * .6)
        r = .115 * (1.2 - t * .6)
        arm = bend([base, base + d * ln * .5 + Vector((rnd(-.12, .12), rnd(-.12, .12), -.10)), base + d * ln + UP * rnd(.1, .45)], 2)
        snapped = rnd(0, 1) < .4
        wood(s, arm[:4] if snapped else arm, [r, r * .88, r * .72, r * .55, r * .2][:4 if snapped else 5], c0, c1, 5)
        if not snapped:
            q = arm[2]
            wood(s, [q, q + d * ln * .28 + Vector((rnd(-.35, .35), rnd(-.35, .35), rnd(.15, .4)))], [r * .55, r * .18], c0, c1, 4)


def dead(seed):
    """Bleached, forked and still standing."""
    random.seed(seed)
    noise.seed_set(seed)
    s = Shape()
    path = bend([(0, 0, -.3), (.05, .06, 1.1), (.20, .14, 2.6), (.46, .02, 4.3), (.26, -.16, 6.3)], 2)
    wood(s, path, [.35, .29, .25, .22, .185, .15, .115, .08, .035], TRUNK_D, BARK_GREY, 7, 4, 1.1, .35)
    fork = path[4]
    arm = bend([fork, fork + Vector((-.55, .34, .7)), fork + Vector((-.85, .62, 1.9))], 2)
    wood(s, arm, [.17, .145, .115, .08, .035], TRUNK, BARK_GREY, 6)
    limbs(s, path, 6, .42, .92, 1.7, TRUNK, BARK_GREY)
    limbs(s, arm, 2, .4, .85, 1.0, TRUNK, BARK_GREY)
    return s


def splinters(s, ring, at, high, c):
    """Torn wood standing up round a break, tallest on the side it tore from last."""
    mid = sum(ring, Vector()) / len(ring)
    last = rnd(0, 6)
    for k in range(len(ring)):
        a, b = ring[k].copy(), ring[(k + 1) % len(ring)].copy()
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
    rings = wood(s, path, [.42, .34, .31, .295, .285, .275, .265, .26, .25, .24], TRUNK_D, BARK_GREY, 10, 5, 1.2, .7, end=False)
    splinters(s, rings[-1], path[-1], 1.3, col(CUT_D))
    limbs(s, path, 4, .45, .88, 1.0, TRUNK, BARK_GREY)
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
    wood(s, path, [.29 - .25 * i / (len(path) - 1) for i in range(len(path))], TRUNK_D, BARK_GREY, 7, 4, .9, .4)
    for i in range(24):
        t = .20 + .74 * i / 23
        base = along(path, t)
        a = i * 2.4 + rnd(-.3, .3)
        d = Vector((math.cos(a), math.sin(a), -.30 + rnd(-.12, .12)))
        ln = 1.8 * (1.14 - t) * (rnd(.7, 1.1) if i % 3 else rnd(.25, .45))
        wood(s, [base, base + d * ln * .6, base + d * ln + UP * ln * .12], [.066, .050, .022], TRUNK, BARK_GREY, 4)
    return s


# --- On the ground ---------------------------------------------------------

def rings_on(s, edge, d):
    """A sawn end: pale wood with its growth rings, fitted to the edge of the trunk."""
    d = Vector(d).normalized()
    edge = [p.copy() for p in edge]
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
    edges = wood(s, [(0, 0, -.25), (0, 0, .02), (0, 0, .18), (.01, 0, .40)], [.36, .31, .27, .25], TRUNK_D, TRUNK, 10, 5, .8, .5, .06, False)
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
    rings = wood(s, path, [.42, .36, .31, .29], TRUNK_D, TRUNK, 9, 4, 1.0, 1.0, .12, False)
    splinters(s, rings[-1], path[-1], .42, col(CUT_D) * .8)
    fungi(s, [Vector(p) for p in path], [(.72, .5, .31), (.85, .8, .30)])
    return s


def branch():
    random.seed(43)
    s = Shape()
    main = bend([(-.8, 0, .05), (-.1, .10, .09), (.75, -.06, .06)], 2)
    wood(s, main, [.055, .05, .04, .03, .012], TRUNK_D, BARK_GREY, 5, start=True)
    for t, x, y, z in ((.35, .30, .38, .10), (.55, .35, -.36, .13), (.72, .28, .25, .05)):
        b = along(main, t)
        wood(s, [b, b + Vector((x, y, z))], [.028, .006], TRUNK, BARK_GREY, 4, end=False)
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
    edges = wood(s, path, [.262, .265, .26, .255, .245, .23, .215], TRUNK_D, TRUNK, 11, rough=.10, moss=.45, end=False)
    rings_on(s, edges[0], (-1, 0, 0))
    rings_on(s, edges[-1], (1, 0, 0))
    b = Vector((.35, .04, .42))
    wood(s, [b - UP * .05, b + Vector((.10, .18, .22)), b + Vector((.18, .28, .40))], [.075, .055, .03], TRUNK, BARK_GREY, 6)
    wood(s, [Vector((-.7, -.20, .32)), Vector((-.78, -.42, .42))], [.06, .045], TRUNK_D, TRUNK, 6)
    fungi(s, path, [(.80, -1.4, .20), (.72, -1.5, .21)])
    return s


MODELS = [
    ("oak_a", lambda: oak(1)), ("oak_b", lambda: oak(2, 8.6, 2.8, 7, .95, .37, 18)), ("oak_c", lambda: oak(5, 7.4, 1.9, 5, 1.06, .43, 12)),
    ("pine_a", lambda: spruce(3)), ("pine_b", lambda: spruce(4, 9.0, 2.05, 7, 1.10, .38)), ("scots", lambda: scots(8)), ("windswept", lambda: windswept(9)),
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
        shapes = build()
        far = None
        if isinstance(shapes, tuple):
            far = shapes[1].build("far")
            far.data.transform(Matrix.Translation((0, 0, .1)) @ Matrix.Scale(.965, 4))
            shapes = shapes[0]
        o = shapes.build("body")
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        if far:
            far.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE')
        count = lambda ob: sum(len(p.vertices) - 2 for p in ob.data.polygons) if ob else 0
        print("BUILT %-12s %5d tris, %4d far" % (name, count(o), count(far)))
        o.name = name
        turned = sum(1 for p in o.data.polygons if o.data.materials[p.material_index].name == "solid" and sum((o.data.corner_normals[i].vector for i in p.loop_indices), Vector()).dot(p.normal) < 0)
        if turned:
            print("INSIDE OUT", name, turned)
        if name.startswith(("oak", "pine", "scots", "wind", "dead")):
            o.location = (x, 0, 0)
            if far:
                far.name = name + "_far"
                far.location = (x, 40, 0)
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
