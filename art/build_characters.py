"""Builds Carcasses' six tactical survivors: mesh, vertex colours, rig, animations.

Run:  blender --background --factory-startup --python build_characters.py -- <glb output folder>
Set ONLY=pmc,nomad to build just those, and QUICK=1 to skip the .blend and the pictures.
Writes characters.blend and preview renders next to this file, and one .glb per character: the
full model (about 96,000 triangles), "mid" for further off and "far" for casting shadows.
Characters face -Y in Blender (+Z in Godot) and stand about 1.8 m tall. The backpack is its own
mesh ("pack") so it can be hidden. Colour and shading live in vertex colours, not textures.
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import surfaces, flesh

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[sys.argv.index("--") + 1]
L, R = 1, -1

# Palette, from the reference board.
OLIVE, OLIVE_D, TAN, BLACK, CHAR = "5F5F48", "484839", "8C7B66", "26262A", "3A3A3E"
BROWN_D, RUST, SAND, SLATE, NAVY = "3A2F28", "74342B", "B0A07A", "5D666E", "3B4155"
PANTS, BOOT, SOLE, SKIN, SKIN_D, STEEL = "4F4A41", "57473A", "1E1B1A", "C08E6E", "9A6B4E", "6A6E73"

parts = []          # (object, weight, group)
group = "body"
T = []              # torso profile of the character being built


def sd(s): return ".L" if s == L else ".R"
def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)
def lerp(a, b, t): return a + (b - a) * t


# --- Skeleton points -------------------------------------------------------

SH, EL, WR = (.188, .005, 1.445), (.262, .02, 1.17), (.318, -.03, .935)
HIP, KN, AN = (.088, 0, .93), (.115, -.012, .50), (.135, .012, .10)
KNUCKLE, TIP, BALL = .834, .800, -.095   # height of the finger joints, and how far forward the toes bend

def along(pts, z):
    for a, b in zip(pts, pts[1:]):
        if z >= b[2] or b is pts[-1]:
            t = (a[2] - z) / (a[2] - b[2])
            if a is pts[0]:
                t = max(t, 0)
            return lerp(a[0], b[0], t), lerp(a[1], b[1], t)

def arm_at(s, z):
    x, y = along((SH, EL, WR), z)
    return x * s, y

def leg_at(s, z):
    x, y = along((HIP, KN, AN), z)
    return x * s, y


# --- Skin weights ----------------------------------------------------------

def w_torso(v):
    up = smooth((v.z - 1.0) / .14)
    leg = .5 * smooth((.98 - v.z) / .14)
    left = smooth((v.x + .07) / .14)
    return {"spine": up, "hips": (1 - up) * (1 - leg), "leg.L": (1 - up) * leg * left, "leg.R": (1 - up) * leg * (1 - left)}

def w_coat(v):
    up = smooth((v.z - 1.0) / .14)
    leg = .72 * smooth((1.0 - v.z) / .45)
    left = smooth((v.x + .12) / .24)
    return {"spine": up, "hips": (1 - up) * (1 - leg), "leg.L": (1 - up) * leg * left, "leg.R": (1 - up) * leg * (1 - left)}

def w_arm(s):
    def f(v):
        a = smooth((abs(v.x) - .12) / .07) if v.z > 1.33 else 1.0
        e = smooth((EL[2] + .05 - v.z) / .10)
        return {"spine": 1 - a, "arm" + sd(s): a * (1 - e), "forearm" + sd(s): a * e}
    return f

def w_leg(s):
    def f(v):
        h = smooth((.98 - v.z) / .13)
        k = smooth((KN[2] + .06 - v.z) / .12)
        return {"hips": 1 - h, "leg" + sd(s): h * (1 - k), "shin" + sd(s): h * k}
    return f


def refine(ws, p):
    """Parts are weighted to the big bones; share those out to the small ones by where each point is."""
    out = {}
    for b, k in ws.items():
        side = b[-2:]
        if b == "spine":
            up = smooth((p.z - 1.17) / .16)
            share = {"spine": 1 - up, "chest": up}
        elif b == "head":
            up = smooth((p.z - 1.52) / .05)
            share = {"neck": 1 - up, "head": up}
        elif b.startswith("forearm"):
            down = smooth((.955 - p.z) / .04)
            share = {b: 1 - down, "hand" + side: down}
        elif b.startswith("shin"):
            down = smooth((.135 - p.z) / .05)
            fore = smooth((BALL * HIP[0] / .088 - p.y + .015) / .03)
            share = {b: 1 - down, "foot" + side: down * (1 - fore), "toes" + side: down * fore}
        else:
            share = {b: 1}
        for n, q in share.items():
            out[n] = out.get(n, 0) + k * q
    return out


# --- Geometry --------------------------------------------------------------

def finish(bm, color, w, kind="cloth"):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("part")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("part", me)
    bpy.context.collection.objects.link(ob)
    me.materials.append(MATS[kind])
    c = [srgb(int(color[i:i + 2], 16) / 255) for i in (0, 2, 4)]
    at = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
    for i in range(len(me.vertices)):
        k = random.uniform(.93, 1.07) * (.95 if kind == "skin" else .84)
        at.data[i].color = (c[0] * k, c[1] * k, c[2] * k, 1)
    parts.append((ob, w, group))
    return ob


def srgb(c): return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4


def dense(rings, step):
    """Fill in rings (z, rx, ry, x, y) so cloth has enough loops for folds and bending."""
    out = []
    rings = [tuple(r) + (0,) * (5 - len(r)) for r in rings]
    for a, b in zip(rings, rings[1:]):
        n = max(1, round(abs(b[0] - a[0]) / step))
        for i in range(n):
            t = i / n
            out.append(tuple(lerp(p, q, t) for p, q in zip(a, b)))
    out.append(rings[-1])
    return out


def ring_pt(r, deg, sq=1.0, grow=0.0):
    t = math.radians(deg)
    s, c = math.sin(t), math.cos(t)
    return Vector((r[3] + math.copysign(abs(s) ** sq, s) * (r[1] + grow), r[4] - math.copysign(abs(c) ** sq, c) * (r[2] + grow), r[0]))


def loft(rings, color, w, n=16, a0=0, a1=360, sq=1.0, grow=0.0, fold=0.0, step=.035, cap=(False, False), thick=0.0, zfn=None, kind="cloth", seed=0):
    """Skin a stack of ellipses. Angle 0 is the front, +90 the character's left."""
    rings = dense(rings, step) if step else [tuple(r) + (0,) * (5 - len(r)) for r in rings]
    bm = bmesh.new()
    full = abs(a1 - a0) >= 360
    cols = n if full else n + 1
    grid = []
    for ri, r in enumerate(rings):
        row = []
        for i in range(cols):
            deg = a0 + (a1 - a0) * i / n
            f = fold * (math.sin(r[0] * 88 + math.radians(deg) * 2 + seed) + .6 * math.sin(r[0] * 47 - math.radians(deg) * 3 + seed * 2.3))
            p = ring_pt(r, deg, sq, grow + f * (r[1] + r[2]) / 2)
            if zfn:
                p.z += zfn(deg, ri / max(1, len(rings) - 1))
            row.append(bm.verts.new(p))
        grid.append(row)
    for r0, r1 in zip(grid, grid[1:]):
        for i in range(n):
            j = (i + 1) % cols
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    if cap[0]:
        bm.faces.new(grid[0])
    if cap[1]:
        bm.faces.new(grid[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if thick:
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=thick)
    return finish(bm, color, w, kind)


def box(size, loc, color, w, top=(1, 1), bevel=.008, rot=(0, 0, 0), shift=(0, 0), kind="cloth", segs=1):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        up = v.co.z > 0
        v.co = Vector((v.co.x * size[0] * (top[0] if up else 1) + (shift[0] if up else 0),
                       v.co.y * size[1] * (top[1] if up else 1) + (shift[1] if up else 0), v.co.z * size[2]))
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, min(size) * .45), segments=segs, affect='EDGES', profile=.5)
    bm.transform(Matrix.Translation(loc) @ Matrix.Rotation(math.radians(rot[2]), 4, 'Z') @
                 Matrix.Rotation(math.radians(rot[1]), 4, 'Y') @ Matrix.Rotation(math.radians(rot[0]), 4, 'X'))
    return finish(bm, color, w, kind)


def rod(a, b, ra, rb, color, w, n=8, kind="cloth"):
    a, b = Vector(a), Vector(b)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=ra, radius2=rb, depth=(b - a).length)
    bm.transform(Matrix.Translation((a + b) / 2) @ Vector((0, 0, 1)).rotation_difference(b - a).to_matrix().to_4x4())
    return finish(bm, color, w, kind)


