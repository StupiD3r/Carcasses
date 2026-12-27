"""Builds the forest: trees, dead trees, stumps, fallen wood and driftwood.

Run:  blender --background --factory-startup --python build_trees.py -- <glb output folder>
Writes trees.blend and preview_trees.png next to this file, and one .glb per model. With ONLY=oak_a,scots
set, it builds just those, for trying things out, and leaves the .blend and preview alone.

These are detailed models: a tree is 50 to 100 thousand triangles, every leaf and needle its own. So
each tree is first planned (limbs, lumps of leaves, boughs) and then drawn three times from that plan:
  body  everything, for the trees you stand next to
  mid   about a tenth of it
  far   a couple of thousand triangles, for the distance, the horizon and every shadow
models.gd switches between them by those names. Earlier sets of trees are in archive-trees/, and the
first ones in trees.blend, in the hidden collection "_Backup".
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_landmarks as L
from build_island import Shape, col, mix, rnd, OUT, HERE, BARK_GREY, MOSS, TAN
import surfaces

TRUNK, TRUNK_D = "6B5745", "483A2F"
CROWN, CROWN_D, CROWN_L, WARM = "5F7238", "34462A", "8A974C", "8C7C3A"
NEEDLE, NEEDLE_D, NEEDLE_L = "46603F", "263A2A", "68804C"
SCOTS, DRIFT, DRIFT_D, CUT, CUT_D, FUNGUS = "7D5A40", "A39C8B", "6F685C", "A58A63", "7C6244", "B39A72"
UP = Vector((0, 0, 1))


# --- Lines -----------------------------------------------------------------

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


def flat(s, pts, c, mat, out):
    """A flat face, turned so its front looks along `out`: the game doesn't draw backs."""
    if (pts[1] - pts[0]).cross(pts[2] - pts[0]).dot(out) < 0:
        pts = pts[::-1]
    s.flat(pts, c, mat, (pts[1] - pts[0]).cross(pts[2] - pts[0]))


# --- The plan of a tree ----------------------------------------------------

TRUNKS, ARMS, BRANCHES, TWIGS = range(4)
#            sides round it, and metres between rings, at each level of detail (0 sides: left out)
SIDES = {TRUNKS: (72, 12, 6), ARMS: (26, 7, 4), BRANCHES: (12, 4, 0), TWIGS: (6, 0, 0)}
STEP = {TRUNKS: (.070, .45, 1.1), ARMS: (.095, .45, 1.0), BRANCHES: (.13, .5, 1), TWIGS: (.12, 1, 1)}


class Tree:
    """What a tree is made of, before deciding how finely to draw it."""
    def __init__(self, fine=1.0):
        self.limbs, self.clumps, self.small, self.boughs, self.hearts, self.extra = [], [], [], [], [], []
        self.fine = fine       # more than 1 for bare trees, whose bark is all there is to see

    def limb(self, pts, r0, r1, kind, c0=TRUNK_D, c1=TRUNK, power=.8, roots=0, moss=0.0, close=False, deep=.15):
        """Adds a limb through a few points, and returns the line it follows."""
        line = bend(pts, 12)
        self.limbs.append((line, r0, r1, kind, c0, c1, power, roots, moss, close, deep, rnd(0, 1000)))
        return line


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

    def holds(self, p, by):
        q = p - self.at
        q = Vector((q.x / self.wide[0], q.y / self.wide[1], q.z / self.high / (self.under if q.z < 0 else 1)))
        return q.length < 1e-6 or q.length < self.surface(q.normalized()) * by


# --- Drawing the wood ------------------------------------------------------

def bark(s, pts, radii, n, c0, c1, roots=0, deep=.15, moss=0.0, close=True, seed=0.0, start=False, foot=1.0):
    """A trunk or limb: plates of bark with dark cracks between them. Returns its last ring."""
    c0, c1, green = col(c0), col(c1), col(MOSS)
    off, phase = Vector((seed % 71, seed % 37, seed % 53)), seed % 6
    rows, tints, run = [], [], 0
    a = None
    for i, (p, r) in enumerate(zip(pts, radii)):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = (Vector((1, 0, 0)) if abs(d.x) < .9 else Vector((0, 1, 0))) if a is None else a
        a = (a - d * a.dot(d)).normalized()
        b = d.cross(a)
        run += (p - pts[i - 1]).length if i else 0
        flare = max(0, 1 - max(p.z, 0) / foot) ** 2.2 if roots else 0   # roots spreading, up to `foot` metres
        row, tint = [], []
        for k in range(n):
            t = math.tau * k / n
            c, z = math.cos(t), math.sin(t)
            o = a * c + b * z
            q = Vector((c * r * 11, z * r * 11, run * 1.6)) + off
            q += Vector((noise.noise(q * .7), noise.noise(q * .7 + off), 0)) * .5
            crack = max(0, 1 - abs(noise.noise(q)) * 4.2) ** 1.5
            across = max(0, 1 - abs(noise.noise(Vector((c * r * 5, z * r * 5, run * 6.5)) + off)) * 7) * .45
            crack = max(crack, across)
            grain = noise.noise(Vector((c * r * 40, z * r * 40, run * 5)) + off)
            lump = noise.noise(Vector((c, z, run * .8)) + off) * .11
            ridge = max(0, math.cos(roots * t + phase)) ** 1.4 if roots else 0
            row.append(p + o * r * (1 + lump - deep * crack + deep * .18 * grain + flare * (.12 + ridge * 1.2)))
            shade = mix(c0, c1, .40 + .60 * i / len(pts)) * (1.14 + .16 * grain - .62 * crack) * (1 - .15 * flare * (1 - ridge))
            if moss:
                m = moss * max(0, o.y * .7 + .3) * max(0, 1 - max(p.z, 0) / 2.4) + .30 * max(0, noise.noise(q * .35))
                shade = mix(shade, green * (1.1 - .45 * crack + .2 * grain), min(.85, m))
            tint.append(shade)
        rows.append(row)
        tints.append(tint)
    idx = []
    for i in range(len(rows)):
        ring = []
        for k in range(n):
            e = rows[i][(k + 1) % n] - rows[i][k - 1]
            v = rows[min(i + 1, len(rows) - 1)][k] - rows[max(i - 1, 0)][k]
            ring.append(s.vert(rows[i][k], e.cross(v), tints[i][k]))
        idx.append(ring)
    for x, y in zip(idx, idx[1:]):
        for k in range(n):
            s.face([x[k], x[(k + 1) % n], y[(k + 1) % n], y[k]], "solid")
    if close:
        flat(s, rows[-1], c1 * .8, "solid", pts[-1] - pts[-2])
    if start:
        flat(s, rows[0], c0 * .8, "solid", pts[0] - pts[1])
    return rows


