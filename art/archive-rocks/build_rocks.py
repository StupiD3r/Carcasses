"""Builds the rocks, gold ore, bushes and small ground plants.

Run:  blender --background --factory-startup --python build_rocks.py -- <glb output folder>
Writes rocks.blend and preview_rocks.png next to this file, and one .glb per model. The ones these took
over from are kept in rocks.blend, in the hidden collection "_Backup" (taken from island.blend).

The game sizes rocks by their width, and gives them a box four fifths as wide to bump into, so they
should fill their outline. The berries on a bush are a second object, "berries", hidden once picked.
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_landmarks as L
import build_trees as T
from build_island import Shape, col, mix, rnd, OUT, HERE, MOSS, LEAF, LEAF_D, LEAF_L

STONE, STONE_D, STONE_L, WARM = "72706A", "45443F", "8C8981", "7A6F62"
ORE, ORE_D, GOLD, GOLD_D = "5C5650", "35322F", "D9A93A", "9A6E1E"
HEATH, HEATH_D, HEATH_L, TWIG = "6B6A42", "37381F", "8F8455", "5A4634"
UP = Vector((0, 0, 1))


# --- Stone -----------------------------------------------------------------

def hewn(size, cuts, up=.0, flat_top=0.0):
    """A block broken along flat planes. Returns a bmesh about the origin."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.4)
    dirs = []
    for i in range(cuts):  # spread evenly, then jostled
        z = 1 - 2 * (i + .5) / cuts
        a = i * 2.39996 + rnd(-.45, .45)
        q = math.sqrt(1 - z * z)
        dirs.append((Vector((math.cos(a) * q, math.sin(a) * q, z + up)).normalized(), rnd(.80, 1.0)))
    if flat_top:
        dirs.append((Vector((rnd(-.12, .12), rnd(-.12, .12), 1)).normalized(), flat_top))
    for d, far in dirs:
        cut = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=d * far, plane_no=d, clear_outer=True)
        edges = [e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if len(edges) > 2:
            bmesh.ops.contextual_create(bm, geom=edges)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=.05)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return bm


def rock_paint(c0, c1, c2, moss, ground=0.0, bands=0.0):
    """Lighter on top, dirtier low down, moss where rain settles, and layers if `bands`."""
    base, dark, light, green = col(c0), col(c1), col(c2), col(MOSS)
    off = Vector((rnd(0, 50), rnd(0, 50), rnd(0, 50)))
    tone = rnd(.93, 1.06)
    face = {}

    def paint(p, n):
        key = tuple(round(x, 2) for x in n)
        k = face.setdefault(key, rnd(-.12, .12))  # each face its own shade
        k2 = noise.noise(p * 1.7 + off)
        c = mix(dark, base, .62 + .42 * n.z + k + .3 * k2)
        c = mix(c, light, max(0, n.z - .3) * .55 + max(0, k) * 1.5)
        if bands and abs(n.z) < .6:
            c = c * (1 - bands * max(0, math.sin(p.z * 21 + 2 * k2)))
        if moss:
            c = mix(c, green, moss * ((n.z - .35) * 1.7 + .9 * k2 + .25 * n.y))
        return c * tone * (.62 + .38 * min(1, max(0, (p.z - ground) / .28)))
    return paint


