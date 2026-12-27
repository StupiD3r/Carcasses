"""Builds what you put up yourself: the log cabin kit on its 2.5 m grid, and the camp's furniture.

Run:  blender --background --factory-startup --python build_kit.py -- <glb output folder>
Writes kit.blend and preview_kit.png next to this file, and one .glb per piece. The pieces these took
over from are kept in kit.blend, in the hidden collection "_Backup" (taken from structures.blend); the
lighter ones after those are in archive-kit. Each comes to 50-80 thousand triangles, by way of fine.py.

Positions are written the way the game sees them, (x, up, towards you), a piece's outside facing you.
build_piece.gd relies on these:
- Pieces fill their grid cell exactly, so neighbours meet. A floor's top is at 0, a wall runs 0 to 2.5.
- The uprights at a wall's ends are objects of their own, "post_l" and "post_r": the game shows only one
  where several walls meet.
- Wear only cuts inwards, so nothing sticks out of its cell or fights with a neighbour.
- The door hinges on x = 0. The barrel has a second object, "water", which the game moves up and down.
"""
import bpy, math, os, sys, random
import numpy as np
from mathutils import Vector, Matrix, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_landmarks as L
import build_props as P
import fine
from fine import Fine, box, plate, rod, pipe, lathe, slab, sweep, layers, lattice, skin, carve, tuned
from build_landmarks import g
from build_island import col, mix, rnd, worn, material, OUT, HERE, MOSS
import surfaces

G, H = 2.5, 1.25
R = G / 16                      # eight logs to a wall
UP = Vector((0, 1, 0))
LOGS = ["6A5440", "5D4937", "735C46", "665039"]
POST, CUT, WEATHER, CHINK = "57452F", "8C7759", "7C7567", "6F6858"
PLANKS = ["75614A", "6A563F", "7F6A51", "6F5B45"]
PLANK_D, IRON, ROPE = "55432F", "3B3D40", "8A7857"
SHAKES = ["5A5042", "4E4538", "665B4B", "574A3A", "615848"]
TIN, STEEL, BEDDING = "6B4A38", "56585B", "8D8064"
fine.WOOD |= {*LOGS, *PLANKS, *SHAKES, POST, CUT, PLANK_D}
fine.BARE |= {IRON, STEEL, TIN}
fine.SOFT |= {ROPE, BEDDING}

# Thousands of triangles to aim for.
SIZES = {"floor": 50, "legs": 30, "wall": 55, "window": 65, "doorway": 60, "door": 50, "gable": 50, "roof": 80, "stairs": 55, "pillar": 50,
         "palisade": 70, "spikes": 60, "chest": 55, "campfire": 60, "bed": 55, "barrel": 50}


# --- Building blocks -------------------------------------------------------

def face(s, pts, c, out):
    """One flat face turned to look along `out`. c is a colour, or a colour for each point."""
    pts, out = [g(p) for p in pts], g(out)
    c = list(c) if isinstance(c, (list, tuple)) else [c] * len(pts)
    n = (pts[1] - pts[0]).cross(pts[2] - pts[0]).normalized()
    if n.dot(out) < 0:
        pts, c, n = pts[::-1], c[::-1], -n
    s.face([s.vert(p, n, k) for p, k in zip(pts, c)], "solid")


def turned(p):
    """Rows of points as the game sees them, the way Blender wants them."""
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)