def draw_wood(s, tree, level):
    ends = []
    for line, r0, r1, kind, c0, c1, power, roots, moss, close, deep, seed in tree.limbs:
        n, step = SIDES[kind][level], STEP[kind][level]
        if tree.fine > 1:
            n = SIDES[max(0, kind - 1)][level] if level else n
        if not n:
            ends.append(None)
            continue
        if level == 0:
            n, step = round(n * tree.fine), step / tree.fine
        long = sum((b - a).length for a, b in zip(line, line[1:]))
        count = max(2, round(long / step))
        pts = [along(line, i / count) for i in range(count + 1)]
        radii = [r0 + (r1 - r0) * (i / count) ** power for i in range(count + 1)]
        ends.append(bark(s, pts, radii, n, c0, c1, roots, deep if level == 0 else deep * .4, moss, close, seed))
    return ends


# --- Drawing leaves and needles --------------------------------------------

def leaf(s, at, out, face, size, wide, tint, n, folded):
    side = out.cross(face)
    if side.length < 1e-4:
        return
    side.normalize()
    up = side.cross(out).normalized()
    tip = at + out * size - up * size * .16
    if not folded:
        s.face([s.vert(at, n, tint * .8), s.vert(at + out * size * .45 + side * wide, n, tint), s.vert(tip, n, tint * 1.08), s.vert(at + out * size * .45 - side * wide, n, tint)], "leaf")
        return
    stem, rib = s.vert(at, n, tint * .72), s.vert(at + out * size * .5 - up * size * .05, n, tint * .90)
    a, b = [s.vert(at + out * size * .42 + side * wide * k + up * size * .06, n, tint * (1 + .03 * k)) for k in (1, -1)]
    end = s.vert(tip, n, tint * 1.10)
    for f in ((stem, a, rib), (stem, rib, b), (a, end, rib), (rib, end, b)):
        s.face(list(f), "leaf")


def heart(s, clumps, tones, lo, hi, core):
    """The shaded inside of the crown, so you never look clean through it."""
    dark, base, _ = tones
    for c in clumps:
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=core, radius=1)
        for v in bm.verts:
            v.co = c.at + (c.point(v.co.normalized()) - c.at) * (.66 + rnd(-.10, .10))
        for f in bm.faces:
            pts = [v.co.copy() for v in f.verts]
            if not any(all(o.holds(p, .60) for p in pts) for o in clumps if o is not c):
                s.face([s.vert(p, (p - c.at).normalized() + UP * .2, mix(dark * .70, base * .62, (p.z - lo) / (hi - lo)) * rnd(.85, 1.15)) for p in pts], "leaf")
        bm.free()


def sprays(clumps, tones, lo, hi, total):
    """Places evenly over the crown for something to grow, as (place, outward, soft normal, tint, clump, depth)."""
    dark, base, light = tones
    warm = col(WARM)
    mid = sum((c.at for c in clumps), Vector()) / len(clumps)
    area = sum(c.r ** 2 for c in clumps)
    for c in clumps:
        count = round(total * c.r ** 2 / area)
        for i in range(count):
            z = 1 - 1.9 * (i + .5) / count
            a = i * 2.39996 + c.seed.x
            q = math.sqrt(max(0, 1 - z * z))
            d = (Vector((math.cos(a) * q, math.sin(a) * q, z)) + Vector((rnd(-.1, .1), rnd(-.1, .1), rnd(-.1, .1)))).normalized()
            depth = rnd(.66, 1.02)
            at = c.at + (c.point(d) - c.at) * depth
            if any(o.holds(at, .72) for o in clumps if o is not c):
                continue
            h = max(0, min(1, (at.z - lo) / (hi - lo)))
            up = .5 + .5 * d.z
            tint = mix(mix(dark, base, .10 + .60 * up + .35 * h), light, max(0, up - .55) * 1.1 + max(0, h - .5) * .5) * (.62 + .38 * (depth - .66) / .36)
            tint = mix(tint, warm, .20 * c.warm + max(0, rnd(-.6, .25))) * c.tone * rnd(.88, 1.12)
            yield at, d, (d + (at - mid).normalized() * .5 + UP * .25).normalized(), tint, depth


def draw_leaves(s, tree, tones, lo, hi, level):
    """Broad leaves, in sprays round a stem."""
    total, per, size, core = ((2050, 8, .225, 3), (850, 5, .36, 2), (230, 3, .60, 1))[level]
    clumps = tree.clumps + (tree.small if level < 2 else [])
    heart(s, clumps, tones, lo, hi, core)
    for at, d, soft, tint, depth in sprays(clumps, tones, lo, hi, total * tree.leafy):
        stem = (d * .55 + Vector((rnd(-.8, .8), rnd(-.8, .8), rnd(-.5, .35)))).normalized()
        if level == 0 and depth > .85:
            e = stem.orthogonal().normalized() * .006
            s.face([s.vert(at - stem * .16 - e, soft, col(TRUNK) * .7), s.vert(at - stem * .16 + e, soft, col(TRUNK) * .7), s.vert(at + stem * size * 1.1, soft, col(TRUNK))], "leaf")
        for j in range(per):
            t = j / (per - 1)
            o = Matrix.Rotation(j * 2.4 + rnd(-.4, .4), 3, stem) @ stem.orthogonal().normalized()
            go = (stem * (.35 + .9 * t) + o * (1 - .55 * t) - UP * .28).normalized()
            n = (soft + go * .25 + o * .15).normalized()
            leaf(s, at + stem * size * (t * 1.15 - .25), go, soft + UP * .3 + o * rnd(-.3, .3), size * rnd(.8, 1.2), size * rnd(.30, .40), tint * rnd(.90, 1.10), n, level == 0)


