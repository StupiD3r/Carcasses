"""Builds Island Rogue's five playable characters from scratch: mesh, rig, animations.

Run:  blender --background --factory-startup --python build_characters.py -- <glb output folder>
Writes characters.blend and preview renders next to this file, and one .glb per character.
Characters face -Y in Blender (which becomes +Z in Godot) and stand about 1.75 m tall.
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[sys.argv.index("--") + 1]
FPS = 30
parts = []      # (object, bone) for the character being built
mats = {}

# --- Helpers ---------------------------------------------------------------

def mat(hexcol, metal=0.0, rough=0.8):
    key = (hexcol, metal)
    if key not in mats:
        def lin(c): return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        rgb = [lin(int(hexcol[i:i + 2], 16) / 255) for i in (0, 2, 4)]
        m = bpy.data.materials.new("c_" + hexcol)
        m.use_nodes = True
        b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        b.inputs["Base Color"].default_value = (*rgb, 1)
        b.inputs["Roughness"].default_value = 0.45 if metal else rough
        b.inputs["Metallic"].default_value = metal
        m.diffuse_color = (*rgb, 1)
        mats[key] = m
    return mats[key]


def finish(bm, color, bone, metal=0.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("part")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("part", me)
    bpy.context.collection.objects.link(ob)
    me.materials.append(mat(color, metal))
    parts.append((ob, bone))
    return ob


def box(size, loc, color, bone, top=(1, 1), bevel=0.02, rot=(0, 0, 0), metal=0.0, segs=2, shift=(0, 0)):
    """Bevelled box; `top` scales the upper face, `shift` slides it."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        up = v.co.z > 0
        v.co = Vector((v.co.x * size[0] * (top[0] if up else 1) + (shift[0] if up else 0),
                       v.co.y * size[1] * (top[1] if up else 1) + (shift[1] if up else 0), v.co.z * size[2]))
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=segs, affect='EDGES', profile=0.5)
    xf = Matrix.Translation(loc) @ Matrix.Rotation(math.radians(rot[2]), 4, 'Z') @ \
        Matrix.Rotation(math.radians(rot[1]), 4, 'Y') @ Matrix.Rotation(math.radians(rot[0]), 4, 'X')
    bm.transform(xf)
    return finish(bm, color, bone, metal)


def ball(r, loc, color, bone, scale=(1, 1, 1), sub=2, metal=0.0):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    bm.transform(Matrix.Translation(loc) @ Matrix.Diagonal((*scale, 1)))
    return finish(bm, color, bone, metal)


def limb(a, b, ra, rb, color, bone, n=10, metal=0.0):
    a, b = Vector(a), Vector(b)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=ra, radius2=rb, depth=(b - a).length)
    q = Vector((0, 0, 1)).rotation_difference(b - a)
    bm.transform(Matrix.Translation((a + b) / 2) @ q.to_matrix().to_4x4())
    return finish(bm, color, bone, metal)


def sheet(rings, color, bone, a0=0, a1=360, n=24, thick=0.012, wobble=0.0, center=(0, 0), cap=False, metal=0.0, sq=1.0):
    """Surface of revolution (or part of one). rings: (z, rx, ry[, yoff]). Angle 0 is the front.
    sq < 1 squares the outline off so it clears boxy bodies and heads."""
    bm = bmesh.new()
    full = abs(a1 - a0) >= 360
    cols = n if full else n + 1
    grid = []
    for ri, ring in enumerate(rings):
        z, rx, ry = ring[:3]
        yo = ring[3] if len(ring) > 3 else 0
        row = []
        for i in range(cols):
            t = math.radians(a0 + (a1 - a0) * i / n)
            w = 1 + (wobble * math.sin(i * 2.4) if ri == len(rings) - 1 else 0)
            sx = math.copysign(abs(math.sin(t)) ** sq, math.sin(t))
            cy = math.copysign(abs(math.cos(t)) ** sq, math.cos(t))
            row.append(bm.verts.new((center[0] + sx * rx * w, center[1] + yo - cy * ry * w,
                                     z + (wobble * 0.35 * math.cos(i * 3.1) if ri == len(rings) - 1 else 0))))
        grid.append(row)
    for r0, r1 in zip(grid, grid[1:]):
        for i in range(n):
            j = (i + 1) % cols
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    if cap:
        bm.faces.new(grid[0])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if thick:
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=thick)
    return finish(bm, color, bone, metal)


# --- Body shared by all ----------------------------------------------------

L, R = 1, -1

def side(s): return ".L" if s == L else ".R"


def joints(w=1.0):
    j = {}
    for s in (L, R):
        j["sh", s] = Vector((0.235 * w * s, 0.0, 0.93))
        j["el", s] = Vector((0.315 * w * s, 0.01, 0.73))
        j["wr", s] = Vector((0.365 * w * s, -0.02, 0.55))
        j["hip", s] = Vector((0.105 * w * s, 0.0, 0.50))
        j["kn", s] = Vector((0.115 * w * s, -0.01, 0.29))
        j["an", s] = Vector((0.12 * w * s, 0.0, 0.09))
    return j