def ball(r, loc, color, w, scale=(1, 1, 1), kind="cloth", sub=2):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    bm.transform(Matrix.Translation(loc) @ Matrix.Diagonal((*scale, 1)))
    return finish(bm, color, w, kind)


def ribbon(pts, width, thick, color, w):
    """Webbing. pts: (position, outward normal)."""
    bm = bmesh.new()
    rows = []
    P = [Vector(p) for p, _ in pts]
    for i, (p, n) in enumerate(pts):
        tan = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        n = Vector(n).normalized()
        side = tan.cross(n).normalized() * width / 2
        n = n * thick
        rows.append([bm.verts.new(P[i] + q) for q in (-side, side, side + n, -side + n)])
    for a, b in zip(rows, rows[1:]):
        for k in range(4):
            bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
    bm.faces.new(rows[0])
    bm.faces.new(rows[-1])
    return finish(bm, color, w)


def extrude_x(profile, x, width, color, w, bevel=.01, yaw=0, kind="cloth"):
    """Side-view outline (y, z) given a width."""
    bm = bmesh.new()
    vs = [bm.verts.new((-width / 2, y, z)) for y, z in profile]
    f = bm.faces.new(vs)
    new = bmesh.ops.extrude_face_region(bm, geom=[f])["geom"]
    for v in new:
        if isinstance(v, bmesh.types.BMVert):
            v.co.x += width
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=2, affect='EDGES', profile=.5)
    bm.transform(Matrix.Translation((x, 0, 0)) @ Matrix.Rotation(math.radians(yaw), 4, 'Z'))
    return finish(bm, color, w, kind)


# --- Torso helpers ---------------------------------------------------------

TORSO = [(.885, .176, .128), (.93, .170, .122), (1.0, .162, .114), (1.08, .157, .110), (1.16, .164, .115), (1.25, .177, .123, 0, -.002),
         (1.34, .188, .127, 0, -.002), (1.41, .188, .120, 0, .002), (1.455, .160, .104, 0, .006), (1.49, .108, .084, 0, .008), (1.515, .072, .070, 0, .008)]
SQ = .82

def set_torso(k=1.0, waist=1.0):
    global T
    T = []
    for r in TORSO:
        r = tuple(r) + (0,) * (5 - len(r))
        m = k * (waist if r[0] < 1.2 else 1)
        T.append((r[0], r[1] * m, r[2] * m, r[3], r[4]))


def tring(z):
    if z <= T[0][0]:
        return (z,) + T[0][1:]
    for a, b in zip(T, T[1:]):
        if z <= b[0]:
            t = (z - a[0]) / (b[0] - a[0])
            return tuple(lerp(p, q, t) for p, q in zip(a, b))
    return (z,) + T[-1][1:]


def shell(z0, z1, grow, color, a0=0, a1=360, n=24, thick=.008, fold=0.0, w=w_torso, zfn=None, step=.03, seed=0):
    k = max(2, round(abs(z1 - z0) / step) + 1)
    rings = [tring(lerp(z0, z1, i / (k - 1))) for i in range(k)]
    return loft(rings, color, w, n=n, a0=a0, a1=a1, sq=SQ, grow=grow, thick=thick, fold=fold, step=0, zfn=zfn, seed=seed)


def on_torso(deg, z, grow=0.0):
    """Point on the torso surface and the yaw that faces outward."""
    r = tring(z)
    p = ring_pt(r, deg, SQ, grow)
    a, b = ring_pt(r, deg - 4, SQ, grow), ring_pt(r, deg + 4, SQ, grow)
    d = b - a
    return p, math.degrees(math.atan2(d.y, d.x))


def pouch(deg, z, size, color, grow=.012, flap=None, w=w_torso, button=None):
    grow -= .010 + .012 * max(0, 1 - abs(abs(deg) - 48) / 20)
    p, yaw = on_torso(deg, z, grow + size[1] / 2)
    box(size, p, color, w, bevel=.007, rot=(0, 0, yaw))
    if flap:
        q, _ = on_torso(deg, z, grow + size[1] / 2 + .003)
        box((size[0] * 1.06, size[1] * 1.08, size[2] * .34), (q.x, q.y, z + size[2] * .36), flap, w, bevel=.006, rot=(0, 0, yaw))
    if button:
        q, _ = on_torso(deg, z, grow + size[1] + .004)
        box((.012, .006, .018), (q.x, q.y, z + size[2] * .2), button, w, bevel=.002, rot=(0, 0, yaw), kind="hard")


def straps(color, x=.100, width=.045, lo=1.12, grow=.012, back=1.2, sternum=True):
    for s in (L, R):
        pts = []
        for z, xx in [(lo, .150), (lo + .06, .134), (lo + .13, .116), (lo + .20, x + .006), (1.39, x), (1.44, x)]:
            r = tring(z)
            f = min(.98, xx / (r[1] + grow))
            y = r[4] - (1 - f ** (2 / SQ)) ** (SQ / 2) * (r[2] + grow)
            pts.append(((xx * s, y, z), (.25 * s, -1, .1 + max(0, z - 1.38) * 8)))
        pts += [((x * s, -.055, 1.492), (0, -.6, 1)), ((x * s, .01, 1.508), (0, 0, 1)), ((x * s, .07, 1.488), (0, .7, 1)), ((x * s, .115, 1.42), (0, 1, .3)), ((x * s, .125, back), (0, 1, 0))]
        ribbon(pts, width, .014, color, w_torso)
        r = tring(1.27)
        box((width * .9, .010, .022), (.112 * s, r[4] - r[2] * .86 - grow - .014, 1.275), BLACK, w_torso, bevel=.003, kind="hard")
    if sternum:
        r = tring(1.33)
        box((.19, .008, .018), (0, r[4] - r[2] - grow - .012, 1.33), BLACK, w_torso, bevel=.003)
        box((.03, .012, .026), (0, r[4] - r[2] - grow - .016, 1.33), CHAR, w_torso, bevel=.004, kind="hard")


# --- Clothes and body ------------------------------------------------------

def jacket(color, dark, collar=True, a0=0, a1=360, hem=.885, zip_=True, pockets=True, grow=.004):
    k = [r for r in T if r[0] >= hem]
    loft([tring(hem)] + k, color, w_torso, n=28, a0=a0, a1=a1, sq=SQ, grow=grow, fold=.018, thick=.01 if a1 - a0 < 360 else 0)
    shell(hem, hem + .035, grow + .005, dark, a0, a1, n=28)
    if collar:
        loft([(1.485, .098, .088, 0, .006), (1.515, .084, .080, 0, .004), (1.56, .082, .080, 0, .000)], dark, "spine", n=20, a0=max(a0, 16), a1=min(a1, 344), thick=.012, step=.02)
    if zip_:
        ribbon([(on_torso(0, z, grow + .002)[0], (0, -1, 0)) for z in (hem, .98, 1.08, 1.18, 1.28, 1.38, 1.44, 1.48)], .020, .005, dark, w_torso)
    if pockets:
        for a in (27, -27):
            pouch(a, 1.325, (.088, .016, .095), color, grow=grow, flap=dark, button=BLACK)


def sleeves(color, dark, mode="long", skin=SKIN, bulk=1.0, sides=(L, R), patch=None, pad=None):
    prof = [(1.507, .012, .165), (1.500, .036, .168), (1.478, .058, .176), (1.44, .071, None), (1.37, .069, None), (1.29, .063, None), (1.22, .060, None),
            (1.17, .061, None), (1.12, .058, None), (1.05, .053, None), (.98, .048, None), (.945, .046, None)]
    for s in sides:
        end = {"long": .93, "rolled": 1.09, "none": 9}[mode]
        rings = []
        for z, r, xo in prof:
            if z < end:
                continue
            x, y = arm_at(s, z)
            rings.append((z, r * bulk, r * bulk * 1.06, xo * s if xo else x, y))
        if rings:
            loft(rings, color, w_arm(s), n=14, fold=.035, seed=s * 2 + 1, step=.025)
        if mode == "rolled":
            x, y = arm_at(s, 1.09)
            loft([(1.135, .062, .066, *arm_at(s, 1.135)), (1.11, .067, .071, *arm_at(s, 1.11)), (1.075, .064, .068, *arm_at(s, 1.075))], dark, w_arm(s), n=14, step=0, thick=.008)
        if mode != "long":
            bare = [(1.507, .012, .165), (1.500, .036, .168), (1.478, .055, .176), (1.44, .068, None), (1.39, .066, None), (1.33, .057, None), (1.28, .058, None), (1.22, .049, None)] if mode == "none" else []
            bare += [(1.17, .045, None), (1.12, .049, None), (1.07, .047, None), (1.0, .037, None), (.95, .030, None), (.91, .029, None)]
            loft([(z, r, r * 1.05, xo * s if xo else arm_at(s, z)[0], arm_at(s, z)[1]) for z, r, xo in bare], skin, w_arm(s), n=12, step=.03, kind="skin")
        if patch:
            x, y = arm_at(s, 1.36)
            box((.012, .062, .05), (x + (.070 * bulk) * s, y, 1.36), patch, "arm" + sd(s), bevel=.004, rot=(0, -14 * s, 0))
        if pad:
            x, y = arm_at(s, EL[2])
            box((.085, .035, .10), (x, y + .055, EL[2]), pad, "forearm" + sd(s), bevel=.014, segs=2)