def draw_tufts(s, tree, tones, lo, hi, level):
    """Bunches of long needles, standing up like brushes."""
    total, per, size, core = ((4400, 14, .205, 3), (1250, 4, .36, 2), (250, 4, .58, 1))[level]
    clumps = tree.clumps + (tree.small if level < 2 else [])
    heart(s, clumps, tones, lo, hi, core)
    for at, d, soft, tint, depth in sprays(clumps, tones, lo, hi, total):
        stem = (d * .6 + UP * .55 + Vector((rnd(-.45, .45), rnd(-.45, .45), rnd(-.2, .2)))).normalized()
        x = stem.orthogonal().normalized()
        y = stem.cross(x)
        for j in range(per):
            a = j * 2.4 + rnd(-.3, .3)
            lean = .25 + .95 * ((j + .5) / per) ** .7
            o = x * math.cos(a) + y * math.sin(a)
            go = (stem * math.cos(lean) + o * math.sin(lean)).normalized()
            n = (soft + go * .35).normalized()
            long = size * rnd(.75, 1.15)
            c = tint * rnd(.85, 1.15)
            if level:
                leaf(s, at, go, soft + o * .3, long, long * .17, c, n, False)
            else:
                w = go.cross(soft)
                w = (w if w.length > .05 else x).normalized() * .0115
                s.face([s.vert(at - w, n, c * .72), s.vert(at + w, n, c * .72), s.vert(at + go * long, n, c * 1.12)], "leaf")


def draw_boughs(s, tree, tones, level):
    """Spruce branches: a drooping stem, side shoots, and needles along all of them."""
    dark = tones[0]
    inside = mix(dark, tones[1], .55)
    for ring, tip, r in tree.hearts:
        for q in range(7):
            a, b = [Vector((math.cos(math.tau * k / 7) * r, math.sin(math.tau * k / 7) * r, 0)) for k in (q, q + 1)]
            s.face([s.vert(ring + a, a.normalized() + UP * .8, inside * .9), s.vert(ring + b, b.normalized() + UP * .8, inside * .9), s.vert(tip, UP, inside)], "leaf")
    for root, d, long, droop, shade in tree.boughs:
        side = Vector((-d.y, d.x, 0))
        spine = lambda u: root + d * long * u + UP * long * (.14 * u - droop * u * u + .16 * u ** 4)
        up = (d * .45 + UP).normalized()
        tone = lambda u: mix(dark, shade, .45 + u * .90)
        if level == 2:          # just the outline, with a toothed edge
            for q in range(3):
                u, v = q / 3, (q + 1) / 3
                w = long * .36 * (1 - u * .62)
                m0, m1 = s.vert(spine(u), up, tone(u)), s.vert(spine(v), up, tone(v))
                for sg in (-1, 1):
                    e = s.vert(spine(v) + side * sg * w + d * long * .04 - UP * .10 * long * (1 - u * .5), up + side * sg * .4, tone(u + .3) * .95)
                    s.face([m0, m1, e] if sg > 0 else [m0, e, m1], "leaf")
            continue
        shoots = max(4, round((9 if level == 0 else 6) * long ** .5 + 2))
        if level == 0:
            pts = [spine(k / 5) for k in range(6)]
            bark(s, pts, [.024 * long ** .5 * (1 - .8 * k / 5) for k in range(6)], 4, TRUNK_D, TRUNK, close=False, deep=0)
        rows = [(spine(1), (spine(1) - spine(.9)).normalized(), long * .13, 1.0)]
        for j in range(shoots):
            u = .12 + .84 * (j + .5) / shoots
            for sg in (-1, 1):
                go = (side * sg * (1 - .35 * u) + d * (.50 + .5 * u) - UP * (.22 - .15 * u) + Vector((rnd(-.12, .12), rnd(-.12, .12), rnd(-.10, .10)))).normalized()
                rows.append((spine(u), go, long * (.44 * (1 - u) ** .65 + .10) * rnd(.82, 1.15), u))
        for at, go, ln, u in rows:
            w = go.cross(UP).normalized()
            out = min(1, u + .25)
            n = (up + w * .1).normalized()
            if level == 1:
                c = tone(out) * rnd(.90, 1.10)
                half = min(.17, ln * .36)
                s.face([s.vert(at, n, c * .75), s.vert(at + go * ln * .45 + w * half - UP * half * .3, n + w * .4, c), s.vert(at + go * (ln + .05), n, c * 1.12), s.vert(at + go * ln * .45 - w * half - UP * half * .3, n - w * .4, c)], "leaf")
                continue
            c = tone(out) * rnd(.92, 1.08)
            thin = min(.016, ln * .1)
            s.face([s.vert(at, n, c * .55), s.vert(at + go * ln * .5 + w * thin, n, c * .6), s.vert(at + go * ln, n, c * .8), s.vert(at + go * ln * .5 - w * thin, n, c * .6)], "leaf")
            count = max(5, round(ln / .076 * tree.leafy))
            for k in range(count):
                t = (k + .5) / count
                p = at + go * ln * t
                for sg in (-1, 1):
                    o = (w * sg * (1.0 - .45 * t) + go * (.55 + .6 * t) + UP * rnd(-.25, .45)).normalized()
                    big = .125 * rnd(.8, 1.2) * (1 - .30 * t)
                    b = go * .029
                    cc = c * rnd(.84, 1.16)
                    s.face([s.vert(p - b, (n + o * .3), cc * .74), s.vert(p + b, (n + o * .3), cc * .74), s.vert(p + o * big, (n + o * .3), cc * 1.16)], "leaf")