def head(skin, brow, iris="2B2622", ears=True, patch=False, mouth="8C4A3C"):
    box((0.40, 0.36, 0.42), (0, 0, 1.28), skin, "head", top=(0.94, 0.94), bevel=0.085, segs=3)
    box((0.29, 0.24, 0.08), (0, -0.025, 1.09), skin, "head", bevel=0.03)     # jaw
    limb((0, 0.0, 0.98), (0, 0, 1.10), 0.085, 0.08, skin, "head")
    box((0.055, 0.07, 0.075), (0, -0.19, 1.245), skin, "head", top=(0.7, 0.5), bevel=0.015, shift=(0, 0.012))
    for s in (L, R):
        if ears:
            box((0.045, 0.08, 0.10), (0.205 * s, 0.01, 1.26), skin, "head", bevel=0.018)
        if patch and s == L:
            continue
        ball(0.034, (0.088 * s, -0.176, 1.305), "FFFFFF", "head", scale=(1, 0.42, 1.18))
        ball(0.021, (0.085 * s, -0.191, 1.302), iris, "head", scale=(1, 0.4, 1.2))
        ball(0.007, (0.078 * s, -0.200, 1.314), "FFFFFF", "head", scale=(1, 0.4, 1), sub=1)
        box((0.085, 0.022, 0.022), (0.09 * s, -0.182, 1.372), brow, "head", bevel=0.007, rot=(0, -7 * s, 0))
    if mouth:
        box((0.085, 0.012, 0.014), (0, -0.178, 1.158), mouth, "head", bevel=0.004)


def arms(j, sleeve, fore, hand, r=0.062, cuff=None):
    for s in (L, R):
        sd = side(s)
        sh, el, wr = j["sh", s], j["el", s], j["wr", s]
        ball(r * 1.18, sh, sleeve, "arm" + sd)
        limb(sh, el, r * 1.08, r * 0.95, sleeve, "arm" + sd)
        ball(r * 0.95, el, fore, "forearm" + sd)
        limb(el, wr, r * 0.92, r * 0.78, fore, "forearm" + sd)
        if cuff:
            d = (wr - el).normalized()
            limb(wr - d * 0.05, wr + d * 0.005, r * 1.08, r * 1.12, cuff, "forearm" + sd)
        d = (wr - el).normalized()
        c = wr + d * 0.055
        box((0.075, 0.10, 0.115), c, hand, "forearm" + sd, bevel=0.028, rot=(0, -14 * s, 0))
        box((0.035, 0.04, 0.065), c + Vector((-0.025 * s, -0.058, 0.012)), hand, "forearm" + sd, bevel=0.013, rot=(18, 0, 0))


def legs(j, thigh, shin, r=0.082, boot=None, foot=None, sole="2E241E", skip=None):
    for s in (L, R):
        sd = side(s)
        hip, kn, an = j["hip", s], j["kn", s], j["an", s]
        limb(hip + Vector((0, 0, 0.03)), kn, r * 1.1, r, thigh, "leg" + sd)
        if s == skip:
            continue
        ball(r * 0.93, kn, shin, "shin" + sd)
        limb(kn, an, r * 0.93, r * 0.82, shin, "shin" + sd)
        if boot:
            limb(an + Vector((0, 0, -0.02)), an + Vector((0, 0, 0.135)), r * 0.98, r * 1.14, boot, "shin" + sd)
            limb(an + Vector((0, 0, 0.115)), an + Vector((0, 0, 0.15)), r * 1.22, r * 1.22, sole, "shin" + sd)
            box((0.145, 0.25, 0.10), (an.x, -0.045, 0.068), boot, "shin" + sd, top=(0.86, 0.72), bevel=0.03, shift=(0, 0.025))
            box((0.155, 0.262, 0.03), (an.x, -0.045, 0.015), sole, "shin" + sd, bevel=0.008)
        elif foot:
            box((0.125, 0.22, 0.075), (an.x, -0.045, 0.038), foot, "shin" + sd, top=(0.85, 0.6), bevel=0.026, shift=(0, 0.035))
            for k in range(4):
                ball(0.017, (an.x + (k - 1.5) * 0.029, -0.155, 0.02), foot, "shin" + sd, sub=1)


def torso(color, w=1.0, hips=None, belt=None, buckle=None):
    box((0.37 * w, 0.23 * w, 0.40), (0, 0, 0.80), color, "spine", top=(1.12, 1.0), bevel=0.055, segs=3)
    box((0.35 * w, 0.225 * w, 0.17), (0, 0, 0.555), hips or color, "hips", bevel=0.045)
    if belt:
        box((0.385 * w, 0.255 * w, 0.055), (0, 0, 0.625), belt, "hips", bevel=0.012)
    if buckle:
        box((0.075, 0.022, 0.062), (0, -0.131 * w, 0.625), buckle, "hips", bevel=0.008, metal=0.8)


# --- The five characters ---------------------------------------------------

