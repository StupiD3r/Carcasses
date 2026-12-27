"""Builds what you put up yourself: the log cabin kit on its 2.5 m grid, and the camp's furniture.

Run:  blender --background --factory-startup --python build_kit.py -- <glb output folder>
Writes kit.blend and preview_kit.png next to this file, and one .glb per piece. The pieces these took
over from are kept in kit.blend, in the hidden collection "_Backup" (taken from structures.blend).

Positions are written the way the game sees them, (x, up, towards you), a piece's outside facing you.
build_piece.gd relies on these:
- Pieces fill their grid cell exactly, so neighbours meet. A floor's top is at 0, a wall runs 0 to 2.5.
- The uprights at a wall's ends are each one closed shape, nearly 2.5 tall and less than .4 wide: the
  game finds them by that, and shows only one where several walls meet.
- The door hinges on x = 0. The barrel has a second object, "water", which the game moves up and down.
"""
import bpy, math, os, sys, random
from mathutils import Vector, Matrix, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_landmarks as L
import build_props as P
from build_landmarks import g, box, plate, rod, pipe, lathe
from build_island import Shape, col, mix, rnd, worn, material, OUT, HERE, MOSS
import surfaces

G, H = 2.5, 1.25
R = G / 16                      # eight logs to a wall
UP = Vector((0, 1, 0))
LOGS = ["6A5440", "5D4937", "735C46", "665039"]
POST, CUT, WEATHER, CHINK = "57452F", "8C7759", "7C7567", "6F6858"
PLANKS = ["75614A", "6A563F", "7F6A51", "6F5B45"]
PLANK_D, IRON, ROPE = "55432F", "3B3D40", "8A7857"
SHAKES = ["5A5042", "4E4538", "665B4B", "574A3A", "615848"]


# --- Building blocks -------------------------------------------------------

def face(s, pts, c, out):
    """One flat face turned to look along `out`. c is a colour, or a colour for each point."""
    pts, out = [g(p) for p in pts], g(out)
    c = list(c) if isinstance(c, (list, tuple)) else [c] * len(pts)
    n = (pts[1] - pts[0]).cross(pts[2] - pts[0]).normalized()
    if n.dot(out) < 0:
        pts, c, n = pts[::-1], c[::-1], -n
    s.face([s.vert(p, n, k) for p, k in zip(pts, c)], "solid")


def log(s, a, b, r, c=None, n=8, segs=1, tip=0.0, caps=(True, True), planes=(None, None), r2=None, wander=.0, rough=.03, cut=CUT):
    """A hewn log: flat sides, sawn ends, or a sharpened far end if `tip` is a length.
    `planes` are (point, normal) to cut an end along."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    ref = UP if abs(d.y) < .9 else Vector((1, 0, 0))
    u = (ref - d * ref.dot(d)).normalized()
    v = d.cross(u)
    base, grey, cut = col(c or random.choice(LOGS)) * rnd(.90, 1.10), col(WEATHER), col(cut) * rnd(.8, 1)
    seed = Vector((rnd(0, 50), rnd(0, 50), rnd(0, 50)))
    end = b - d * tip
    rings = []
    for i in range(segs + 1):
        t = i / segs
        at = a.lerp(end, t)
        if 0 < i < segs:
            at += u * rnd(-wander, wander) + v * rnd(-wander, wander)
        q = (r + ((r2 or r) - r) * t) * rnd(1 - rough, 1 + rough * .5)
        rings.append([at + (u * math.cos((k + .5) * math.tau / n) + v * math.sin((k + .5) * math.tau / n)) * q for k in range(n)])
    for ring, cutter in ((rings[0], planes[0]), (rings[-1], planes[1])):
        if cutter:
            p0, pn = Vector(cutter[0]), Vector(cutter[1])
            for k, p in enumerate(ring):
                ring[k] = p + d * ((p0 - p).dot(pn) / d.dot(pn))
    for lo, hi in zip(rings, rings[1:]):
        for k in range(n):
            j = (k + 1) % n
            out = (lo[k] + lo[j] + hi[k] + hi[j]) / 4 - (sum(lo, Vector()) + sum(hi, Vector())) / (2 * n)
            up = out.normalized().dot(UP)
            tone = (.92 + .14 * up) * (.93 + .14 * ((k * 5) % 7) / 6)
            quad = [lo[k], lo[j], hi[j], hi[k]]
            face(s, quad, [mix(base, grey, .22 + .16 * up + .45 * noise.noise(p * 1.7 + seed)) * tone for p in quad], out)
    if caps[0]:
        face(s, rings[0], cut, -d)
    if tip:
        for k in range(n):
            j = (k + 1) % n
            face(s, [rings[-1][k], rings[-1][j], b], cut * (.82 + .2 * (k % 3) / 2), (rings[-1][k] + rings[-1][j]) / 2 - end + d * r * .3)
    elif caps[1]:
        face(s, rings[-1], cut, d)


def board(s, a, b, up, w, t, c, ch=.010):
    """A plank whose top runs from a to b, its long top edges knocked off."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    n = Vector(up)
    n = (n - d * n.dot(d)).normalized()
    v = n.cross(d)
    prof = [(-w / 2, -t), (w / 2, -t), (w / 2, -ch), (w / 2 - ch, 0), (-w / 2 + ch, 0), (-w / 2, -ch)]
    lo, hi = [[e + v * x + n * y for x, y in prof] for e in (a, b)]
    base = col(c) * rnd(.92, 1.08)
    seed = Vector((rnd(0, 50), 0, 0))
    shade = lambda p: base * (1 + .22 * noise.noise(p * 2.3 + seed))
    mid = (sum(lo, Vector()) + sum(hi, Vector())) / 12
    for k in range(6):
        j = (k + 1) % 6
        q = [lo[k], lo[j], hi[j], hi[k]]
        o = sum(q, Vector()) / 4 - mid
        face(s, q, [shade(p) * (1.10 if k in (2, 4) else .7 if k == 0 else 1) for p in q], o - d * o.dot(d))
    face(s, lo, base * .85, -d)
    face(s, hi, base * .85, d)