# --- Broadleaf -------------------------------------------------------------

def oak(seed, height=8.0, spread=2.4, limbs=6, tone=1.0, low=.40, small=15, leafy=1.0):
    """A stout trunk that forks into limbs, each carrying its own lump of the crown."""
    random.seed(seed)
    noise.seed_set(seed)
    t = Tree()
    t.leafy = leafy
    k = height / 8.0
    lean = Vector((rnd(-.4, .4), rnd(-.4, .4), 0))
    fork = height * low
    path = t.limb([(0, 0, -.3), lean * .10 + UP * .65, lean * .9 + Vector((rnd(-.14, .14), rnd(-.14, .14), fork * .62)), lean * .8 + UP * fork, lean * 1.2 + UP * height * .70], .44 * k, .13 * k, TRUNKS, roots=5, moss=.7)
    t.clumps.append(Clump(lean * 1.3 + UP * (height - 1.55 * k), 1.75 * k))
    turn = rnd(0, 6)
    for i in range(limbs):
        a = turn + math.tau * i / limbs + rnd(-.22, .22)
        p = lean + Vector((math.cos(a), math.sin(a), 0)) * spread * k * (1.0 - .22 * (i % 2)) * rnd(.9, 1.1) + UP * (fork + (1.35 + (i % 2) * .85 + rnd(-.15, .25)) * k)
        t.clumps.append(Clump(p, rnd(1.25, 1.6) * k))
        base = along(path, .50 + .20 * i / limbs)
        arm = t.limb([base, base.lerp(p, .5) - UP * .18 + Vector((rnd(-.12, .12), rnd(-.12, .12), 0)), p], .18 * k, .04 * k, ARMS, TRUNK, TRUNK_D, 1, moss=.25)
        for j in range(5):
            b = along(arm, .34 + .14 * j)
            d = ((p - base).normalized() + Vector((rnd(-1, 1), rnd(-1, 1), rnd(-.1, .8)))).normalized()
            twig = t.limb([b, b + d * .5 - UP * .04, b + d * 1.15 + UP * .15], .055 * k, .012, BRANCHES, TRUNK, TRUNK_D, 1)
            for q in (.45, .7):
                c = along(twig, q)
                t.limb([c, c + (d + Vector((rnd(-1, 1), rnd(-1, 1), rnd(-.3, .6)))).normalized() * .5], .016, .004, TWIGS, TRUNK, TRUNK_D, 1)
    big = list(t.clumps)
    for i in range(small):      # little ones at the edge, so the outline isn't all one size
        o = big[i % len(big)]
        a = math.atan2(o.at.y - lean.y, o.at.x - lean.x) + rnd(-1.2, 1.2)
        t.small.append(Clump(o.at.lerp(o.point(Vector((math.cos(a), math.sin(a), rnd(-.45, 1))).normalized()), .9), rnd(.5, .85) * k, .9, .7))
    a = rnd(0, 6)               # the stub of a lost limb
    at, d = along(path, .40), Vector((math.cos(a), math.sin(a), .35))
    t.limb([at + d * .10 * k, at + d * .30 * k, at + d * .50 * k], .12 * k, .085 * k, ARMS, close=True)
    tones = [col(c) * tone for c in (CROWN_D, CROWN, CROWN_L)]
    t.draw = lambda s, level: draw_leaves(s, t, tones, fork, height, level)
    return t


# --- Conifers --------------------------------------------------------------

def stubs(t, path, z0, z1, count, reach, c0=BARK_GREY, c1=TRUNK_D, droop=-.15):
    """Dead branches low on the trunk, where the light never gets."""
    for i in range(count):
        z = z0 + (z1 - z0) * (i + rnd(.1, .9)) / count
        base = min(path, key=lambda p: abs(p.z - z))
        a = i * 2.4 + rnd(-.4, .4)
        d = Vector((math.cos(a), math.sin(a), droop + rnd(-.1, .25)))
        ln = reach * rnd(.55, 1.1)
        arm = t.limb([base, base + d * ln * .6, base + d * ln + UP * rnd(.0, .12)], .042, .010, BRANCHES, c0, c1, 1, close=True)
        for q in (.5, .75):
            b = along(arm, q)
            t.limb([b, b + (d + Vector((rnd(-1, 1), rnd(-1, 1), rnd(-.4, .5)))).normalized() * ln * .35], .012, .003, TWIGS, c0, c1, 1)


def spruce(seed, height=11.0, width=2.4, tiers=17, tone=1.0, bare=.31, leafy=1.0):
    random.seed(seed)
    noise.seed_set(seed)
    t = Tree()
    t.leafy = leafy
    tones = [col(c) * tone for c in (NEEDLE_D, NEEDLE, NEEDLE_L)]
    lean = Vector((rnd(-.25, .25), rnd(-.25, .25), 0))
    path = t.limb([(0, 0, -.3), lean * .1 + UP * height * .2, lean * .45 + UP * height * .55, lean + UP * height * .985], .30, .018, TRUNKS, roots=5, moss=.5, power=1)
    z0 = height * bare
    stubs(t, path, height * .11, z0 + .2, 7, .85)
    zs = [z0 + (height * .955 - z0) * (i / (tiers - 1)) ** .92 for i in range(tiers)]
    for i, z in enumerate(zs):
        k = i / (tiers - 1)
        reach = (width * (1 - k) ** .85 + .20) * rnd(.92, 1.08)
        root = lean * (z / height) + UP * z
        n = 10 if k < .5 else 8 if k < .85 else 5
        off = rnd(0, 6)
        for j in range(n):
            a = off + math.tau * j / n + rnd(-.18, .18)
            shade = mix(tones[1], tones[2], .5 * k + rnd(-.1, .45)) * rnd(.88, 1.1)
            t.boughs.append((root + UP * rnd(-.14, .14), Vector((math.cos(a), math.sin(a), 0)), reach * rnd(.80, 1.12), .36 + .12 * (1 - k), shade))
        if i < tiers - 2:
            t.hearts.append((root - UP * .05, root + UP * (zs[i + 1] - z) * 1.6, reach * .17))
    for j in range(6):          # the leader on top
        a = math.tau * j / 6
        t.boughs.append((lean + UP * height * (.955 + .006 * j), Vector((math.cos(a) * .55, math.sin(a) * .55, 0)), .26, -.9, tones[2]))
    t.draw = lambda s, level: draw_boughs(s, t, tones, level)
    return t


