"""The first, simple building pieces and mallet. The game's own now come from build_kit.py and build_items.py;
build_kit.py keeps these as a backup, so they are still made for structures.blend, but no longer exported.

Run:  blender --background --factory-startup --python build_structures.py -- <glb output folder>
Writes structures.blend next to this file, and one .glb per piece.
Pieces stand on z = 0, centred, with their outside towards -Y (Godot +Z). Colour is per vertex.
"""
import os, sys, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector, Matrix
import build_island as bi
from build_island import Shape, tube, box, beam, col, mix, rnd
import surfaces

G = 2.5
H = G / 2
LOG = "6A5440"
LOGS = ["6A5440", "5D4937", "735C46", "665039"]
CUT, PLANK, PLANK_D, ROPE, IRON = "A58A62", "7A6348", "57452F", "8E7C5A", "55585B"


def log(s, a, b, r, n=9, tip=None, c=None):
    """A debarked log with pale sawn ends, or sharpened if `tip` is a length."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    c = col(c or random.choice(LOGS)) * rnd(.9, 1.1)
    end = b - d * tip if tip else b
    pts = [a.lerp(end, k / 3) for k in range(4)]
    tube(s, pts, [r * rnd(.95, 1.03) for _ in pts], c * .85, c, n, rough=.05)
    u = d.orthogonal().normalized()
    v = d.cross(u)
    ring = lambda at, q: [at + (u * math.cos(k * math.tau / n) + v * math.sin(k * math.tau / n)) * q for k in range(n)]
    cut = col(CUT)
    s.flat(ring(a, r * .97)[::-1], cut * rnd(.85, 1), "solid", -d)
    if tip:
        rr = ring(end, r)
        for k in range(n):
            s.flat([rr[k], rr[(k + 1) % n], b], cut * rnd(.8, 1), "solid", (rr[k] - end + d * r).normalized())
    else:
        s.flat(ring(b, r * .97), cut * rnd(.85, 1), "solid", d)


def lash(s, at, r, axis='z', w=.10):
    for k in range(3):
        o = (k - 1) * w * .36
        p = Vector(at)
        q = {'x': Vector((1, 0, 0)), 'y': Vector((0, 1, 0)), 'z': Vector((0, 0, 1))}[axis]
        tube(s, [p + q * (o - w * .16), p + q * (o + w * .16)], [r, r], col(ROPE) * .8, col(ROPE), 10, rough=.03)


R = G / 16   # eight logs to a wall


def course(s, a, b, i):
    """One wall log, with a strip of packing on top so no daylight shows between it and the next."""
    z = R + i * 2 * R
    log(s, (a, 0, z), (b, 0, z), R * 1.03)
    box(s, (b - a - .04, .09, .07), ((a + b) / 2, 0, z + R), "4A3D2E", bevel=.004)


def courses(s, rows, x0=-H, x1=H):
    for i in rows:
        course(s, x0, x1, i)


def posts(s, z=G):
    for x in (-H, H):
        log(s, (x, 0, 0), (x, 0, z), R * 1.12, 10, c="57452F")


def wall():
    s = Shape()
    courses(s, range(8)), posts(s)
    return s


def window():
    s = Shape()
    courses(s, (0, 1, 2, 6, 7))
    for i in (3, 4, 5):
        for a, b in ((-H, -.52), (.52, H)):
            course(s, a, b, i)
    z0, z1 = 6 * R, 12 * R
    for x in (-.52, .52):
        box(s, (.09, .36, z1 - z0), (x, 0, (z0 + z1) / 2), PLANK)
    for z in (z0 + .03, z1 - .03):
        box(s, (1.13, .40, .07), (0, 0, z), PLANK)
    posts(s)
    return s


def doorway():
    s = Shape()
    courses(s, (7,))
    for i in range(7):
        for a, b in ((-H, -.68), (.68, H)):
            course(s, a, b, i)
    for x in (-.68, .68):
        box(s, (.10, .38, 14 * R), (x, 0, 7 * R), PLANK_D)
    box(s, (1.46, .38, .08), (0, 0, 14 * R - .03), PLANK_D)
    posts(s)
    return s


def door():
    """Hinge on the origin; the door runs along +X."""
    s = Shape()
    w, h = 1.24, 2.10
    for i in range(5):
        box(s, (w / 5 - .012, .06, h - rnd(0, .02)), (w / 5 * (i + .5), 0, h / 2 + .03), PLANK if i % 2 else LOG)
    for z in (.38, 1.72):
        for y in (-.045, .045):
            box(s, (w - .06, .035, .15), (w / 2, y, z), PLANK_D)
        for x in (.14, .62, 1.10):
            box(s, (.035, .14, .035), (x, 0, z), IRON, bevel=.004)
    beam(s, (.10, -.045, .46), (w - .10, -.045, 1.64), .035, PLANK_D, .13)
    for y in (-.09, .09):
        box(s, (.05, .05, .20), (w - .13, y, 1.05), IRON, bevel=.008)
    return s


def floor():
    s = Shape()
    n = 9
    for i in range(n):
        w = G / n
        box(s, (w - .012, G - rnd(0, .02), .07), (-H + w * (i + .5), 0, -.035 + rnd(-.004, .004)), random.choice([PLANK, PLANK, "6E583F", "846C50"]), bevel=.008)
    for y in (-H + .14, 0, H - .14):
        log(s, (-H + .01, y, -.155), (H - .01, y, -.155), .088, 8)
    return s


def legs():
    s = Shape()
    for x in (-H + .16, H - .16):
        for y in (-H + .16, H - .16):
            log(s, (x, y, -2.1), (x, y, -.20), .125, 8, c="57452F")
    return s


def stairs():
    """Climbs from -Y at the ground to +Y at the next floor."""
    s = Shape()
    for x in (-H + .16, H - .16):
        log(s, (x, -H + .10, .02), (x, H - .02, G - .16), .10, 8, c="57452F")
    n = 10
    for i in range(n):
        z = G * (i + 1) / n
        box(s, (G - .12, .30, .07), (rnd(-.01, .01), -H + G * (i + .5) / n, z - .035), random.choice([PLANK, "6E583F"]))
    for x in (-H + .16, H - .16):
        log(s, (x, H - .16, 0), (x, H - .16, G - .20), .09, 8)
    return s


def roof():
    """Low edge at -Y on z = 0, high edge at +Y one storey up."""
    s = Shape()
    d = Vector((0, 1, 1)).normalized()
    up = Vector((0, -1, 1)).normalized()
    for x in (-H + .14, 0, H - .14):
        a = Vector((x, -H, 0)) - d * .18
        log(s, a, Vector((x, H, G)) + d * .02, .075, 8, c="57452F")
    L = G * math.sqrt(2)
    n = 11
    for i in range(n):
        for k in range(5):
            w = G / 5
            at = Vector((0, -H, 0)) + d * (L * (i + .5) / n - .06) + up * (.115 + rnd(0, .012)) + Vector((-H + w * (k + .5 + (.5 if i % 2 else 0) * .3) - .03, 0, 0))
            box(s, (w - .010, L / n * 1.45, .030), at, random.choice(["4F4335", "5B4D3C", "443A2E", "625443"]), (math.radians(45) - .07, 0, rnd(-.015, .015)), .006)
    return s


def gable():
    """Fills the end under a roof: rises towards +X."""
    s = Shape()
    for i in range(8):
        z = R + i * 2 * R
        x0 = -H + (z + R * .3)
        if x0 < H - .12:
            log(s, (x0, 0, z), (H, 0, z), R * 1.03)
            if x0 + .34 < H:
                box(s, (H - x0 - .34, .09, .07), ((H + x0 + .34) / 2, 0, z + R), "4A3D2E", bevel=.004)
    log(s, (H, 0, 0), (H, 0, G - .06), R * 1.08, 10, c="57452F")
    log(s, (-H + .02, 0, .02), (H, 0, G), .085, 8, c="57452F")
    return s


def pillar():
    s = Shape()
    log(s, (0, 0, 0), (0, 0, G), .175, 12, c="5D4937")
    for z in (.16, G - .16):
        lash(s, (0, 0, z), .185)
    return s


def palisade():
    s = Shape()
    n = 7
    w = G / n
    for i in range(n):
        x = -H + w * (i + .5)
        log(s, (x, rnd(-.02, .02), -.7), (x + rnd(-.03, .03), 0, 2.75 + rnd(-.12, .16)), w * .52, 9, tip=.42)
    for z in (.65, 1.85):
        log(s, (-H, .235, z), (H, .235, z), .075, 8, c="57452F")
        for i in (0, 3, 6):
            lash(s, (-H + w * (i + .5), .10, z), w * .60, 'z', .13)
    return s


def spikes():
    s = Shape()
    log(s, (-H + .05, 0, .34), (H - .05, 0, .34), .10, 9, c="57452F")
    for i in range(7):
        x = -H + .22 + i * (G - .44) / 6
        log(s, (x, .55, -.12), (x + rnd(-.05, .05), -.72, 1.05 + rnd(-.06, .08)), .062, 7, tip=.26)
        log(s, (x + .11, -.42, -.12), (x + .11 + rnd(-.04, .04), .42, .92), .050, 7, tip=.22)
    for x in (-.7, .1, .85):
        lash(s, (x, 0, .34), .125, 'x', .12)
    return s


def chest():
    s = Shape()
    w, d, h = 1.30, .74, .62
    for i in range(4):
        for y in (-d / 2, d / 2):
            log(s, (-w / 2, y, .08 + i * .15), (w / 2, y, .08 + i * .15), .078, 8)
        for x in (-w / 2 + .10, w / 2 - .10):
            log(s, (x, -d / 2 - .04, .08 + i * .15), (x, d / 2 + .04, .08 + i * .15), .068, 8)
    box(s, (w - .1, d - .1, .06), (0, 0, .06), PLANK_D)
    for i in range(5):
        box(s, (w + .10, (d + .18) / 5 - .01, .06), (0, -(d + .18) / 2 + (d + .18) / 5 * (i + .5), h + .10), PLANK)
    for x in (-.42, .42):
        box(s, (.08, d + .22, .025), (x, 0, h + .14), IRON, bevel=.004)
        box(s, (.08, .025, .20), (x, -d / 2 - .115, h + .03), IRON, bevel=.004)
    box(s, (.12, .04, .14), (0, -d / 2 - .12, h + .03), IRON, bevel=.006)
    return s


def campfire():
    s = Shape()
    for k in range(9):
        a = k * math.tau / 9
        bi.boulder(s, (.56 * math.cos(a), .56 * math.sin(a), .07), rnd(.13, .17), .75, False, 6, 2)
    for k in range(5):
        a = k * math.tau / 5 + .3
        log(s, (.40 * math.cos(a), .40 * math.sin(a), .05), (-.04 * math.cos(a), -.04 * math.sin(a), .40), .055, 7, c="2B231C")
    box(s, (.62, .62, .03), (0, 0, .02), "211C18")
    return s


def mallet():
    """The builder's hammer. Haft up +Z, origin in the fist, like the other tools."""
    s = Shape()
    log(s, (0, 0, -.14), (0, 0, .29), .0165, 10, c="6B4A30")
    log(s, (0, -.080, .27), (0, .080, .27), .037, 12, c="7A6348")
    for y in (-.056, .056):
        lash(s, (0, y, .27), .039, 'y', .018)
    lash(s, (0, 0, 0), .0185, 'z', .09)
    return s


MODELS = [(f.__name__, f) for f in (floor, legs, wall, window, doorway, door, gable, roof, stairs, pillar, palisade, spikes, chest, campfire, mallet)]


KEPT = []


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(bi.OUT, exist_ok=True)
    for i, (name, fn) in enumerate(MODELS):
        random.seed(100 + i)
        o = fn().build("body")
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        if name in KEPT:
            bpy.ops.export_scene.gltf(filepath=os.path.join(bi.OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE')
            surfaces.finish(os.path.join(bi.OUT, name + ".glb"), "structures")
        print("BUILT %-10s %5d tris" % (name, sum(len(p.vertices) - 2 for p in o.data.polygons)))
        o.name = name
        o.location = (i % 5 * 3.6, i // 5 * 5, 0)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "structures.blend"))
    print("DONE")


HERE = os.path.dirname(os.path.abspath(__file__))
main()