def lash(s, at, along, r, w=.09, n=8):
    """A few turns of rope."""
    lathe(s, [(r * .97, -w / 2), (r * 1.07, -w * .28), (r * 1.02, 0), (r * 1.07, w * .28), (r * .97, w / 2)], at, along, worn(ROPE, .25, 0), n, 20)


# --- Walls -----------------------------------------------------------------

def chink(s, x0, x1, y):
    """Clay packed into the seam between two logs, front and back."""
    lo, hi = max(y - .055, .004), min(y + .055, G - .008)
    c = [col(CHINK) * rnd(.86, 1.06) for _ in range(4)]
    for z in (-.105, .105):
        face(s, [(x0, lo, z), (x1, lo, z), (x1, hi, z), (x0, hi, z)], c, (0, 0, z))


def courses(s, rows, x0=-H, x1=H, segs=2):
    for i in rows:
        log(s, (x0, R + i * 2 * R, 0), (x1, R + i * 2 * R, 0), R * 1.05, LOGS[(i * 3 + int(x0 > 0)) % 4], segs=segs, caps=(False, False), wander=.006)


def posts(s):
    for x in (-H, H):
        log(s, (x, 0, 0), (x, G, 0), .185, POST)


def wall():
    random.seed(100)
    s = Shape()
    courses(s, range(8))
    for i in range(9):
        chink(s, -H, H, i * 2 * R)
    posts(s)
    return s


def window():
    random.seed(101)
    s = Shape()
    courses(s, (0, 1, 2, 6, 7))
    for a, b in ((-H, -.52), (.52, H)):
        courses(s, (3, 4, 5), a, b, 1)
        for i in (4, 5):
            chink(s, a, b, i * 2 * R)
    for i in (0, 1, 2, 3, 6, 7, 8):
        chink(s, -H, H, i * 2 * R)
    y0, y1 = 6 * R, 12 * R
    for x in (-.52, .52):
        box(s, (.09, y1 - y0, .37), (x, (y0 + y1) / 2, 0), PLANKS[1], bevel=0)
    box(s, (1.18, .06, .44), (0, y0 + .02, .01), PLANKS[2], bevel=.01)
    box(s, (1.16, .08, .40), (0, y1 - .02, 0), PLANK_D, bevel=0)
    for sx in (-1, 1):    # shutters, folded back
        for i in range(3):
            box(s, (.150, .92 - .02 * (i % 2), .025), (sx * (.655 + i * .157), (y0 + y1) / 2 + rnd(-.01, .01), .200), PLANKS[i], bevel=0)
        for y in (y0 + .18, y1 - .18):
            box(s, (.46, .08, .022), (sx * .812, y, .222), PLANK_D, bevel=0)
            box(s, (.11, .035, .012), (sx * .60, y, .238), IRON, bevel=0)
    posts(s)
    return s


