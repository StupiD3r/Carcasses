"""Builds Carcasses' guns, first-person arms, grenade and ammo boxes.

Run:  blender --background --factory-startup --python build_guns.py -- <glb output folder>
Writes guns.blend and preview_guns.png next to this file, and one .glb per model.

Real-world metres. The barrel points along +Y in Blender (-Z, forward, in Godot) and the origin is
the top of the pistol grip. Moving parts are separate objects: "mag" and "slide" on the guns,
"arm_r" and "arm_l" in the arms files, each a skeleton with bones upper, fore, hand and a few for every
finger, resting as they grip. The arms use materials named sleeve and glove so the game
can tint them to match the chosen character.
"""
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix
import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import surfaces
import keen as k
from build_rocks import layers

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[sys.argv.index("--") + 1]

PALETTE = {  # colour, metallic, roughness
    "steel": ("3A3C40", .35, .45), "black": ("222326", .1, .6), "worn": ("5B5E63", .45, .4),
    "wood": ("65402A", 0, .55), "wood_d": ("4C3022", 0, .6), "tan": ("8C7B66", 0, .7), "tan_d": ("6E604F", 0, .75),
    "olive": ("5A5D43", 0, .75), "olive_d": ("42452F", 0, .8), "brass": ("B08A3E", .5, .35), "copper": ("8F5433", .4, .4),
    "card": ("7D6A4C", 0, .9), "slate": ("4B5662", 0, .85), "rust": ("74342B", 0, .8),
    "lens": ("2F4A5C", .2, .12), "bone": ("B0A587", 0, .7), "sleeve": ("5F5F48", 0, .9), "glove": ("26262A", 0, .8), "glove_d": ("37383C", 0, .7),
}
MATS = {}
current = None  # bmesh being filled
used = []
bones = []      # of the arm being built: [name, head, tail, parent, axis it bends about]
skin = {}       # which bones each point follows; "hand" if it isn't in here


def srgb(c): return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4


def material(name):
    if name not in MATS:
        m = bpy.data.materials.new(name)
        if name == "dot":
            col, metal, rough = (1, .05, .03), 0, .5
        else:
            h, metal, rough = PALETTE[name]
            col = [srgb(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)]
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*col, 1)
        b.inputs["Metallic"].default_value = metal
        b.inputs["Roughness"].default_value = rough
        if name == "dot":
            b.inputs["Emission Color"].default_value = (*col, 1)
            b.inputs["Emission Strength"].default_value = 4
        m.diffuse_color = (*col, 1)
        MATS[name] = m
    return MATS[name]


def begin():
    global current
    current = bmesh.new()
    used.clear()
    bones.clear()
    skin.clear()


def end(name):
    me = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(current, faces=current.faces)
    current.to_mesh(me)
    current.free()
    for n in used:
        me.materials.append(material(n))
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(32))
    ob = bpy.data.objects.new(name + "_mesh" if bones else name, me)
    bpy.context.collection.objects.link(ob)
    if bones:
        hang(ob, name)
    return ob


def hang(ob, name):
    """Hang a finished arm on its bones."""
    arm = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    for n, a, b, parent, axis in bones:
        e = arm.data.edit_bones.new(n)
        e.head, e.tail = a, b
        e.align_roll(axis)
    for n, a, b, parent, axis in bones:
        if parent:
            arm.data.edit_bones[n].parent = arm.data.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    for b in bones:
        if b[0] not in ob.vertex_groups:
            ob.vertex_groups.new(name=b[0])
    ob.parent = arm
    ob.modifiers.new("Armature", 'ARMATURE').object = arm


def pick(obs):
    """Select finished objects for export, with their skeletons."""
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs:
        o.select_set(True)
        if o.parent:
            o.parent.select_set(True)


def file_away(name, obs, at):
    """Name exported objects after their model and lay them out in the .blend."""
    for o in obs:
        top = o.parent or o
        if o.parent:
            o.name = name + "_" + o.name.split(".")[0]
        top.name = name + "_" + top.name.split(".")[0]
        top.location += Vector(at)


def add(bm, mat, xf=Matrix(), weights=None):
    """Merge a finished part into the current object. `weights`: bones to follow, for each point."""
    n0 = len(current.verts)
    for i, w in enumerate(weights or ()):
        skin[n0 + i] = w
    if mat not in used:
        used.append(mat)
    idx = used.index(mat)
    bm.transform(xf)
    me = bpy.data.meshes.new("tmp")
    for f in bm.faces:
        f.material_index = idx
    bm.to_mesh(me)
    bm.free()
    current.from_mesh(me)
    bpy.data.meshes.remove(me)


def turn(rx=0, ry=0, rz=0):
    return (Matrix.Rotation(math.radians(rz), 4, 'Z') @ Matrix.Rotation(math.radians(ry), 4, 'Y')
            @ Matrix.Rotation(math.radians(rx), 4, 'X'))


def box(x, y, z, mat, bevel=.002, rot=(0, 0, 0)):
    """Box from (min, max) ranges on each axis, rotated about its own centre."""
    size = Vector((x[1] - x[0], y[1] - y[0], z[1] - z[0]))
    mid = Vector(((x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * size.x, v.co.y * size.y, v.co.z * size.z))
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, min(size) * .45), segments=2, affect='EDGES', profile=.6)
    add(bm, mat, Matrix.Translation(mid) @ turn(*rot))


def rod(a, b, ra, rb, mat, n=14):
    a, b = Vector(a), Vector(b)
    d = b - a
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=ra, radius2=rb, depth=d.length)
    add(bm, mat, Matrix.Translation((a + b) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4())


def ball(p, r, mat, scale=(1, 1, 1), n=2):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=n, radius=r)
    add(bm, mat, Matrix.Translation(p) @ Matrix.Diagonal((*scale, 1)))