def hands(glove, fingers=None, sides=(L, R), skin=SKIN, cuff=True):
    """Relaxed hands; `fingers` is the colour of the finger tips (skin for fingerless gloves)."""
    fingers = fingers or glove
    for s in sides:
        b = "hand" + sd(s)
        x, y = arm_at(s, .935)
        kg = "skin" if glove == skin else "cloth"
        kf = "skin" if fingers == skin else kg
        if cuff:
            loft([(.965, .042, .045, *arm_at(s, .965)), (.93, .038, .043, x, y), (.905, .034, .042, x + .004 * s, y - .004)], glove, "forearm" + sd(s), n=12, step=0, cap=(True, True), kind=kg)
        cx, cy = x + .010 * s, y - .010
        box((.036, .082, .085), (cx, cy, .868), glove, b, top=(1, .82), bevel=.012, segs=2, rot=(8, -8 * s, 0), kind=kg)
        for k in range(4):
            fy = cy - .034 + k * .0215
            ln = (.030, .036, .034, .026)[k]
            p0 = Vector((cx + .004 * s, fy, .832))
            p1 = p0 + Vector((-.004 * s, -.004, -ln))
            p2 = p1 + Vector((-.018 * s, -.004, -.026))
            rod(p0, p1, .0112, .0105, glove, "fingers" + sd(s), 6, kg)
            rod(p1 + Vector((0, 0, .003)), p2, .0102, .0082, fingers, "tips" + sd(s), 6, kf)
        t0 = Vector((cx - .010 * s, cy - .036, .885))
        t1 = t0 + Vector((-.010 * s, -.020, -.032))
        rod(t0, t1, .0135, .012, glove, "thumb" + sd(s), 6, kg)
        rod(t1, t1 + Vector((-.004 * s, -.006, -.026)), .0115, .009, fingers, "thumb" + sd(s), 6, kf)
        if kg == "cloth":
            box((.012, .066, .022), (cx + .018 * s, cy, .846), BLACK, b, bevel=.005, rot=(8, -8 * s, 0))


def trousers(color, dark, bulk=1.0, cargo=True, pads=None, tuck=True):
    loft([(.80, .10, .085), (.84, .150, .108), (.90, .165, .116), (.97, .160, .112), (1.03, .155, .108)], color, w_torso, n=24, sq=.85, step=.03, cap=(True, False))
    prof = [(.945, .070, .096), (.90, .088, .106), (.83, .092, .104), (.74, .086, .094), (.65, .077, .084), (.57, .072, .078), (.50, .071, .077), (.43, .069, .076),
            (.34, .068, .075), (.285, .068, .074), (.25, .064, .069), (.215, .052, .056), (.17, .045, .050)]
    for s in (L, R):
        loft([(z, rx * bulk, ry * bulk, *leg_at(s, z)) for z, rx, ry in prof], color, w_leg(s), n=16, fold=.032, step=.025, seed=s * 1.7)
        if cargo:
            x, y = leg_at(s, .69)
            box((.030, .115, .135), (x + .083 * bulk * s, y, .69), color, "leg" + sd(s), bevel=.010, rot=(0, -5 * s, 0))
            box((.036, .122, .042), (x + .088 * bulk * s, y, .748), dark, "leg" + sd(s), bevel=.008, rot=(0, -5 * s, 0))
        # Side seam and knee.
        if pads:
            x, y = leg_at(s, .50)
            box((.108, .036, .150), (x, y - .076, .505), pads, w_leg(s), bevel=.022, segs=2, top=(.9, 1))
            box((.076, .016, .095), (x, y - .096, .510), pads, w_leg(s), bevel=.012, segs=2)
            for z in (.555, .455):
                loft([(z + .011, .078, .084, *leg_at(s, z)), (z - .011, .077, .083, *leg_at(s, z))], BLACK, w_leg(s), n=14, step=0, thick=.006)
        else:
            x, y = leg_at(s, .50)
            box((.10, .014, .135), (x, y - .076, .505), dark, w_leg(s), bevel=.012, segs=2)


def boots(color=BOOT, sole=SOLE, high=.250):
    for s in (L, R):
        b = "shin" + sd(s)
        x, y = leg_at(s, .10)
        yaw = 7 * s
        loft([(.06, .046, .056, x, .012), (.12, .049, .056, x, .012), (.17, .055, .061, x, .010), (.21, .060, .065, *leg_at(s, .21)), (high, .063, .068, *leg_at(s, high))], color, b, n=14, step=.03)
        loft([(high - .020, .067, .072, *leg_at(s, high)), (high + .006, .069, .074, *leg_at(s, high))], sole, b, n=14, step=0, thick=.008)
        extrude_x([(.075, .018), (-.185, .018), (-.195, .045), (-.175, .068), (-.125, .082), (-.070, .108), (-.045, .135), (.055, .135), (.078, .080)], x, .094, color, b, bevel=.017, yaw=yaw)
        extrude_x([(.084, 0), (-.150, 0), (-.200, .012), (-.204, .030), (.084, .030)], x, .102, sole, b, bevel=.006, yaw=yaw)
        extrude_x([(-.150, .028), (-.200, .028), (-.202, .052), (-.180, .064), (-.150, .070)], x, .098, sole, b, bevel=.010, yaw=yaw)
        for k in range(6):
            t = k / 5
            box((.052, .008, .007), (x - s * .0 + math.sin(math.radians(yaw)) * (.09 - .05 * t), (-.106, -.086, -.066, -.054, -.053, -.054)[k], (.094, .108, .126, .152, .180, .208)[k]), sole, b, bevel=.002, rot=(-35 - 50 * t, 0, yaw))


def belt(color=BLACK, z=.985, buckle=STEEL, grow=.006):
    shell(z - .020, z + .020, grow, color, thick=.008)
    p, _ = on_torso(0, z, grow + .010)
    box((.050, .010, .036), p, buckle, w_torso, bevel=.004, kind="hard")


HEAD = [(1.545, .040, .046, 0, -.030), (1.562, .052, .068, 0, -.030), (1.592, .063, .084, 0, -.018), (1.63, .070, .093, 0, -.008), (1.67, .075, .098, 0, -.002),
        (1.71, .077, .100, 0, .002), (1.75, .071, .093, 0, .005), (1.782, .051, .068, 0, .006), (1.80, .018, .024, 0, .006)]

def hring(z):
    for a, b in zip(HEAD, HEAD[1:]):
        if z <= b[0]:
            t = max(0, (z - a[0]) / (b[0] - a[0]))
            return tuple(lerp(p, q, t) for p, q in zip(a, b))
    return HEAD[-1]


def hshell(zs, grow, color, a0=0, a1=360, n=20, thick=.006, zfn=None, kind="cloth", fold=0.0, cap=(False, False)):
    g = grow if isinstance(grow, (list, tuple)) else [grow] * len(zs)
    rings = []
    for z, e in zip(zs, g):
        r = hring(z)
        rings.append((z, r[1] + e, r[2] + e, r[3], r[4]))
    return loft(rings, color, "head", n=n, a0=a0, a1=a1, step=0, thick=thick, zfn=zfn, kind=kind, fold=fold, cap=cap)