def log(s, a, b, r, c=None, n=8, segs=1, tip=0.0, caps=(True, True), planes=(None, None), r2=None, wander=.0, rough=.03, cut=CUT, bury=False):
    """A hewn log: flat sides scooped by the adze, cracks and knots, sawn ends, or a sharpened far end if
    `tip` is a length. `planes` are (point, normal) to cut an end along. `bury`: its top and bottom are
    hidden by the logs above and below, so the detail goes to its sides."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    ref = UP if abs(d.y) < .9 else Vector((1, 0, 0))
    u = (ref - d * ref.dot(d)).normalized()
    v = d.cross(u)
    base, grey, cut = np.array(col(c or random.choice(LOGS)) * rnd(.90, 1.10)), np.array(col(WEATHER)), np.array(col(cut) * rnd(.8, 1))
    for _ in range(3):
        rnd(0, 50)
    long, seed = (b - a).length - tip, s.mark()
    off, thick = [], []
    for i in range(segs + 1):
        off.append((rnd(-wander, wander), rnd(-wander, wander)) if 0 < i < segs else (0, 0))
        thick.append((r + ((r2 or r) - r) * i / segs) * rnd(1 - rough, 1 + rough * .5))
    a, d, u, v = (np.array(k) for k in (a, d, u, v))
    step = fine.STEP

    # Round it: a polygon with its corners worn.
    sides = int(np.clip(math.tau * r / (step * 1.3), n * 2, 80))
    th = np.linspace(0, math.tau, sides, endpoint=False)
    if bury:
        th = th + .3 * np.sin(2 * th)
    lobes = np.stack([np.maximum(np.cos(th - math.tau * k / n), 0) for k in range(n)])
    side, round_ = lobes.argmax(0), (lobes ** 44).sum(0) ** (-1 / 44) * math.cos(math.pi / n)

    # Along it: [how far, how thick, which part], the parts being 0 the bark side, 1 a sawn end, 2 the point.
    e, inner = min(.008, r * .12), max(2, round(r / (step * 1.6)))
    rows = [(k, 1, 0) for k in np.linspace(0, 1, max(2, round(long / (step * 3.2))) + 1)]
    end = [(1 - e / r) * k / inner for k in range(inner, 0, -1)] + [.002]
    if caps[0]:
        rows = [(0, k, 1) for k in end[::-1]] + [(e / long, 1, 0)] + rows[1:]
    if tip:
        rows += [(1 + k * tip / long, max(1 - k, .004), 2) for k in np.linspace(0, 1, max(4, round(tip / (step * 2))) + 1)[1:]]
    elif caps[1]:
        rows = rows[:-1] + [(1 - e / long, 1, 0)] + [(1, k, 1) for k in end]
    t, sc, part = (np.repeat(np.array(k, float)[:, None], sides, 1) for k in zip(*rows))
    k = np.linspace(0, 1, segs + 1)
    span = np.clip(t, 0, 1)
    ox, oy = (np.interp(span, k, [q[i] for q in off]) for i in (0, 1))
    size = np.interp(span, k, thick) * sc
    ang = np.repeat(th[None], len(rows), 0)
    lobe = np.repeat(side[None], len(rows), 0)
    q = np.stack([np.cos(ang) * r * sc, np.sin(ang) * r * sc, t * long], -1).reshape(-1, 3) + seed % 17
    into = np.zeros(t.shape)
    tone = np.ones(t.shape)
    if not fine.DRY:
        deep = min(.0055, r * .055)
        into, tone, _ = (k.reshape(t.shape) if k is not None else k for k in carve("wood", q, seed, deep, np.zeros(len(q))))
        beat = np.array([.13 + .09 * ((k * 7 + seed) % 11) / 10 for k in range(n)])[side][None]     # one stroke of the adze
        stroke = (t * long + .05 * lattice(q * 5, seed + 20).reshape(t.shape)) / beat + (lobe * .37 + seed * .13)
        stroke = 1 - (2 * (stroke % 1) - 1) ** 2
        into = into + deep * .9 * stroke * np.where(part == 2, 1.4, 1)
        tone = tone * (.94 + .09 * stroke)
        for k in range(int(long * 1.6 + (seed % 3) * .4) if r > .06 else 0):      # knots
            w0, a0 = (.13 + .618 * (k * 1.7 + seed * .31)) % 1 * long, seed * 1.3 + k * 2.4
            if bury:
                a0 = math.pi / 2 * (1 if k % 2 else -1) + .5 * math.sin(a0)
            far = np.hypot((t * long - w0) / 1.7, r * ((ang - a0 + math.pi) % math.tau - math.pi)) / (.016 + .012 * ((seed + k * 5) % 7) / 6)
            into = into + .004 * np.exp(-((far - 1) / .3) ** 2)
            tone = tone * (1 - .48 * np.exp(-(far / .9) ** 4) - .15 * np.exp(-((far - 1.7) / .5) ** 2))
        into = np.where(part == 1, 0, into) * np.minimum(sc * 2, 1)
    out = (np.repeat(round_[None], len(rows), 0) * size - into)
    lat = (np.cos(ang) * out + ox)[..., None] * u + (np.sin(ang) * out + oy)[..., None] * v
    lo, hi = np.zeros(t.shape), np.full(t.shape, long)
    if planes[0]:
        lo = (np.array(planes[0][0]) - a - lat) @ np.array(planes[0][1]) / (d @ np.array(planes[0][1]))
    if planes[1]:
        hi = (np.array(planes[1][0]) - a - lat) @ np.array(planes[1][1]) / (d @ np.array(planes[1][1]))
    p = a + lat + (lo + (hi - lo) * t)[..., None] * d
    tris = skin(len(rows), sides)
    if fine.DRY:
        return s.mesh(turned(p).reshape(-1, 3), tris, None)

    # Colour: greyer on top and in patches, pale where it was cut, with rings and splits in the ends.
    up = np.cos(ang) * u[1] + np.sin(ang) * v[1]
    mild = np.clip(.22 + .16 * up + .34 * layers(p.reshape(-1, 3) * 1.7 + seed % 23, seed, 2).reshape(t.shape), 0, 1)[..., None]
    c = (base * (1 - mild) + grey * mild) * ((.92 + .14 * up) * (.95 + .10 * ((lobe * 5) % 7) / 6))[..., None]
    split = np.exp(-(lattice(np.stack([np.cos(ang) * 1.6, np.sin(ang) * 1.6, sc * .4], -1).reshape(-1, 3), seed + 31) / .05) ** 2).reshape(t.shape)
    ends = np.where(part == 1, (.90 + .12 * np.sin(sc * r * 330 + 1.2 * np.sin(ang * 2))) * (1 - .4 * split * (sc > .15)), .82 + .2 * (lobe % 3) / 2)
    c = np.where((part > 0)[..., None], cut * ends[..., None], c)
    s.mesh(turned(p).reshape(-1, 3), tris, c.reshape(-1, 3), np.where(part == 1, 1, tone).ravel(), kind="wood")


def board(s, a, b, up, w, t, c, ch=.010, warp=None, paint=None):
    """A plank whose top runs from a to b, its long edges worn."""
    a, b = Vector(a), Vector(b)
    d, n = (b - a).normalized(), Vector(up)
    n = (n - d * n.dot(d)).normalized()
    v = n.cross(d)
    base = col(c) * rnd(.92, 1.08)
    seed = Vector((rnd(0, 50), 0, 0))
    m = Matrix((g(v), g(n), g(d))).transposed().to_4x4()
    m.translation = g((a + b) / 2 - n * t / 2)
    under = g(n)
    slab(s, (w, t, (b - a).length), m, c, paint or (lambda p, q: base * ((1 + .22 * noise.noise(p * 2.3 + seed)) * (.85 + .15 * q.dot(under)))), ch, "wood", warp)


def lash(s, at, along, r, w=.09, n=8):
    """A few turns of rope, its ends tucked under."""
    at, along = Vector(at), Vector(along).normalized()
    u = along.orthogonal().normalized()
    v = along.cross(u)
    thick = .0105
    turns = max(2, round(w / (thick * 2)))
    pts = []
    for i in range(turns * 14 + 1):
        k = i / (turns * 14)
        q = r * .985 + thick * .45 - .014 * (k < .01 or k > .99)
        pts.append(at + along * (w * (k - .5)) + (u * math.cos(k * turns * math.tau) + v * math.sin(k * turns * math.tau)) * q)
    pipe(s, pts, thick, ROPE)


def nail(s, x, y, z):
    lathe(s, [(.0105, -.008), (.0105, .001), (.007, .0035), (0, .004)], (x, y, z), UP, worn(IRON, .3, 0), 8)


# --- Walls -----------------------------------------------------------------

def chink(s, x0, x1, y, half=.078):
    """Clay packed into the seam between two logs, front and back: lumpy, thumbed in, and cracked."""
    lo, hi = max(y - half, .004), min(y + half, G - .008)
    tint = np.array(col(CHINK)) * sum(rnd(.86, 1.06) for _ in range(4)) / 4
    nx, ny = max(2, round((x1 - x0) / (fine.STEP * 1.8))) + 1, max(3, round((hi - lo) / (fine.STEP * 1.3))) + 1
    i, j = (k.ravel() for k in np.meshgrid(np.arange(nx - 1), np.arange(ny - 1), indexing="ij"))
    q = i * ny + j
    for z in (-1, 1):
        x, h = (k.ravel() for k in np.meshgrid(np.linspace(x0, x1, nx), np.linspace(lo, hi, ny), indexing="ij"))
        p, tone = np.stack([x, h, np.full(len(x), z * .088)], 1), None
        if not fine.DRY:
            at = p * (1, 1, 9) + s.mark() % 19
            lump, crack = layers(at * (9, 14, 9), 61, 2), np.exp(-(fine.cracks(at * 7, 62) / .04) ** 2) * np.clip(.3 + 2 * lattice(at * 3, 63), 0, 1)
            p[:, 2] += z * (.006 * lump - .003 * crack)
            tone = 1 + .14 * np.clip(lump, -1, 1) - .3 * crack
        t = np.concatenate([np.stack([q, q + ny, q + ny + 1], 1), np.stack([q, q + ny + 1, q + 1], 1)])
        s.mesh(turned(p), t if z > 0 else t[:, ::-1], np.repeat(tint[None], len(p), 0), tone, kind="plain")


def courses(s, rows, x0=-H, x1=H, segs=2):
    for i in rows:
        log(s, (x0, R + i * 2 * R, 0), (x1, R + i * 2 * R, 0), R * 1.05, LOGS[(i * 3 + int(x0 > 0)) % 4], segs=segs, caps=(False, False), wander=.006, bury=True)


def with_posts(s):
    """The finished wall: its logs, and the uprights at its ends."""
    out = [s.build("body")]
    for name, x in (("post_l", -H), ("post_r", H)):
        post = Fine("wood")
        post.marks = 40 + len(name) + int(x > 0) * 7
        log(post, (x, 0, 0), (x, G, 0), .185, POST)
        out.append(post.build(name))
    return out


def wall():
    random.seed(100)
    s = Fine("wood")
    courses(s, range(8))
    for i in range(9):
        chink(s, -H, H, i * 2 * R)
    return with_posts(s)


def window():
    random.seed(101)
    s = Fine("wood")
    courses(s, (0, 1, 2, 6, 7))
    for a, b in ((-H, -.52), (.52, H)):
        courses(s, (3, 4, 5), a, b, 1)
        for i in (4, 5):
            chink(s, a, b, i * 2 * R)
    for i in (0, 1, 2, 3, 6, 7, 8):
        chink(s, -H, H, i * 2 * R, .045 if i in (3, 6) else .078)     # kept inside the sill and the lintel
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
    return with_posts(s)


def doorway():
    random.seed(102)
    s = Fine("wood")
    courses(s, (7,))
    for a, b in ((-H, -.68), (.68, H)):
        courses(s, range(7), a, b, 1)
        for i in range(7):
            chink(s, a, b, i * 2 * R)
    chink(s, -H, H, 14 * R, .055)
    chink(s, -H, H, G)
    for x in (-.68, .68):
        box(s, (.10, 14 * R, .38), (x, 7 * R, 0), PLANK_D, bevel=.012)
    box(s, (1.62, .10, .42), (0, 14 * R - .015, 0), PLANKS[1], bevel=.012)
    box(s, (1.27, .022, .34), (0, .011, 0), PLANK_D, bevel=0)
    return with_posts(s)


def door():
    """Hinged on x = 0, running along +x."""
    random.seed(103)
    s = Fine("wood")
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
    box(s, (.40, .30, .012), (.93, .60, .034), TIN, (0, 0, .06), 0, L.rusty("5E5A54", .55, 5))   # patched with tin
    for z in (-1, 1):
        box(s, (.06, .20, .015), (w - .12, 1.06, z * .036), IRON, bevel=0)
        pipe(s, [(w - .12, 1.14, z * .04), (w - .12, 1.12, z * .085), (w - .12, 1.00, z * .085), (w - .12, .98, z * .04)], .012, IRON, 5)
    return s


def gable():
    """Fills the end under a roof: rises towards +x."""
    random.seed(104)
    s = Fine("wood")
    slope = ((-H + .02, 0, 0), (-1, 1, 0))
    for i in range(7):
        y = R + i * 2 * R
        log(s, (-H + y, y, 0), (H, y, 0), R * 1.05, LOGS[(i * 3) % 4], segs=2 if i < 4 else 1, caps=(True, False), planes=(slope, None), wander=.004, cut=POST, bury=True)
        if i:
            chink(s, -H + i * 2 * R + .07, H, i * 2 * R)
    chink(s, -H + .1, H, 0)
    log(s, (-H + .02, .0, 0), (H, G - .02, 0), .085, POST, 6)
    post = Fine("wood")
    post.marks = 60
    log(post, (H, 0, 0), (H, G - .06, 0), .180, POST)
    return [s.build("body"), post.build("post_r")]


# --- Floors, roof, stairs --------------------------------------------------

def floor():
    random.seed(105)
    s = Fine("wood")
    n = 9
    w = G / n
    for i in range(n):
        x, y = -H + w * (i + .5), rnd(-.006, 0)
        board(s, (x, y, -H + rnd(0, .003)), (x, y, H - rnd(0, .003)), UP, w - .010, .07, PLANKS[(i * 7 + i // 4) % 4])
        for z in (-H + .14, H - .14):
            for dx in (-.07, .07):
                nail(s, x + dx, y, z)
    for e in (-1, 1):   # battens, so no light comes up where floors meet
        box(s, (G, .03, .06), (0, -.083, e * (H - .03)), PLANK_D, bevel=0)
        box(s, (.05, .03, G), (e * (H - .025), -.083, 0), PLANK_D, bevel=0)
    for z in (-H + .14, 0, H - .14):
        log(s, (-H + .01, -.160, z), (H - .01, -.160, z), .094, POST, 6)
    return s


def legs():
    random.seed(106)
    s = Fine("wood")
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
    s = Fine("wood")
    d, up = Vector((0, 1, -1)).normalized(), Vector((0, 1, 1)).normalized()
    long = G * math.sqrt(2)
    back = ((0, G, -H), (0, 0, 1))
    for x in (-H + .14, 0, H - .14):
        log(s, on_roof(x, 0, 0), on_roof(x, long, 0), .075, POST, 6, planes=(None, back), caps=(False, True))
        log(s, on_roof(x, -.19, 0), on_roof(x, .02, 0), .058, POST, 6, caps=(True, False))   # the tail, thinner, so it hides in a roof below
    box(s, (G, .155, .09), (0, .030, H - .03), PLANK_D, bevel=0)   # closes the gap over the wall below
    # The boarding you see from inside.
    n = 9
    for i in range(n):
        a, b = long * i / n, long * (i + 1) / n
        tone = col(PLANKS[(i * 3) % 4]) * rnd(.62, .78)
        lift = .078 + .004 * (i % 2)
        end = b + (.078 if i == n - 1 else .012)
        mid = (a + end) / 2
        board(s, on_roof(-H, mid, lift), on_roof(H, mid, lift), -up, end - a, .013, PLANKS[i % 4], .004, paint=lambda p, q, tone=tone: tone * (1 + .3 * noise.noise(p * 2.3)))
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
            shade = lambda p, base=base: mix(mix(base, grey, .15 + .3 * noise.noise(p * 2)), moss, max(0, noise.noise(p * 1.4 + Vector((7, 3, 1))) * 1.3 - .12))
            def ridge(p, lo=lo, hi=hi):   # the last row is cut upright where two roofs meet
                k = math.sqrt(.5)
                along, off = (p[:, 2] + p[:, 1] + H) * k, (p[:, 2] - p[:, 1] - H) * k
                p = p + np.array(g(d)) * (off * np.clip((along - lo) / (hi - lo), 0, 1) ** 2)[:, None]
                return p
            if i == rows - 1:
                hi = long
            gap0, gap1 = (.004 if abs(x) < H - .001 else 0 for x in (x0, x1))
            x, w = (x0 + gap0 + x1 - gap1) / 2, x1 - x0 - gap0 - gap1
            board(s, on_roof(x, lo, top0), on_roof(x, hi, top1), up, w, .035, SHAKES[0], .006, ridge if i == rows - 1 else None,
                  lambda p, q, lo=lo, hi=hi, shade=shade: shade(p) * (1 - .30 * max(0, min(1, ((p.y + p.z + H) * math.sqrt(.5) - lo) / (hi - lo)))) * (.72 + .28 * max(0, q.dot(g(up)))))
    return s


def stairs():
    """Climbs from you at the ground to the next floor at the back."""
    random.seed(108)
    s = Fine("wood")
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
    s = Fine("wood")
    log(s, (0, 0, 0), (0, G, 0), .185, LOGS[1], segs=2)
    for y in (.20, G - .20):
        lash(s, (0, y, 0), UP, .186, .12)
    return s


# --- Defences --------------------------------------------------------------

def palisade():
    random.seed(110)
    s = Fine("wood")
    n = 7
    w = G / n
    for i in range(n):
        x = -H + w * (i + .5)
        log(s, (x, -.7, rnd(-.02, .02)), (x + rnd(-.03, .03), 2.75 + rnd(-.16, .18), rnd(-.03, .03)), w * .55, LOGS[(i * 3) % 4], 7, 2, tip=rnd(.36, .48), caps=(False, False), r2=w * .50, wander=.012)
    for y in (.62, 1.80):
        log(s, (-H, y, -.235), (H, y, -.235), .075, POST, 6)
        for i in (0, 3, 6):
            x = -H + w * (i + .5)
            for m in (-1, 1):
                for k in (-.012, .012):
                    pipe(s, [(x + q * m + k, y + h, z) for q, h, z in ((-.10, -.12, -.17), (-.085, -.10, -.255), (-.05, -.058, -.306 - .006 * m), (0, 0, -.322 - .008 * m), (.05, .058, -.306 - .006 * m), (.085, .10, -.255), (.10, .12, -.17))], .0115, ROPE)
    return s


def spikes():
    random.seed(111)
    s = Fine("wood")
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
    s = Fine("wood")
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
    seat = Vector((0, .54, 0))
    for i, ((z0, y0), (z1, y1)) in enumerate(zip(arc, arc[1:])):
        a, b = Vector((0, y0, z0)), Vector((0, y1, z1))
        out = Vector((1, 0, 0)).cross(b - a).normalized() * -1
        out = out if out.dot((a + b) / 2 - seat) > 0 else -out
        mid = (a + b) / 2
        board(s, mid - Vector((.675, 0, 0)), mid + Vector((.675, 0, 0)), out, (b - a).length + .004, .030, PLANKS[(i * 3) % 4], .005)
        for x in (-.40, .40):    # iron bands over it
            plate(s, a + out * .006 + (a - b).normalized() * .007 + Vector((x, 0, 0)), b + out * .006 + (b - a).normalized() * .007 + Vector((x, 0, 0)), (1, 0, 0), .09, .016, IRON)
    inside = [(z * .975, .54 + (y - .54) * .955) for z, y in arc]
    for x in (-.655, .655):
        face(s, [(x, y, z) for z, y in inside], col(PLANK_D), (x, 0, 0))
    for (z0, y0), (z1, y1) in zip(inside, inside[1:]):
        face(s, [(-.655, y0, z0), (.655, y0, z0), (.655, y1, z1), (-.655, y1, z1)], col(PLANK_D) * .4, (0, y0 + y1 - 1.1, z0 + z1))
    face(s, [(-.675, .54, -.415), (.675, .54, -.415), (.675, .54, .415), (-.675, .54, .415)], col(PLANK_D) * .5, -UP)
    for x in (-.40, .40):
        for z in (-1, 1):
            box(s, (.09, .46, .012), (x, .30, z * (d / 2 + .004)), IRON, bevel=0)
    box(s, (.15, .16, .02), (0, .46, d / 2 + .008), IRON, bevel=0)
    box(s, (.07, .20, .02), (0, .54, d / 2 + .062), "56585B", (-.12, 0, 0), 0)
    return s


def campfire():
    """Yours, kept burning: a ring of stones with a pot hung over it."""
    random.seed(113)
    s = Fine("wood")
    for i in range(9):
        a = math.tau * i / 9 + .15
        r = rnd(.12, .16)
        P.stone(s, (math.cos(a) * .52, .06, math.sin(a) * .52), (r, r * .85, r * .9), c1="35332F", points=11)
    lathe(s, [(.45, .012), (.25, .05), (0, .07)], (0, 0, 0), UP, lambda p, n: mix(col(P.CHAR), col(P.ASH), .5 + noise.noise(p * 9) - p.xy.length * .7), 9, 60, "stone")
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
    s = Fine("wood")
    for x in (-.465, .465):
        log(s, (x, 0, -.97), (x, .74, -.97), .052, POST, 6, caps=(False, True))
        log(s, (x, 0, .97), (x, .50, .97), .052, POST, 6, caps=(False, True))
        log(s, (x, .25, -.97), (x, .25, .97), .048, LOGS[2], 6, caps=(False, False))
    for y, z in ((.62, -.97), (.25, -.97), (.25, .97), (.42, .97)):
        log(s, (-.50, y, z), (.50, y, z), .040, LOGS[0], 6)
    for i in range(4):
        box(s, (.17, .28, .02), (-.30 + i * .20, .44, -.985), PLANKS[i], bevel=0)
    box(s, (.90, .16, 1.86), (0, .345, 0), BEDDING, bevel=.045, paint=worn(BEDDING, .25, 0))
    # The blanket, hanging over both sides.
    prof = [(-.515, .235), (-.500, .400), (-.42, .452), (0, .468), (.42, .452), (.500, .400), (.515, .235)]
    prof = np.array(prof)
    run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(prof, axis=0).T))])
    nx, nz = round(run[-1] / (fine.STEP * 1.5)) + 1, round(1.12 / (fine.STEP * 1.5)) + 1
    k = np.linspace(0, run[-1], nx)
    soft = np.stack([sum(np.interp(k + d, run, prof[:, i]) for d in (-.03, -.015, 0, .015, .03)) / 5 for i in (0, 1)], 1)
    zs = np.concatenate([[-.22] * 3, np.linspace(-.22, .90, nz), [.90] * 3])
    tuck = np.concatenate([[.045, .02, .006], np.zeros(nz), [.006, .02, .045]])          # its ends roll under
    x, z = np.repeat(soft[None, :, 0], len(zs), 0), np.repeat(zs[:, None], nx, 1)
    y = np.repeat(soft[None, :, 1], len(zs), 0) - tuck[:, None] * (np.abs(x) < .49)
    x = x - np.sign(x) * tuck[:, None] * (np.abs(x) >= .49)
    flat = np.stack([x, np.repeat(k[None], len(zs), 0), z], -1).reshape(-1, 3)
    if fine.DRY:
        s.mesh(turned(flat), skin(len(zs), nx, False), None)
    else:
        drop = np.clip((.44 - y) / .2, 0, 1).ravel()                                      # how far down the side
        wave, small = layers(flat * (3, 3, 3.5), 21, 2), layers(flat * (11, 11, 9), 22, 2)
        crease = np.exp(-(lattice(flat * (2.4, 2.4, 3.2), 23) / .07) ** 2) * np.clip(.4 + lattice(flat * 2, 24), 0, 1)
        hang = np.sin(flat[:, 2] * 24 + 3 * lattice(flat * 3, 25)) * drop
        edge = (flat[:, 2] < -.05) * (1 - drop) * .010                                    # turned back at the top
        x = x.ravel() * (1 + .02 * hang + .008 * wave)
        y = y.ravel() + .010 * wave + .004 * small + .008 * crease * (1 - drop) + edge
        z = flat[:, 2] + .03 * lattice(np.stack([x * 4, 0 * x, 0 * x + 5], 1), 26) * (flat[:, 2] < 0)
        wool, fold = np.array(col("4C5641")), np.array(col("7E7A5E"))
        band = np.exp(-((flat[:, 2] - .72) / .05) ** 6)[:, None]
        c = np.where((flat[:, 2] < -.05)[:, None], fold, wool * (1 - .25 * band))
        s.mesh(turned(np.stack([x, y, z], 1)), skin(len(zs), nx, False)[:, ::-1], c, 1 + .20 * np.clip(wave, -1, 1) + .10 * np.clip(small, -1, 1) - .28 * crease - .12 * hang, kind="cloth")
    P.bag(s, (0, .475, -.68), (.30, .070, .155), 0, "A79C82")
    return s


def barrel():
    random.seed(115)
    s = Fine("wood")
    n = 12
    tones = [col(random.choice(PLANKS)) * rnd(.72, .92) for _ in range(n)]
    def staves(p, nn):
        k = int(math.atan2(p.y, p.x) / math.tau * n + n) % n
        out = p.xy.length > .3235
        return tones[k] * (.80 + .25 * min(p.z, 1)) if out else col("2E261D") * (.7 + .4 * p.z)
    def gaps(p):   # a groove between staves
        far = np.abs((np.arctan2(p[:, 1], p[:, 0]) / math.tau * n + .5) % 1 - .5) * math.tau * .37 / n
        p[:, :2] *= (1 - .018 * np.exp(-(far / .006) ** 2) * (np.hypot(p[:, 0], p[:, 1]) > .3))[:, None]
        return p
    lathe(s, [(.335, 0), (.375, .22), (.390, .48), (.380, .74), (.350, .95), (.318, .95), (.314, .58), (0, .58)], (0, 0, 0), UP, staves, n, 12, "wood", gaps)
    for y, r in ((.10, .355), (.33, .384), (.66, .386), (.86, .364)):
        lathe(s, [(r - .01, -.028), (r + .010, -.026), (r + .008, .026), (r - .012, .028)], (0, y, 0), UP, L.rusty(IRON, .3, 6), n, 12)
    # A dipper hooked over the rim.
    pipe(s, [(.300, .86, .16), (.335, .985, .175), (.392, .97, .20), (.405, .66, .205)], .010, IRON, 5)
    lathe(s, [(0, -.07), (.045, -.06), (.055, .02), (.047, .02), (0, -.03)], (.425, .62, .215), UP, worn("5A5D60", .2, 0), 7, 40)
    body = s.build("body")
    s = Fine("plain")
    ring = [Vector((math.cos(math.tau * k / 48) * .322, 0, math.sin(math.tau * k / 48) * .322)) for k in range(48)]
    face(s, ring, [col("35525C") * (.9 + .2 * ((k // 4) % 3) / 2) for k in range(48)], UP)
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


def make(build):
    """One piece as its objects, brought to its number of triangles."""
    def once():
        out = build()
        return out if isinstance(out, list) else [out.build("body")]
    return tuned(once, SIZES[build.__name__] * 1000)


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(OUT, exist_ok=True)
    home = bpy.data.collections.new("BuildingKit")
    bpy.context.scene.collection.children.link(home)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children["BuildingKit"]
    made = {}
    for build in MODELS:
        name, obs = build.__name__, make(build)
        bpy.ops.object.select_all(action='DESELECT')
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE')
        surfaces.finish(os.path.join(OUT, name + ".glb"), "structures")
        print("BUILT %-10s %5d tris" % (name, sum(len(p.vertices) - 2 for o in obs for p in o.data.polygons)))
        for o in obs:
            o.name = name + "_" + o.name     # so the next piece's can be called the same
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