def cushions(t, spots, wide=(1, 1)):
    """Flat-bottomed pads of needles."""
    for p, r in spots:
        t.clumps.append(Clump(p, r, .50, .30, .30, wide))
    for c in list(t.clumps):
        for _ in range(4):
            a = rnd(0, 6.28)
            p = c.point(Vector((math.cos(a), math.sin(a), rnd(.0, .35))).normalized())
            t.small.append(Clump(c.at.lerp(p, .86), c.r * rnd(.34, .52), .62, .40))


def carry(t, base, p, r, c0, c1):
    """A limb out to a pad of needles, dividing under it."""
    arm = t.limb([base, base.lerp(p, .55) - UP * .12, p], .115, .030, ARMS, c0, c1, 1)
    for j in range(6):
        b = along(arm, .50 + .08 * j)
        a = j * 2.4
        t.limb([b, b + Vector((math.cos(a), math.sin(a), .12)) * r * .45, b + Vector((math.cos(a), math.sin(a), .30)) * r * .85], .034, .008, BRANCHES, c0, c1, 1)


def scots(seed, height=12.0):
    """A tall bare trunk, reddening as it climbs, with flat cushions of needles at the top."""
    random.seed(seed)
    noise.seed_set(seed)
    t = Tree()
    path = t.limb([(0, 0, -.3), (.08, .05, height * .18), (.50, -.12, height * .45), (.22, .2, height * .70), (.55, .3, height * .92)], .34, .09, TRUNKS, TRUNK_D, SCOTS, roots=5, moss=.4, power=1)
    stubs(t, path, height * .28, height * .54, 7, 1.0, SCOTS)
    spots = []
    for i, (k, out, r) in enumerate(((.60, 1.9, 1.15), (.68, 2.0, 1.35), (.76, 1.75, 1.30), (.84, 1.6, 1.35), (.92, 1.1, 1.25))):
        a = .8 + i * 2.4 + rnd(-.25, .25)
        base = along(path, k)
        p = base + Vector((math.cos(a), math.sin(a), 0)) * out * rnd(.92, 1.10) + UP * rnd(.35, .60)
        carry(t, base, p, r, SCOTS, TRUNK_D)
        spots.append((p, r))
    cushions(t, spots + [(path[-1] + UP * .25, 1.55)])
    tones = [col(c) * 1.10 for c in (NEEDLE_D, NEEDLE, NEEDLE_L)]
    t.draw = lambda s, level: draw_tufts(s, t, tones, height * .55, height, level)
    return t


def windswept(seed, height=7.0):
    """Grown on the shore with the wind always on one side."""
    random.seed(seed)
    noise.seed_set(seed)
    t = Tree()
    path = t.limb([(0, 0, -.3), (.05, 0, 1.0), (.45, .14, 2.7), (1.35, .05, 4.4), (2.4, -.1, 5.6)], .38, .09, TRUNKS, roots=5, moss=.5, power=1)
    stubs(t, path, 1.5, 3.2, 5, .8, BARK_GREY)
    spots = []
    for k, x, y, z, r in ((.56, 1.7, 1.0, .55, 1.05), (.66, 1.8, -1.1, .65, 1.15), (.80, 1.7, .8, .75, 1.20), (.86, .2, -.4, .95, 1.10), (1.0, .9, -.2, .50, 1.35)):
        base = along(path, k)
        p = base + Vector((x * rnd(.9, 1.1), y, z))
        carry(t, base, p, r, TRUNK, TRUNK_D)
        spots.append((p, r))
    cushions(t, spots, (1.35, .95))
    tones = [col(c) * 1.14 for c in (NEEDLE_D, NEEDLE, NEEDLE_L)]
    t.draw = lambda s, level: draw_tufts(s, t, tones, 3.2, height, level)
    return t


# --- Dead ------------------------------------------------------------------

def arms(t, path, count, lo, hi, reach, c0, c1):
    """Heavy broken limbs, many snapped off short, with what's left of their twigs."""
    for i in range(count):
        k = lo + (hi - lo) * (i + rnd(.1, .8)) / count
        base = along(path, k)
        a = i * 2.4 + rnd(-.4, .4)
        d = Vector((math.cos(a), math.sin(a), rnd(.35, .85))).normalized()
        ln = reach * rnd(.6, 1.1) * (1.25 - k * .6)
        r = .115 * (1.2 - k * .6)
        snapped = rnd(0, 1) < .4
        pts = [base, base + d * ln * .5 + Vector((rnd(-.12, .12), rnd(-.12, .12), -.10)), base + d * ln + UP * rnd(.1, .45)]
        arm = t.limb(pts[:2] if snapped else pts, r, r * (.6 if snapped else .12), ARMS, c0, c1, 1, close=True)
        for j in range(2 if snapped else 5):
            q = along(arm, .45 + .11 * j)
            e = (d + Vector((rnd(-.9, .9), rnd(-.9, .9), rnd(.0, .7)))).normalized() * ln * rnd(.25, .5)
            twig = t.limb([q, q + e * .5 + UP * rnd(-.05, .05), q + e], r * .34, .006, BRANCHES, c0, c1, 1)
            q = along(twig, .55)
            t.limb([q, q + (e.normalized() + Vector((rnd(-1, 1), rnd(-1, 1), rnd(-.3, .8)))).normalized() * .28], .012, .003, TWIGS, c0, c1, 1)


