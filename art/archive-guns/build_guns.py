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
from mathutils import Vector, Matrix
import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import surfaces

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[sys.argv.index("--") + 1]

PALETTE = {  # colour, metallic, roughness
    "steel": ("3A3C40", .35, .45), "black": ("222326", .1, .6), "worn": ("5B5E63", .45, .4),
    "wood": ("65402A", 0, .55), "wood_d": ("4C3022", 0, .6), "tan": ("8C7B66", 0, .7), "tan_d": ("6E604F", 0, .75),
    "olive": ("5A5D43", 0, .75), "olive_d": ("42452F", 0, .8), "brass": ("B08A3E", .5, .35), "copper": ("8F5433", .4, .4),
    "card": ("7D6A4C", 0, .9), "slate": ("4B5662", 0, .85), "rust": ("74342B", 0, .8),
    "sleeve": ("5F5F48", 0, .9), "glove": ("26262A", 0, .8), "glove_d": ("37383C", 0, .7),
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
        rig(ob, name)
    return ob


def rig(ob, name):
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
    groups = {b[0]: ob.vertex_groups.new(name=b[0]) for b in bones}
    for i in range(len(ob.data.vertices)):
        for b, k in skin.get(i, {"hand": 1}).items():
            if k > .001:
                groups[b].add([i], k, 'REPLACE')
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


# --- Guns ------------------------------------------------------------------

def ak():
    begin()
    side([(-.045, .000), (.215, .000), (.215, .056), (-.045, .052)], .0165, "steel", .003)
    side([(-.045, .050), (.185, .050), (.180, .070), (.150, .076), (-.030, .072), (-.045, .062)], .0150, "black", .004)
    for i in range(4):  # ribs on the dust cover
        box((-.0155, .0155), (.010 + i * .034, .016 + i * .034), (.060, .0775), "black", .001)
    box((.0165, .0185), (.010, .125), (.036, .042), "worn", .0008, (4, 0, 0))   # selector lever
    box((.0160, .0175), (.070, .150), (.050, .062), "black", .0008)             # ejection port
    rod((.012, .140, .056), (.038, .140, .058), .0045, .0055, "worn", 10)       # charging handle
    side([(-.045, .004), (-.045, .050), (-.110, .044), (-.285, .034), (-.292, -.082), (-.270, -.086), (-.115, -.004)], .0165, "wood", .007)
    box((-.0170, .0170), (-.298, -.288), (-.084, .036), "black", .003, (3, 0, 0))
    grip("wood_d")
    trigger_group(.004, .068, .002)
    side([(.215, .004), (.215, .054), (.385, .050), (.385, .012), (.330, .004)], .0215, "wood", .007)
    side([(.222, .060), (.222, .090), (.360, .086), (.360, .060)], .0150, "wood", .006)
    box((-.0225, .0225), (.384, .396), (.008, .056), "steel", .003)
    rod((0, .20, .033), (0, .640, .033), .0082, .0078, "steel")
    rod((0, .355, .073), (0, .455, .073), .0085, .0085, "steel")
    side([(.440, .024), (.470, .024), (.470, .060), (.455, .084), (.436, .084)], .0095, "steel", .003)
    side([(.572, .022), (.606, .022), (.602, .060), (.594, .072), (.582, .072), (.576, .060)], .0085, "steel", .003)
    rod((0, .588, .070), (0, .588, .1105), .0016, .0014, "worn", 8)
    for s in (-1, 1):
        box((s * .0095 - .0014, s * .0095 + .0014), (.582, .594), (.068, .112), "steel", .0008, (0, s * 5, 0))
    side([(.632, .020), (.632, .046), (.668, .046), (.660, .020)], .0115, "black", .003)
    side([(.180, .072), (.222, .076), (.222, .098), (.184, .094)], .0110, "steel", .002)
    for s in (-1, 1):  # notch, open in the middle so you can aim through it
        box((s * .0065 - .0040, s * .0065 + .0040), (.186, .192), (.090, .1105), "steel", .0008)
    body = end("body")
    begin()
    curve_mag(.128, .008, .062, .205, 34, .0125, "worn")
    return [body, end("mag")]


def carbine():
    begin()
    side([(-.048, .000), (.120, -.012), (.150, .000), (.150, .040), (-.048, .040)], .0150, "black", .003)
    side([(-.048, .040), (.160, .040), (.160, .078), (-.040, .078), (-.048, .070)], .0160, "black", .003)
    box((-.0120, .0120), (-.040, .385), (.078, .083), "steel", .0008)
    for i in range(21):  # top rail
        box((-.0125, .0125), (-.034 + i * .020, -.024 + i * .020), (.082, .0880), "black", .0008)
    box((.0155, .0170), (.050, .120), (.046, .064), "steel", .0008)
    rod((.012, .040, .055), (.022, .034, .055), .006, .006, "worn", 8)
    box((-.018, .018), (-.060, -.048), (.062, .072), "worn", .002)
    side([(.088, -.024), (.150, -.018), (.150, .010), (.088, .010)], .0165, "black", .003)
    grip("tan_d")
    trigger_group(.004, .070, -.002)
    # Stock on its buffer tube.
    rod((0, -.048, .050), (0, -.215, .050), .0140, .0140, "steel")
    side([(-.118, .066), (-.118, .030), (-.170, .022), (-.262, -.062), (-.276, -.062), (-.276, .072), (-.150, .072)], .0170, "tan", .006)
    box((-.0175, .0175), (-.286, -.274), (-.064, .074), "black", .004)
    # Handguard with side rails.
    side([(.160, .018), (.160, .076), (.385, .076), (.385, .022), (.375, .018)], .0200, "tan", .006)
    for s in (-1, 1):
        for i in range(5):
            box((s * .0200 - .0015, s * .0200 + .0015), (.180 + i * .040, .206 + i * .040), (.038, .054), "tan_d", .001)
    for i in range(8):
        box((-.0110, .0110), (.250 + i * .016, .259 + i * .016), (.012, .020), "black", .0008)
    side([(.258, .014), (.300, .014), (.282, -.052), (.262, -.052)], .0120, "black", .005)  # foregrip
    rod((0, .380, .050), (0, .530, .050), .0078, .0074, "steel")
    rod((0, .530, .050), (0, .575, .050), .0112, .0108, "black", 12)
    for i in range(6):
        a = i * math.pi / 3
        rod((math.cos(a) * .0108, .540, .050 + math.sin(a) * .0108), (math.cos(a) * .0106, .566, .050 + math.sin(a) * .0106), .0020, .0020, "steel", 6)
    # Flashlight on the right side rail.
    rod((.0310, .285, .048), (.0310, .355, .048), .0090, .0090, "black", 12)
    rod((.0310, .355, .048), (.0310, .378, .048), .0100, .0125, "black", 12)
    # Red dot sight: a hollow frame with a floating dot.
    box((-.0150, .0150), (.040, .092), (.088, .098), "black", .002)
    for s in (-1, 1):
        box((s * .0165 - .0022, s * .0165 + .0022), (.046, .086), (.096, .134), "black", .0015)
    box((-.0187, .0187), (.046, .086), (.132, .1365), "black", .0015)
    ball((0, .066, .1155), .00055, "dot", n=1)
    body = end("body")
    begin()
    curve_mag(.119, -.006, .058, .165, 16, .0118, "steel")
    return [body, end("mag")]


def pistol():
    begin()
    side([(-.050, .004), (.115, .004), (.115, .022), (-.050, .022)], .0125, "black", .002)
    side([(-.050, .010), (.004, .010), (.000, -.020), (-.024, -.098), (-.066, -.092), (-.046, -.020), (-.056, .004)], .0145, "black", .005)
    for s in (-1, 1):  # grip panels
        side([(-.040, -.012), (-.006, -.012), (-.026, -.084), (-.056, -.080)], .0012, "tan_d", .0008, s * .0145)
    trigger_group(.002, .054, .006)
    body = end("body")
    begin()
    side([(-.056, .021), (.122, .021), (.122, .046), (.116, .051), (-.052, .051), (-.056, .046)], .0135, "steel", .003)
    for s in (-1, 1):
        for i in range(6):
            box((s * .0135 - .0008, s * .0135 + .0008), (-.050 + i * .007, -.047 + i * .007), (.026, .046), "black", .0004)
    box((.0128, .0140), (.018, .052), (.034, .048), "worn", .0005)
    rod((0, .110, .037), (0, .1235, .037), .0062, .0062, "worn")
    box((-.0018, .0018), (.106, .114), (.050, .0585), "worn", .0005)
    for s in (-1, 1):
        box((s * .0056 - .0034, s * .0056 + .0034), (-.048, -.040), (.050, .0585), "black", .0005)
    slide = end("slide")
    begin()
    side([(-.040, .000), (-.010, .000), (-.030, -.094), (-.060, -.090)], .0100, "worn", .002)
    box((-.0145, .0145), (-.071, -.023), (-.108, -.098), "black", .003, (-8, 0, 0))
    return [body, slide, end("mag")]


# --- First-person arms -----------------------------------------------------

def smooth(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


def tube(line, radii, weights, mat, n):
    """Skin round a line of points, closed at both ends."""
    bm = bmesh.new()
    rows, ws, side = [], [], None
    for i, (p, r) in enumerate(zip(line, radii)):
        d = (line[min(i + 1, len(line) - 1)] - line[max(i - 1, 0)]).normalized()
        side = d.orthogonal() if side is None else side
        side = (side - d * side.dot(d)).normalized()
        up = d.cross(side)
        rows.append([bm.verts.new(p + (side * math.cos(math.tau * k / n) + up * math.sin(math.tau * k / n)) * r) for k in range(n)])
        ws += [weights[i]] * n
    for a, b in zip(rows, rows[1:]):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    bm.faces.new(rows[0][::-1])
    bm.faces.new(rows[-1])
    bm.verts.index_update()
    add(bm, mat, weights=ws)


def finger(pts, r=.0092, mat="glove", name=None):
    """A finger through its joints, with a bone between each two. Named f0 (the first finger) to f3, or t."""
    pts = [Vector(p) for p in pts]
    at = [0]
    for a, b in zip(pts, pts[1:]):
        at.append(at[-1] + (b - a).length)
    axis = Vector()
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        axis += (b - a).cross(c - b)
    for j, (a, b) in enumerate(zip(pts, pts[1:])):
        bones.append(["%s_%d" % (name, j), a, b, "%s_%d" % (name, j - 1) if j else "hand", axis.normalized()])
    count = max(8, round(at[-1] / .0028))
    line, radii, weights = [], [], []
    for i in range(count + 1):
        s = at[-1] * i / count
        j = min(sum(1 for q in at[1:-1] if s >= q), len(pts) - 2)
        line.append(pts[j].lerp(pts[j + 1], (s - at[j]) / (at[j + 1] - at[j])))
        near = min(abs(s - q) for q in at[1:-1])
        radii.append(r * (1.02 - .12 * s / at[-1] + .09 * math.exp(-(near / .005) ** 2)))   # thicker at the knuckles
        w = {}
        for q in range(len(pts) - 1):       # handed over gradually at each joint
            k = (smooth((s - at[q]) / .010 + .5) if q else 1) * (1 - smooth((s - at[q + 1]) / .010 + .5) if q < len(pts) - 2 else 1)
            w["%s_%d" % (name, q)] = k
        weights.append(w)
    for _ in range(3):
        line = [line[0]] + [(a + b * 2 + c) / 4 for a, b, c in zip(line, line[1:], line[2:])] + [line[-1]]
    d = (line[-1] - line[-2]).normalized()
    for out, k in ((.45, .88), (.75, .62), (.92, .30)):     # a round tip
        line.append(line[count] + d * r * out)
        radii.append(radii[count] * k)
        weights.append(weights[count])
    tube(line, radii, weights, mat, 12)


def forearm(wrist, elbow, upper=(.05, -.36, .02)):
    """Glove, sleeve and all the way up to the shoulder, in one piece. `upper` leads there from the elbow."""
    w, e = Vector(wrist), Vector(elbow)
    u = e + Vector(upper)
    d, long = (e - w).normalized(), (e - w).length
    bones.insert(0, ["hand", w, w - d * .07, "fore", UP])
    bones.insert(0, ["fore", e, w, "upper", UP])
    bones.insert(0, ["upper", u, e, None, UP])
    def part(a, b, ra, rb, mat, step=.007):
        n = max(1, round((b - a) / step))
        ts = [a + (b - a) * i / n for i in range(n + 1)]
        tube([w + d * t for t in ts], [ra + (rb - ra) * i / n for i in range(n + 1)], [{"fore": smooth((t + .022) / .050), "hand": 1 - smooth((t + .022) / .050)} for t in ts], mat, 20)
    part(-.024, -.004, .020, .029, "glove", .005)
    part(-.006, .055, .029, .032, "glove")
    part(.030, .046, .0335, .0340, "glove_d")
    part(.050, .072, .0385, .0395, "sleeve")
    total = long - .066 + (u - e).length
    count = round(total / .011)
    line, radii, weights = [], [], []
    for i in range(count + 1):
        s = .066 + total * i / count
        line.append(w + d * s if s < long else e + (u - e).normalized() * (s - long))
        t = min(1, (s - .066) / (long - .066)) if s < long else 1 + (s - long) / (total + .066 - long)
        near = math.exp(-((s - long) / .06) ** 2)       # cloth gathers at the elbow
        radii.append((.0365 + .0155 * t if t < 1 else .052 + .022 * (t - 1)) + (.0012 + .0022 * near) * math.sin(s * 210 + 2 * math.sin(s * 31)))
        k = smooth((s - long) / .13 + .5)
        weights.append({"fore": 1 - k, "upper": k})
    for _ in range(8):
        line = [line[0]] + [(a + b * 2 + c) / 4 for a, b, c in zip(line, line[1:], line[2:])] + [line[-1]]
    tube(line, radii, weights, "sleeve", 22)


UP = Vector((0, 0, 1))


def right_hand(half=.0145):
    """Wrapped round the pistol grip, trigger finger forward."""
    begin()
    h = half + .010
    box((half + .001, half + .023), (-.058, .004), (-.078, .004), "glove", .010, (14, 0, 0))
    box((-half - .004, half + .020), (-.074, -.046), (-.066, .000), "glove", .010, (14, 0, 0))
    box((half + .020, half + .026), (-.046, -.006), (-.056, -.010), "glove_d", .003, (14, 0, 0))
    for i in range(3):
        z, y = -.026 - i * .0185, -.002 - i * .007
        finger([(h, y - .012, z), (h, y + .012, z), (0, y + .021, z), (-h + .002, y + .004, z)], name="f%d" % (i + 1))
    finger([(h, -.010, -.004), (h, .024, -.004), (.004, .034, -.012)], .0085, name="f0")
    finger([(-half + .002, -.054, -.002), (-h, -.024, .000), (-h, .008, -.004)], .0095, name="t")
    forearm((.026, -.082, -.044), (.150, -.40, -.215))
    return end("arm_r")


def left_hand(hy, hz, hw):
    """Under the handguard, palm up."""
    begin()
    box((-hw - .010, hw + .006), (hy - .042, hy + .042), (hz - .026, hz - .002), "glove", .010)
    for i in range(4):
        y = hy - .032 + i * .0205
        finger([(hw - .004, y, hz - .015), (hw + .011, y, hz - .004), (hw + .011, y, hz + .022), (hw + .002, y, hz + .036)], name="f%d" % (3 - i))
    finger([(-hw - .008, hy - .034, hz - .012), (-hw - .011, hy - .006, hz + .010), (-hw - .010, hy + .026, hz + .024)], .0098, name="t")
    box((-hw * .8, hw * .8), (hy - .034, hy + .026), (hz - .031, hz - .024), "glove_d", .003)
    forearm((-.030, hy - .066, hz - .034), (-.215, hy - .37, hz - .235), (-.02, -.36, -.01))
    return end("arm_l")


def left_hand_pistol():
    """Cupped over the right hand."""
    begin()
    box((-.050, -.026), (-.052, .018), (-.088, -.012), "glove", .010, (10, 0, 0))
    for i in range(4):
        z, y = -.022 - i * .0185, .010 - i * .006
        finger([(-.040, y, z), (-.026, y + .026, z), (.012, y + .032, z), (.038, y + .012, z)], .0092, name="f%d" % i)
    finger([(-.034, -.034, -.010), (-.030, .002, .006), (-.024, .036, .010)], .0095, name="t")
    forearm((-.046, -.080, -.066), (-.205, -.39, -.235), (-.05, -.36, .02))
    return end("arm_l")


# --- Pickups ---------------------------------------------------------------

def grenade():
    begin()
    ball((0, 0, 0), .030, "olive", (1, 1, 1.22), 3)
    for z in (-.018, -.006, .006, .018):
        r = .030 * math.sqrt(max(0, 1 - (z / .0366) ** 2))
        rod((0, 0, z - .0013), (0, 0, z + .0013), r + .0012, r + .0012, "olive_d", 20)
    rod((0, 0, .030), (0, 0, .052), .0120, .0105, "worn", 12)
    side([(-.004, .050), (-.004, .057), (.016, .057), (.038, .020), (.036, -.006), (.033, -.006), (.033, .018), (.014, .050)], .0055, "steel", .001)
    n = 12
    pts = [(-.022 + 0, -.010 + math.cos(i * math.tau / n) * .011, .048 + math.sin(i * math.tau / n) * .011) for i in range(n + 1)]
    for a, b in zip(pts, pts[1:]):
        rod(a, b, .0014, .0014, "brass", 6)
    rod((-.022, -.004, .050), (.010, -.004, .050), .0013, .0013, "brass", 6)
    return [end("body")]


def ammo(mat, r, length, tip):
    def f():
        begin()
        box((-.045, .045), (-.028, .028), (0, .058), mat, .003)
        box((-.0462, .0462), (-.0292, .0292), (.018, .036), "card", .002)
        for i in range(4):  # loose rounds standing in front of the box
            x = -.030 + i * .020
            rod((x, .044, 0), (x, .044, length * .72), r, r, "brass", 12)
            rod((x, .044, length * .72), (x, .044, length * .80), r, r * .72, "brass", 12)
            rod((x, .044, length * .80), (x, .044, length), r * .68, r * .16, tip, 12)
        return [end("body")]
    return f


MODELS = [
    ("ak", ak), ("carbine", carbine), ("pistol", pistol),
    ("arms_ak", lambda: [right_hand(), left_hand(.315, .004, .0215)]),
    ("arms_carbine", lambda: [right_hand(), left_hand(.215, .016, .0200)]),
    ("arms_pistol", lambda: [right_hand(.0155), left_hand_pistol()]),
    ("grenade", grenade),
    ("ammo_762", ammo("rust", .0062, .062, "copper")),
    ("ammo_556", ammo("olive", .0052, .062, "copper")),
    ("ammo_9", ammo("slate", .0058, .034, "copper")),
]


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(OUT, exist_ok=True)
    roots = {}
    for name, build in MODELS:
        obs = build()
        pick(obs)
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_animations=False)
        surfaces.finish(os.path.join(OUT, name + ".glb"), "guns")
        print("BUILT", name, sum(len(p.vertices) - 2 for o in obs for p in o.data.polygons), "tris")
        file_away(name, obs, (0, 0, 0))
        roots[name] = obs

    # Lay everything out for the .blend and the preview.
    spots = {"ak": (0, 0, .62), "arms_ak": (0, 0, .62), "carbine": (0, 0, .28), "arms_carbine": (0, 0, .28), "pistol": (0, .86, .62),
             "arms_pistol": (0, .86, .62), "grenade": (0, .72, .16), "ammo_762": (0, .86, .12), "ammo_556": (0, 1.0, .12), "ammo_9": (0, 1.14, .12)}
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
    main()