def head(skin=SKIN, brow="33261E", iris="4A5A4C"):
    loft([(1.47, .056, .058, 0, .008), (1.52, .053, .055, 0, .004), (1.58, .053, .056, 0, .002)], skin, "head", n=14, kind="skin")
    loft(HEAD, skin, "head", n=20, step=.02, cap=(True, True), kind="skin")
    # Brow ridge, nose and cheekbones around the eyes, which are all most masks show.
    box((.094, .022, .014), (0, -.092, 1.712), skin, "head", bevel=.006, segs=2, kind="skin")
    box((.020, .024, .044), (0, -.096, 1.676), skin, "head", top=(.62, .35), bevel=.007, segs=2, shift=(0, .006), kind="skin")
    for s in (L, R):
        ball(.0135, (.031 * s, -.0865, 1.687), "D8D2C8", "head", scale=(1.12, .75, .62), kind="skin")
        ball(.0062, (.030 * s, -.0962, 1.687), iris, "head", scale=(1, .5, 1.12), kind="skin", sub=1)
        ball(.0030, (.030 * s, -.0990, 1.687), "0C0A0A", "head", scale=(1, .5, 1), kind="skin", sub=1)
        box((.036, .010, .0055), (.031 * s, -.0955, 1.6975), skin, "head", bevel=.002, rot=(-20, -5 * s, 14 * s), kind="skin")
        box((.040, .010, .0085), (.032 * s, -.102, 1.7105), brow, "head", bevel=.003, rot=(0, -9 * s, 15 * s))
        box((.014, .034, .050), (.078 * s, .012, 1.672), skin, "head", bevel=.006, segs=2, rot=(0, -8 * s, 0), kind="skin")


def mask(color, neck=True, full=False, fold=.012):
    """Face covering from the nose down; `full` adds the balaclava over the skull."""
    def rise(deg, t):
        d = min(deg % 360, 360 - deg % 360)
        return t ** 3 * (.012 * max(0, 1 - d / 28) - .012 * smooth((d - 40) / 60) * (0 if full else 1))
    hshell([1.548, 1.566, 1.592, 1.62, 1.642, 1.660], [.006, .007, .007, .007, .007, .007], color, thick=.005, zfn=rise, fold=fold)
    ball(.020, (0, -.0915, 1.648), color, "head", scale=(.80, 1.05, 1.5))
    if neck:
        loft([(1.475, .068, .070, 0, .006), (1.51, .062, .064, 0, .004), (1.555, .060, .068, 0, -.004)], color, "head", n=18, fold=.03, step=.018)
    if full:
        hshell([1.655, 1.68, 1.708], .006, color, a0=52, a1=308, thick=.005)
        hshell([1.708, 1.73, 1.755, 1.782, 1.798], .006, color, thick=.004, cap=(False, True))


def hair(color, z1=1.722):
    """Short back and sides showing under a hat."""
    hshell([1.622, 1.645, 1.675, 1.705, z1], [.002, .006, .008, .008, .008], color, a0=80, a1=280, n=18, thick=.004, fold=.02)
    for s in (L, R):
        box((.010, .024, .055), (.077 * s, -.020, 1.700), color, "head", bevel=.004)


def cap_hat(color, dark, back=False):
    hshell([1.706, 1.728, 1.758, 1.785, 1.80], [.009, .013, .017, .022, .022], color, n=20, thick=.005, cap=(False, True), zfn=lambda d, t: .006 * t)
    hshell([1.702, 1.716], .013, dark, n=20, thick=.005)
    r = hring(1.71)
    loft([(1.717, r[1] + .012, r[2] + .012, 0, r[4]), (1.722, r[1] + .012, r[2] + .040, 0, r[4]), (1.718, r[1] + .006, r[2] + .066, 0, r[4]), (1.711, r[1] - .010, r[2] + .080, 0, r[4])],
         dark, "head", n=14, a0=-62, a1=62, step=0, thick=.006, zfn=lambda d, t: -.006 * (d / 62) ** 2 * (.3 + t))
    ball(.007, (0, .004, 1.808), dark, "head", scale=(1, 1, .5), sub=1)
    r = hring(1.748)
    box((.040, .006, .026), (0, r[4] - r[2] - .017, 1.748), dark, "head", bevel=.004, rot=(-16, 0, 0))


def backpack(color, dark, size=1.0, roll=None, tall=False):
    global group
    group = "pack"
    h = .46 * size * (1.12 if tall else 1)
    z = 1.475 - h / 2 + (.05 if tall else 0)
    wd = .30 * size
    y = .205
    w = "spine"
    box((wd, .155, h), (0, y, z), color, w, top=(.88, .82), bevel=.030, segs=3)
    # Lid, front pocket, lower pocket, side pouches.
    top = z + h / 2
    box((wd * .96, .185, .085), (0, y + .004, top - .012), dark, w, top=(.86, .80), bevel=.026, segs=3)
    box((wd * .74, .060, h * .34), (0, y + .098, z - h * .22), color, w, top=(.94, .72), bevel=.018, segs=2)
    box((wd * .78, .068, .040), (0, y + .100, z - h * .22 + h * .15), dark, w, bevel=.010)
    box((wd * .60, .044, h * .24), (0, y + .088, z + h * .16), color, w, top=(.94, .8), bevel=.014, segs=2)
    box((wd * .63, .050, .030), (0, y + .090, z + h * .16 + h * .105), dark, w, bevel=.008)
    for s in (L, R):
        box((.070, .110, h * .40), ((wd / 2 + .022) * s, y + .004, z - h * .22), color, w, top=(.9, .9), bevel=.018, segs=2)
        box((.076, .116, .034), ((wd / 2 + .022) * s, y + .004, z - h * .22 + h * .18), dark, w, bevel=.010)
        # Compression straps and buckles.
        box((.020, .010, h * .86), (wd * .27 * s, y + .083, z + .01), BLACK, w, bevel=.003, rot=(4, 0, 0))
        box((.028, .014, .024), (wd * .27 * s, y + .122, z - .010), CHAR, w, bevel=.004, kind="hard")
        box((.026, .014, .030), (wd * .27 * s, y + .098, top - .062), CHAR, w, bevel=.004, kind="hard")
    for k in (-.06, .06):
        box((wd * 1.02, .158, .016), (0, y, z + h * k * 3.2), dark, w, bevel=.004)
    rod((-.035, y - .03, top + .034), (.035, y - .03, top + .034), .008, .008, BLACK, w, 6)
    if roll:
        zz = z - h / 2 - .035
        rod((-wd * .52, y + .02, zz), (wd * .52, y + .02, zz), .052, .052, roll, w, 14)
        for s in (L, R):
            rod(((wd * .30 - .010) * s, y + .02, zz), ((wd * .30 + .010) * s, y + .02, zz), .056, .056, BLACK, w, 14)
            rod((wd * .52 * s, y + .02, zz), ((wd * .52 + .003) * s, y + .02, zz), .034, .030, dark, w, 12)
    group = "body"


def holster(s=R, color=BLACK):
    x, y = leg_at(s, .74)
    b = "leg" + sd(s)
    box((.034, .078, .150), (x + .100 * s, y - .005, .745), color, b, top=(1, 1.15), bevel=.010, rot=(0, -5 * s, 0))
    box((.024, .040, .070), (x + .108 * s, y + .020, .845), CHAR, b, bevel=.007, rot=(-16, -5 * s, 0), kind="hard")
    for z in (.70, .78):
        loft([(z + .011, .097, .106, *leg_at(s, z)), (z - .011, .095, .104, *leg_at(s, z))], color, b, n=16, step=0, thick=.006)


# --- The six ---------------------------------------------------------------

def survivor():
    set_torso()
    head()
    mask(BLACK)
    hair("2A211C")
    cap_hat("45464B", "36373B")
    jacket(OLIVE, OLIVE_D)
    sleeves(OLIVE, OLIVE_D, "rolled", patch=OLIVE_D)
    hands(CHAR, SKIN)
    trousers(PANTS, "3F3B34", pads="5E564A")
    boots()
    belt(BLACK, .915, grow=.012)
    pouch(62, .925, (.07, .036, .085), OLIVE_D, grow=.020, flap=BROWN_D)
    straps(OLIVE_D)
    backpack("565742", "424233", roll="6E6450")
    holster(R)