def dead(seed):
    """Bleached, forked and still standing."""
    random.seed(seed)
    noise.seed_set(seed)
    t = Tree(1.6)
    path = t.limb([(0, 0, -.3), (.05, .06, 1.1), (.20, .14, 2.6), (.46, .02, 4.3), (.26, -.16, 6.3)], .36, .025, TRUNKS, TRUNK_D, BARK_GREY, 1, 5, .35, True, .20)
    fork = along(path, .5)
    arm = t.limb([fork, fork + Vector((-.55, .34, .7)), fork + Vector((-.85, .62, 1.9))], .17, .025, TRUNKS, TRUNK, BARK_GREY, 1, close=True)
    arms(t, path, 8, .42, .92, 1.7, TRUNK, BARK_GREY)
    arms(t, arm, 3, .4, .85, 1.0, TRUNK, BARK_GREY)
    return t


def splinters(s, ring, at, high, c, last):
    """Torn wood standing up round a break, tallest on the side it tore from last."""
    mid = sum(ring, Vector()) / len(ring)
    n = len(ring)
    for turn in (1.0, .72, .42):
        for k in range(n):
            a, b = mid.lerp(ring[k], turn), mid.lerp(ring[(k + 1) % n], turn)
            tall = .10 + .90 * max(0, math.cos(math.tau * k / n - last)) ** 1.5
            tip = a.lerp(b, rnd(.1, .9)).lerp(mid, rnd(.0, .2)) + UP * high * tall * rnd(.35, 1.1) * (1.1 - .4 * (1 - turn))
            inner = a.lerp(b, .5).lerp(mid, .30) - UP * .08
            flat(s, [a, b, tip], c * rnd(.7, 1.0) * (1 if turn < 1 else .7), "solid", (a + b) / 2 - mid)
            flat(s, [b, a, inner], c * .5, "solid", UP)
            flat(s, [a, inner, tip], c * rnd(.85, 1.15), "solid", mid - a + UP * .3)
            flat(s, [inner, b, tip], c * rnd(.85, 1.15), "solid", mid - b + UP * .3)


def fungi(s, spots, fine=True):
    """Shelves of bracket fungus: [where it joins, which way it looks]."""
    n, m = (14, 5) if fine else (5, 1)
    for base, a in spots:
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0))
        w = rnd(.10, .16)
        rows = []
        for j in range(m + 1):
            k = 1 - j / m * .92
            rows.append([base + (side * math.cos(math.pi * i / n) + d * math.sin(math.pi * i / n) * .9) * w * k * (1 + .06 * math.sin(i * 1.9)) + UP * (.075 * (1 - k ** 2)) for i in range(n + 1)])
        for j, (x, y) in enumerate(zip(rows, rows[1:])):
            for i in range(n):
                flat(s, [x[i], x[i + 1], y[i + 1], y[i]], col(FUNGUS if j % 2 else "8E7350") * rnd(.92, 1.08), "solid", UP + d * .4)
        for i in range(n):
            flat(s, [rows[0][i], rows[0][i + 1], base - UP * .04], col(TAN) * .6, "solid", -UP)


def snag(seed):
    """What's left of a big tree that snapped."""
    random.seed(seed)
    noise.seed_set(seed)
    t = Tree(2.1)
    path = t.limb([(0, 0, -.3), (.04, 0, 1.2), (.14, .08, 2.8), (.20, .12, 4.3)], .40, .26, TRUNKS, TRUNK_D, BARK_GREY, .6, 5, .7, False, .19)
    arms(t, path, 6, .45, .88, 1.0, TRUNK, BARK_GREY)
    last = rnd(0, 6)
    shelves = [(k, a) for k, a in ((.36, .6), (.41, .8), (.46, .5), (.60, 3.6), (.63, 3.8))]
    holes = ((.72, 1.9), (.80, 2.1), (.66, 4.6), (.76, 4.4))
    def extra(s, level):
        random.seed(seed)
        ring = t.ends[0][-1]
        splinters(s, ring, path[-1], 1.3, col(CUT_D), last)
        if level < 2:
            fungi(s, [(along(path, k) + Vector((math.cos(a), math.sin(a), 0)) * .26, a) for k, a in shelves], level == 0)
            for k, a in holes:  # woodpeckers
                d = Vector((math.cos(a), math.sin(a), 0))
                side = Vector((-d.y, d.x, 0))
                p = along(path, k) + d * .325
                flat(s, [p + side * math.cos(q * math.tau / 14) * .05 + UP * math.sin(q * math.tau / 14) * .07 for q in range(14)], col(TRUNK_D) * .2, "solid", d)
    t.draw = extra
    return t


def dead_spruce(seed, height=9.0):
    """A bare pole bristling with broken twigs, tilting over."""
    random.seed(seed)
    noise.seed_set(seed)
    t = Tree(1.35)
    path = t.limb([(0, 0, -.3), (.14, .03, height * .2), (.75, .08, height * .55), (1.75, .05, height * .96)], .30, .03, TRUNKS, TRUNK_D, BARK_GREY, 1, 5, .4, True, .18)
    for i in range(52):
        k = .16 + .80 * i / 51
        base = along(path, k)
        a = i * 2.4 + rnd(-.3, .3)
        d = Vector((math.cos(a), math.sin(a), -.30 + rnd(-.12, .12)))
        ln = 1.8 * (1.14 - k) * (rnd(.7, 1.1) if i % 3 else rnd(.2, .4))
        arm = t.limb([base, base + d * ln * .6, base + d * ln + UP * ln * .12], .045 * (1.3 - k * .6), .009, BRANCHES, TRUNK, BARK_GREY, 1, close=True)
        for q in (.4, .6, .8) if i % 3 else ():
            b = along(arm, q)
            t.limb([b, b + (d + Vector((rnd(-1, 1), rnd(-1, 1), rnd(-.6, .2)))).normalized() * ln * .22], .011, .003, TWIGS, TRUNK, BARK_GREY, 1)
    return t