def block(s, at, size, cuts=13, turn=0.0, tilt=(0, 0), paint=None, mat="solid", fine=True, up=.0, flat_top=0.0, halves=None):
    bm = hewn(size, cuts, up, flat_top)
    if halves:  # keep one side of a split
        side, gap = halves
        cut = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(side * gap, 0, 0), plane_no=(-side, .18 * side, .12 * side), clear_outer=True)
        bmesh.ops.contextual_create(bm, geom=[e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if fine:  # more corners, so there's somewhere to put the colour
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        long = [e for e in bm.edges if e.calc_length() > .42]
        bmesh.ops.subdivide_edges(bm, edges=long, cuts=1)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
    m = Matrix.Translation(at) @ Matrix.Rotation(turn, 4, 'Z') @ Matrix.Rotation(tilt[0], 4, 'X') @ Matrix.Rotation(tilt[1], 4, 'Y')
    s.bmesh(bm, paint or rock_paint(STONE, STONE_D, STONE_L, 0), mat, m, 8)


def rubble(s, count, r, small, big, moss=.5, c=STONE, start=0.0, sweep=math.tau):
    for i in range(count):
        a = start + sweep * (i + rnd(.1, .9)) / count
        k = rnd(small, big)
        block(s, (math.cos(a) * r[0], math.sin(a) * r[1], k * .25), (k * rnd(.9, 1.25), k, k * rnd(.6, .85)), 9, rnd(0, 6), (rnd(-.2, .2), rnd(-.2, .2)),
            rock_paint(c, STONE_D, STONE_L, moss), fine=False)


def rock_a():
    """A big mossy boulder, half sunk."""
    random.seed(91)
    s = Shape()
    block(s, (0, 0, .42), (1.02, .92, .80), 17, .3, (.06, -.05), rock_paint(STONE, STONE_D, STONE_L, 1.0))
    rubble(s, 5, (1.0, .92), .16, .30, .8, start=-.6, sweep=3.6)
    return [s.build("rock")]


def rock_b():
    """One that frost has split in two."""
    random.seed(92)
    s = Shape()
    for side, tilt in ((-1, -.05), (1, .15)):
        random.seed(921)  # the same block both times
        block(s, (side * .11, side * .03, .42), (1.12, .84, .88), 17, 0, (0, tilt), rock_paint(WARM, STONE_D, STONE_L, .7), halves=(side, .03))
    random.seed(922)
    for i in range(4):  # chips in the gap
        k = rnd(.07, .13)
        block(s, (rnd(-.06, .10), -.66 + i * .40, .06), (k, k, k * .8), 8, rnd(0, 6), fine=False, paint=rock_paint(WARM, STONE_D, STONE_L, .3))
    rubble(s, 3, (1.12, .90), .15, .24, .5, WARM, 2.2, 2.4)
    return [s.build("rock")]


def rock_c():
    """Slabs lying in layers."""
    random.seed(93)
    s = Shape()
    z = -.06
    for i, (w, d, h, x, y) in enumerate(((1.12, .92, .24, 0, 0), (1.02, .86, .17, -.05, .06), (.88, .70, .22, .10, .02), (.60, .50, .14, -.02, .08))):
        block(s, (x, y, z + h), (w, d, h * 1.25), 13, .25 * i - .2, (rnd(-.04, .04), .07), rock_paint(WARM if i % 2 else STONE, STONE_D, STONE_L, .9 if i > 1 else .4, bands=.22), flat_top=.8)
        z += h * 1.75
    rubble(s, 3, (1.14, .94), .13, .22, .4, WARM, .4, 2.0)
    return [s.build("rock")]


def rock_d():
    """A leaning tooth of bare rock."""
    random.seed(94)
    s = Shape()
    block(s, (0, .05, .50), (.80, .70, 1.02), 16, .2, (.13, .16), rock_paint(STONE, STONE_D, STONE_L, .45, bands=.12), up=.12)
    block(s, (-.52, -.30, .22), (.46, .44, .52), 12, 1.0, (-.1, -.25), rock_paint(STONE, STONE_D, STONE_L, .7))
    rubble(s, 4, (.86, .78), .13, .24, .6, start=-1.0, sweep=2.8)
    return [s.build("rock")]


def rock_e():
    """A huddle of smaller boulders."""
    random.seed(95)
    s = Shape()
    for x, y, w, h, c in ((-.42, .10, .62, .62, STONE), (.48, .22, .54, .50, WARM), (.10, -.44, .48, .40, STONE), (.74, -.36, .26, .24, STONE)):
        block(s, (x, y, h * .32), (w, w * .9, h * 1.18), 14, rnd(0, 6), (rnd(-.12, .12), rnd(-.12, .12)), rock_paint(c, STONE_D, STONE_L, .95))
    rubble(s, 3, (.98, .74), .10, .17, .6, start=2.4, sweep=2.2)
    return [s.build("rock")]


def rock_f():
    """Low and broad, worn smooth on top and thick with moss."""
    random.seed(96)
    s = Shape()
    block(s, (0, 0, .24), (1.10, .86, .56), 18, 0, (.05, .09), rock_paint(STONE, STONE_D, STONE_L, 1.35), flat_top=.86)
    block(s, (.62, .52, .16), (.40, .36, .34), 12, .7, (0, -.1), rock_paint(WARM, STONE_D, STONE_L, .9))
    rubble(s, 3, (1.08, .84), .12, .22, .9, start=3.2, sweep=2.4)
    return [s.build("rock")]


def nugget(s, at, r, d):
    """A lump of gold standing out of the stone along d."""
    bm = hewn((r, r, r * 1.25), 7)
    a, b = col(GOLD), col(GOLD_D)
    k = rnd(.88, 1.08)
    s.bmesh(bm, lambda p, n: mix(b, a, .60 + .5 * n.z) * k, "gold", Matrix.Translation(at) @ Vector(d).to_track_quat('Z', 'Y').to_matrix().to_4x4() @ Matrix.Rotation(rnd(0, 6), 4, 'Z'), 8)


def ore(seed, size, veins, extra):
    """Dark rock with gold running through it in seams."""
    random.seed(seed)
    s = Shape()
    at = Vector((0, 0, size[2] * .52))
    bm = hewn(size, 16)
    planes = [(f.normal.copy(), f.calc_center_median().copy()) for f in bm.faces]
    bm.free()
    paint = rock_paint(ORE, ORE_D, STONE, .12)
    random.seed(seed)  # the same rock again
    block(s, at, size, 16, 0, (0, 0), paint)

    def surface(d):  # how far out the rock goes that way
        return min((c.dot(n) / d.dot(n) for n, c in planes if d.dot(n) > .05), default=1)
    gold = col(GOLD)
    for axis, a0, a1, count in veins:
        axis = Vector(axis).normalized()
        u = axis.orthogonal().normalized()
        v = axis.cross(u)
        pts = []
        for i in range(count * 6 + 1):
            a = a0 + (a1 - a0) * i / (count * 6)
            d = (u * math.cos(a) + v * math.sin(a) + axis * .10 * math.sin(a * 5)).normalized()
            pts.append((d, at + d * surface(d)))
        wide = [rnd(.016, .040) for _ in pts]
        for i, ((d0, p0), (d1, p1)) in enumerate(zip(pts, pts[1:])):   # the seam itself, a low ridge
            if min(p0.z, p1.z) < .02:
                continue
            side = (p1 - p0).cross(d0).normalized()
            tone = gold * rnd(.70, .92)
            r0, r1 = p0 + d0 * .035, p1 + d1 * .035
            for sg in (-1, 1):
                e0, e1 = p0 + side * sg * wide[i] - d0 * .01, p1 + side * sg * wide[i + 1] - d1 * .01
                T.flat(s, [r0, r1, e1, e0], tone, "gold", d0 + d1 + side * sg)
        for i in range(count):
            d, p = pts[i * 6 + 2]
            if p.z > .06:
                nugget(s, p, rnd(.06, .115), (d + Vector((rnd(-.4, .4), rnd(-.4, .4), rnd(-.1, .4)))).normalized())
    for i in range(extra):
        a = rnd(0, 6.28)
        k = rnd(.10, .20)
        block(s, (math.cos(a) * size[0] * .98, math.sin(a) * size[1] * .98, k * .3), (k * 1.2, k, k * .8), 9, rnd(0, 6), fine=False, paint=rock_paint(ORE, ORE_D, STONE, .1))
        if i % 2 == 0:
            nugget(s, (math.cos(a) * size[0] * .98, math.sin(a) * size[1] * .98, k * .95), .05, UP)
    return [s.build("rock")]


def pebbles():
    """A scatter of loose stones."""
    random.seed(97)
    s = Shape()
    for i in range(8):
        a, r = i * 2.4, .12 * math.sqrt(i) * 1.3
        k = rnd(.05, .13) if i else .15
        block(s, (math.cos(a) * r, math.sin(a) * r, k * .28), (k * rnd(1, 1.3), k, k * .7), 8, rnd(0, 6), fine=False, paint=rock_paint(WARM if i % 3 == 0 else STONE, STONE_D, STONE_L, .3))
    return [s.build("stones")]


# --- Plants ----------------------------------------------------------------

def bush():
    """Berry bush. The berries sit on the outside, where you can see them."""
    random.seed(98)
    noise.seed_set(98)
    s, b = Shape(), Shape()
    tints = (col(LEAF_D), col(LEAF) * .96, col(LEAF_L) * .92)
    lumps = (((-.05, .05, .56), .56), ((.46, .12, .40), .42), ((-.40, -.26, .38), .42), ((.12, -.44, .34), .38), ((-.22, .46, .34), .36))
    for i, (p, r) in enumerate(lumps):
        T.foliage(s, p, r, 24 if i == 0 else 17, -.05, 1.1, tints, .80, (.42, .62), .30, .40)
    for i in range(6):
        a = i * 1.05
        T.wood(s, [(math.cos(a) * .05, math.sin(a) * .05, -.05), (math.cos(a) * .30, math.sin(a) * .30, .38)], [.025, .012], TWIG, TWIG, 4, end=False)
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