def scavenger():
    set_torso(.97)
    head(SKIN_D, iris="3B2A1E")
    mask("5A4F44")
    cloth, dark = "93806A", "6F5F4E"
    # Belted tunic with patches.
    jacket(cloth, dark, collar=False, hem=.885, pockets=False)
    loft([(.90, .176, .130), (.85, .196, .154), (.80, .208, .170)], cloth, w_coat, n=28, a0=6, a1=354, sq=SQ, fold=.03, thick=.010, step=.025, grow=.004)
    ribbon([(on_torso(a, z, .010)[0], (math.sin(math.radians(a)), -math.cos(math.radians(a)), .1)) for a, z in
            [(-52, 1.435), (-40, 1.38), (-24, 1.31), (-6, 1.235), (12, 1.17), (30, 1.10), (48, 1.04), (66, .99)]], .042, .012, BROWN_D, w_torso)
    pouch(-24, 1.19, (.085, .012, .08), dark, grow=.004)
    pouch(26, 1.34, (.075, .010, .065), "A6937A", grow=.004)
    belt(BROWN_D, 1.005, grow=.012)
    pouch(36, .985, (.075, .040, .085), BROWN_D, grow=.022, flap="4A3B30")
    pouch(-48, .985, (.090, .046, .100), OLIVE_D, grow=.022, flap=BROWN_D)
    sleeves(cloth, dark, "long", sides=(R,))
    sleeves(cloth, dark, "rolled", skin=SKIN_D, sides=(L,))
    hands(BROWN_D, sides=(R,))
    hands(SKIN_D, sides=(L,), skin=SKIN_D, cuff=False)
    # Watch and a wrap on the bare arm.
    loft([(.972, .042, .044, *arm_at(L, .972)), (.948, .040, .042, *arm_at(L, .948))], BLACK, "forearm.L", n=12, step=0, thick=.006)
    x, y = arm_at(L, .960)
    rod((x + .040, y, .960), (x + .049, y, .960), .017, .016, STEEL, "forearm.L", 14, "hard")
    rod((x + .046, y, .960), (x + .0496, y, .960), .0135, .0135, "15181C", "forearm.L", 14, "hard")
    trousers("6B5E4F", "574C40", pads="4C443B")
    boots("4A3C31")
    hshell([1.722, 1.745, 1.770], .007, "3A2C22", a0=-75, a1=75, n=12, thick=.004, fold=.03)
    # Hood, worn up, with a loose cowl.
    loft([(1.845, .010, .012, 0, .045), (1.838, .055, .062, 0, .036), (1.805, .092, .108, 0, .022), (1.75, .110, .128, 0, .012), (1.69, .114, .130, 0, .010), (1.62, .108, .124, 0, .010), (1.56, .104, .112, 0, .008), (1.50, .118, .108, 0, .006)],
         cloth, "head", n=26, a0=44, a1=316, thick=.012, step=.03, fold=.02)
    loft([(1.846, .010, .012, 0, .045), (1.839, .056, .064, 0, .036), (1.806, .096, .120, 0, .014), (1.775, .108, .134, 0, .002), (1.750, .112, .140, 0, -.004)], cloth, "head", n=10, a0=-54, a1=54, thick=.012, step=0)
    loft([(1.565, .080, .086, 0, -.004), (1.53, .112, .108, 0, -.002), (1.49, .142, .122, 0, .002), (1.46, .155, .128, 0, .004)], dark, "spine", n=26, step=.018, fold=.05, thick=.010)
    straps(BROWN_D, sternum=False)
    backpack("66604A", "4B4738", size=.92, roll="7B6D59")


def pmc():
    flesh.BODY.update(hidden=True, wear=.2)
    set_torso(1.05)
    head(iris="50606C")
    base, dark, gear = "48494D", "37393D", "303236"
    mask(BLACK, full=True)
    # Ballistic glasses.
    hshell([1.656, 1.684, 1.712], .017, "15181C", a0=-68, a1=68, n=16, thick=.004, kind="hard")
    hshell([1.690, 1.701], .012, BLACK, a0=66, a1=294, n=14, thick=.004)
    # High-cut helmet with rails, shroud and headset.
    cut = lambda d, t: (1 - t) * (-.030 * smooth((min(d % 360, 360 - d % 360) - 95) / 60) + .012 * smooth((min(d % 360, 360 - d % 360) - 40) / 30) * (1 - smooth((min(d % 360, 360 - d % 360) - 95) / 30)))
    hshell([1.712, 1.735, 1.760, 1.785, 1.80], [.024, .030, .034, .040, .040], gear, n=24, thick=.008, cap=(False, True), zfn=lambda d, t: cut(d, t) + .016 * t, kind="hard")
    r = hring(1.758)
    box((.040, .014, .040), (0, r[4] - r[2] - .036, 1.758), BLACK, "head", bevel=.005, rot=(-14, 0, 0), kind="hard")
    for s in (L, R):
        box((.012, .110, .022), ((hring(1.742)[1] + .034) * s, .010, 1.742), BLACK, "head", bevel=.004, rot=(0, -8 * s, 0), kind="hard")
        rod((.076 * s, .010, 1.672), (.108 * s, .010, 1.672), .036, .031, gear, "head", 14, "hard")
        rod((.107 * s, .010, 1.672), (.112 * s, .010, 1.672), .020, .018, dark, "head", 12, "hard")
        ribbon([((.080 * s, -.030, 1.70), (s, 0, 0)), ((.076 * s, -.045, 1.62), (s, -.3, 0)), ((.050 * s, -.085, 1.560), (s, -1, -.5))], .012, .004, CHAR, "head")
    rod((.095 * L, -.010, 1.655), (.060, -.105, 1.612), .004, .004, BLACK, "head", 6)
    ball(.009, (.055, -.110, 1.610), BLACK, "head", sub=1)
    jacket(base, dark, pockets=False)
    sleeves(base, dark, "long", bulk=1.06, patch=NAVY, pad=gear)
    hands(BLACK)
    # Plate carrier.
    shell(1.075, 1.395, .020, gear, n=28, thick=.012)
    for f, y0 in ((1, 0), (-1, 180)):
        p, _ = on_torso(y0, 1.27, .034)
        box((.235, .036, .285), p, gear, "spine", top=(.80, 1), bevel=.016, segs=2)
    for s in (L, R):
        ribbon([((.098 * s, -.135, 1.39), (0, -1, .3)), ((.100 * s, -.090, 1.47), (0, -.8, .8)), ((.100 * s, .0, 1.512), (0, 0, 1)), ((.100 * s, .085, 1.475), (0, .8, .8)), ((.098 * s, .135, 1.39), (0, 1, .3))], .058, .018, gear, "spine")
    for x in (-.084, -.028, .028, .084):
        p, _ = on_torso(0, 1.165, .066)
        box((.050, .036, .125), (x, p.y, 1.165), dark, "spine", bevel=.007)
        box((.040, .026, .040), (x, p.y + .002, 1.238), BLACK, "spine", bevel=.005, kind="hard")
        box((.012, .006, .075), (x, p.y - .020, 1.175), BLACK, "spine", bevel=.002)
    p, _ = on_torso(0, 1.335, .056)
    box((.130, .022, .062), (-.025, p.y, 1.335), dark, "spine", bevel=.007)
    box((.055, .008, .024), (-.035, p.y - .014, 1.345), SLATE, "spine", bevel=.003)
    box((.036, .030, .085), (.088, p.y + .002, 1.325), BLACK, "spine", bevel=.006, kind="hard")
    rod((.098, p.y + .004, 1.36), (.098, p.y + .004, 1.47), .0045, .003, BLACK, "spine", 6, "hard")
    for a in (78, -78):
        pouch(a, 1.18, (.110, .034, .120), dark, grow=.032, flap=gear, w="spine")
    p, _ = on_torso(180, 1.22, .058)
    box((.190, .055, .180), (0, p.y + .010, 1.21), dark, "spine", bevel=.016, segs=2)
    box((.196, .060, .040), (0, p.y + .011, 1.285), gear, "spine", bevel=.010)
    trousers(base, dark, bulk=1.05, pads=gear)
    boots("2F2C2C", "161516")
    belt(BLACK, .985, grow=.014)
    for a in (48, 82, -48, -112, 118):
        pouch(a, .965, (.066, .040, .092), gear, grow=.024, flap=dark)
    holster(R)