# --- On the ground: seen from close by, but many of them, so a few thousand triangles each ----------

def log(s, pts, r, c0, c1, n, step, moss=0.0, roots=0, deep=.12, close=True, start=False, foot=1.0):
    """A piece of wood through a few points; r is its thickness at each end or a list along it."""
    line = bend(pts, 12)
    long = sum((b - a).length for a, b in zip(line, line[1:]))
    count = max(2, round(long / step))
    return bark(s, [along(line, i / count) for i in range(count + 1)], [r[0] + (r[1] - r[0]) * i / count for i in range(count + 1)], n, c0, c1, roots, deep, moss, close, rnd(0, 1000), start, foot)


def sawn(s, edge, d):
    """A sawn end: pale wood with its growth rings and a few splits, fitted to the edge of the trunk."""
    d = Vector(d).normalized()
    n = len(edge)
    at = sum(edge, Vector()) / n + Vector((.01, .01, 0))
    steps = 15
    split = [rnd(0, n) for _ in range(3)]
    pts = [[at.lerp(p, 1 - j / steps * .97) for p in edge] for j in range(steps + 1)]
    def tint(j, k):
        near = min(min(abs(k - q), n - abs(k - q)) for q in split)
        c = mix(col(CUT), col(CUT_D), .75 if j % 3 == 0 else .10 + .3 * j / steps) * (.93 + .14 * noise.noise(Vector((j * .8, k * .3, 4))))
        return c * (.55 if near < .6 and j < 10 else 1) * (.7 if j == 0 else 1)
    for j in range(steps):
        for k in range(n):
            i = (k + 1) % n
            quad = [pts[j][k], pts[j][i], pts[j + 1][i], pts[j + 1][k]]
            if (quad[1] - quad[0]).cross(quad[2] - quad[0]).dot(d) < 0:
                s.face([s.vert(p, d, c) for p, c in zip(quad[::-1], [tint(j + 1, k), tint(j + 1, i), tint(j, i), tint(j, k)])], "solid")
            else:
                s.face([s.vert(p, d, c) for p, c in zip(quad, [tint(j, k), tint(j, i), tint(j + 1, i), tint(j + 1, k)])], "solid")
    flat(s, pts[-1], col(CUT_D) * .8, "solid", d)


def stump_a():
    random.seed(41)
    s = Shape()
    rows = log(s, [(0, 0, -.25), (0, 0, .05), (0, 0, .20), (.01, 0, .40)], (.29, .26), TRUNK_D, TRUNK, 64, .022, .5, 5, .13, False, foot=.34)
    sawn(s, rows[-1], UP)
    for i in range(12):  # chips from the axe
        p = Vector((rnd(-.7, .7), rnd(-.7, .7), .03))
        d = Vector((rnd(-1, 1), rnd(-1, 1), .1)).normalized() * rnd(.03, .07)
        flat(s, [p - d, p + UP.cross(d) * .5, p + d + UP * .03], col(CUT) * rnd(.8, 1.1), "solid", UP)
    return s


def stump_b():
    """Rotten and mossy, broken rather than cut."""
    random.seed(42)
    s = Shape()
    rows = log(s, [(0, 0, -.25), (0, 0, .02), (.02, 0, .22), (.05, .02, .42)], (.34, .30), TRUNK_D, TRUNK, 60, .022, 1.0, 4, .16, False, foot=.36)
    splinters(s, rows[-1], None, .42, col(CUT_D) * .8, rnd(0, 6))
    fungi(s, [(Vector((math.cos(a) * .31 + .03, math.sin(a) * .31, z)), a) for z, a in ((.24, .5), (.31, .8), (.18, .9))])
    return s


def branch():
    random.seed(43)
    s = Shape()
    main = [(-.8, 0, .05), (-.1, .10, .09), (.75, -.06, .06)]
    log(s, main, (.055, .012), TRUNK_D, BARK_GREY, 10, .07, start=True)
    line = bend(main, 12)
    for k, x, y, z in ((.35, .30, .38, .10), (.55, .35, -.36, .13), (.72, .28, .25, .05), (.45, -.05, .22, .12), (.85, .15, -.14, .06)):
        b = along(line, k)
        e = b + Vector((x, y, z))
        log(s, [b, b.lerp(e, .5) - UP * .02, e], (.028, .005), TRUNK, BARK_GREY, 6, .08, close=False)
        log(s, [b.lerp(e, .6), b.lerp(e, .6) + Vector((.10, y * .5, .06))], (.010, .003), TRUNK, BARK_GREY, 4, .08, close=False)
    return s


def driftwood_a():
    """A whole trunk the sea has stripped, roots and all."""
    random.seed(44)
    s = Shape()
    main = [(-1.45, 0, .16), (-.4, .10, .14), (.6, -.02, .16), (1.35, .05, .20)]
    log(s, main, (.05, .20), DRIFT, DRIFT_D, 34, .05, deep=.10, start=True)
    line = bend(main, 12)
    for i in range(9):
        a = math.tau * i / 9 + .3
        d = Vector((.35, math.cos(a), math.sin(a) * .8 + .15))
        b = line[-1] - Vector((.05, 0, 0))
        knee = b + d * rnd(.22, .30)
        log(s, [b, knee, knee + d * .16 + Vector((-.10, rnd(-.12, .12), rnd(-.08, .10))), knee + d * rnd(.22, .36) + Vector((rnd(-.28, -.05), rnd(-.2, .2), rnd(-.12, .12)))], (.10, .010), DRIFT_D, DRIFT, 12, .05, close=False)
    b = along(line, .4)
    log(s, [b, b + Vector((-.12, .26, .26)), b + Vector((-.30, .38, .46))], (.06, .012), DRIFT_D, DRIFT, 12, .05)
    return s