def side(profile, half, mat, bevel=.003, x=0):
    """Extrude a side-view outline of (y, z) points across the gun's width."""
    bm = bmesh.new()
    a = [bm.verts.new((x - half, y, z)) for y, z in profile]
    b = [bm.verts.new((x + half, y, z)) for y, z in profile]
    bm.faces.new(a)
    bm.faces.new(b[::-1])
    for i in range(len(profile)):
        j = (i + 1) % len(profile)
        bm.faces.new((a[i], b[i], b[j], a[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=2, affect='EDGES', profile=.6, clamp_overlap=True)
    add(bm, mat)


def curve_mag(y, z, depth, length, bend, half, mat, n=6):
    """A magazine that sweeps forward as it goes down."""
    front, back = [], []
    for i in range(n + 1):
        t = i / n
        a = math.radians(bend * t)
        c = Vector((y + math.sin(a) * length * t * .55, z - length * t * math.cos(a * .5)))
        d = Vector((math.cos(a), math.sin(a))) * depth / 2
        front.append(tuple(c + d))
        back.append(tuple(c - d))
    side(front + back[::-1], half, mat, .003)
    for i in range(1, n):  # pressed ribs
        a, b = Vector(front[i]), Vector(back[i])
        rod((half - .0005, *(a * .85 + b * .15)), (half - .0005, *(a * .15 + b * .85)), .0018, .0018, mat, 6)
        rod((-half + .0005, *(a * .85 + b * .15)), (-half + .0005, *(a * .15 + b * .85)), .0018, .0018, mat, 6)


def trigger_group(y0, y1, z, mat="black"):
    box((-.004, .004), (y0, y1), (z - .034, z - .030), mat, .001)
    box((-.004, .004), (y1 - .004, y1), (z - .033, z), mat, .001)
    side([(y0 + .022, z), (y0 + .030, z), (y0 + .034, z - .022), (y0 + .029, z - .022)], .003, "worn", .001)


def grip(mat, z=0.0, h=.095, back=.034, half=.0145):
    side([(-.046, z), (.006, z), (.000, z - .030), (-.014 - back * .45, z - h), (-.052 - back * .55, z - h + .008), (-.044, z - .025)], half, mat, .005)


# --- High detail: shared parts -----------------------------------------------

def screw(y, z, x, s, r=.0034, mat="worn", cut=20):
    """A slotted screw head on one side."""
    a = Vector((math.cos(math.radians(cut)), math.sin(math.radians(cut)))) * r
    k.plate(k.disc((y, z), r), .0012, mat, .0006, x * s, [(k.slot((y - a[0], z - a[1]), (y + a[0], z + a[1]), r * .16), .0008, s, .0003)], step=.0005)


def pin(y, z, x, s, r=.0026, mat="steel"):
    k.plate(k.disc((y, z), r), .0008, mat, .0005, x * s, [(k.disc((y, z), r * .45), .0004, s, .0005)], step=.0005)


def strap(pts, wide, thick, mat, smooth_=True, sq=5):
    """A flat strip bent along (y, z) points, `wide` across the gun."""
    line = k.bend([(0, *q) for q in pts], .001) if smooth_ else np.array([(0, *q) for q in pts], float)
    way = np.gradient(line, axis=0)
    k.sweep(line, 1, mat, 28, np.cross(way, (1, 0, 0)), flat=(wide / 2, thick / 2, sq))


def across(y):
    """For things drawn as seen from behind: their outline's (x, z), set at y."""
    return Matrix.Translation((0, y, 0)) @ k.turn(rz=-90)


def upon(z):
    """For things drawn as seen from above: their outline's (y, x), set at height z."""
    return Matrix(((0, 0, 1, 0), (0, 1, 0, 0), (-1, 0, 0, z), (0, 0, 0, 1)))


def checks(area, size=.0025, high=.0006):
    """Cut chequering inside an outline."""
    def f(p, side):
        u, v = (p[:, 0] + p[:, 1]) * .7071 / size, (p[:, 0] - p[:, 1]) * .7071 / size
        d = np.minimum(np.abs(u - np.round(u)), np.abs(v - np.round(v))) * 2
        return -high * (1 - k.ease(d / .55)) * k.ease(-area(p) / .0012)
    return f


def stipple(area, size=700, high=.0005, seed=5):
    def f(p, side):
        return high * layers(np.column_stack([p * size, np.full(len(p), side * 3.0)]), seed, 1) * k.ease(-area(p) / .002)
    return f


def grained(seed, along=(1, 0)):
    """Wood: fine streaks and a few scratches."""
    a = np.array(along, float)
    def tone(p, side):
        u, v = p @ a, p @ np.array((-a[1], a[0]))
        w = layers(np.column_stack([u * 7, v * 160 + 2 * np.sin(u * 22), np.full(len(p), seed + side)]), seed, 2)
        return 1 - .30 * np.clip(w, -.4, 1)
    return tone


def dents(seed, high=.0003, size=60):
    return lambda p, side: -high * np.clip(layers(np.column_stack([p * size, np.full(len(p), side * 5.0)]), seed, 2) - .25, 0, 1) * 2


def bore(y, z, r, mat="black", x=0):
    k.turned([(0, r), (.0004, r * .98)], (x, y, z), (0, 1, 0), mat, wear=0, tone=lambda w, h: np.full(w.shape, .18))


def magazine(y, z, depth, length, bend, half, mat, style, wanted, name="mag"):
    """Sweeps forward as it goes down. style: "ribs" pressed steel, or "waffle" moulded."""
    k.begin()
    n = 40
    mid, way = [], []
    for i in range(n + 1):
        t = i / n
        a = math.radians(bend * t)
        mid.append((y + math.sin(a) * length * t * .55, z - length * t * math.cos(a * .5)))
        way.append((math.cos(a), math.sin(a)))
    mid, way = np.array(mid), np.array(way)
    def lane(v, a=0, b=n): return [tuple(q) for q in (mid + way * v * depth)[a:b + 1]]
    def run(v, r, a, b): return k.many([k.slot(p, q, r) for p, q in zip(lane(v, a, b)[::3], lane(v, a, b)[3::3])])
    marks = []
    if style == "ribs":
        for v in (-.27, -.02, .23):
            marks.append((run(v, .0042, 5, 35), -.0011, 0, .0022))
        for i in (6, 13):
            marks.append((k.slot(lane(-.36)[i], lane(.36)[i], .0016), -.0007, 0, .0012))
    else:
        for i in range(8, 37, 4):
            for v in (-.30, -.10, .10, .30):
                marks.append((k.slot(lane(v - .055)[i], lane(v + .055)[i], .0021), -.0010, 0, .0008))
        marks.append((run(-.44, .0010, 3, 36), .0006, 0))
    marks.append((run(.43, .0011, 3, 36), .0007, 0))
    side_ = k.poly(lane(.5) + lane(-.5)[::-1], .003)
    k.plate(side_, half, mat, .0030, 0, marks, dents(4, .0002), step=.0007)
    end_ = lane(.56, n - 3) + lane(-.55, n - 3)[::-1]
    k.plate(k.poly(end_, .0016), half + .0016, mat, .0012)
    top = mid[0]
    for s in (-1, 1):       # feed lips, with a round lying between them
        k.block((s * half * .72 - .0016, s * half * .72 + .0016), (top[0] - depth * .46, top[0] + depth * .1), (top[1] - .004, top[1] + .0035), mat, .0010)
    a = top[0] - depth * .44
    k.turned([(0, .0048), (.0012, .0048), (.0016, .0040), (.0024, .0040), (.0030, .0050), (depth * .56, .0048), (depth * .62, .0034), (depth * .70, .0033)], (0, a, top[1] - .0006), (0, 1, .03), "brass")
    k.turned([(0, .0031), (depth * .08, .0028), (depth * .16, .0016), (depth * .19, .0005)], (0, a + depth * .70, top[1] + .0006), (0, 1, .03), "copper")
    return shut(name, wanted)


def shut(name, wanted, **more):
    ob = k.close(name + "_mesh" if bones else name, wanted, PALETTE, **more)
    if bones:
        hang(ob, name)
    return ob


# --- Guns ------------------------------------------------------------------

def ak():
    k.begin()
    P, box_ = k.poly, k.block
    # Receiver: a folded steel box, riveted.
    side_ = P([(-.045, .000), (.215, .000), (.215, .056), (-.045, .052)], .002)
    marks = [(k.slot((.112, .017), (.150, .021), .0085), .0012, 0, .0030), (k.rect((.066, .152), (.050, .070), .002), .0050, 1),
             (k.slot((-.040, .0065), (.095, .0065), .0010), .0005, 0), (k.slot((.170, .0065), (.210, .0065), .0010), .0005, 0),
             (k.rect((.176, .213), (.010, .052), .002), -.0007, 0), (k.rect((-.043, -.018), (.008, .046), .002), -.0006, 0)]
    k.plate(side_, .0165, "steel", .0020, 0, marks, dents(2))
    for s in (-1, 1):
        for y, z in ((.184, .018), (.184, .040), (.204, .018), (.204, .040), (-.036, .016), (-.036, .036), (-.024, .026), (.052, .012), (.070, .012), (.160, .010)):
            k.lump((s * .0166, y, z), .0032, "steel", (.45, 1, 1))
        pin(.018, .020, .0170, s, .0032), pin(.040, .020, .0170, s, .0028)
    # Dust cover, its ribs pressed out of the same sheet.
    top = P([(-.045, .050), (.185, .050), (.180, .070), (.150, .076), (-.030, .072), (-.045, .062)], .004)
    ribs = k.many([k.rect((.010 + i * .034, .016 + i * .034), (.052, .0777), .0025) for i in range(4)])
    k.plate(top | ribs, .0150, "black", .0105, 0, [(k.rect((.066, .152), (.044, .0645), .002), .0075, 1)] + [(k.rect((.0095 + i * .034, .0165 + i * .034), (.053, .090), .002), -.0009, 0, .0014) for i in range(4)], dents(3), wear=.8)
    box_((-.0045, .0045), (-.0485, -.043), (.052, .062), "worn", .0012)                       # its catch
    # Bolt carrier in the port, with the handle.
    k.turned([(0, .0072), (.030, .0072), (.031, .0062), (.035, .0062), (.036, .0072), (.079, .0072)], (.0052, .069, .0565), (0, 1, 0), "worn")
    k.sweep(k.bend([(.008, .138, .0565), (.018, .139, .0567), (.027, .1405, .0575)]), np.interp(np.linspace(0, 1, len(k.bend([(.008, .138, .0565), (.018, .139, .0567), (.027, .1405, .0575)]))), (0, 1), (.0050, .0038)), "worn", 24)
    k.turned([(0, .0030), (.003, .0046), (.008, .0058), (.012, .0056), (.0145, .0036)], (.0245, .1400, .0572), (1, .06, .08), "worn")
    # Selector lever.
    lever = k.disc((.014, .036), .0065) | P([(.012, .0305), (.070, .0345), (.126, .0405), (.127, .0455), (.070, .0425), (.012, .0425)], .002)
    k.plate(lever, .0011, "worn", .0007, .0182, [(k.slot((.034, .0385), (.110, .0420), .0010), -.0007, 1, .0008), (k.disc((.014, .036), .0032), -.0010, 1)])
    box_((.0180, .0225), (.112, .121), (.0392, .0420), "worn", .0009, (6, 0, 0))
    # Stock.
    stock = P([(-.045, .004), (-.045, .050), (-.110, .044), (-.285, .034), (-.292, -.082), (-.270, -.086), (-.115, -.004)], .012)
    k.plate(stock, lambda p: .0140 + .0030 * k.ease((-.06 - p[:, 0]) / .16), "wood", .0135, 0,
            [(k.slot((-.060, .030), (-.105, .029), .0018), .0010, 0, .0014), (k.disc((-.215, -.022), .0055), .0016, 0, .0016)], dents(7, .0004, 40), tone=grained(9, (.985, .17)))
    for s in (-1, 1):
        screw(-.215, -.022, .0152, s, .0040, "worn", 50)
    k.plate(P([(-.300, .0365), (-.2895, .0365), (-.2795, -.0845), (-.2905, -.0870)], .003), .0172, "steel", .0030, 0, [(k.slot((-.294, .018), (-.2885, -.060), .0008), .0005, 0)])
    k.plate(P([(-.047, .046), (-.047, .0525), (-.092, .0478), (-.092, .0440)], .001), .0062, "steel", .0010)          # tang
    loop = k.bend([(-.0085, -.205, -.052), (-.0085, -.209, -.063), (0, -.211, -.066), (.0085, -.209, -.063), (.0085, -.205, -.052)], .001)
    k.sweep(loop, .0014, "steel", 14)
    # Grip.
    g_ = P([(-.046, .002), (.006, .002), (.000, -.030), (-.0293, -.095), (-.0707, -.087), (-.044, -.025)], .008)
    k.plate(g_, lambda p: .0125 + .0022 * k.ease(-p[:, 1] / .06), "wood_d", .0110, 0, [], checks(P([(-.036, -.018), (-.008, -.018), (-.016, -.045), (-.036, -.082), (-.058, -.078)], .004)), tone=grained(4, (.4, .92)), step=.0006)
    # Trigger, its guard and the magazine catch.
    strap([(.000, -.0010), (.0045, -.022), (.011, -.0310), (.024, -.0325), (.052, -.0320), (.0635, -.029), (.0660, -.018), (.0660, .001)], .0110, .0018, "black")
    k.plate(P([(.026, .003), (.034, .003), (.0365, -.010), (.0400, -.021), (.0365, -.0235), (.0310, -.012)], .003), .0032, "worn", .0014)
    k.plate(P([(.0675, .002), (.080, .002), (.079, -.012), (.0765, -.024), (.0690, -.026), (.0700, -.012)], .003), .0055, "black", .0014, 0, [(k.slot((.0690, -.0205 + i * .0035), (.078, -.0195 + i * .0035), .0007), .0006, 0) for i in range(3)])
    # Handguards.
    low = P([(.215, .004), (.215, .054), (.385, .050), (.385, .012), (.330, .004)], .006)
    k.plate(low, .0215, "wood", .0125, 0, [(k.slot((.232, .032), (.368, .031), .0042), .0026, 0, .0040)], dents(12, .0004, 40), tone=grained(21))
    k.plate(P([(.222, .0550), (.222, .090), (.360, .086), (.360, .0525)], .006), .0150, "wood", .0125, 0, [(k.slot((.236, .0735), (.346, .0725), .0018), .0010, 0, .0014)], tone=grained(33))
    k.plate(P([(.384, .008), (.396, .010), (.396, .053), (.384, .056)], .002), .0228, "steel", .0050, 0, [(k.rect((.387, .393), (.010, .054), .001), .0006, 0)])
    k.plate(P([(.356, .061), (.364, .061), (.364, .087), (.356, .0885)], .001), .0154, "steel", .0110)
    for s in (-1, 1):
        k.turned([(0, .0036), (.0022, .0036), (.0028, .0028)], (s * .0222, .390, .044), (s, 0, 0), "worn")
    # Barrel, gas tube and block.
    k.turned([(0, .0105), (.196, .0105), (.200, .0088), (.232, .0086), (.440, .0078)], (0, .20, .033), (0, 1, 0), "steel")
    holes = lambda w, h: -.0030 * k.ease(1.6 - np.minimum(np.hypot((w - .070) / .0022, (np.mod(h + math.pi / 4, math.pi / 2) - math.pi / 4) * .0085 / .0022), np.hypot((w - .082) / .0022, (np.mod(h, math.pi / 2) - math.pi / 4) * .0085 / .0022)))
    k.turned([(0, .0092), (.012, .0092), (.013, .0083), (.055, .0083), (.056, .0090), (.094, .0090), (.095, .0083), (.100, .0083)], (0, .355, .073), (0, 1, 0), "steel", holes)
    k.plate(P([(.438, .020), (.472, .020), (.474, .046), (.468, .064), (.456, .0845), (.434, .0845), (.436, .060)], .004), .0100, "steel", .0055, 0, [(k.disc((.455, .033), .0040), -.0006, 0), (k.slot((.444, .070), (.456, .070), .0009), .0006, 0)])
    pin(.462, .046, .0100, 1), pin(.462, .046, .0100, -1)
    k.plate(P([(.476, .012), (.506, .012), (.506, .026), (.476, .026)], .002), .0050, "steel", .0012, 0, [(k.rect((.480, .502), (.010, .0155), .001), .0014, 0)])
    k.turned([(0, .0022), (.236, .0022), (.238, .0030), (.246, .0030), (.248, .0018)], (0, .392, .0150), (0, 1, .008), "worn")   # cleaning rod
    # Front sight: a post between ears.
    k.turned([(0, .0118), (.036, .0118)], (0, .571, .033), (0, 1, 0), "steel")
    k.plate(P([(.572, .024), (.606, .024), (.603, .056), (.597, .0725), (.580, .0725), (.576, .056)], .003), .0086, "steel", .0035, 0, [(k.disc((.589, .056), .0038), .0014, 0, .0012)])
    k.turned([(0, .0034), (.008, .0034), (.009, .0017), (.0385, .0013)], (0, .588, .072), (0, 0, 1), "worn")
    for s in (-1, 1):
        k.plate(P([(.578, .066), (.599, .066), (.5955, .096), (.5925, .1118), (.5835, .1118), (.5800, .096)], .003), .0014, "steel", .0010, s * .0095)
    # Slanted brake.
    k.plate(P([(.632, .0215), (.632, .0445), (.6555, .0445), (.6680, .0215)], .001), .0115, "black", .0108)
    k.turned([(0, .0119), (.005, .0119)], (0, .6325, .033), (0, 1, 0), "black", lambda w, h: -.0008 * (np.cos(h * 12) > .3))
    k.turned([(0, .0052), (.0004, .0051)], (0, .6616, .033), (0, .88, .48), "black", wear=0, tone=lambda w, h: np.full(w.shape, .15))
    # Rear sight: block, leaf and slider, open in the middle.
    k.plate(P([(.178, .054), (.226, .054), (.226, .0955), (.216, .098), (.184, .0935)], .002), .0110, "steel", .0020, 0, [(k.disc((.217, .087), .0032), -.0008, 0), (k.slot((.186, .078), (.210, .0795), .0010), .0007, 0)])
    box_((-.0068, .0068), (.172, .222), (.0950, .0975), "steel", .0008, (4.5, 0, 0))
    box_((-.0100, .0100), (.198, .206), (.0945, .0990), "worn", .0012, (4.5, 0, 0))
    for s in (-1, 1):
        box_((s * .0065 - .0040, s * .0065 + .0040), (.1855, .1920), (.0900, .1105), "steel", .0009)
    body = shut("body", 80000)
    return [body, magazine(.128, .008, .062, .205, 34, .0125, "worn", "ribs", 14000)]


def rail(y0, y1, z, mat="black"):
    """A rail with cross slots: narrow at the waist, so a mount can grip it."""
    n = int((y1 - y0) / .0102)
    teeth = k.many([k.rect((y0 + i * .0102, y0 + i * .0102 + .0052), (z - .002, z + .0052), .0004) for i in range(n + 1)])
    def half(p): return np.interp(p[:, 1] - z, (-.006, -.0005, .0012, .0036, .0055), (.0092, .0092, .0123, .0123, .0100))
    k.plate(k.rect((y0 - .001, y1 + .001), (z - .006, z + .0016), .0006) | teeth, half, mat, .0006, step=.0009)


def carbine():
    k.begin()
    P, box_ = k.poly, k.block
    # Lower receiver with a flared magazine well.
    low = P([(-.048, .002), (.086, -.010), (.086, -.024), (.150, -.018), (.150, .040), (-.048, .040)], .003)
    k.plate(low, lambda p: .0148 + .0014 * k.ease((p[:, 0] - .080) / .006), "black", .0025, 0,
            [(P([(.094, -.012), (.142, -.006), (.142, .028), (.094, .028)], .004), .0009, 0, .0014), (k.slot((.088, -.0185), (.150, -.0130), .0016), -.0010, 0, .0012),
             (k.rect((-.044, -.020), (.010, .034), .003), .0006, 0), (k.slot((-.010, .034), (.076, .034), .0008), .0005, 0)], stipple(low, 420, .00012))
    up = P([(-.048, .041), (.160, .041), (.160, .079), (-.040, .079), (-.048, .070)], .003)
    k.plate(up, .0160, "black", .0050, 0,
            [(k.rect((.048, .122), (.045, .0655), .003), .0050, 1), (P([(.026, .042), (.046, .042), (.046, .066), (.040, .066)], .003), -.0042, 1, .0050),
             (k.rect((.128, .158), (.044, .076), .003), .0006, 0), (k.slot((-.040, .0455), (.020, .0455), .0008), .0005, 0)], stipple(up, 420, .00012, 8))
    k.turned([(0, .0078), (.018, .0078), (.019, .0070), (.024, .0070), (.025, .0078), (.076, .0078)], (.0048, .047, .0555), (0, 1, 0), "worn")     # bolt
    k.plate(P([(.050, .0445), (.120, .0445), (.120, .0265), (.050, .0265)], .003), .0008, "steel", .0005, .0178, [(k.slot((.056, .0355), (.114, .0355), .0030), .0007, 1, .0014)])   # its cover, hanging open
    k.turned([(0, .0016), (.074, .0016)], (.0170, .048, .0448), (0, 1, 0), "steel")
    knurl = lambda w, h: -.0005 * (np.sin(h * 14) > 0) * (w > .010)
    k.turned([(0, .0062), (.009, .0062), (.010, .0070), (.019, .0070), (.0205, .0055)], (.0100, .038, .0560), (.86, -.51, 0), "worn", knurl)            # forward assist
    # Charging handle.
    k.plate(P([(-.0610, -.0175), (-.0610, .0175), (-.0530, .0195), (-.0480, .0080), (-.0300, .0070), (-.0300, -.0070), (-.0480, -.0080), (-.0530, -.0195)], .002), .0036, "worn", .0014, xf=upon(.0705),
            marks=[(k.slot((-.0590, .010 + i * .003), (-.0525, .010 + i * .003), .0006), .0005, 0) for i in range(3)])
    # Controls and pins.
    for s in (-1, 1):
        pin(-.040, .030, .0156, s, .0040), pin(.140, .032, .0166, s, .0040), pin(.022, .012, .0152, s, .0027), pin(.044, .012, .0152, s, .0027)
        k.plate(k.disc((-.004, .016), .0050) | P([(-.004, .0125), (.016, .0110), (.018, .0150), (-.004, .0195)], .001), .0018, "steel", .0010, s * .0160, [(k.slot((.006 + i * .0032, .010), (.007 + i * .0032, .018), .0006), .0006, 0) for i in range(3)])
    k.plate(k.rect((.079, .089), (.010, .021), .003), .0022, "worn", .0010, .0165, [(k.slot((.080, .0125 + i * .003), (.088, .0125 + i * .003), .0006), .0006, 1) for i in range(3)])
    k.plate(P([(.078, .014), (.084, .014), (.084, .030), (.090, .034), (.090, .039), (.078, .039)], .001), .0018, "worn", .0008, -.0165, [(k.slot((.080, .0345), (.088, .0345), .0006), .0006, -1)])
    rail(-.034, .384, .0830)
    # Grip and trigger.
    g_ = P([(-.046, .000), (.006, .000), (.002, -.018), (-.0025, -.030), (-.0070, -.034), (-.0293, -.095), (-.0707, -.087), (-.0500, -.040), (-.0440, -.022), (-.0520, -.006)], .006)
    k.plate(g_, lambda p: .0128 + .0018 * k.ease(-p[:, 1] / .06), "tan_d", .0100, 0, [(k.slot((-.063, -.0845), (-.034, -.0905), .0009), .0007, 0)],
            stipple(P([(-.038, -.016), (-.006, -.016), (-.032, -.084), (-.060, -.078)], .004), 520, .0008), step=.0007)
    strap([(-.002, -.0030), (.0040, -.022), (.011, -.0345), (.026, -.0375), (.052, -.0365), (.0665, -.033), (.0690, -.022), (.0690, -.006)], .0105, .0020, "black")
    k.plate(P([(.024, .000), (.033, .000), (.0355, -.010), (.0400, -.023), (.0360, -.0260), (.0305, -.014)], .003), .0032, "worn", .0014)
    # Stock on its buffer tube.
    notch = lambda w, h: -.0018 * (np.cos(h) < -.86) * (np.mod(w, .018) < .0065) * (w > .03)
    k.turned([(0, .0165), (.004, .0165), (.005, .0140), (.150, .0140)], (0, -.047, .050), (0, -1, 0), "steel", notch)
    k.turned([(0, .0175), (.007, .0175)], (0, -.0485, .050), (0, -1, 0), "steel", lambda w, h: -.0014 * (np.cos(h * 6) > .8), wear=1)
    st = P([(-.118, .068), (-.118, .030), (-.170, .022), (-.262, -.062), (-.276, -.062), (-.276, .072), (-.150, .072)], .006)
    k.plate(st, holes=P([(-.196, .018), (-.260, .018), (-.260, -.040)], .006), half=lambda p: .0165 + .0012 * k.ease((p[:, 1] - .02) / .02), mat="tan", r=.0060, marks=
            [(k.slot((-.140, .050), (-.262, .050), .0055), .0018, 0, .0030)], bump=stipple(st, 380, .00016, 3))
    k.plate(P([(-.166, .026), (-.205, .010), (-.200, .004), (-.166, .018)], .002), .0060, "black", .0016)       # its lever
    pad = k.rect((-.287, -.2745), (-.0645, .0745), .004)
    k.plate(pad, .0176, "black", .0030, 0, [(k.rect((-.2885, -.2855), (-.056 + i * .0085, -.052 + i * .0085), .0005), .0040, 0, .0008) for i in range(15)], wear=.4)
    # Handguard, slotted right through so the barrel shows.
    hand = P([(.160, .019), (.160, .077), (.385, .077), (.385, .022), (.377, .019)], .004)
    slots = k.many([k.slot((.181 + i * .0405, .0475), (.205 + i * .0405, .0475), .0046) for i in range(5)])
    vents = k.many([k.slot((.186 + i * .0405, .0665), (.200 + i * .0405, .0665), .0028) for i in range(5)])
    k.plate(hand, .0202, "tan", .0100, 0, holes=slots | vents, marks= [(k.slot((.170, .0305), (.376, .0305), .0011), .0008, 0), (k.rect((.160, .1685), (.015, .080), .001), -.0008, 0)], bump=stipple(hand, 380, .00016, 6))
    k.block((-.0170, .0170), (.166, .380), (.030, .034), "black", .001), k.block((-.0170, .0170), (.166, .380), (.0605, .0635), "black", .001)
    k.plate(k.rect((.246, .378), (.0155, .0205), .001) | k.many([k.rect((.250 + i * .0128, .2566 + i * .0128), (.0120, .018), .0005) for i in range(10)]), .0108, "black", .0008)
    fg = P([(.256, .015), (.301, .015), (.296, -.010), (.283, -.052), (.262, -.052), (.259, -.020)], .005)
    k.plate(fg, .0122, "black", .0090, 0, [(k.slot((.250, -.012 - i * .0065), (.305, -.012 - i * .0065), .0013), .0011, 0, .0012) for i in range(6)], wear=.6)
    screw(.268, .009, .0118, 1), screw(.290, .009, .0118, -1)
    # Barrel, gas block and flash hider.
    k.turned([(0, .0100), (.200, .0100), (.214, .0086), (.262, .0086), (.263, .0078), (.366, .0074), (.367, .0084), (.371, .0084)], (0, .160, .050), (0, 1, 0), "steel")
    slits = lambda w, h: -.0040 * k.ease((np.cos(h * 6) - .25) / .35) * k.ease((w - .009) / .003) * k.ease((.037 - w) / .003)
    k.turned([(0, .0098), (.002, .0112), (.043, .0112), (.0455, .0100), (.0458, .0062), (.036, .0054), (.036, 0)], (0, .5305, .050), (0, 1, 0), "black", slits)
    # Flashlight on the right.
    ribbed = lambda w, h: -.0007 * (np.sin(w * math.tau / .0026) > .1) * ((w > .020) & (w < .048)) - .0006 * (np.cos(h * 10) > .6) * (w > .078)
    k.turned([(0, .0070), (.002, .0090), (.012, .0090), (.013, .0084), (.015, .0084), (.016, .0092), (.066, .0092), (.074, .0122), (.094, .0126), (.0955, .0118), (.0955, .0106), (.0915, .0100), (.0900, .0)], (.0325, .282, .048), (0, 1, 0), "black", ribbed)
    k.lump((.0325, .3725, .048), .0098, "worn", (1, .10, 1), wear=0)
    k.plate(k.disc((.0325, .048), .0112) | k.rect((.0175, .0325), (.0400, .0560), .001), .0060, "black", .0010, xf=across(.318))
    body = shut("body", 74000)
    # Red dot sight: a hood you look through, on a clamp. Apart, so a scope can take its place.
    k.begin()
    hood = k.rect((-.0187, .0187), (.0935, .1365), .0055) - k.rect((-.0146, .0146), (.0985, .1328), .0040)
    k.plate(hood, lambda p: .0200 - .0050 * k.ease((.112 - p[:, 1]) / -.024), "black", .0016, xf=across(.066))
    k.block((-.0150, .0150), (.040, .092), (.0885, .0975), "black", .0022)
    for y in (.050, .082):
        k.turned([(0, .0046), (.004, .0046), (.0048, .0036)], (.0145, y, .0925), (1, 0, 0), "worn", lambda w, h: -.0007 * (np.cos(h * 9) > .4) * (w < .0044))
    k.turned([(0, .0062), (.0045, .0062), (.0052, .0050)], (-.0182, .068, .1080), (-1, 0, 0), "black", lambda w, h: -.0006 * (np.cos(h * 16) > .2))
    k.turned([(0, .0045), (.0022, .0045), (.0028, .0036)], (0, .064, .1362), (0, 0, 1), "black", lambda w, h: -.0005 * (np.cos(h * 12) > .2))
    for z in (.1065, .1165):
        k.lump((.0188, .070, z), .0030, "worn", (.35, 1, 1))
    k.lump((0, .066, .1155), .00055, "dot", n=4)
    sight = shut("sight", 9000)
    return [body, sight, magazine(.119, -.006, .058, .165, 16, .0118, "steel", "waffle", 13000)]


def pistol():
    k.begin()
    P = k.poly
    top = P([(-.050, .004), (.115, .004), (.115, .0215), (-.050, .0215)], .0015)
    k.plate(top, .0125, "black", .0016, 0, step=.0006, marks=[(k.rect((.070 + i * .0125, .0755 + i * .0125), (.002, .0095), .0006), .0022, 0) for i in range(3)] + [(k.slot((-.044, .0165), (.110, .0165), .0006), .0004, 0)], wear=.7)
    g_ = P([(-.050, .012), (.006, .012), (.004, .002), (.000, -.020), (-.024, -.098), (-.066, -.092), (-.0475, -.030), (-.0465, -.014), (-.0600, .0025), (-.0600, .0085)], .005)
    k.plate(g_, lambda p: .0128 + .0018 * k.ease((.005 - p[:, 1]) / .03), "black", .0085, 0, [(k.slot((-.064, -.0865), (-.026, -.0925), .0007), .0006, 0)],
            stipple(P([(-.042, -.006), (-.003, -.006), (-.0255, -.088), (-.0590, -.083)], .003), 520, .0004), wear=.6, step=.0007)
    for s in (-1, 1):
        panel = P([(-.0400, -.0120), (-.0060, -.0120), (-.0260, -.0840), (-.0560, -.0800)], .005)
        k.plate(panel, .0016, "tan_d", .0010, s * .0142, [], checks(panel.grown(-.0022), .0026, .0008), step=.0005)
        screw(-.0245, -.0200, .0156, s, .0026), screw(-.0420, -.0765, .0156, s, .0026, cut=70)
        pin(.030, .0130, .0128, s, .0022), pin(-.034, .0120, .0128, s, .0022)
    strap([(.001, -.0010), (.0050, -.013), (.0110, -.0245), (.0240, -.0280), (.0420, -.0275), (.0520, -.0235), (.0530, -.012), (.0530, .006)], .0095, .0022, "black")
    k.plate(P([(.024, .008), (.031, .008), (.0330, -.002), (.0380, -.0145), (.0345, -.0175), (.0285, -.006)], .0025), .0030, "worn", .0012)
    k.plate(P([(.000, .0135), (.026, .0145), (.030, .0185), (.026, .0205), (.000, .0200)], .001), .0014, "worn", .0008, -.0136, [(k.slot((.004 + i * .003, .015), (.004 + i * .003, .019), .0005), .0005, -1) for i in range(4)])   # slide stop
    k.turned([(0, .0036), (.0028, .0036), (.0034, .0028)], (-.0105, -.0045, -.007), (-1, 0, 0), "worn", lambda w, h: -.0004 * (np.cos(h * 10) > .2))
    k.block((-.0142, .0142), (.046, .053), (.0135, .0190), "worn", .0010)                      # takedown lever
    # The barrel stays put when the slide goes back.
    k.turned([(0, .0068), (.090, .0068), (.0905, .0062), (.0930, .0062), (.0932, .0046), (.085, .0044), (.085, 0)], (0, .0305, .037), (0, 1, 0), "worn")
    body = shut("body", 32000)
    k.begin()
    top = P([(-.056, .0215), (.122, .0215), (.122, .046), (.116, .051), (-.052, .051), (-.056, .046)], .002)
    marks = [(k.slot((-.0505 + i * .0052, .0245), (-.0475 + i * .0052, .0470), .0010), .0010, 0, .0008) for i in range(8)] + [(k.slot((.080 + i * .0052, .0245), (.083 + i * .0052, .0470), .0010), .0010, 0, .0008) for i in range(5)]
    k.plate(top, lambda p: np.interp(p[:, 1], (.021, .042, .051), (.0135, .0135, .0112)), "steel", .0022, 0,
            marks + [(k.rect((.014, .056), (.0335, .060), .002), .0046, 1), (k.slot((-.010, .0265), (.074, .0265), .0005), .0004, 0)], dents(6, .0002), step=.00048)
    k.block((-.0085, .0098), (.0145, .0555), (.0345, .0500), "worn", .0016)                     # the chamber, seen through the port
    k.plate(P([(-.004, .0395), (.0135, .0380), (.0135, .0435), (-.004, .0425)], .001), .0010, "worn", .0006, .0132)       # extractor
    k.turned([(0, .0092), (.0016, .0092), (.0018, .0072), (-.004, .0070), (-.004, 0)], (0, .1210, .037), (0, 1, 0), "steel")
    k.plate(P([(.1040, .0495), (.1155, .0495), (.1135, .0585), (.1065, .0585)], .0008), .0018, "worn", .0006)
    k.block((-.0095, .0095), (-.0495, -.0385), (.0490, .0525), "black", .0008)
    for s in (-1, 1):
        k.plate(P([(-.0490, .0510), (-.0390, .0510), (-.0400, .0585), (-.0480, .0585)], .0008), .0034, "black", .0006, s * .0056)
        k.lump((s * .0056, -.0483, .0555), .0011, "bone", (1, .5, 1), wear=0)
    k.lump((0, -.0562, .0370), .0040, "worn", (1, .25, 1))
    slide = shut("slide", 30000)
    k.begin()
    m = P([(-.040, .000), (-.010, .000), (-.030, -.094), (-.060, -.090)], .002)
    k.plate(m, .0100, "worn", .0022, 0, step=.0006, marks=[(k.disc((-.0235 - i * .0029 - .004, -.026 - i * .0125), .0014), .0016, 0, .0006) for i in range(5)] + [(k.slot((-.0130, -.006), (-.0315, -.088), .0008), .0005, 0)])
    k.block((-.0147, .0147), (-.0715, -.0225), (-.1085, -.0985), "black", .0032, (-8, 0, 0))
    k.turned([(0, .0048), (.0010, .0048), (.0014, .0041), (.0022, .0041), (.0026, .0047), (.0180, .0046)], (0, -.0370, .0010), (0, 1, .10), "brass")
    k.turned([(0, .0045), (.004, .0040), (.0075, .0022), (.0085, .0006)], (0, -.0191, .0028), (0, 1, .10), "copper")
    return [body, slide, shut("mag", 10000)]


# --- First-person arms -----------------------------------------------------

def smooth(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


def finger(pts, r=.0092, mat="glove", name=None):
    """A gloved finger through its joints, with a bone between each two. Named f0 (the first finger) to f3, or t."""
    pts = [Vector(p) for p in pts]
    at = [0]
    for a, b in zip(pts, pts[1:]):
        at.append(at[-1] + (b - a).length)
    axis = Vector()
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        axis += (b - a).cross(c - b)
    for j, (a, b) in enumerate(zip(pts, pts[1:])):
        bones.append(["%s_%d" % (name, j), a, b, "%s_%d" % (name, j - 1) if j else "hand", axis.normalized()])
    long = at[-1]
    count = round(long / .0013)
    line, radii, weights = [], [], []
    for i in range(count + 1):
        s = long * i / count
        j = min(sum(1 for q in at[1:-1] if s >= q), len(pts) - 2)
        line.append(pts[j].lerp(pts[j + 1], (s - at[j]) / (at[j + 1] - at[j])))
        near = min(abs(s - q) for q in at[1:-1])
        radii.append(r * (1.02 - .12 * s / long + .07 * math.exp(-(near / .005) ** 2)))   # thicker at the knuckles
        w = {}
        for q in range(len(pts) - 1):       # handed over gradually at each joint
            m = (smooth((s - at[q]) / .010 + .5) if q else 1) * (1 - smooth((s - at[q + 1]) / .010 + .5) if q < len(pts) - 2 else 1)
            w["%s_%d" % (name, q)] = m
        weights.append(w)
    for _ in range(14):
        line = [line[0]] + [(a + b * 2 + c) / 4 for a, b, c in zip(line, line[1:], line[2:])] + [line[-1]]
    d = (line[-1] - line[-2]).normalized()
    for i in range(1, 9):     # a round tip
        a = i / 8.5 * math.pi / 2
        line.append(line[count] + d * r * .95 * math.sin(a))
        radii.append(radii[count] * math.cos(a))
        weights.append(weights[count])
    way = np.gradient(np.array([tuple(q) for q in line]), axis=0)
    seed = len(bones) * 7
    def detail(S, H):
        back, h = np.cos(H), 0
        near = np.min([np.abs(S - q) for q in at[1:-1]], axis=0)
        body = k.ease((long + r * .3 - S) / .004)
        h = .0010 * k.ease((back - .35) / .25) * k.ease((near - .0040) / .0016) * k.ease((S - .006) / .003) * body                 # padding between the joints
        h = h - .0011 * np.exp(-(near / .0011) ** 2) * k.ease((-back + .1) / .6)                                                     # creases inside them
        h = h - .0006 * (.5 + .5 * np.sin(S * math.tau / .0024)) * np.exp(-(near / .0042) ** 2) * k.ease(back / .5)
        for side in (1, -1):
            off = (H - math.pi + side * 1.75) * r
            h = h - .0006 * np.exp(-(off / .0005) ** 2) * body                                                                       # seams, stitched
            h = h + .0004 * np.exp(-((off + side * .0014) / .0004) ** 2) * (np.sin(S * math.tau / .0026) > -.2) * body
        q = np.stack([S * 260, back * 2.2, np.sin(H) * 2.2], -1).reshape(-1, 3)
        return h + .0004 * layers(q, seed, 2).reshape(S.shape) * body
    k.sweep(line, radii, mat, 44, np.cross(way, np.array(axis.normalized())), detail, weights)


def forearm(wrist, elbow, upper=(.05, -.36, .02)):
    """Glove, sleeve and all the way up to the shoulder. `upper` leads there from the elbow."""
    w, e = Vector(wrist), Vector(elbow)
    u = e + Vector(upper)
    d, long = (e - w).normalized(), (e - w).length
    bones.insert(0, ["hand", w, w - d * .07, "fore", UP])
    bones.insert(0, ["fore", e, w, "upper", UP])
    bones.insert(0, ["upper", u, e, None, UP])
    seed = 40 + int(abs(e.x) * 900)

    def part(a, b, ra, rb, mat, detail=None, sides=72, step=.0016, edge=None):
        n = max(2, round((b - a) / step))
        ts = [a + (b - a) * i / n for i in range(n + 1)]
        k.sweep([w + d * t for t in ts], [ra + (rb - ra) * i / n for i in range(n + 1)], mat, sides, UP, detail,
                [{"fore": smooth((t + .022) / .050), "hand": 1 - smooth((t + .022) / .050)} for t in ts], edge=edge)

    def puckers(S, H): return .0009 * layers(np.stack([S * 190, np.cos(H) * 1.6, np.sin(H) * 1.6], -1).reshape(-1, 3), seed, 2).reshape(S.shape)
    def hem(b): return lambda S, H: -.0016 * (1 - k.ease(np.minimum(S, b - S) / .0022)) - .0006 * np.exp(-((np.minimum(S, b - S) - .0040) / .0005) ** 2) * (np.sin(H * 90) > -.3)
    part(-.024, -.004, .020, .029, "glove", puckers)
    part(-.006, .055, .029, .032, "glove", lambda S, H: puckers(S, H) - .0007 * (.5 + .5 * np.sin(S * math.tau / .0042)) * k.ease((S - .034) / .004))      # ribbed at the end
    part(.026, .044, .0340, .0345, "glove_d", hem(.018))                                                                                                    # strap, and its tab
    part(.049, .073, .0390, .0400, "sleeve", hem(.024), 84)
    total = long - .066 + (u - e).length
    count = round(total / .0034)
    line, radii, weights = [], [], []
    for i in range(count + 1):
        s = .066 + total * i / count
        line.append(w + d * s if s < long else e + (u - e).normalized() * (s - long))
        t = min(1, (s - .066) / (long - .066)) if s < long else 1 + (s - long) / (total + .066 - long)
        radii.append(.0368 + .0155 * t if t < 1 else .0523 + .022 * (t - 1))
        m = smooth((s - long) / .13 + .5)
        weights.append({"fore": 1 - m, "upper": m})
    for _ in range(85):
        line = [line[0]] + [(a + b * 2 + c) / 4 for a, b, c in zip(line, line[1:], line[2:])] + [line[-1]]

    def folds(S, H):
        near = np.exp(-((S + .066 - long) / .075) ** 2)       # cloth gathers at the elbow
        q = np.stack([S * 24, np.cos(H) * .9 + S * 2, np.sin(H) * .9], -1).reshape(-1, 3)
        big = layers(q, seed, 2).reshape(S.shape)
        ridge = 1 - np.abs(layers(q * (1.9, 1.3, 1.3), seed + 3, 2).reshape(S.shape)) * 2.4
        hug = k.ease(S / .03)
        seam = np.exp(-((np.mod(H + .3, math.tau) - math.pi) * .045 / .0011) ** 2)
        return ((.0016 + .0022 * near) * big + (.0016 + .0040 * near) * np.clip(ridge, 0, 1) ** 2) * hug - .0011 * seam
    k.sweep(line, radii, "sleeve", 84, UP, folds, weights)


UP = Vector((0, 0, 1))


def palm(lumps, knuckles):
    """The body of a hand: boxes and balls run together into one glove."""
    since = len(k.parts)
    for l in lumps:
        k.block(*l[:3], "glove", .0155, l[3], step=.004)
    for at, r in knuckles:
        k.lump(at, r, "glove", n=10)
    def relief(p, n): return .0007 * layers(p * 130, 9, 2) - .0010 * k.ease((np.abs(layers(p * (30, 60, 45), 4, 1)) - .03) / -.03)
    k.melt(since, "glove", .0019, 18, relief)


def pad(x, y, z, rot, holes=True):
    """A stiff plate stitched to the back of the hand, its broad side facing whichever way it's thinnest."""
    k.block(x, y, z, "glove_d", .0030, rot, .0014, warp=padded if holes else None)


def padded(p):
    """Three ribs moulded across it."""
    thin = int(np.ptp(p, axis=0).argmin())
    a = [i for i in range(3) if i != thin]
    size = np.ptp(p, axis=0) / 2
    inner = k.ease((1 - np.abs(p[:, a[0]]) / size[a[0]]) / .25) * k.ease((1 - np.abs(p[:, a[1]]) / size[a[1]]) / .25)
    p = p.copy()
    p[:, thin] += np.sign(p[:, thin]) * inner * .0012 * np.cos(p[:, a[1]] / size[a[1]] * math.pi * 2.5)
    return p


def right_hand(half=.0145):
    """Wrapped round the pistol grip, trigger finger forward."""
    begin(), k.begin()
    h = half + .010
    palm([((half + .001, half + .023), (-.058, .004), (-.078, .004), (14, 0, 0)), ((-half - .004, half + .020), (-.074, -.046), (-.066, .000), (14, 0, 0))],
         [((h, -.014, -.004), .0098)] + [((h, -.014 - i * .007, -.026 - i * .0185), .0100) for i in range(3)])
    pad((half + .0195, half + .0262), (-.047, -.007), (-.057, -.011), (14, 0, 0))
    for i in range(3):
        z, y = -.026 - i * .0185, -.002 - i * .007
        finger([(h, y - .012, z), (h, y + .012, z), (0, y + .021, z), (-h + .002, y + .004, z)], name="f%d" % (i + 1))
    finger([(h, -.010, -.004), (h, .024, -.004), (.004, .034, -.012)], .0085, name="f0")
    finger([(-half + .002, -.054, -.002), (-h, -.024, .000), (-h, .008, -.004)], .0095, name="t")
    forearm((.026, -.082, -.044), (.150, -.40, -.215))
    return shut("arm_r", 45000)


def left_hand(hy, hz, hw):
    """Under the handguard, palm up."""
    begin(), k.begin()
    palm([((-hw - .010, hw + .006), (hy - .042, hy + .042), (hz - .026, hz - .002), (0, 0, 0))],
         [((hw - .004, hy - .032 + i * .0205, hz - .015), .0098) for i in range(4)] + [((-hw - .004, hy - .036, hz - .013), .0105)])
    for i in range(4):
        y = hy - .032 + i * .0205
        finger([(hw - .004, y, hz - .015), (hw + .011, y, hz - .004), (hw + .011, y, hz + .022), (hw + .002, y, hz + .036)], name="f%d" % (3 - i))
    finger([(-hw - .008, hy - .034, hz - .012), (-hw - .011, hy - .006, hz + .010), (-hw - .010, hy + .026, hz + .024)], .0098, name="t")
    pad((-hw * .8, hw * .8), (hy - .034, hy + .026), (hz - .0315, hz - .0235), (0, 0, 0))
    forearm((-.030, hy - .066, hz - .034), (-.215, hy - .37, hz - .235), (-.02, -.36, -.01))
    return shut("arm_l", 45000)


def left_hand_pistol():
    """Cupped over the right hand."""
    begin(), k.begin()
    palm([((-.050, -.026), (-.052, .018), (-.088, -.012), (10, 0, 0))], [((-.040, .008 - i * .006, -.022 - i * .0185), .0098) for i in range(4)])
    for i in range(4):
        z, y = -.022 - i * .0185, .010 - i * .006
        finger([(-.040, y, z), (-.026, y + .026, z), (.012, y + .032, z), (.038, y + .012, z)], .0092, name="f%d" % i)
    finger([(-.034, -.034, -.010), (-.030, .002, .006), (-.024, .036, .010)], .0095, name="t")
    forearm((-.046, -.080, -.066), (-.205, -.39, -.235), (-.05, -.36, .02))
    return shut("arm_l", 45000)


# --- Attachments -------------------------------------------------------------

def suppressor():
    """Screws on at the origin and reaches forward."""
    k.begin()
    def cut(w, h):
        flute = np.min([np.abs(w - q) for q in (.043, .079, .115, .151)], axis=0)
        flats = .0012 * k.ease((np.cos(h * 6) - .6) / .3) * (w < .012) * (w > -.006)
        return -.0014 * k.ease(1.6 - flute / .0014) - flats - .0011 * k.ease((np.cos(h * 9) - .35) / .3) * k.ease((flute - .006) / .002) * (w > .049) * (w < .145)
    k.turned([(-.012, .0135), (.010, .0145), (.014, .0170), (.020, .0190), (.172, .0190), (.186, .0158), (.1895, .0148), (.1900, .0062), (.180, .0055), (.180, 0)], (0, 0, 0), (0, 1, 0), "black", cut)
    return [shut("body", 40000)]


def scope():
    k.begin()
    z = .044
    grip_ = lambda w, h: -.0009 * k.ease((np.cos(h * 26) - .1) / .4) * ((w > -.121) & (w < -.108))
    k.turned([(-.1100, 0), (-.1100, .0140), (-.1185, .0165), (-.1245, .0172), (-.1250, .0190), (-.1240, .0205), (-.0980, .0205), (-.0940, .0200), (-.0750, .0152), (.0700, .0152), (.0950, .0232), (.1000, .0238), (.1290, .0238), (.1300, .0228), (.1298, .0208), (.1230, .0204), (.1130, .0190), (.1130, 0)], (0, 0, z), (0, 1, 0), "black", grip_)
    k.lump((0, .1232, z), .0203, "lens", (1, .14, 1), wear=0)
    k.lump((0, -.1192, z), .0164, "lens", (1, .14, 1), wear=0)
    fine = lambda w, h: -.0007 * k.ease((np.cos(h * 22) - .1) / .4) * (w > .004) * (w < .0125)
    for at, way in (((0, -.005 + .010, z + .0130), (0, 0, 1)), ((.0130, .005, z), (1, 0, 0)), ((-.0130, .005, z), (-1, 0, 0))):
        k.turned([(0, .0125), (.0035, .0125), (.0040, .0100), (.0135, .0100), (.0142, .0090)] if way[0] >= 0 else [(0, .0125), (.0035, .0125), (.0040, .0100), (.0085, .0100), (.0092, .0090)], at, way, "worn" if way[0] >= 0 else "black", fine)
    k.block((-.0165, .0165), (-.012, .022), (z - .0165, z + .0165), "black", .0060)
    for y in (-.035, .045):       # rings, in two halves with their screws
        ring = (k.disc((0, z), .0192) | k.rect((-.0225, .0225), (z - .0045, z + .0045), .001) | k.poly([(-.0130, .002), (.0130, .002), (.0080, z - .010), (-.0080, z - .010)], .002)) - k.disc((0, z), .0150)
        k.plate(ring, .0070, "steel", .0012, 0, [(k.slot((-.0235, z), (-.0150, z), .0004), .0010, 0), (k.slot((.0150, z), (.0235, z), .0004), .0010, 0)], xf=across(y))
        k.block((-.0140, .0140), (y - .0095, y + .0095), (0, .0070), "steel", .0014)
        for s in (-1, 1):
            for q in (-.0035, .0035):
                k.turned([(0, .0021), (.0016, .0021), (.0020, .0016)], (s * .0205, y + q, z + .0043), (0, 0, 1), "worn")
        k.turned([(0, .0052), (.0042, .0052), (.0050, .0042)], (.0135, y, .0040), (1, 0, 0), "worn", lambda w, h: -.0008 * (np.cos(h * 6) > .5))
    return [shut("body", 60000)]


def extmag():
    m = magazine(0, .1205, .062, .236, 12.5, .0125, "steel", "waffle", 26000, "body")
    return [m]


# --- Pickups ---------------------------------------------------------------

def grenade():
    k.begin()
    def cast(d):
        z, a = d[:, 2], np.arctan2(d[:, 1], d[:, 0])
        rows, cols = np.abs(np.mod(z * 3.4 + .5, 1) - .5), np.abs(np.mod(a * 8 / math.tau + .5, 1) - .5)
        groove = np.maximum(1 - np.abs(rows - .5) / .15, 1 - np.abs(cols - .5) / .12 * np.sqrt(np.clip(1 - z * z, .02, 1)))
        return 1 - .055 * k.ease(groove) * (np.abs(z) < .86) + .006 * layers(d * 9, 5, 2)
    k.lump((0, 0, 0), .0312, "olive", (1, 1, 1.20), cast, 96)
    k.turned([(0, .0140), (.004, .0140), (.005, .0118), (.0165, .0112), (.018, .0095), (.0235, .0095)], (0, 0, .0315), (0, 0, 1), "worn", lambda w, h: -.0006 * (np.cos(h * 14) > .2) * (w < .0042))
    lever = k.poly([(-.007, .0515), (-.007, .0570), (.013, .0575), (.0220, .0530), (.0385, .0210), (.0372, -.0070), (.0345, -.0070), (.0352, .0200), (.0190, .0495), (.0120, .0535)], .002)
    k.plate(lever, .0058, "steel", .0008, step=.0003)
    k.plate(k.rect((-.004, .010), (.0490, .0530), .001), .0036, "steel", .0008)
    ring = [(-.022, -.010 + math.cos(a) * .0112, .046 + math.sin(a) * .0112) for a in np.linspace(0, math.tau, 60)]
    k.sweep(ring, .0014, "brass", 14)
    k.sweep(k.bend([(-.0225, -.004, .0510), (-.012, -.004, .0505), (.0125, -.004, .0505)]), .0012, "brass", 12)
    k.sweep(k.bend([(.0120, -.004, .0505), (.0140, -.001, .0520), (.0130, .001, .0490)]), .0008, "brass", 10)
    return [shut("body", 30000)]


def ammo(mat, r, length, tip):
    def f():
        k.begin()
        def crushed(p): return p * (1 - .012 * layers(p * 40, 3, 2)[:, None])
        k.block((-.045, .045), (-.028, .028), (0, .0565), mat, .0022, warp=crushed)
        k.block((-.0458, .0458), (-.0288, .0288), (.0440, .0585), mat, .0022, warp=crushed)      # its lid
        k.block((-.0462, .0462), (-.0292, .0292), (.0170, .0350), "card", .0008)
        for i in range(3):
            k.block((-.034, .034 - i * .014), (.0288, .0295), (.0205 + i * .0040, .0222 + i * .0040), mat, .0002)
        k.block((-.012, .012), (.0282, .0294), (.0400, .0475), "card", .0010)
        for i in range(4):  # loose rounds standing in front of the box
            x, n = -.030 + i * .020, length
            k.turned([(0, r * .96), (.0010, r), (.0014, r * .82), (.0024, r * .82), (.0032, r * 1.0), (n * .70, r * .97), (n * .78, r * .72), (n * .84, r * .71)], (x, .044, 0), (0, 0, 1), "brass", sides=36)
            k.turned([(0, r * .66), (n * .06, r * .60), (n * .12, r * .38), (n * .155, r * .14)], (x, .044, n * .84), (0, 0, 1), tip, sides=30)
        return [shut("body", 16000)]
    return f


MODELS = [
    ("ak", ak), ("carbine", carbine), ("pistol", pistol),
    ("arms_ak", lambda: [right_hand(), left_hand(.315, .004, .0215)]),
    ("arms_carbine", lambda: [right_hand(), left_hand(.215, .016, .0200)]),
    ("arms_pistol", lambda: [right_hand(.0155), left_hand_pistol()]),
    ("suppressor", suppressor), ("scope", scope), ("extmag", extmag),
    ("grenade", grenade),
    ("ammo_762", ammo("rust", .0062, .062, "copper")),
    ("ammo_556", ammo("olive", .0052, .062, "copper")),
    ("ammo_9", ammo("slate", .0058, .034, "copper")),
]


def save(name, obs, folder):
    pick(obs)
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE', export_animations=False)
    surfaces.finish(path, folder)
    print("BUILT", name, " ".join("%s:%d" % (o.name.split(".")[0], sum(len(p.vertices) - 2 for p in o.data.polygons)) for o in obs))


def main():
    only = [x for x in os.environ.get("ONLY", "").split(",") if x]
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(OUT, exist_ok=True)
    roots = {}
    for name, build in MODELS:
        if only and name not in only:
            continue
        begin()     # no bones left over from the arms before
        obs = build()
        save(name, obs, "guns")
        file_away(name, obs, (0, 0, 0))
        k.done(name)
        roots[name] = obs
    if "QUICK" in os.environ:       # just the models
        return

    # Lay everything out for the .blend and the preview.
    spots = {"ak": (0, 0, .62), "arms_ak": (0, 0, .62), "carbine": (0, 0, .28), "arms_carbine": (0, 0, .28), "pistol": (0, .86, .62),
             "arms_pistol": (0, 3, .62), "grenade": (0, .72, .16), "ammo_762": (0, .86, .12), "ammo_556": (0, 1.0, .12), "ammo_9": (0, 1.14, .12),
             "suppressor": (0, .70, .36), "scope": (0, 1.12, .34), "extmag": (0, 1.10, .62)}
    for name, obs in roots.items():
        for o in obs:
            (o.parent or o).location = spots[name]
            if name.startswith("ammo"):
                o.rotation_euler.z = -math.pi / 2
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 24
    sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y = 1700, 800
    sc.view_settings.view_transform = 'Standard'
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (.30, .33, .37, 1)
    for loc, e, size in (((3, 1.5, 3), 90, 2), ((2, -2, 1), 40, 2)):
        l = bpy.data.lights.new("l", 'AREA')
        l.energy, l.size = e, size
        o = bpy.data.objects.new("l", l)
        o.location = loc
        o.rotation_euler = (Vector((0, .4, .4)) - o.location).to_track_quat('-Z', 'Y').to_euler()
        bpy.context.collection.objects.link(o)
    c = bpy.data.cameras.new("c")
    c.type = 'ORTHO'
    c.ortho_scale = 1.75
    cam = bpy.data.objects.new("c", c)
    cam.location = (3, .30, .95)
    cam.rotation_euler = (Vector((0, .44, .42)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "guns.blend"))
    sc.render.filepath = os.path.join(HERE, "preview_guns.png")
    bpy.ops.render.render(write_still=True)
    print("DONE")


if __name__ == "__main__":
    import build_guns       # the same as everybody else gets, so there is one set of bones and materials
    build_guns.main()