def raider():
    set_torso(1.05)
    head(SKIN, brow="2B1D16", iris="5C3F2A")
    # Rolled beanie and a red scarf over the nose.
    hshell([1.722, 1.745, 1.770, 1.790, 1.80], [.008, .012, .016, .020, .020], "4A4038", n=20, thick=.006, cap=(False, True), zfn=lambda d, t: .008 * t)
    hshell([1.716, 1.728, 1.744], [.013, .018, .014], "3A322C", n=20, thick=.006, fold=.02)
    hair("2B1D16")
    mask(RUST, fold=.03)
    loft([(1.605, .078, .094, 0, -.010), (1.575, .094, .106, 0, -.012), (1.54, .106, .112, 0, -.008), (1.50, .118, .116, 0, -.002), (1.472, .122, .112, 0, .004)], RUST, "spine", n=26, fold=.07, step=.013, thick=.008)
    loft([(1.482, .120, .112, 0, .002), (1.462, .160, .142, 0, .002), (1.440, .208, .170, 0, .002)], "6E2D25", "spine", a0=-32, a1=32, sq=SQ, step=.013, thick=.006, fold=.02,
         zfn=lambda d, t: -.115 * t * (1 - abs(d) / 32))
    # Undershirt, open vest, bare arms.
    jacket("4C4640", "3C3732", collar=False, zip_=False, pockets=False)
    sleeves("4C4640", "3C3732", "none", bulk=1.0)
    vest, dark = "4A3F35", "352D27"
    shell(1.02, 1.405, .014, vest, a0=16, a1=344, n=30, thick=.014, fold=.01)
    for s in (L, R):
        ribbon([((.108 * s, -.120, 1.40), (0, -1, .3)), ((.112 * s, -.078, 1.47), (0, -.8, .8)), ((.112 * s, .0, 1.508), (0, 0, 1)), ((.112 * s, .078, 1.47), (0, .8, .8)), ((.108 * s, .125, 1.40), (0, 1, .3))], .075, .014, vest, "spine")
        pouch(33 * s, 1.31, (.085, .026, .085), dark, grow=.026, flap=vest, button=STEEL)
        pouch(33 * s, 1.165, (.100, .034, .115), dark, grow=.026, flap=vest, button=STEEL)
        pouch(74 * s, 1.16, (.095, .030, .110), dark, grow=.026, flap=vest)
        # Forearm wraps.
        loft([(1.045, .054, .057, *arm_at(s, 1.045)), (1.0, .049, .052, *arm_at(s, 1.0)), (.95, .043, .046, *arm_at(s, .95))], "57493C", w_arm(s), n=12, step=.018, fold=.05, thick=.005)
    rod((-.10, -.138, 1.40), (-.10, -.150, 1.30), .010, .008, STEEL, "spine", 6, "hard")
    hands(BLACK, SKIN)
    trousers("574B40", "443A32", bulk=1.03, pads="3B332D")
    boots("463729")
    belt(BROWN_D, .985, grow=.012)
    pouch(58, .970, (.075, .042, .090), dark, grow=.022, flap=vest)
    pouch(-120, .970, (.085, .046, .095), dark, grow=.022, flap=vest)
    # Knife on the hip.
    x, y = leg_at(L, .82)
    box((.022, .042, .165), (x + .100, y - .01, .800), BROWN_D, "leg.L", bevel=.006, rot=(0, -5, 0))
    box((.020, .026, .085), (x + .092, y - .01, .920), BLACK, "leg.L", bevel=.006, rot=(0, -5, 0), kind="hard")
    holster(R, BROWN_D)


def explorer():
    set_torso(.98)
    head(SKIN_D, brow="2A1E18")
    mask("6E6455", neck=True)
    hair("2A1E18")
    # Boonie hat.
    hat, band = "7A6E59", "4D4537"
    hshell([1.716, 1.745, 1.775, 1.797, 1.80], [.010, .015, .024, .026, .010], hat, n=22, thick=.006, cap=(False, True), zfn=lambda d, t: .016 * t)
    hshell([1.722, 1.742], .018, band, n=22, thick=.005)
    r = hring(1.71)
    loft([(1.722, r[1] + .010, r[2] + .010, 0, r[4]), (1.716, r[1] + .040, r[2] + .040, 0, r[4]), (1.704, r[1] + .072, r[2] + .072, 0, r[4]), (1.698, r[1] + .080, r[2] + .080, 0, r[4])], hat, "head", n=28, step=0, thick=.007,
         zfn=lambda d, t: t * .010 * math.cos(math.radians(d) * 2 + .5) - t * .006)
    # Open jacket over a grey shirt.
    jacket("666B70", "565A5F", collar=False, zip_=False, pockets=False, grow=0)
    shell(1.485, 1.512, .008, "565A5F", n=20, thick=.006)
    olive, dark = "5E6149", "484B39"
    loft([(z, *tring(z)[1:]) for z in (.90, .95, 1.02, 1.10, 1.18, 1.26, 1.34, 1.41, 1.455, 1.48)], olive, w_torso, n=30, a0=30, a1=330, sq=SQ, grow=.014, fold=.02, thick=.010, step=.03)
    shell(.90, .93, .020, dark, a0=30, a1=330, n=28)
    loft([(1.475, .112, .094, 0, .006), (1.51, .092, .086, 0, .006), (1.545, .096, .090, 0, .006)], dark, "spine", n=20, a0=34, a1=326, thick=.010, step=.02)
    for s in (L, R):
        pouch(44 * s, 1.315, (.075, .014, .090), olive, grow=.024, flap=dark, button=BLACK)
        pouch(50 * s, 1.03, (.085, .014, .100), olive, grow=.024, flap=dark)
    sleeves(olive, dark, "rolled", skin=SKIN_D, patch=dark)
    hands(BROWN_D, SKIN_D)
    trousers("73664F", "5E533F", pads=None)
    boots("5C4632")
    belt(BROWN_D, .955, grow=.004)
    # Binoculars on the chest.
    for s in (L, R):
        rod((.026 * s, -.148, 1.245), (.030 * s, -.166, 1.165), .017, .023, BLACK, "spine", 12, "hard")
        ribbon([((.028 * s, -.138, 1.25), (0, -1, 0)), ((.050 * s, -.138, 1.34), (0, -1, 0)), ((.066 * s, -.122, 1.43), (0, -1, .3)), ((.070 * s, -.070, 1.50), (0, -.7, 1))], .010, .005, BROWN_D, "spine")
    box((.030, .022, .040), (0, -.152, 1.215), BLACK, "spine", bevel=.005, kind="hard")
    straps("4A4A36", x=.118, grow=.026, sternum=False)
    backpack("5A5C46", "454636", size=1.02, tall=True, roll="8A7B60")


def nomad():
    flesh.BODY.update(hidden=True)
    set_torso(1.0)
    head(SKIN, iris="6A7A80")
    coat, dark, inner = "43403F", "322F2F", "2A2829"
    mask("232224", full=True)
    jacket(inner, "1F1E20", collar=False, pockets=False)
    # Long coat, open down the front.
    loft([(z, *tring(z)[1:]) for z in (1.0, 1.08, 1.16, 1.25, 1.34, 1.41, 1.455, 1.485)], coat, w_torso, n=32, a0=17, a1=343, sq=SQ, grow=.016, fold=.02, thick=.011, step=.03)
    tail = lambda d, t: t ** 4 * .030 * math.sin(math.radians(d) * 9)
    loft([(1.01, .188, .140), (.92, .206, .158, 0, .004), (.78, .212, .168, 0, .012), (.62, .234, .192, 0, .022), (.46, .254, .214, 0, .032), (.36, .264, .226, 0, .038)],
         coat, w_coat, n=40, a0=22, a1=338, sq=.9, fold=.030, thick=.010, step=.04, zfn=tail, seed=4)
    for a in (19, -19):
        ribbon([(on_torso(a, z, .024)[0], (math.sin(math.radians(a)), -1, 0)) for z in (1.02, 1.10, 1.20, 1.30, 1.40, 1.45)], .040, .008, dark, w_torso)
    sleeves(coat, dark, "long", bulk=1.14)
    for s in (L, R):
        loft([(1.0, .064, .068, *arm_at(s, 1.0)), (.945, .063, .067, *arm_at(s, .945))], dark, w_arm(s), n=14, step=0, thick=.010)
    hands("1F1E20")
    # Shoulder cape and hood.
    loft([(1.505, .112, .100, 0, .006), (1.475, .172, .126, 0, .006), (1.43, .222, .146, 0, .006), (1.375, .248, .158, 0, .008), (1.33, .256, .164, 0, .010)], dark, lambda v: {"spine": 1 - .45 * smooth((abs(v.x) - .15) / .08), "arm" + (".L" if v.x > 0 else ".R"): .45 * smooth((abs(v.x) - .15) / .08)},
         n=34, a0=24, a1=336, sq=.85, step=.025, fold=.03, thick=.010, zfn=lambda d, t: t ** 3 * .012 * math.sin(math.radians(d) * 7))
    loft([(1.862, .008, .010, 0, .030), (1.850, .046, .058, 0, .024), (1.812, .090, .110, 0, .016), (1.755, .110, .130, 0, .010), (1.69, .114, .132, 0, .010), (1.62, .110, .126, 0, .012), (1.56, .110, .116, 0, .010), (1.49, .130, .116, 0, .006)],
         coat, "head", n=26, a0=40, a1=320, thick=.012, step=.03, fold=.018)
    loft([(1.863, .008, .010, 0, .030), (1.851, .047, .064, 0, .020), (1.815, .094, .124, 0, .006), (1.780, .108, .140, 0, -.006), (1.748, .114, .148, 0, -.012)], coat, "head", n=12, a0=-52, a1=52, thick=.012, step=0, zfn=lambda d, t: t * .010 * (1 - abs(d) / 52))
    loft([(1.555, .082, .088, 0, -.004), (1.525, .104, .104, 0, -.004), (1.485, .126, .118, 0, 0)], inner, "spine", n=24, step=.015, fold=.06, thick=.008)
    belt(BROWN_D, 1.01, grow=.030)
    pouch(46, .995, (.070, .040, .085), BROWN_D, grow=.040, flap=inner)
    pouch(-46, .995, (.085, .044, .095), BROWN_D, grow=.040, flap=inner)
    ribbon([(on_torso(a, z, .030)[0], (math.sin(math.radians(a)), -math.cos(math.radians(a)), .1)) for a, z in [(48, 1.32), (30, 1.25), (12, 1.18), (-8, 1.11), (-28, 1.05), (-44, 1.02)]], .034, .010, BROWN_D, w_torso)
    trousers("38353A", "2B292D", cargo=False, pads="2A282B")
    boots("332B27", "151314")