def castaway():
    j = joints()
    skin, hair, shirt = "D99A6C", "6B3E22", "EFE3C8"
    head(skin, hair, iris="2F6B62")
    # Scruffy hair and beard.
    box((.425, .20, .32), (0, .115, 1.29), hair, "head", bevel=.06)
    for k, (x, a) in enumerate([(-.15, 12), (-.05, -8), (.05, 10), (.15, -12)]):
        box((.12, .09, .15), (x, .165, 1.13 - .02 * (k % 2)), hair, "head", bevel=.03, rot=(-8, a, 0), top=(1.15, 1.2))
    for x, a in [(-.12, 20), (-.01, -10), (.11, -22)]:
        box((.13, .06, .08), (x, -.158, 1.43), hair, "head", bevel=.022, rot=(0, a, 0))
    for s in (L, R):
        box((.05, .10, .17), (.20 * s, -.05, 1.35), hair, "head", bevel=.018)
    for x, y, z, r in [(0, -.155, 1.085, .07), (-.075, -.135, 1.10, .06), (.075, -.135, 1.10, .06), (-.135, -.09, 1.14, .055), (.135, -.09, 1.14, .055), (0, -.13, 1.03, .05)]:
        ball(r, (x, y, z), hair, "head", sub=1)
    for s in (L, R):
        box((0.075, 0.03, 0.026), (0.036 * s, -0.196, 1.188), hair, "head", bevel=0.01, rot=(0, 14 * s, 0))
    # Frayed straw hat with a red band.
    sheet([(1.63, .02, .02), (1.625, .11, .10), (1.585, .165, .155), (1.46, .205, .195)], "E3BE6A", "head", cap=True)
    sheet([(1.52, .200, .190), (1.462, .214, .204)], "C8412F", "head")
    sheet([(1.468, .20, .19), (1.455, .29, .28), (1.425, .385, .37)], "E3BE6A", "head", n=28, wobble=0.045)
    # Open torn shirt over a bare chest.
    torso(skin, hips="2F7F7A")
    sheet([(1.015, .17, .10), (.985, .222, .132), (.80, .220, .134), (.62, .212, .138), (.555, .218, .146)], shirt, "spine", a0=14, a1=346, n=30, wobble=0.05, sq=.55)
    limb((-0.05, -0.12, 0.99), (0, -0.143, 0.90), .008, .008, "5A3A22", "spine", 6)
    limb((0.05, -0.12, 0.99), (0, -0.143, 0.90), .008, .008, "5A3A22", "spine", 6)
    ball(0.03, (0, -0.15, 0.885), "F7D7C4", "spine", scale=(1, .5, 1.15), sub=1)
    # Rope belt with a hanging knot.
    for z, c in ((.642, "B98B4E"), (.612, "A67A40")):
        sheet([(z + .013, .222, .150), (z, .230, .158), (z - .013, .222, .150)], c, "hips", n=28, thick=.012, sq=.55)
    limb((.06, -.165, .615), (.075, -.175, .50), .015, .012, "B98B4E", "hips", 6)
    limb((.085, -.165, .615), (.115, -.17, .53), .015, .012, "B98B4E", "hips", 6)
    arms(j, shirt, skin, skin)
    for s in (L, R):
        limb(j["el", s] + Vector((-.012 * s, 0, .035)), j["el", s] + Vector((.006 * s, 0, -.012)), .073, .078, "D8C9A6", "arm" + side(s))
    # Rolled-up trousers, bare feet.
    legs(j, "2F7F7A", skin, r=0.076, foot=skin)
    for s in (L, R):
        limb(j["kn", s] + Vector((0, 0, -.03)), j["kn", s] + Vector((0, 0, .03)), .094, .092, "276A66", "leg" + side(s))
    box((.075, .02, .07), (.115, -.082, .42), "D9A441", "leg.L", bevel=.004, rot=(0, 9, 0))


def ranger():
    j = joints(0.93)
    skin, hair, green, leather = "8E5637", "2A1B17", "3F7A3A", "7A4B2A"
    head(skin, hair, iris="3B2412", mouth="6B2F2A")
    # Swept fringe and a long braid over the shoulder.
    box((.40, .10, .10), (0, -.145, 1.465), hair, "head", bevel=.035, rot=(-12, 0, 0))
    box((.16, .05, .12), (-.105, -.182, 1.41), hair, "head", top=(1.3, 1), bevel=.02, rot=(0, 24, 0))
    for s in (L, R):
        box((.05, .13, .22), (.198 * s, -.08, 1.30), hair, "head", bevel=.02)
    for k, (x, y, z) in enumerate([(-.18, -.10, 1.14), (-.185, -.135, 1.065), (-.18, -.155, .99), (-.172, -.162, .915), (-.165, -.162, .845)]):
        ball(.046 - k * .003, (x, y, z), hair, "spine" if k > 1 else "head", scale=(1, .85, 1), sub=1)
    box((.055, .055, .03), (-.163, -.162, .80), "D8A33A", "spine", bevel=.008, metal=.7)
    ball(.034, (-.16, -.162, .765), hair, "spine", scale=(.8, .8, 1.3), sub=1)
    # Hood and cloak.
    sheet([(1.60, .02, .03, .06), (1.575, .13, .15, .05), (1.49, .215, .225, .035), (1.32, .245, .245, .03), (1.16, .235, .235, .035), (1.03, .215, .19, .02)],
          green, "head", a0=46, a1=314, n=24, thick=.022)
    sheet([(1.605, .02, .03, .06), (1.58, .135, .155, .05), (1.50, .222, .232, .035)], green, "head", a0=-46, a1=46, n=8, thick=.022)
    sheet([(1.06, .15, .13), (1.01, .25, .165), (.94, .30, .185), (.87, .315, .195)], "356A32", "spine", n=28, thick=.018, sq=.75)
    sheet([(.95, .27, .18), (.75, .29, .215), (.50, .32, .26), (.30, .345, .30)], green, "spine", a0=92, a1=268, n=18, thick=.016, wobble=.05)
    ball(.034, (0, -.20, .955), "D8A33A", "spine", scale=(1, .5, 1), metal=.7)
    # Tunic, strap, belt and pouch.
    torso("C9A877", w=.90, hips="C9A877", belt=leather, buckle="D8A33A")
    sheet([(.62, .185, .125), (.50, .215, .155), (.42, .225, .165)], "C9A877", "hips", n=20, thick=.014)
    box((.055, .02, .46), (.0, -.118, .78), leather, "spine", bevel=.006, rot=(0, -38, 0))
    box((.10, .06, .10), (.16, -.12, .565), leather, "hips", bevel=.02, rot=(0, 0, 22))
    arms(j, "C9A877", leather, skin, r=.053, cuff="5E381F")
    legs(j, "4A4036", "4A4036", r=.07, boot=leather)
    # Quiver with arrows.
    limb((.10, .245, .62), (-.12, .26, 1.03), .062, .078, "5E381F", "spine", 12)
    limb((-.105, .259, 1.0), (-.125, .261, 1.04), .087, .087, "D8A33A", "spine", 12)
    for dx, dy, c in [(-.03, -.02, "D94F3D"), (.03, .0, "F2EBDD"), (0, .03, "D94F3D"), (-.035, .03, "F2EBDD")]:
        a = Vector((-.12 + dx, .26 + dy, 1.0))
        b = a + Vector((-.095, .007, .20))
        limb(a, b, .008, .008, "C79A5B", "spine", 6)
        box((.05, .008, .085), b - Vector((-.012, 0, .03)), c, "spine", bevel=0, rot=(0, -25, 0))
        box((.008, .05, .085), b - Vector((-.012, 0, .03)), c, "spine", bevel=0, rot=(0, -25, 0))