def doorway():
    random.seed(102)
    s = Shape()
    courses(s, (7,))
    for a, b in ((-H, -.68), (.68, H)):
        courses(s, range(7), a, b, 1)
        for i in range(7):
            chink(s, a, b, i * 2 * R)
    chink(s, -H, H, 14 * R)
    chink(s, -H, H, G)
    for x in (-.68, .68):
        box(s, (.10, 14 * R, .38), (x, 7 * R, 0), PLANK_D, bevel=.012)
    box(s, (1.62, .10, .42), (0, 14 * R - .015, 0), PLANKS[1], bevel=.012)
    box(s, (1.27, .022, .34), (0, .011, 0), PLANK_D, bevel=0)
    posts(s)
    return s


def door():
    """Hinged on x = 0, running along +x."""
    random.seed(103)
    s = Shape()
    w, h = 1.24, 2.08
    for i in range(5):
        box(s, (w / 5 - .010, h - rnd(0, .025), .055), (w / 5 * (i + .5), h / 2 + .028, 0), PLANKS[(i * 3) % 4], bevel=0)
    for y in (.36, 1.74):
        box(s, (w - .06, .14, .03), (w / 2, y, -.042), PLANK_D, bevel=0)
        plate(s, (.0, y, .036), (.86, y, .036), UP, .075, .018, IRON)     # strap hinge
        plate(s, (.86, y, .036), (.98, y, .036), UP, .035, .018, IRON)
        rod(s, (0, y - .07, .03), (0, y + .07, .03), .022, IRON, n=6)
        for x in (.16, .48, .80):
            box(s, (.03, .03, .012), (x, y, .050), "56585B", bevel=0)
    plate(s, (.10, .44, -.042), (w - .10, 1.66, -.042), UP, .12, .028, PLANK_D)
    box(s, (.40, .30, .012), (.93, .60, .034), "6B4A38", (0, 0, .06), 0, L.rusty("5E5A54", .55, 5))   # patched with tin
    for z in (-1, 1):
        box(s, (.06, .20, .015), (w - .12, 1.06, z * .036), IRON, bevel=0)
        pipe(s, [(w - .12, 1.14, z * .04), (w - .12, 1.12, z * .085), (w - .12, 1.00, z * .085), (w - .12, .98, z * .04)], .012, IRON, 5)
    return s


def gable():
    """Fills the end under a roof: rises towards +x."""
    random.seed(104)
    s = Shape()
    slope = ((-H + .02, 0, 0), (-1, 1, 0))
    for i in range(7):
        y = R + i * 2 * R
        log(s, (-H + y, y, 0), (H, y, 0), R * 1.05, LOGS[(i * 3) % 4], segs=2 if i < 4 else 1, caps=(True, False), planes=(slope, None), wander=.004, cut=POST)
        if i:
            chink(s, -H + i * 2 * R + .07, H, i * 2 * R)
    chink(s, -H + .1, H, 0)
    log(s, (H, 0, 0), (H, G - .06, 0), .180, POST)
    log(s, (-H + .02, .0, 0), (H, G - .02, 0), .085, POST, 6)
    return s


# --- Floors, roof, stairs --------------------------------------------------