# --- Rig, colour bake, animation -------------------------------------------

def rig(name, bones=None):
    """bones: optional (name, head, tail, parent) list to use instead of the human skeleton."""
    arm = bpy.data.armatures.new(name + "_rig")
    ob = bpy.data.objects.new(name, arm)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    def bone(n, a, b, parent=None):
        e = arm.edit_bones.new(n)
        e.head, e.tail = a, b
        e.parent = arm.edit_bones.get(parent) if parent else None
    if bones:
        for b in bones:
            bone(*b)
    else:
        bone("root", (0, 0, 0), (0, 0, .2))
        bone("hips", (0, 0, .95), (0, 0, 1.07), "root")
        bone("spine", (0, 0, 1.07), (0, 0, 1.25), "hips")
        bone("chest", (0, 0, 1.25), (0, 0, 1.45), "spine")
        bone("neck", (0, .005, 1.45), (0, .005, 1.52), "chest")
        bone("head", (0, .005, 1.52), (0, .005, 1.78), "neck")
        m = lambda p, s: (p[0] * s, p[1], p[2])
        for s in (L, R):
            d = sd(s)
            bone("arm" + d, m(SH, s), m(EL, s), "chest")
            bone("forearm" + d, m(EL, s), m(WR, s), "arm" + d)
            x, y = WR[0] + .010, WR[1] - .010
            bone("hand" + d, m(WR, s), m((x, y, KNUCKLE), s), "forearm" + d)
            bone("fingers" + d, m((x + .004, y, KNUCKLE), s), m((x, y - .004, TIP), s), "hand" + d)
            bone("tips" + d, m((x, y - .004, TIP), s), m((x - .018, y - .008, TIP - .026), s), "fingers" + d)
            bone("thumb" + d, m((x - .010, y - .036, .885), s), m((x - .022, y - .060, .830), s), "hand" + d)
            bone("leg" + d, m(HIP, s), m(KN, s), "hips")
            bone("shin" + d, m(KN, s), m(AN, s), "leg" + d)
            ball_ = (AN[0], BALL * HIP[0] / .088, .03)
            bone("foot" + d, m(AN, s), m(ball_, s), "shin" + d)
            bone("toes" + d, m(ball_, s), m((AN[0], ball_[1] - .09, .03), s), "foot" + d)
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in ob.pose.bones:
        pb.rotation_mode = 'QUATERNION'

    for o, w, _ in parts:
        groups = {}
        for v in o.data.vertices:
            ws = refine(w(v.co) if callable(w) else {w: 1.0}, v.co)
            for b, k in ws.items():
                if k > .001:
                    if b not in groups:
                        groups[b] = o.vertex_groups.new(name=b)
                    groups[b].add([v.index], k, 'REPLACE')
    meshes = []
    for g in ("body", "pack"):
        obs = [o for o, _, gg in parts if gg == g]
        if not obs:
            continue
        bpy.ops.object.select_all(action='DESELECT')
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.object.join()
        me = obs[0]
        me.name = g if g == "pack" else name + "_body"
        me.data.name = name + "_" + g
        for p in me.data.polygons:
            p.use_smooth = True
        me.data.set_sharp_from_angle(angle=math.radians(38))
        me.parent = ob
        me.modifiers.new("Armature", 'ARMATURE').object = ob
        meshes.append(me)
    bake_ao(meshes)
    return ob, meshes


def bake_ao(meshes, rays=22, dist=.22):
    """Darken creases and layered gear in the vertex colours."""
    verts, polys = [], []
    for m in meshes:
        off = len(verts)
        verts += [v.co.copy() for v in m.data.vertices]
        polys += [[i + off for i in p.vertices] for p in m.data.polygons]
    tree = BVHTree.FromPolygons(verts, polys)
    dirs = []
    for i in range(rays):
        z = (i + .5) / rays
        r = math.sqrt(1 - z * z)
        a = i * 2.39996
        dirs.append(Vector((r * math.cos(a), r * math.sin(a), z)))
    up = Vector((0, 0, 1))
    for m in meshes:
        col = m.data.color_attributes["Col"]
        for v in m.data.vertices:
            q = up.rotation_difference(v.normal)
            o = v.co + v.normal * .003
            occ = tot = 0.0
            for d in dirs:
                tot += d.z
                hit = tree.ray_cast(o, q @ d, dist)
                if hit[0] is not None:
                    occ += d.z * (1 - hit[3] / dist) ** .7
            k = lerp(1.08, .34, min(1, occ / tot * 1.25)) * lerp(.86, 1.04, v.normal.z * .5 + .5)
            c = col.data[v.index].color
            col.data[v.index].color = (c[0] * k, c[1] * k, c[2] * k, 1)


def settle(r):
    """Fills in the small joints a pose doesn't mention. The game does the same, in motion.gd."""
    r = dict(r)
    fallen = any(r.get("root", (0, 0, 0)))
    part = lambda b, k: tuple(v * k for v in r.get(b, (0, 0, 0)))
    if "chest" not in r:       # a back bends all the way up
        r["chest"], r["spine"] = part("spine", .45), part("spine", .55)
    if "neck" not in r:
        r["neck"], r["head"] = part("head", .35), part("head", .65)
    for s in (".L", ".R"):
        if "foot" + s not in r:
            a = r.get("leg" + s, (0, 0, 0))[0] + r.get("shin" + s, (0, 0, 0))[0]
            turn = 28 if fallen else max(-18, min(26, -.85 * a))   # soles level; the heel comes up behind
            r["foot" + s] = (turn, 0, 0)
            r["toes" + s] = (0 if fallen or a + turn > 30 else min(0, -(a + turn)), 0, 0)
        if "fingers" + s in r:
            r.setdefault("tips" + s, part("fingers" + s, 1.1))
            r.setdefault("thumb" + s, part("fingers" + s, .5))
    return r


def curl(k):
    """Both hands closed by k degrees; less than nothing spreads them."""
    return {"fingers.L": (0, k, 0), "fingers.R": (0, -k, 0)}