def driftwood_b():
    random.seed(45)
    s = Shape()
    main = [(-.7, .05, .06), (0, -.08, .10), (.65, .12, .07)]
    log(s, main, (.060, .020), DRIFT, DRIFT_D, 12, .06, deep=.10, start=True)
    b = along(bend(main, 12), .55)
    log(s, [b, b + Vector((.25, -.30, .16)), b + Vector((.42, -.52, .20))], (.05, .008), DRIFT_D, DRIFT, 9, .06)
    log(s, [(-.35, .42, .04), (0, .47, .045), (.30, .50, .05)], (.035, .02), DRIFT, DRIFT_D, 8, .06, start=True)
    return s


def seat():
    """The log by each camp's fire. Same size as before: it's solid."""
    random.seed(46)
    s = Shape()
    main = [(-1.5, 0, .24), (-.5, .06, .25), (.6, -.04, .24), (1.45, .05, .22)]
    rows = log(s, main, (.262, .215), TRUNK_D, TRUNK, 64, .034, .45, deep=.13, close=False)
    sawn(s, rows[0], (-1, 0, 0))
    sawn(s, rows[-1], (1, 0, 0))
    b = Vector((.35, .04, .42))
    log(s, [b - UP * .05, b + Vector((.10, .18, .22)), b + Vector((.18, .28, .40))], (.075, .03), TRUNK, BARK_GREY, 16, .04)
    log(s, [(-.7, -.20, .32), (-.74, -.31, .37), (-.78, -.42, .42)], (.06, .045), TRUNK_D, TRUNK, 14, .04)
    fungi(s, [(Vector((.90, -.21, .25)), -1.4), (Vector((.66, -.24, .24)), -1.5), (Vector((.78, -.20, .33)), -1.45)])
    return s


MODELS = [
    ("oak_a", lambda: oak(1)), ("oak_b", lambda: oak(2, 8.6, 2.8, 7, .95, .37, 18, .88)), ("oak_c", lambda: oak(5, 7.4, 1.9, 5, 1.06, .43, 12, .9)),
    ("pine_a", lambda: spruce(3)), ("pine_b", lambda: spruce(4, 9.0, 2.15, 15, 1.10, .35, 1.1)), ("scots", lambda: scots(8)), ("windswept", lambda: windswept(9)),
    ("dead", lambda: dead(6)), ("dead_b", lambda: snag(7)), ("dead_c", lambda: dead_spruce(10)),
    ("stump_a", stump_a), ("stump_b", stump_b), ("branch", branch), ("driftwood_a", driftwood_a), ("driftwood_b", driftwood_b), ("log", seat),
]


def draw(tree, seed):
    """The three versions of a planned tree."""
    out = []
    for level, name in enumerate(("body", "mid", "far")):
        random.seed(seed * 7 + level)
        s = Shape()
        tree.ends = draw_wood(s, tree, level)
        if hasattr(tree, "draw"):
            tree.draw(s, level)
        out.append(s.build(name))
    return out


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
    only = [n for n in os.environ.get("ONLY", "").split(",") if n]
    extra = os.environ.get("CLOSEUPS")       # a folder for close-ups, while working on them
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(OUT, exist_ok=True)
    home = bpy.data.collections.new("Nature")
    bpy.context.scene.collection.children.link(home)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children["Nature"]
    count = lambda ob: sum(len(p.vertices) - 2 for p in ob.data.polygons)
    x, small, spots = 0, 0, {}
    for i, (name, build) in enumerate(MODELS):
        if only and name not in only:
            continue
        made = build()
        obs = draw(made, i + 1) if isinstance(made, Tree) else [made.build("body")]
        bpy.ops.object.select_all(action='DESELECT')
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE')
        surfaces.finish(os.path.join(OUT, name + ".glb"), "island")
        print("BUILT %-12s %s tris, %.1f high" % (name, " / ".join(str(count(o)) for o in obs), obs[0].dimensions.z))
        turned = sum(1 for p in obs[0].data.polygons if obs[0].data.materials[p.material_index].name == "solid" and sum((obs[0].data.corner_normals[k].vector for k in p.loop_indices), Vector()).dot(p.normal) < 0)
        if turned > 200:
            print("INSIDE OUT", name, turned)
        if len(obs) > 1:
            at = Vector((x, 0, 0))
            x += 6.4
        else:
            at = Vector((12 + small * 3.2, -9, 0))
            small += 1
        spots[name] = at
        for k, o in enumerate(obs):
            o.name = name + ("", "_mid", "_far")[k]
            o.location = at + Vector((0, 40 * k, 0))
    if not only:
        keep_old()
    look = L.studio()
    if extra:
        for name, at in spots.items():
            if at.y == 0:
                look((at.x + 1.5, 1.7, 10.5), (at.x, 4.6, 0), 24, (520, 700), os.path.join(extra, "hp_%s.png" % name))
                look((at.x + .9, 1.6, 2.6), (at.x, 1.3, 0), 26, (520, 400), os.path.join(extra, "hp_%s_bark.png" % name))
            else:
                look((at.x + .7, 1.2, 9 + 2.0), (at.x, .15, 9), 32, (520, 400), os.path.join(extra, "hp_%s.png" % name))
    if not only:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "trees.blend"), compress=True)
        look((28.5, 6, 45), (28.5, 5.2, 0), 26, (1800, 640), os.path.join(HERE, "preview_trees.png"))
    print("DONE")


if __name__ == "__main__":
    main()
