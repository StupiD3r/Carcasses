"""Plain pieces shared by the build scripts, in the game's axes: boxes, bars, rods, dishes and tin sheets.
fine.py has high-detail versions of these. Also the light and camera the preview pictures are taken with.
"""
import bpy, bmesh, math, random
from mathutils import Vector, Matrix, noise
import build_island as I
from build_island import col, mix, rnd, worn

STEEL, DARK, RUST, PALE = "5B5A55", "33343A", "7A3F30", "A39C8B"
OLIVE, OLIVE_L, CONCRETE, TIMBER, TIMBER_D = "4F553F", "666B4C", "77746B", "65503A", "4A3B2C"
ORANGE, GLASS, CABLE, LED = "B4562F", "1E2A2C", "26272B", "4F8A5A"


# --- Building blocks, in the game's axes -----------------------------------

def g(p):
    """Game (x, up, towards you) to Blender."""
    return Vector((p[0], -p[2], p[1]))


def rusty(c, amount=.5, scale=2.2):
    """Paint with rust breaking through."""
    base, rust = col(c), col("5A3524")
    off = Vector((rnd(0, 50), rnd(0, 50), rnd(0, 50)))
    k0 = rnd(.92, 1.06)
    return lambda p, n: mix(base, rust, (noise.noise(p * scale + off) + amount - .5) * 2) * k0 * (1 - .3 * max(0, 1 - max(p.z, 0) / .4))


def box(s, size, at, c, rot=(0, 0, 0), bevel=.012, paint=None):
    I.box(s, (size[0], size[2], size[1]), g(at), c, (rot[0], -rot[2], rot[1]), bevel, paint)


def plate(s, a, b, wide, w, t, c, paint=None):
    """A flat bar from a to b, `w` across in the direction `wide` and `t` thick."""
    a, b, u = g(a), g(b), g(wide)
    d = (b - a).normalized()
    u = (u - d * u.dot(d)).normalized()
    n = d.cross(u)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    m = Matrix((u * w, n * t, b - a)).transposed().to_4x4()
    s.bmesh(bm, paint or worn(c), "solid", Matrix.Translation((a + b) / 2) @ m, 20)


def rod(s, a, b, r, c, r2=None, n=8, caps=True, paint=None):
    a, b = g(a), g(b)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, segments=n, radius1=r, radius2=r if r2 is None else r2, depth=(b - a).length, cap_ends=caps)
    s.bmesh(bm, paint or worn(c), "solid", Matrix.Translation((a + b) / 2) @ (b - a).to_track_quat('Z', 'Y').to_matrix().to_4x4(), 50 if n > 5 else 20)


def pipe(s, pts, r, c, n=6):
    for a, b in zip(pts, pts[1:]):
        rod(s, a, b, r, c, n=n, caps=False)


def sag(a, b, drop, steps=5):
    a, b = Vector(a), Vector(b)
    return [a.lerp(b, i / steps) - Vector((0, drop * math.sin(math.pi * i / steps), 0)) for i in range(steps + 1)]


def lathe(s, prof, at, facing, paint, n=16, smooth=40):
    """Spin a profile of (radius, along) around the direction it faces."""
    bm = bmesh.new()
    rings = []
    for r, z in prof:
        rings.append([bm.verts.new((math.cos(math.tau * k / n) * r, math.sin(math.tau * k / n) * r, z)) for k in range(n)] if r > 0 else [bm.verts.new((0, 0, z))])
    for a, b in zip(rings, rings[1:]):
        for k in range(n):
            j = (k + 1) % n
            f = ([a[k], a[j], b[j], b[k]] if len(a) > 1 and len(b) > 1 else [a[0], b[j], b[k]] if len(a) == 1 else [a[k], a[j], b[0]])
            bm.faces.new(f)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    s.bmesh(bm, paint, "solid", Matrix.Translation(g(at)) @ g(facing).to_track_quat('Z', 'Y').to_matrix().to_4x4(), smooth)