def pose(ob, frame, rots, move=(0, 0, 0)):
    """rots: bone -> (x, y, z) degrees about world axes. -x swings a limb forward."""
    rots = settle(rots)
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
    rest = {"arm.L": (2, -3, 0), "arm.R": (2, 3, 0), "forearm.L": (-14, 0, 0), "forearm.R": (-14, 0, 0), "spine": (2, 0, 0), "head": (-1, 0, 0), **curl(14)}
    breath = {"arm.L": (3, -5, 0), "arm.R": (3, 5, 0), "forearm.L": (-18, 0, 0), "forearm.R": (-18, 0, 0), "spine": (3.2, 0, 0), "head": (-3, 0, 5), **curl(22)}
    acts["idle"] = clip("idle", [(0, rest), (32, breath), (64, rest)])

    def gait(a, lean, knee, armbend, dur, bob):
        def contact(s):
            return {**curl(18 + armbend * .55), "spine": (lean, 0, 7 * s), "head": (-lean * .7, 0, -6 * s), "leg.L": (-a * s, 0, 0), "leg.R": (a * s, 0, 0),
                    "shin.L": (5 if s > 0 else knee * .5, 0, 0), "shin.R": (5 if s < 0 else knee * .5, 0, 0),
                    "arm.L": (a * .8 * s, -3, 0), "arm.R": (-a * .8 * s, 3, 0), "forearm.L": (-armbend, 0, 0), "forearm.R": (-armbend, 0, 0)}
        def passing(s):
            return {**curl(18 + armbend * .55), "spine": (lean, 0, 0), "head": (-lean * .7, 0, 0), "leg.L": (-a * .5 if s > 0 else 2, 0, 0), "leg.R": (-a * .5 if s < 0 else 2, 0, 0),
                    "shin.L": (knee if s > 0 else 3, 0, 0), "shin.R": (knee if s < 0 else 3, 0, 0),
                    "arm.L": (0, -3, 0), "arm.R": (0, 3, 0), "forearm.L": (-armbend, 0, 0), "forearm.R": (-armbend, 0, 0)}
        q = dur // 4
        return [(0, contact(1), (0, 0, -bob * 2)), (q, passing(-1)), (2 * q, contact(-1), (0, 0, -bob * 2)), (3 * q, passing(1)), (4 * q, contact(1), (0, 0, -bob * 2))]
    acts["walk"] = clip("walk", gait(24, 4, 44, 22, 32, .020))
    acts["sprint"] = clip("sprint", gait(42, 14, 84, 80, 20, .035))
    ready = {**curl(20), "fingers.R": (0, -58, 0), "hand.R": (-12, 0, 0), "arm.R": (-68, 34, 0), "forearm.R": (-112, 0, 20), "arm.L": (4, -5, 0), "forearm.L": (-22, 0, 0), "spine": (-1, 0, 0), "head": (0, 0, 0)}
    nod = {**ready, "head": (12, 0, 0)}
    acts["emote-yes"] = clip("emote-yes", [(0, rest), (9, ready), (15, nod), (20, ready), (26, ready), (36, rest)])
    acts["attack-melee-right"] = clip("attack-melee-right", [(0, rest), (5, {**curl(60), "arm.R": (-160, 0, 0), "forearm.R": (-50, 0, 0), "spine": (-8, 0, -18), "arm.L": (-25, -8, 0), "forearm.L": (-40, 0, 0)}),
        (9, {**curl(60), "arm.R": (-40, 0, 0), "forearm.R": (-10, 0, 0), "spine": (16, 0, 22), "arm.L": (25, -8, 0), "forearm.L": (-30, 0, 0), "leg.R": (12, 0, 0), "leg.L": (-16, 0, 0)}), (18, rest)])
    flop = {"root": (88, 0, 0), "arm.L": (-15, -50, 0), "arm.R": (-15, 50, 0), "leg.L": (-8, -7, 0), "leg.R": (4, 7, 0), "shin.L": (14, 0, 0), "head": (-6, 0, 24)}
    acts["die"] = clip("die", [(0, rest), (6, {"spine": (-14, 0, 0), "head": (-16, 0, 0), "arm.L": (-40, -30, 0), "arm.R": (-40, 30, 0), "leg.L": (-14, 0, 0), "leg.R": (-14, 0, 0), "shin.L": (34, 0, 0), "shin.R": (34, 0, 0)}, (0, 0, -.03)),
        (18, flop, (0, 0, .15)), (22, {**flop, "root": (86, 0, 0)}, (0, 0, .17)), (26, flop, (0, 0, .15))])
    return acts


# --- Build everything ------------------------------------------------------

MATS = {}

def make_materials():
    for name, rough, metal in (("cloth", .92, 0), ("skin", .65, 0), ("hard", .62, .05)):
        m = bpy.data.materials.new("t_" + name)
        m.use_nodes = True
        nt = m.node_tree
        b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        a = nt.nodes.new("ShaderNodeVertexColor")
        a.layer_name = "Col"
        nt.links.new(a.outputs["Color"], b.inputs["Base Color"])
        MATS[name] = m


CAST = [("survivor", survivor), ("scavenger", scavenger), ("pmc", pmc), ("raider", raider), ("explorer", explorer), ("nomad", nomad)]

BUILT, WANTED = 120000, 96000      # triangles each is modelled with, and what is left once flat stretches are thinned out
MID, FAR = 9000, 2600      # the copy seen from further off, and the one that casts the shadow

def main():
    flesh.install(sys.modules[__name__])      # the same building blocks, in high detail
    only = [x for x in os.environ.get("ONLY", "").split(",") if x]
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    scene = bpy.context.scene
    scene.render.fps = 30
    os.makedirs(OUT, exist_ok=True)
    make_materials()
    built = []
    for name, fn in CAST:
        if only and name not in only:
            continue
        def build():
            flesh.BODY.update(calm=True)
            fn()
        flesh.tuned(name, build, BUILT)
        ob, meshes = rig(name)
        flesh.trimmed(meshes, WANTED)
        parts.clear()
        for m in meshes:
            flesh.soften(m.data)
        meshes += [flesh.thinner(meshes, "mid", MID), flesh.thinner(meshes, "far", FAR)]
        acts = animate(ob)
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
        for m in meshes:
            m.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True,
                                  export_animations=True, export_animation_mode='NLA_TRACKS', export_yup=True,
                                  export_vertex_color='ACTIVE')
        surfaces.finish(os.path.join(OUT, name + ".glb"), "characters")
        zs = [v.co.z for m in meshes for v in m.data.vertices]
        print("BUILT %-9s tris=%s step=%.1f mm height=%.2f..%.2f" % (name, " ".join("%s:%d" % (m.name, flesh.count([m])) for m in meshes), flesh.STEP * 1000, min(zs), max(zs)))
        for m in meshes:
            if m.name in ("mid", "far", "pack"):
                m.hide_render = m.name != "pack"
                m.name = m.data.name = name + "_" + m.name      # frees the plain name, which the game goes by, for the next one
        built.append(ob)
        ob.location.x = (len(built) - 3.5) * .92

    if "QUICK" in os.environ:      # just the models
        return

    def light(loc, energy, size, col):
        d = bpy.data.lights.new("light", 'AREA')
        d.energy, d.size, d.color = energy, size, col
        o = bpy.data.objects.new("light", d)
        o.location = loc
        o.rotation_euler = (Vector((0, 0, 1)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(o)
    light((-2.5, -7, 4.5), 800, 5, (1, .96, .9))
    light((4.5, -3.5, 2.5), 170, 4, (.8, .88, 1))
    light((0, 5.5, 4.5), 420, 6, (.95, .97, 1))
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value = (.055, .058, .062, 1)
    bg.inputs[1].default_value = 3.0
    gm = bpy.data.meshes.new("floor")
    gm.from_pydata([(-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0)], [], [(0, 1, 2, 3)])
    fm = bpy.data.materials.new("floor")
    fm.use_nodes = True
    next(n for n in fm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs["Base Color"].default_value = (.045, .046, .05, 1)
    gm.materials.append(fm)
    scene.collection.objects.link(bpy.data.objects.new("floor", gm))
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cd.lens = 70
    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.taa_render_samples = 8
    scene.view_settings.view_transform = 'Standard'

    def shoot(file, loc, target, res=(1800, 780)):
        scene.render.resolution_x, scene.render.resolution_y = res
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(HERE, file)
        bpy.ops.render.render(write_still=True)

    def show(ob, clip, frame, yaw):
        ob.rotation_euler.z = math.radians(yaw)
        for tr in ob.animation_data.nla_tracks:
            tr.mute = tr.name != clip
            st = tr.strips[0]
            length = st.action.frame_range[1]
            st.frame_start = -frame if tr.name == clip else 0
            st.frame_end = st.frame_start + length

    scene.frame_set(0)
    for ob in built:
        show(ob, "idle", 0, -22)
    shoot("preview_front.png", (0, -11.2, 1.35), (0, 0, .93))
    cd.lens = 200
    for half, x in (("a", -1.38), ("b", 1.38)):
        shoot("preview_close_%s.png" % half, (x, -11.2, 1.6), (x, 0, 1.36), (1500, 700))
    cd.lens = 70
    for ob in built:
        show(ob, "idle", 0, 155)
    shoot("preview_back.png", (0, -11.2, 1.35), (0, 0, .93))
    for ob, (c, f) in zip(built, [("walk", 0), ("sprint", 0), ("emote-yes", 9), ("attack-melee-right", 5), ("walk", 8), ("sprint", 5)]):
        show(ob, c, f, -38)
    shoot("preview_motion.png", (0, -11.2, 1.35), (0, 0, .93))
    for ob in built:
        show(ob, "idle", 0, 0)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "characters.blend"))
    print("DONE")


if __name__ == "__main__":
    main()