def pirate():
    j = joints(1.04)
    skin, hair, coat, gold = "E0A880", "1F1A1C", "23395B", "E0AE3C"
    head(skin, hair, iris="3A2A1C", patch=True, mouth=None)
    # Eyepatch.
    box((.10, .02, .095), (.09, -.184, 1.30), "17151A", "head", bevel=.02, top=(1.15, 1))
    box((.415, .375, .022), (0, 0, 1.352), "17151A", "head", bevel=.007, rot=(0, 9, 0))
    # Big black beard with two beaded tails, and a moustache.
    box((.33, .16, .15), (0, -.12, 1.105), hair, "head", top=(1.08, 1), bevel=.05)
    box((.22, .13, .13), (0, -.145, 1.00), hair, "head", top=(1.25, 1.1), bevel=.045)
    for s in (L, R):
        limb((.05 * s, -.165, .97), (.075 * s, -.18, .84), .038, .014, hair, "head", 8)
        limb((.062 * s, -.172, .90), (.066 * s, -.175, .88), .036, .036, gold, "head", 8, metal=.8)
        box((.115, .045, .04), (.055 * s, -.205, 1.185), hair, "head", bevel=.015, rot=(0, 16 * s, 0))
        box((.05, .20, .24), (.20 * s, .06, 1.24), hair, "head", bevel=.02)
    ball(.018, (-.235, -.005, 1.195), gold, "head", metal=.8, sub=1)
    box((.425, .22, .38), (0, .11, 1.27), hair, "head", bevel=.05)
    # Tricorn hat with gold trim and a feather.
    sheet([(1.645, .02, .02), (1.64, .12, .115), (1.60, .185, .178), (1.44, .215, .205)], "2A2024", "head", cap=True)
    bm = bmesh.new()
    inner, outer = [], []
    n = 36
    trim = []
    for i in range(n):
        t = i / n * math.tau
        c = math.cos(3 * t)
        r = .335 + .085 * c
        z = 1.47 + .135 * (1 - c) / 2
        inner.append(bm.verts.new((math.sin(t) * .205, -math.cos(t) * .195, 1.452)))
        outer.append(bm.verts.new((math.sin(t) * r, -math.cos(t) * r, z)))
        trim.append(Vector((math.sin(t) * r, -math.cos(t) * r, z)))
    for i in range(n):
        k = (i + 1) % n
        bm.faces.new((inner[i], inner[k], outer[k], outer[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=.018)
    finish(bm, "2A2024", "head")
    for i in range(n):
        limb(trim[i], trim[(i + 1) % n], .013, .013, gold, "head", 6, metal=.8)
    for k in range(6):
        t = k / 5
        box((.022, .085 - .04 * t, .085), (-.215 - .05 * t, .06 + .17 * t, 1.60 + .17 * math.sin(t * 2.2)), "D8402F" if k < 5 else "F4EDE0",
            "head", bevel=.01, rot=(-50 + 55 * t, -12, 0))
    # Long coat over a white shirt, red sash.
    torso("F4EDE0", hips="3A2F2B")
    sheet([(1.025, .17, .105), (.99, .234, .134), (.80, .230, .138), (.62, .222, .145)], coat, "spine", a0=16, a1=344, n=28, thick=.02, sq=.55)
    sheet([(.63, .226, .150), (.45, .258, .19), (.24, .295, .235)], coat, "hips", a0=24, a1=336, n=28, thick=.02, sq=.7)
    for s in (L, R):
        limb((.115 * s, -.135, .99), (.128 * s, -.142, .64), .014, .014, gold, "spine", 6, metal=.8)
        for z in (.90, .82, .74):
            ball(.019, (.165 * s, -.122, z), gold, "spine", scale=(1, .6, 1), metal=.8, sub=1)
        # Epaulettes.
        sheet([(1.035, .03, .03), (1.02, .085, .09), (.985, .10, .105)], gold, "arm" + side(s), n=12, center=(.255 * s, 0), cap=True, metal=.8)
    box((.485, .325, .085), (0, 0, .635), "B8322B", "hips", bevel=.02)
    box((.075, .03, .24), (-.115, -.172, .50), "B8322B", "hips", top=(.7, 1), bevel=.01, rot=(4, 5, 0))
    box((.07, .03, .19), (-.05, -.175, .53), "9C2823", "hips", top=(.7, 1), bevel=.01, rot=(4, -5, 0))
    box((.09, .025, .085), (.05, -.165, .635), gold, "hips", bevel=.01, metal=.8)
    arms(j, coat, coat, skin, r=.064, cuff="F4EDE0")
    for s in (L, R):
        d = (j["wr", s] - j["el", s]).normalized()
        limb(j["wr", s] - d * .075, j["wr", s] - d * .02, .078, .086, gold, "forearm" + side(s), metal=.8)
    # One boot, one peg leg.
    legs(j, "3A2F2B", "3A2F2B", r=.08, boot="2A2024", sole="14100F", skip=R)
    kn = j["kn", R]
    ball(.082, kn, "3A2F2B", "shin.R")
    limb(kn + Vector((0, 0, .01)), kn + Vector((0, 0, -.07)), .092, .078, "5C3820", "shin.R", 12)
    limb(kn + Vector((0, 0, -.06)), (kn.x, kn.y, .02), .042, .030, "A8713F", "shin.R", 10)
    limb((kn.x, kn.y, .03), (kn.x, kn.y, 0), .036, .038, "6E6E74", "shin.R", 10, metal=.8)


def guardian():
    j = joints(1.16)
    skin, steel, dark, blue = "C98B63", "AEB8C4", "6D7886", "2F5FA8"
    head(skin, "3A2A20", iris="2C4E7A", ears=False)
    # Open-faced helmet with cheek guards, nose guard and a blue crest.
    sheet([(1.555, .02, .02), (1.545, .11, .105), (1.49, .205, .195), (1.40, .232, .222)], steel, "head", cap=True, thick=.02, metal=.7, sq=.75)
    sheet([(1.41, .230, .220), (1.25, .234, .222), (1.09, .228, .216)], steel, "head", a0=50, a1=310, n=24, thick=.02, metal=.7, sq=.65)
    sheet([(1.425, .238, .228), (1.385, .243, .233)], "D9A93F", "head", metal=.8, thick=.016, sq=.7)
    box((.034, .03, .15), (0, -.222, 1.335), steel, "head", bevel=.008, metal=.7, top=(1.5, 1))
    for s in (L, R):
        box((.075, .11, .20), (.185 * s, -.135, 1.16), steel, "head", bevel=.02, metal=.7, rot=(0, 0, 38 * s))
        ball(.022, (.246 * s, -.03, 1.37), "D9A93F", "head", metal=.8, sub=1)
    for k in range(9):
        t = math.radians(-52 + k * 19)
        box((.055, .085, .15), (0, math.sin(t) * .24 + .01, 1.375 + math.cos(t) * .245), blue if k % 2 else "3A70C2", "head", bevel=.014, rot=(-math.degrees(t), 0, 0), top=(.8, 1.15))
    # Breastplate with a gold emblem, blue tabard.
    torso(dark, w=1.16, hips="38424F", belt="5B3B22", buckle="D9A93F")
    box((.45, .30, .33), (0, -.005, .855), steel, "spine", top=(1.06, .92), bevel=.075, segs=3, metal=.7)
    box((.05, .03, .33), (0, -.152, .85), steel, "spine", bevel=.012, metal=.7)
    ball(.055, (0, -.158, .90), "D9A93F", "spine", scale=(1, .4, 1.2), metal=.8, sub=1)
    sheet([(1.075, .13, .125), (1.02, .165, .145)], steel, "spine", thick=.022, metal=.7)
    box((.19, .02, .30), (0, -.163, .47), blue, "hips", bevel=.006, rot=(3, 0, 0))
    box((.19, .02, .30), (0, .163, .47), blue, "hips", bevel=.006, rot=(-3, 0, 0))
    box((.19, .024, .03), (0, -.171, .335), "D9A93F", "hips", bevel=.005, metal=.8, rot=(3, 0, 0))
    for s in (L, R):
        box((.13, .27, .19), (.175 * s, 0, .515), steel, "hips", bevel=.03, metal=.7, rot=(0, -10 * s, 0), top=(.75, .9))
    arms(j, dark, steel, "4A3626", r=.072, cuff="D9A93F")
    for s in (L, R):
        # Layered pauldrons.
        c = j["sh", s]
        sheet([(1.09, .02, .02), (1.075, .09, .10), (1.02, .135, .15), (.96, .15, .165)], steel, "arm" + side(s), n=14, center=(c.x + .02 * s, 0), cap=True, thick=.02, metal=.7)
        sheet([(.965, .142, .155), (.90, .135, .145)], dark, "arm" + side(s), n=14, center=(c.x + .035 * s, 0), thick=.018, metal=.7)
        sheet([(.972, .155, .17), (.95, .158, .173)], "D9A93F", "arm" + side(s), n=14, center=(c.x + .02 * s, 0), thick=.014, metal=.8)
    legs(j, "38424F", steel, r=.088, boot=dark, sole="2A3038")
    for s in (L, R):
        k = j["kn", s]
        box((.12, .07, .12), (k.x, k.y - .075, k.z), steel, "shin" + side(s), bevel=.028, metal=.7)
        ball(.02, (k.x, k.y - .115, k.z), "D9A93F", "shin" + side(s), metal=.8, sub=1)
    # Round shield on the back.
    y = .235
    limb((0, y - .02, .80), (0, y + .02, .80), .27, .27, "D9A93F", "spine", 20, metal=.8)
    limb((0, y, .80), (0, y + .035, .80), .235, .225, blue, "spine", 20)
    box((.06, .02, .42), (0, y + .038, .80), "E9EDF2", "spine", bevel=.006)
    box((.42, .02, .06), (0, y + .038, .80), "E9EDF2", "spine", bevel=.006)
    ball(.065, (0, y + .035, .80), "D9A93F", "spine", scale=(1, .6, 1), metal=.8)


def engineer():
    j = joints(1.0)
    skin, hair, orange, shirt = "F0C29E", "C4552B", "D97A2B", "3E6E8E"
    head(skin, hair, iris="3F7A4A", mouth="A85A4A")
    # Ginger hair in a bun, freckles.
    box((.42, .22, .32), (0, .10, 1.265), hair, "head", bevel=.055)
    for x, z, a in [(-.12, 1.425, 18), (-.02, 1.44, 5), (.10, 1.43, -16)]:
        box((.13, .06, .075), (x, -.165, z), hair, "head", bevel=.022, rot=(0, a, 0))
    for s in (L, R):
        box((.045, .09, .20), (.197 * s, -.09, 1.29), hair, "head", bevel=.018)
        for dx, dz in [(.0, 0), (.028, .012), (.05, -.006)]:
            ball(.0065, ((.065 + dx) * s, -.182, 1.235 + dz), "C98058", "head", sub=1)
    ball(.085, (0, .245, 1.27), hair, "head")
    limb((0, .19, 1.27), (0, .215, 1.27), .06, .06, "3E6E8E", "head", 12)
    # Hard hat with a lamp, goggles pushed up on it.
    sheet([(1.615, .02, .02), (1.605, .11, .115), (1.55, .195, .20), (1.44, .228, .225)], "F2C230", "head", cap=True, thick=.02, sq=.8)
    sheet([(1.455, .225, .222), (1.44, .255, .275)], "F2C230", "head", thick=.018)
    box((.20, .13, .018), (0, -.275, 1.443), "F2C230", "head", bevel=.007, rot=(7, 0, 0))
    box((.05, .38, .035), (0, .0, 1.60), "D9A71F", "head", bevel=.012)
    sheet([(1.515, .218, .218), (1.482, .230, .228)], "3A3230", "head", thick=.014, sq=.8)
    for s in (L, R):
        limb((.068 * s, -.195, 1.503), (.075 * s, -.255, 1.512), .058, .054, "8A6A3A", "head", 14, metal=.7)
        limb((.074 * s, -.25, 1.511), (.0755 * s, -.262, 1.513), .043, .043, "7FD6E8", "head", 14)
    # Dungarees with straps and pocket over a rolled shirt.
    torso(shirt, hips=orange, belt="5B3B22", buckle="C9CDD2")
    box((.27, .03, .235), (0, -.122, .775), orange, "spine", bevel=.014, top=(.86, 1))
    box((.13, .02, .09), (0, -.142, .775), "B9601D", "spine", bevel=.008)
    limb((-.03, -.15, .80), (-.03, -.15, .865), .009, .009, "F2C230", "spine", 6)
    limb((.012, -.15, .80), (.012, -.15, .85), .010, .010, "D8D8DC", "spine", 6)
    for s in (L, R):
        box((.05, .02, .16), (.105 * s, -.112, .935), orange, "spine", bevel=.006, rot=(-14, 6 * s, 0))
        box((.05, .20, .02), (.115 * s, 0, 1.012), orange, "spine", bevel=.006)
        ball(.018, (.10 * s, -.14, .875), "E8E8EC", "spine", scale=(1, .6, 1), metal=.7, sub=1)
        box((.055, .02, .33), (.10 * s, .122, .83), orange, "spine", bevel=.006)
    arms(j, shirt, skin, "7A4B2A", r=.058, cuff="5E381F")
    for s in (L, R):
        limb(j["el", s] + Vector((-.012 * s, 0, .035)), j["el", s] + Vector((.006 * s, 0, -.012)), .069, .073, "2F5873", "arm" + side(s))
    legs(j, orange, orange, r=.078, boot="4A352A", sole="221A16")
    for s in (L, R):
        box((.11, .03, .10), (.115 * s, -.082, .30), "B9601D", "shin" + side(s), bevel=.01)
    # Wrench on the hip.
    box((.03, .022, .22), (.225, -.03, .53), "B4BAC2", "hips", bevel=.007, metal=.8)
    for dy in (-.028, .028):
        box((.03, .026, .07), (.225, -.03 + dy, .655), "B4BAC2", "hips", bevel=.007, metal=.8)
    box((.03, .075, .035), (.225, -.03, .625), "B4BAC2", "hips", bevel=.007, metal=.8)
    # Steam backpack: boiler, pipe and gauge.
    box((.27, .10, .30), (0, .175, .80), "6B4A30", "spine", bevel=.025)
    for s in (L, R):
        limb((.075 * s, .245, .66), (.075 * s, .245, .93), .062, .062, "C07A3C", "spine", 14, metal=.8)
        ball(.062, (.075 * s, .245, .93), "C07A3C", "spine", scale=(1, 1, .7), metal=.8)
        for z in (.72, .87):
            limb((.075 * s, .245, z - .011), (.075 * s, .245, z + .011), .067, .067, "E0B060", "spine", 14, metal=.8)
    limb((.075, .245, .96), (.075, .25, 1.09), .022, .022, "7C828C", "spine", 10, metal=.8)
    limb((.075, .25, 1.08), (.075, .25, 1.115), .034, .034, "7C828C", "spine", 10, metal=.8)
    limb((0, .29, .80), (0, .318, .80), .042, .042, "E0B060", "spine", 14, metal=.8)
    limb((0, .316, .80), (0, .323, .80), .033, .033, "F4F0E4", "spine", 14)
    box((.008, .008, .03), (.006, .325, .81), "C8322B", "spine", bevel=0, rot=(0, 30, 0))


# --- Rig and animation -----------------------------------------------------

def rig(name, w):
    j = joints(w)
    arm = bpy.data.armatures.new(name + "_rig")
    ob = bpy.data.objects.new(name, arm)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    def bone(n, a, b, parent=None):
        e = arm.edit_bones.new(n)
        e.head, e.tail = a, b
        e.parent = arm.edit_bones.get(parent) if parent else None
    bone("root", (0, 0, 0), (0, 0, .2))
    bone("hips", (0, 0, .52), (0, 0, .64), "root")
    bone("spine", (0, 0, .64), (0, 0, 1.0), "hips")
    bone("head", (0, 0, 1.03), (0, 0, 1.45), "spine")
    for s in (L, R):
        d = side(s)
        bone("arm" + d, j["sh", s], j["el", s], "spine")
        bone("forearm" + d, j["el", s], j["wr", s], "arm" + d)
        bone("leg" + d, j["hip", s], j["kn", s], "hips")
        bone("shin" + d, j["kn", s], j["an", s], "leg" + d)
    bpy.ops.object.mode_set(mode='OBJECT')
    for ob_, b in parts:
        g = ob_.vertex_groups.new(name=b)
        g.add(range(len(ob_.data.vertices)), 1.0, 'REPLACE')
    bpy.ops.object.select_all(action='DESELECT')
    for ob_, _ in parts:
        ob_.select_set(True)
    body = parts[0][0]
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    body.name = name + "_mesh"
    body.data.name = body.name
    body.parent = ob
    m = body.modifiers.new("Armature", 'ARMATURE')
    m.object = ob
    for pb in ob.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    return ob, body


def pose(ob, frame, rots, move=(0, 0, 0)):
    """rots: bone -> (x, y, z) degrees about world axes. -x swings a limb forward."""
    for pb in ob.pose.bones:
        rx, ry, rz = rots.get(pb.name, (0, 0, 0))
        q = Quaternion((0, 0, 1), math.radians(rz)) @ Quaternion((0, 1, 0), math.radians(ry)) @ Quaternion((1, 0, 0), math.radians(rx))
        rest = pb.bone.matrix_local.to_quaternion()
        pb.rotation_quaternion = rest.inverted() @ q @ rest
        pb.keyframe_insert("rotation_quaternion", frame=frame)
        if pb.name == "root":
            pb.location = rest.inverted() @ Vector(move)
            pb.keyframe_insert("location", frame=frame)


def animate(ob):
    ad = ob.animation_data_create()
    def clip(name, keys):
        ad.action = bpy.data.actions.new(name + "|" + ob.name)
        ad.action.use_fake_user = True
        for k in keys:
            pose(ob, *k)
        return ad.action
    acts = {}
    rest = {"arm.L": (0, -3, 0), "arm.R": (0, 3, 0), "forearm.L": (-12, 0, 0), "forearm.R": (-12, 0, 0)}
    breath = {"spine": (2, 0, 0), "head": (-1.5, 0, 2), "arm.L": (2, -7, 0), "arm.R": (2, 7, 0), "forearm.L": (-17, 0, 0), "forearm.R": (-17, 0, 0)}
    acts["idle"] = clip("idle", [(0, rest), (30, breath), (60, rest)])

    def gait(a, lean, knee, armbend, dur, bob):
        def st(s, lift):
            o = {"spine": (lean, 0, 6 * s), "head": (-lean * .7, 0, -5 * s), "leg.L": (-a * s, 0, 0), "leg.R": (a * s, 0, 0),
                 "shin.L": (4 if s > 0 else knee * .55, 0, 0), "shin.R": (4 if s < 0 else knee * .55, 0, 0),
                 "arm.L": (a * .85 * s, -4, 0), "arm.R": (-a * .85 * s, 4, 0), "forearm.L": (-armbend, 0, 0), "forearm.R": (-armbend, 0, 0)}
            return o
        def mid(s):   # leg on side s is passing forward
            return {"spine": (lean, 0, 0), "head": (-lean * .7, 0, 0), "leg.L": (-a * .45 if s > 0 else 3, 0, 0), "leg.R": (-a * .45 if s < 0 else 3, 0, 0),
                    "shin.L": (knee if s > 0 else 2, 0, 0), "shin.R": (knee if s < 0 else 2, 0, 0),
                    "arm.L": (0, -4, 0), "arm.R": (0, 4, 0), "forearm.L": (-armbend, 0, 0), "forearm.R": (-armbend, 0, 0)}
        q = dur // 4
        return [(0, st(1, 0), (0, 0, -bob)), (q, mid(-1), (0, 0, bob)), (2 * q, st(-1, 0), (0, 0, -bob)), (3 * q, mid(1), (0, 0, bob)), (4 * q, st(1, 0), (0, 0, -bob))]
    acts["walk"] = clip("walk", gait(28, 3, 42, 18, 28, .012))
    acts["sprint"] = clip("sprint", gait(46, 13, 80, 75, 20, .03))
    cheer = lambda up, n: {"arm.R": (-150 if up else -125, 12, 0), "forearm.R": (-25 if up else -60, 0, 0), "arm.L": (6, -14, 0), "forearm.L": (-55, 0, 0),
                           "head": (n, 0, 4), "spine": (-4, 0, 0)}
    acts["emote-yes"] = clip("emote-yes", [(0, rest), (7, cheer(True, -8), (0, 0, .06)), (13, cheer(False, 12)), (19, cheer(True, -8), (0, 0, .05)), (25, cheer(False, 12)), (34, rest)])
    acts["attack-melee-right"] = clip("attack-melee-right", [(0, rest), (5, {"arm.R": (-165, 0, 0), "forearm.R": (-50, 0, 0), "spine": (-8, 0, -18), "arm.L": (-25, -10, 0), "forearm.L": (-40, 0, 0)}),
        (9, {"arm.R": (-40, 0, 0), "forearm.R": (-10, 0, 0), "spine": (16, 0, 22), "arm.L": (25, -12, 0), "forearm.L": (-30, 0, 0), "leg.R": (12, 0, 0), "leg.L": (-16, 0, 0)}), (18, rest)])
    flop = {"root": (88, 0, 0), "arm.L": (-15, -60, 0), "arm.R": (-15, 60, 0), "leg.L": (-10, -8, 0), "leg.R": (4, 8, 0), "shin.L": (14, 0, 0), "head": (-6, 0, 18)}
    acts["die"] = clip("die", [(0, rest), (6, {"spine": (-14, 0, 0), "head": (-16, 0, 0), "arm.L": (-40, -30, 0), "arm.R": (-40, 30, 0), "shin.L": (18, 0, 0), "shin.R": (18, 0, 0)}), (17, flop, (0, 0, .16)), (22, {**flop, "root": (85, 0, 0)}, (0, 0, .19)), (26, flop, (0, 0, .16))])
    return acts


# --- Build everything ------------------------------------------------------

def main():
    global parts
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    scene = bpy.context.scene
    scene.render.fps = FPS
    os.makedirs(OUT, exist_ok=True)
    built = []
    for name, fn, w in [("castaway", castaway, 1.0), ("ranger", ranger, .93), ("pirate", pirate, 1.04), ("guardian", guardian, 1.16), ("engineer", engineer, 1.0)]:
        parts = []
        fn()
        ob, body = rig(name, w)
        acts = animate(ob)
        # NLA tracks give the exporter clean clip names.
        ad = ob.animation_data
        ad.action = None
        for clip, act in acts.items():
            tr = ad.nla_tracks.new()
            tr.name = clip
            tr.strips.new(clip, 0, act)
            tr.mute = True
        for pb in ob.pose.bones:
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.location = (0, 0, 0)
        bpy.ops.object.select_all(action='DESELECT')
        ob.select_set(True)
        body.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True,
                                  export_animations=True, export_animation_mode='NLA_TRACKS', export_yup=True, export_apply=False)
        tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
        zs = [v.co.z for v in body.data.vertices]
        print("BUILT %s tris=%d height=%.2f..%.2f materials=%d" % (name, tris, min(zs), max(zs), len(body.data.materials)))
        built.append((ob, acts))

    # Line them up for the .blend and the preview renders.
    for i, (ob, acts) in enumerate(built):
        ob.location.x = (i - 2) * 1.05
        tr = ob.animation_data.nla_tracks["idle"]
        tr.mute = False
    scene.frame_set(0)
    def light(kind, loc, energy, size=4, col=(1, 1, 1)):
        d = bpy.data.lights.new("light", kind)
        d.energy = energy
        d.color = col
        if kind == 'AREA':
            d.size = size
        o = bpy.data.objects.new("light", d)
        o.location = loc
        o.rotation_euler = (Vector((0, 0, .8)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(o)
        return o
    light('AREA', (-3, -5, 5), 420, 4, (1, .96, .9))
    light('AREA', (4, -4, 2.5), 170, 5, (.8, .9, 1))
    light('AREA', (1, 5, 4), 380, 4)
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value = (.32, .38, .46, 1)
    bg.inputs[1].default_value = .7
    gm = bpy.data.meshes.new("floor")
    gm.from_pydata([(-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0)], [], [(0, 1, 2, 3)])
    fl = bpy.data.objects.new("floor", gm)
    gm.materials.append(mat("5C6B7A"))
    scene.collection.objects.link(fl)
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cd.lens = 60
    scene.render.engine = 'BLENDER_EEVEE'
    scene.view_settings.view_transform = 'Standard'
    scene.eevee.taa_render_samples = 16
    scene.render.resolution_x, scene.render.resolution_y = 1700, 720
    def shoot(file, loc, target):
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(HERE, file)
        bpy.ops.render.render(write_still=True)
    shoot("preview_front.png", (0, -9.6, 1.55), (0, 0, .86))
    for ob, _ in built:
        ob.rotation_euler.z = math.radians(145)
    shoot("preview_back.png", (0, -9.6, 1.55), (0, 0, .86))
    # Same five in motion, one clip each.
    for (ob, _), clip, fr in zip(built, ["walk", "attack-melee-right", "emote-yes", "sprint", "die"], [0, 5, 7, 0, 26]):
        ob.rotation_euler.z = math.radians(-35 if clip != "die" else 0)
        for tr in ob.animation_data.nla_tracks:
            tr.mute = tr.name != clip
        st = ob.animation_data.nla_tracks[clip].strips[0]
        st.frame_start -= fr
        st.frame_end = st.frame_start + st.action.frame_range[1]
    shoot("preview_motion.png", (0, -9.6, 1.55), (0, 0, .86))
    for (ob, _) in built:
        ob.rotation_euler.z = 0
        for tr in ob.animation_data.nla_tracks:
            tr.mute = tr.name != "idle"
            st = tr.strips[0]
            st.frame_start = 0
            st.frame_end = st.action.frame_range[1]
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "characters.blend"))
    print("DONE")


main()