def floor():
    random.seed(105)
    s = Shape()
    n = 9
    w = G / n
    for i in range(n):
        x, y = -H + w * (i + .5), rnd(-.006, 0)
        board(s, (x, y, -H + rnd(0, .008)), (x, y, H - rnd(0, .008)), UP, w - .010, .07, PLANKS[(i * 7 + i // 4) % 4])
        for z in (-H + .14, H - .14):
            for dx in (-.07, .07):
                face(s, [(x + dx - .010, y + .002, z - .010), (x + dx + .010, y + .002, z - .010), (x + dx + .010, y + .002, z + .010), (x + dx - .010, y + .002, z + .010)], col(IRON), UP)
    for z in (-H + .14, 0, H - .14):
        log(s, (-H + .01, -.160, z), (H - .01, -.160, z), .094, POST, 6)
    return s


def legs():
    random.seed(106)
    s = Shape()
    e = H - .16
    for x in (-e, e):
        for z in (-e, e):
            log(s, (x, -2.1, z), (x, -.20, z), .125, POST, 7, caps=(False, False))
            plate(s, (x, -.80, z), (x - math.copysign(.55, x), -.22, z), UP, .09, .07, PLANK_D)
    return s


def on_roof(x, along, off):
    """A place on the roof: `along` the slope from its low edge, `off` it by so much."""
    k = math.sqrt(.5)
    return Vector((x, (along + off) * k, H - (along - off) * k))


def roof():
    """Low edge towards you at 0, high edge a storey up at the back. Both edges are cut upright, so two
    roofs meet cleanly at a ridge, and one above another carries on with its shakes overlapping."""
    random.seed(107)
    s = Shape()
    d, up = Vector((0, 1, -1)).normalized(), Vector((0, 1, 1)).normalized()
    long = G * math.sqrt(2)
    back = ((0, G, -H), (0, 0, 1))
    for x in (-H + .14, 0, H - .14):
        log(s, on_roof(x, 0, 0), on_roof(x, long, 0), .075, POST, 6, planes=(None, back), caps=(False, True))
        log(s, on_roof(x, -.19, 0), on_roof(x, .02, 0), .058, POST, 6, caps=(True, False))   # the tail, thinner, so it hides in a roof below
    box(s, (G, .125, .09), (0, .045, H - .03), PLANK_D, bevel=0)   # closes the gap over the wall below
    # The boarding you see from inside.
    n = 9
    for i in range(n):
        a, b = long * i / n, long * (i + 1) / n
        tone = col(PLANKS[(i * 3) % 4]) * rnd(.62, .78)
        lift = .004 * (i % 2)
        end = b + (.078 if i == n - 1 else 0)
        face(s, [on_roof(-H, a, .078 + lift), on_roof(H, a, .078 + lift), on_roof(H, end, .078 + lift), on_roof(-H, end, .078 + lift)], tone, -up)
    face(s, [on_roof(-H, 0, .078), on_roof(H, 0, .078), on_roof(H, 0, .12), on_roof(-H, 0, .12)], col(PLANK_D), -d)
    for x in (-H, H):
        face(s, [on_roof(x, 0, .078), on_roof(x, long + .078, .078), on_roof(x, long + .11, .11), on_roof(x, 0, .11)], col(PLANK_D), (x, 0, 0))
    rows, moss, grey = 8, col(MOSS), col(WEATHER)
    step = long / rows
    for i in range(rows):
        cuts = [0]
        while len(cuts) < 7:
            cuts.append(cuts[-1] + rnd(.8, 1.2))
        cuts = [-H + G * c / (cuts[-1]) for c in cuts]
        for k, (x0, x1) in enumerate(zip(cuts, cuts[1:])):
            lo, lift = -.20 + i * step + rnd(-.035, .035), rnd(-.006, .008)
            hi, top0, top1 = lo + step + .18, .165 + lift, .118 + lift * .3
            if i == rows - 1:
                hi = long + top1
            base = col(random.choice(SHAKES)) * rnd(.88, 1.12)
            shade = lambda p: mix(mix(base, grey, .15 + .3 * noise.noise(p * 2)), moss, max(0, noise.noise(p * 1.4 + Vector((7, 3, 1))) * 1.3 - .12))
            a, b, c, e = on_roof(x0, lo, top0), on_roof(x1, lo, top0), on_roof(x1, hi, top1), on_roof(x0, hi, top1)
            face(s, [a, b, c, e], [shade(a), shade(b), shade(c) * .72, shade(e) * .72], up)
            under = on_roof(x0, lo, top0 - .035), on_roof(x1, lo, top0 - .035)
            face(s, [a, b, under[1], under[0]], base * .68, -d)
            for x, p, q, sx in ((x0, a, e, -1), (x1, b, c, 1)):
                edge = abs(x) > H - .001
                face(s, [p, q, on_roof(x, hi if not edge else hi - .01, .10), on_roof(x, lo, .10 if edge else top0 - .035)], base * .6, (sx, 0, 0))
            if i == 0:
                face(s, [under[0], under[1], on_roof(x1, .02, .118), on_roof(x0, .02, .118)], base * .5, -up)
            if i == rows - 1:
                face(s, [e, c, on_roof(x1, long + .07, .07), on_roof(x0, long + .07, .07)], base * .6, (0, 0, -1))
    return s


def stairs():
    """Climbs from you at the ground to the next floor at the back."""
    random.seed(108)
    s = Shape()
    n = 10
    for i in range(n):
        y, z = G * (i + 1) / n, H - G * (i + .5) / n
        board(s, (-H + .06 + rnd(0, .02), y, z), (H - .06 - rnd(0, .02), y, z), UP, .30, .06, PLANKS[(i * 3) % 4], .012)
    for x in (-H + .20, 0, H - .20):   # stringers
        a, b = Vector((x, -.08, H - .06)), Vector((x, G - .28, -H + .14))
        plate(s, a, b, UP, .22, .07, PLANK_D)
    for x in (-H + .20, H - .20):
        log(s, (x, 0, -H + .16), (x, G - .07, -H + .16), .085, POST, 7, caps=(False, False))
        log(s, (x, 0, .1), (x, G / 2 - .22, .1), .070, POST, 7, caps=(False, False))
    plate(s, (-H + .2, .25, -H + .16), (H - .2, G - .5, -H + .16), UP, .10, .05, PLANK_D)
    return s


def pillar():
    random.seed(109)
    s = Shape()
    log(s, (0, 0, 0), (0, G, 0), .185, LOGS[1], segs=2)
    for y in (.20, G - .20):
        lash(s, (0, y, 0), UP, .186, .12)
    return s


# --- Defences --------------------------------------------------------------

def palisade():
    random.seed(110)
    s = Shape()
    n = 7
    w = G / n
    for i in range(n):
        x = -H + w * (i + .5)
        log(s, (x, -.7, rnd(-.02, .02)), (x + rnd(-.03, .03), 2.75 + rnd(-.16, .18), rnd(-.03, .03)), w * .55, LOGS[(i * 3) % 4], 7, 2, tip=rnd(.36, .48), caps=(False, False), r2=w * .50, wander=.012)
    for y in (.62, 1.80):
        log(s, (-H, y, -.235), (H, y, -.235), .075, POST, 6)
        for i in (0, 3, 6):
            x = -H + w * (i + .5)
            plate(s, (x - .09, y - .11, -.312), (x + .09, y + .11, -.312), (1, -1, 0), .045, .02, ROPE)
            plate(s, (x + .09, y - .11, -.318), (x - .09, y + .11, -.318), (1, 1, 0), .045, .02, ROPE)
    return s


def spikes():
    random.seed(111)
    s = Shape()
    log(s, (-H + .05, .34, 0), (H - .05, .34, 0), .105, POST, 7)
    for i in range(7):
        x = -H + .22 + i * (G - .44) / 6
        log(s, (x, -.14, -.55), (x + rnd(-.06, .06), 1.05 + rnd(-.08, .10), .72), .066, None, 6, tip=.30, caps=(True, False), r2=.056)
        log(s, (x + .12, -.14, .42), (x + .12 + rnd(-.05, .05), .92 + rnd(-.06, .06), -.44), .054, None, 6, tip=.24, caps=(True, False), r2=.046)
    for x in (-.72, .08, .84):
        lash(s, (x, .34, 0), (1, 0, 0), .115, .12, 7)
    return s


# --- Furniture -------------------------------------------------------------

def chest():
    """A plank coffer with a coped lid and iron bands."""
    random.seed(112)
    s = Shape()
    w, d = 1.26, .74
    for z in (-1, 1):
        for i in range(3):
            box(s, (w, .150, .035), (0, .135 + i * .156, z * (d / 2 - .02)), PLANKS[(i + (z > 0)) % 4], bevel=0)
    for x in (-1, 1):
        for i in range(3):
            box(s, (.035, .150, d - .07), (x * (w / 2 - .02), .135 + i * .156, 0), PLANKS[(i * 3) % 4], bevel=0)
        for z in (-1, 1):
            box(s, (.09, .54, .09), (x * (w / 2 - .015), .27, z * (d / 2 - .015)), PLANK_D, bevel=.012)
        pipe(s, [(x * (w / 2 + .01), .42, -.12), (x * (w / 2 + .055), .33, -.10), (x * (w / 2 + .055), .33, .10), (x * (w / 2 + .01), .42, .12)], .016, ROPE, 5)
    box(s, (w - .06, .03, d - .06), (0, .06, 0), PLANK_D, bevel=0)
    arc = [(-.415, .540), (-.375, .665), (-.200, .745), (.0, .765), (.200, .745), (.375, .665), (.415, .540)]   # the lid, seen from its end
    def cope(x0, x1, grow, tone, ends):
        pts = [(z * (1 + grow), y + (grow * .45 if y > .55 else 0)) for z, y in arc]
        for i, ((z0, y0), (z1, y1)) in enumerate(zip(pts, pts[1:])):
            c = tone(i)
            face(s, [(x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1)], [c * .95, c * 1.05, c, c * .92], (0, y0 + y1 - 1.1, z0 + z1))
        if ends:
            for x in (x0, x1):
                face(s, [(x, y, z) for z, y in pts], ends, (x - (x0 + x1) / 2, 0, 0))
        return pts
    cope(-.675, .675, 0, lambda i: col(PLANKS[(i * 3) % 4]), col(PLANK_D))
    face(s, [(-.675, .54, -.415), (.675, .54, -.415), (.675, .54, .415), (-.675, .54, .415)], col(PLANK_D) * .5, -UP)
    for x in (-.40, .40):
        cope(x - .045, x + .045, .035, lambda i: col(IRON) * (1 + .1 * (i % 2)), col(IRON))
        for z in (-1, 1):
            box(s, (.09, .46, .012), (x, .30, z * (d / 2 + .004)), IRON, bevel=0)
    box(s, (.15, .16, .02), (0, .46, d / 2 + .008), IRON, bevel=0)
    box(s, (.07, .20, .02), (0, .54, d / 2 + .062), "56585B", (-.12, 0, 0), 0)
    return s


def campfire():
    """Yours, kept burning: a ring of stones with a pot hung over it."""
    random.seed(113)
    s = Shape()
    for i in range(9):
        a = math.tau * i / 9 + .15
        r = rnd(.12, .16)
        P.stone(s, (math.cos(a) * .52, .06, math.sin(a) * .52), (r, r * .85, r * .9), c1="35332F", points=11)
    lathe(s, [(.45, .012), (.25, .05), (0, .07)], (0, 0, 0), UP, lambda p, n: mix(col(P.CHAR), col(P.ASH), .5 + noise.noise(p * 9) - p.xy.length * .7), 9, 60)
    for i in range(5):
        a = math.tau * i / 5 + .3
        d = Vector((math.cos(a), 0, math.sin(a)))
        c = col(P.CHAR), col(LOGS[0])
        rod(s, d * .40 + UP * .05, d * -.04 + UP * .30, .050, P.CHAR, .040, 6, paint=lambda p, n: mix(*c, max(0, p.xy.length - .18) * 3.4))
    for x in (-.60, .60):              # forked sticks
        log(s, (x * 1.06, -.12, 0), (x, .95, 0), .030, LOGS[1], 5, r2=.024, caps=(False, True))
        log(s, (x, .82, 0), (x * 1.02, 1.04, .09), .020, LOGS[1], 5, r2=.014, caps=(False, True))
        log(s, (x, .90, 0), (x, 1.04, -.07), .018, LOGS[1], 5, r2=.014, caps=(False, True))
    log(s, (-.70, .985, 0), (.70, .985, .01), .022, LOGS[2], 5)
    at = Vector((.10, .60, 0))
    lathe(s, [(0, 0), (.085, .0), (.125, .05), (.125, .15), (.140, .165), (.115, .165), (.105, .10), (0, .10)], at, UP, worn("2C2D2F", .3, 0), 10, 40)
    pipe(s, [at + Vector((-.128, .15, 0)), at + Vector((-.07, .29, 0)), at + Vector((.07, .29, 0)), at + Vector((.128, .15, 0))], .008, IRON, 4)
    pipe(s, [at + Vector((0, .28, 0)), at + Vector((0, .41, 0))], .008, IRON, 4)
    return s


def bed():
    """A pole-frame cot, its head at the back."""
    random.seed(114)
    s = Shape()
    for x in (-.465, .465):
        log(s, (x, 0, -.97), (x, .74, -.97), .052, POST, 6, caps=(False, True))
        log(s, (x, 0, .97), (x, .50, .97), .052, POST, 6, caps=(False, True))
        log(s, (x, .25, -.97), (x, .25, .97), .048, LOGS[2], 6, caps=(False, False))
    for y, z in ((.62, -.97), (.25, -.97), (.25, .97), (.42, .97)):
        log(s, (-.50, y, z), (.50, y, z), .040, LOGS[0], 6)
    for i in range(4):
        box(s, (.17, .28, .02), (-.30 + i * .20, .44, -.985), PLANKS[i], bevel=0)
    box(s, (.90, .16, 1.86), (0, .345, 0), "8D8064", bevel=.045, paint=worn("8D8064", .25, 0))
    # The blanket, hanging over both sides.
    prof = [(-.515, .235), (-.500, .400), (-.42, .452), (0, .468), (.42, .452), (.500, .400), (.515, .235)]
    zs = [-.22, -.06, .30, .66, .90]
    wool, fold = col("4C5641"), col("7E7A5E")
    pt = lambda x, y, z: Vector((x * (1 + .03 * noise.noise(Vector((z * 4, y * 3, 1)))), y + .022 * noise.noise(Vector((x * 3, z * 3.5, 2))), z + (.05 * noise.noise(Vector((x * 4, 0, 5))) if z < 0 else 0)))
    for i, (z0, z1) in enumerate(zip(zs, zs[1:])):
        for (x0, y0), (x1, y1) in zip(prof, prof[1:]):
            q = [pt(x0, y0, z0), pt(x1, y1, z0), pt(x1, y1, z1), pt(x0, y0, z1)]
            tone = fold if i == 0 else wool * (1.0 if i != 3 else .82)
            face(s, q, [tone * (1 + .35 * noise.noise(p * 3)) for p in q], (x0 + x1, y0 + y1 - .55, 0))
    face(s, [pt(x, y, zs[0]) for x, y in prof], fold * .7, (0, 0, -1))
    face(s, [pt(x, y, zs[-1]) for x, y in prof], wool * .8, (0, 0, 1))
    P.bag(s, (0, .475, -.68), (.30, .070, .155), 0, "A79C82")
    return s


def barrel():
    random.seed(115)
    s = Shape()
    n = 12
    tones = [col(random.choice(PLANKS)) * rnd(.72, .92) for _ in range(n)]
    def staves(p, nn):
        k = int(math.atan2(nn.y, nn.x) / math.tau * n + n) % n
        out = p.xy.length > .331
        return tones[k] * (.80 + .25 * min(p.z, 1)) if out else col("2E261D") * (.7 + .4 * p.z)
    lathe(s, [(.335, 0), (.375, .22), (.390, .48), (.380, .74), (.350, .95), (.318, .95), (.322, .58), (0, .58)], (0, 0, 0), UP, staves, n, 12)
    for y, r in ((.10, .355), (.33, .384), (.66, .386), (.86, .364)):
        lathe(s, [(r - .01, -.028), (r + .010, -.026), (r + .008, .026), (r - .012, .028)], (0, y, 0), UP, L.rusty(IRON, .3, 6), n, 12)
    # A dipper hooked over the rim.
    pipe(s, [(.300, .86, .16), (.335, .985, .175), (.392, .97, .20), (.405, .66, .205)], .010, IRON, 5)
    lathe(s, [(0, -.07), (.045, -.06), (.055, .02), (.047, .02), (0, -.03)], (.425, .62, .215), UP, worn("5A5D60", .2, 0), 7, 40)
    body = s.build("body")
    s = Shape()
    ring = [Vector((math.cos(math.tau * k / n) * .327, 0, math.sin(math.tau * k / n) * .327)) for k in range(n)]
    face(s, ring, [col("35525C") * (.9 + .2 * (k % 3) / 2) for k in range(n)], UP)
    s.mats[0] = "water"
    material("water").node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = .12
    water = s.build("water")
    water.location = g((0, .86, 0))
    return [body, water]


MODELS = [floor, legs, wall, window, doorway, door, gable, roof, stairs, pillar, palisade, spikes, chest, campfire, bed, barrel]


# --- Showing them ----------------------------------------------------------

def keep_old():
    """The originals, out of sight."""
    home = bpy.data.collections.new("_Backup")
    bpy.context.scene.collection.children.link(home)
    with bpy.data.libraries.load(os.path.join(HERE, "structures.blend")) as (src, dst):
        dst.objects = [n for n in src.objects if n != "mallet"]
    for o in dst.objects:
        home.objects.link(o)
        o.name = "old_" + o.name.split(".")[0]
    home.hide_render = True
    bpy.context.view_layer.layer_collection.children["_Backup"].hide_viewport = True
    print("KEPT", len(dst.objects), "originals")


def cabin(put):
    """A two by two cabin with a pitched roof, put together the way the game does."""
    for x in (-H, H):
        for z in (-H, H):
            put("floor", (x, 0, z))
            put("legs", (x, 0, z))
        put("wall", (x, 0, -G), 180)
        put("roof", (x, G, H))
        put("roof", (x, G, -H), 180)
    put("doorway", (-H, 0, G))
    put("door", (-H - .62, 0, G), 60)
    put("window", (H, 0, G))
    for x, out in ((-G, -90), (G, 90)):
        put("window" if x > 0 else "wall", (x, 0, H), out)
        put("wall", (x, 0, -H), out)
        put("gable", (x, G, H), 90)
        put("gable", (x, G, -H), -90)
    put("bed", (1.5, 0, -1.2))


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(OUT, exist_ok=True)
    home = bpy.data.collections.new("BuildingKit")
    bpy.context.scene.collection.children.link(home)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children["BuildingKit"]
    made = {}
    for build in MODELS:
        name, obs = build.__name__, build()
        obs = obs if isinstance(obs, list) else [obs.build("body")]
        bpy.ops.object.select_all(action='DESELECT')
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE')
        surfaces.finish(os.path.join(OUT, name + ".glb"), "structures")
        print("BUILT %-10s %5d tris" % (name, sum(len(p.vertices) - 2 for o in obs for p in o.data.polygons)))
        made[name] = obs
    # Each piece on its own in a row behind, and a camp made of copies in front.
    show = bpy.data.collections.new("Camp")
    bpy.context.scene.collection.children.link(show)
    def put(name, at, turn=0):
        m = Matrix.Translation(g(at)) @ Matrix.Rotation(math.radians(turn), 4, 'Z')
        for o in made[name]:
            c = o.copy()
            c.matrix_world = m @ Matrix.Translation(o.location)
            c.name = "camp_" + name
            show.objects.link(c)
    base = .35
    lift = lambda fn: lambda name, at, turn=0: fn(name, (at[0], at[1] + base, at[2]), turn)
    cabin(lift(put))
    put("stairs", (6.2, 0, .6), 0)
    for x, z in ((4.95, -.65), (7.45, -.65)):
        put("pillar", (x, 0, z))
    for i in range(4):
        put("palisade", (-8.2 + i * G, 0, -5.6))
        put("palisade", (1.8 + i * G, 0, -5.6))
    put("spikes", (-6.3, 0, 1.2), 35)
    put("spikes", (-7.9, 0, -.8), 60)
    put("campfire", (-3.6, 0, 5.4), 20)
    put("chest", (3.9, 0, 3.6), -25)
    put("barrel", (.15, 0, 3.4), 30)
    put("bed", (7.6, 0, 4.0), -40)
    for i, name in enumerate(made):
        for o in made[name]:
            o.location += g((-24 + i * 3.4, 0, -40))
            o.name = name + ("_water" if o.name.startswith("water") else "")
    keep_old()
    look = L.studio()
    extra = os.environ.get("CLOSEUPS")
    if extra:
        for name, at, to, lens in (("front", (-1.5, 2.0, 10.5), (0, 2.1, 0), 26), ("side", (8.5, 3.6, 6.5), (1, 2.3, 0), 26), ("inside", (-1.9, 1.95, 1.9), (1.6, 1.9, -1.8), 18),
                                    ("furniture", (1.8, 1.9, 6.9), (2.2, .5, 3.4), 30), ("fire", (-2.4, 1.5, 7.6), (-3.6, .45, 5.4), 35), ("defence", (-3.4, 2.0, 4.0), (-6.8, 1.0, -2.5), 24), ("bed", (6.2, 1.6, 6.4), (7.4, .4, 4.0), 35)):
            look(at, to, lens, (900, 560), os.path.join(extra, "kt_%s.png" % name))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "kit.blend"))
    look((-5.0, 4.6, 14.5), (.2, 1.6, 0), 27, (1800, 1000), os.path.join(HERE, "preview_kit.png"))
    print("DONE")


if __name__ == "__main__":
    main()