def dish(s, r, at, facing, c=PALE, n=20, ribs=0):
    """A bowl with a rolled rim, a feed on three arms and, if big, ribs behind."""
    deep = r * .34
    curve = lambda k: deep * k * k
    prof = [(0, 0)] + [(r * k, curve(k)) for k in (.35, .7, 1)] + [(r * 1.03, deep + .01), (r * 1.03, deep - .05)] + [(r * k, curve(k) - .05) for k in (.7, .35)] + [(0, -.05)]
    lathe(s, prof, at, facing, rusty(c, .06, 1.4), n, 35)
    q = g(facing).to_track_quat('Z', 'Y')
    back = lambda v: (lambda b: (b.x, b.z, -b.y))(g(at) + q @ Vector(v))   # local to the bowl -> game
    focus = (0, 0, r * .85)
    for k in range(3):
        a = math.tau * k / 3 + .5
        rod(s, back((math.cos(a) * r * .92, math.sin(a) * r * .92, curve(.92))), back(focus), .012 + r * .008, STEEL, n=4, caps=False)
    rod(s, back((0, 0, r * .72)), back((0, 0, r * .95)), r * .09, DARK, r * .05, 8)
    for k in range(ribs):
        a = math.tau * k / ribs
        c_, s_ = math.cos(a), math.sin(a)
        for k0, k1 in ((.08, .5), (.5, .97)):
            plate(s, back((c_ * r * k0, s_ * r * k0, curve(k0) - .13)), back((c_ * r * k1, s_ * r * k1, curve(k1) - .13)), facing, .10, .03, STEEL)


def corrugated(s, wide, long, at, c, rot=(0, 0, 0), waves=12, amp=.03, paint=None):
    """Tin sheet lying flat, its ridges running along `long`."""
    paint = paint or rusty(c, .45, 1.1)
    r = Matrix.Rotation(rot[1], 4, 'Z') @ Matrix.Rotation(-rot[2], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X')
    bm = bmesh.new()
    rows = []
    for side in (0, -.02):
        for y in (-long / 2, 0, long / 2):
            rows.append([bm.verts.new((-wide / 2 + wide * i / (waves * 2), y, (amp if i % 2 else -amp) + side)) for i in range(waves * 2 + 1)])
    for lo, hi, up in ((0, 1, 1), (1, 2, 1), (3, 4, 0), (4, 5, 0), (3, 0, 1), (2, 5, 1)):
        for i in range(waves * 2):
            f = [rows[lo][i], rows[lo][i + 1], rows[hi][i + 1], rows[hi][i]]
            bm.faces.new(f if up else f[::-1])
    s.bmesh(bm, paint, "solid", Matrix.Translation(g(at)) @ r, 10)


def bolts(s, spots, r=.035, c=DARK, up=(0, 1, 0)):
    for p in spots:
        e = Vector(p) + Vector(up) * .05
        rod(s, p, e, r, c, n=6)


def cloth_label(s, at, wide, high, c, rot=(0, 0, 0)):
    box(s, (wide, high, .012), at, c, rot, 0)


# --- Pictures --------------------------------------------------------------

def studio():
    """Light, ground and a camera. Returns look(from, to, lens, size, file), which takes a picture."""
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 24
    sc.cycles.use_denoising = False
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
    bpy.context.scene.collection.objects.link(o)
    me = bpy.data.meshes.new("ground")
    me.from_pydata([(-60, -60, 0), (90, -60, 0), (90, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
    gm = bpy.data.materials.new("ground")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*col("6B7040"), 1)
    me.materials.append(gm)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("ground", me))
    c = bpy.data.cameras.new("c")
    cam = bpy.data.objects.new("c", c)
    bpy.context.scene.collection.objects.link(cam)
    sc.camera = cam
    def look(at, to, lens, size, name):
        cam.location = g(at)
        cam.rotation_euler = (g(to) - cam.location).to_track_quat('-Z', 'Y').to_euler()
        c.lens = lens
        sc.render.resolution_x, sc.render.resolution_y = size
        sc.render.filepath = name
        bpy.ops.render.render(write_still=True)
    return look
