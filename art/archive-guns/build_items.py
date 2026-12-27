"""Builds Carcasses' tools, bow, supplies, clothing and bags, plus the hands that hold the tools.

Run:  blender --background --factory-startup --python build_items.py -- <glb output folder>
Writes items.blend next to this file and one .glb per model. The game's icons are renders of these models.

Tools use the gun builder (plain materials): the haft runs up +Z, the working edge faces +Y (forward in
Godot) and the origin is the middle of the fist. Clothing and bags use the character builder (vertex colours).
"""
import os, sys, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector, Matrix
import build_guns as g
import build_characters as bc
from build_guns import begin, end, box, rod, ball, side, finger, forearm, add
import surfaces

g.PALETTE.update({
    "bark": ("46382B", 0, .95), "cut": ("9A7B54", 0, .85), "haft": ("6B4A30", 0, .75), "haft_d": ("4A3424", 0, .8),
    "stone": ("6C6A64", 0, .9), "stone_d": ("4E4D49", 0, .9), "gold": ("B5852F", .55, .42), "rope": ("8A7855", 0, .95),
    "leather": ("553C2B", 0, .8), "leather_d": ("38291F", 0, .85), "iron": ("63656A", .4, .5), "rusty": ("6E4630", .1, .85),
    "red": ("7E2A20", 0, .6), "berry": ("7D1A20", 0, .4), "greens": ("4C5C34", 0, .85), "fish": ("5F7078", .1, .45),
    "fish_d": ("3C4A50", .1, .5), "fish_b": ("A5A594", .05, .5), "glass": ("4B2D16", 0, .18), "label": ("B3A583", 0, .9),
    "enamel": ("73807A", .05, .4), "enamel_d": ("2F3638", .05, .4), "drink": ("3A2010", 0, .2), "bone": ("B0A587", 0, .7), "feather": ("8C8778", 0, .95),
})
PI = math.pi


# --- Shapes ----------------------------------------------------------------

def tube(rings, mat, n=12):
    """Rings of (centre, rx, rz) across the Y axis: fish, horn-like spikes."""
    bm = bmesh.new()
    rows = [[bm.verts.new((c[0] + rx * math.sin(i * math.tau / n), c[1], c[2] + rz * math.cos(i * math.tau / n))) for i in range(n)] for c, rx, rz in rings]
    for a, b in zip(rows, rows[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(rows[0]), bm.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    add(bm, mat)


def path(pts, r0, r1, mat, n=10):
    k = len(pts) - 1
    for i in range(k):
        a, b = r0 + (r1 - r0) * i / k, r0 + (r1 - r0) * (i + 1) / k
        rod(pts[i], pts[i + 1], a, b, mat, n)
        if i:
            ball(pts[i], a, mat, n=2)


def wedge(profile, back, edge, mat, half=.012, thin=.0012):
    """Side outline of (y, z) that thins from `back` to a sharp edge at `edge`."""
    bm = bmesh.new()
    def h(y): return thin + (half - thin) * max(0, min(1, (edge - y) / (edge - back)))
    a = [bm.verts.new((-h(y), y, z)) for y, z in profile]
    b = [bm.verts.new((h(y), y, z)) for y, z in profile]
    bm.faces.new(a), bm.faces.new(b[::-1])
    for i in range(len(profile)):
        j = (i + 1) % len(profile)
        bm.faces.new((a[i], b[i], b[j], a[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    add(bm, mat)


def blade(rows, mat):
    """Rows of (z, y_back, y_front, half thickness), diamond in section."""
    bm = bmesh.new()
    rs = [[bm.verts.new(p) for p in ((0, y1, z), (h, (y0 + y1) / 2, z), (0, y0, z), (-h, (y0 + y1) / 2, z))] for z, y0, y1, h in rows]
    for a, b in zip(rs, rs[1:]):
        for i in range(4):
            bm.faces.new((a[i], a[(i + 1) % 4], b[(i + 1) % 4], b[i]))
    bm.faces.new(rs[0]), bm.faces.new(rs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    add(bm, mat)


def chunk(p, r, mat, seed, scale=(1, 1, 1), rough=.22, sub=2):
    rnd = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    cuts = [(Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized(), r * rnd.uniform(1 - rough * 1.7, 1 - rough * .3)) for _ in range(11)]
    for v in bm.verts:   # slice flat faces, like broken stone
        for d, k in cuts:
            over = v.co.dot(d) - k
            if over > 0:
                v.co -= d * over
    add(bm, mat, Matrix.Translation(p) @ g.turn(rnd.uniform(0, 360), rnd.uniform(0, 360), 0) @ Matrix.Diagonal((*scale, 1)))


def lashing(z0, z1, r, mat="rope", ry=None, turns=5, y=0):
    for i in range(turns):
        z = z0 + (z1 - z0) * (i + .5) / turns
        t = (z1 - z0) / turns * .52
        rod((0, y, z - t), (0, y, z + t), r, r, mat, 14)
        rod((0, y, z - t * .3), (0, y, z + t * .3), r * 1.06, r * 1.06, mat, 14)


def haft(lo, hi, mat="haft", r=.0155, wrap="leather", crooked=0.0):
    k = 7
    pts = [(crooked * math.sin(i * 1.9), crooked * math.cos(i * 1.3 + 1), lo + (hi - lo) * i / k) for i in range(k + 1)]
    path(pts, r * 1.08, r * .96, mat, 12)
    if wrap:
        lashing(-.055, .055, r * 1.16, wrap, turns=7)


# --- Tools, by tier: rough wood, knapped stone, fine brass -------------------

def sword(t):
    def f():
        begin()
        if t == 1:
            haft(-.075, .07, "haft", .0145, "rope")
            blade([(.060, -.017, .017, .011), (.10, -.027, .027, .011), (.36, -.029, .029, .009), (.47, -.024, .024, .007), (.545, -.003, .003, .002)], "cut")
            blade([(.075, -.008, .008, .0135), (.38, -.007, .007, .0115), (.45, -.001, .001, .004)], "haft")
            lashing(.062, .092, .021, "rope", turns=3)
        elif t == 2:
            haft(-.08, .08, "haft_d", .0150, "leather")
            box((-.008, .008), (-.026, .026), (.07, .52), "haft", .005)
            for s in (1, -1):
                for i in range(7):
                    z = .125 + i * .060
                    wedge([(s * .020, z - .029), (s * .046, z - .018), (s * .050, z + .004), (s * .043, z + .024), (s * .020, z + .029)], s * .020, s * .050, "stone" if i % 2 else "stone_d", .0068)
            lashing(.075, .100, .028, "rope", turns=2)
            box((-.0095, .0095), (-.010, .010), (.12, .50), "haft_d", .003)
            ball((0, 0, -.085), .020, "haft_d", (1, 1, .8))
        else:
            haft(-.070, .062, "haft_d", .0140, "leather_d")
            box((-.012, .012), (-.040, .052), (.060, .074), "gold", .004)
            ball((0, 0, -.082), .0205, "gold", (.85, 1.1, .9))
            rod((0, 0, -.072), (0, 0, -.064), .018, .017, "gold")
            blade([(.072, -.018, .020, .0050), (.20, -.018, .021, .0046), (.38, -.016, .026, .0042), (.50, -.010, .029, .0036), (.565, .004, .026, .0026), (.605, .021, .023, .0008)], "worn")
            blade([(.080, -.0165, -.002, .0056), (.34, -.0150, .001, .0052), (.42, -.009, -.007, .001)], "gold")
        return [end("body")]
    return f


def axe(t):
    def f():
        begin()
        top = .36
        if t == 1:
            haft(-.13, top + .035, "bark", .0160, "rope", .003)
            wedge([(-.050, top - .012), (.020, top - .026), (.092, top - .038), (.104, top - .004), (.090, top + .030), (.020, top + .022), (-.050, top + .012)], -.05, .104, "bone", .017)
            lashing(top - .045, top + .035, .0235, "rope", turns=6)
        elif t == 2:
            haft(-.14, top + .040, "haft", .0160, "leather")
            wedge([(-.062, top - .020), (-.030, top - .032), (.040, top - .036), (.094, top - .062), (.116, top - .030), (.120, top + .012), (.104, top + .046), (.040, top + .030), (-.030, top + .030), (-.062, top + .016)], -.062, .120, "stone", .023)
            wedge([(.066, top - .050), (.096, top - .063), (.1175, top - .030), (.1215, top + .012), (.105, top + .047), (.074, top + .038), (.086, top - .004)], .02, .1215, "stone_d", .0185)
            for a in (-1, 1):
                rod((.017 * a, -.024, top - .042), (.017 * a, .026, top + .040), .0045, .0045, "rope", 6)
                rod((.017 * a, .026, top - .042), (.017 * a, -.024, top + .040), .0045, .0045, "rope", 6)
            lashing(top - .064, top - .036, .0215, "rope", turns=3)
            lashing(top + .034, top + .046, .0205, "rope", turns=1)
        else:
            haft(-.15, top + .030, "haft_d", .0155, "leather_d")
            box((-.0165, .0165), (-.046, .024), (top - .028, top + .026), "iron", .005)
            wedge([(.018, top - .022), (.060, top - .030), (.100, top - .076), (.124, top - .040), (.131, top + .000), (.122, top + .040), (.060, top + .024), (.018, top + .020)], .018, .131, "iron", .0145)
            wedge([(.082, top - .053), (.100, top - .0765), (.1245, top - .040), (.1318, top), (.1225, top + .0405), (.092, top + .033), (.103, top - .002)], -.01, .1318, "gold", .0165)
            box((-.0180, .0180), (-.0475, -.034), (top - .029, top + .027), "gold", .004)
            rod((0, 0, top + .024), (0, 0, top + .036), .013, .011, "gold")
            rod((0, 0, -.158), (0, 0, -.140), .019, .018, "gold")
        return [end("body")]
    return f


def pickaxe(t):
    def f():
        begin()
        top = .38
        def spike(s, mat, tip, r, reach=.185, drop=.052, tipk=.34):
            n = 7
            rows = []
            for i in range(n + 1):
                u = i / n
                k = r * (1 - u ** 1.5 * .93)
                rows.append(((0, s * (.012 + reach * u), top - drop * u * u), k * .82, k))
            cut = int(n * (1 - tipk))
            tube(rows[:cut + 1], mat, 8)
            tube([rows[cut]] + rows[cut + 1:], tip, 8)
        if t == 1:
            haft(-.14, top + .040, "bark", .0165, "rope", .003)
            spike(1, "haft", "bone", .021), spike(-1, "haft", "haft_d", .021, .10, .012)
            lashing(top - .036, top + .034, .0255, "rope", turns=6)
        elif t == 2:
            haft(-.15, top + .040, "haft", .0165, "leather")
            spike(1, "stone", "stone_d", .027), spike(-1, "stone", "stone_d", .027, .125, .024)
            chunk((0, 0, top), .036, "stone", 3, (.85, 1.1, .85), .15)
            for a in (-1, 1):
                rod((.028 * a, -.030, top - .036), (.028 * a, .030, top + .036), .0048, .0048, "rope", 6)
                rod((.028 * a, .030, top - .036), (.028 * a, -.030, top + .036), .0048, .0048, "rope", 6)
            lashing(top - .066, top - .034, .0225, "rope", turns=3)
        else:
            haft(-.16, top + .030, "haft_d", .0160, "leather_d")
            spike(1, "iron", "gold", .023, .20, .056), spike(-1, "iron", "gold", .023, .165, .040, .30)
            box((-.021, .021), (-.032, .032), (top - .030, top + .028), "iron", .006)
            box((-.0225, .0225), (-.020, .020), (top - .0315, top - .020), "gold", .003)
            rod((0, 0, top + .026), (0, 0, top + .037), .013, .011, "gold")
            rod((0, 0, -.168), (0, 0, -.150), .0195, .0185, "gold")
        return [end("body")]
    return f


TIP = (-.15, .48)   # string ends (y, z); the game draws the string itself

def bow(t):
    def f():
        begin()
        flip = (0, .5, .8)[t - 1]
        def limb(s):
            pts = []
            for i in range(11):
                u = i / 10
                y = -.15 * u ** 2 * (1 + flip * math.sin(u * PI)) 
                pts.append((0, y, s * (.03 + .45 * u)))
            return pts
        body = ("haft", "haft_d", "leather_d")[t - 1]
        for s in (1, -1):
            pts = limb(s)
            path(pts, (.0135, .0140, .0135)[t - 1], .0055, body, 10)
            if t == 2:
                for i in (2, 5, 8):
                    a, b = Vector(pts[i]), Vector(pts[i + 1])
                    rod(a.lerp(b, .15), a.lerp(b, .75), .0155 - i * .0007, .0150 - i * .0007, "rope", 10)
                chunk((0, .016, s * .085), .015, "stone", 5, (.7, .6, 1.4))
            if t == 3:
                for i, m in ((0, "gold"), (4, "gold"), (9, "gold")):
                    a, b = Vector(pts[i]), Vector(pts[i + 1])
                    rod(a.lerp(b, .1), a.lerp(b, .55), .0165 - i * .0009, .0160 - i * .0009, m, 12)
                path([(0, p[1] + .0075 - .004 * k / 10, p[2]) for k, p in enumerate(pts[1:9])], .0085, .0045, "cut", 8)
            rod((0, TIP[0] - .002, s * (TIP[1] - .010)), (0, TIP[0] + .004, s * (TIP[1] + .012)), .0068, .0045, "gold" if t == 3 else "bone", 8)
        rod((0, 0, -.045), (0, 0, .045), .0165, .0165, body)
        lashing(-.050, .050, .0180, "rope" if t == 1 else "leather", turns=7)
        body_ob = end("body")
        begin()
        rod((0, TIP[0], -TIP[1]), (0, TIP[0], TIP[1]), .0016, .0016, "bone", 6)
        return [body_ob, end("string")]
    return f


def arrow():
    begin()
    rod((0, -.34, 0), (0, .31, 0), .0055, .0055, "cut", 8)
    rod((0, -.352, 0), (0, -.335, 0), .0068, .0068, "leather_d", 8)
    for k in range(3):
        a = k * math.tau / 3 + PI / 2
        bm = bmesh.new()
        vs = [bm.verts.new((math.cos(a) * r, y, math.sin(a) * r)) for r, y in ((.004, -.32), (.028, -.325), (.026, -.27), (.004, -.215))]
        bm.faces.new(vs)
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=.002)
        add(bm, "feather" if k else "red")
    rod((0, .285, 0), (0, .315, 0), .0072, .0072, "rope", 8)
    body = end("body")
    begin()
    side([(.305, -.004), (.318, -.016), (.385, 0), (.318, .016), (.305, .004)], .0028, "iron", .0008)
    return [body, end("head")]


# --- Hands -----------------------------------------------------------------

def fist(s=1, r=.0165):
    """Closed round an upright haft. s = 1 is the right hand."""
    n0 = len(g.current.verts)
    h = r + .009
    box((h - .002, h + .021), (-.050, .010), (-.043, .043), "glove", .011)
    box((-r - .004, h + .018), (-.052, -.020), (-.040, .040), "glove", .011)
    box((h + .018, h + .024), (-.040, .002), (-.032, .032), "glove_d", .003)
    for i in range(4):
        z = .0295 - i * .0195
        finger([(h, -.010, z), (h, .016, z - .001), (.002, .0285, z - .002), (-h + .001, .010, z - .002), (-h + .004, -.006, z - .001)], .0095, name="f%d" % i)
        box((-.002, h + .006), (.030, .040), (z - .0075, z + .0065), "glove_d", .003)
    finger([(-r + .006, -.040, .020), (-h - .002, -.014, .030), (-h - .001, .012, .026)], .0100, name="t")
    forearm((.022, -.066, -.030), (.120, -.40, -.235))
    if s < 0:
        g.current.verts.ensure_lookup_table()
        for v in g.current.verts:
            v.co.x *= -1
        for b in g.bones:
            for q in (1, 2):
                b[q] = Vector((-b[q][0], b[q][1], b[q][2]))
            b[4] = Vector((b[4][0], -b[4][1], -b[4][2]))    # the way a joint turns is mirrored the other way about


def arm_tool():
    begin()
    fist()
    return [end("arm_r")]


def arms_bow():
    begin()
    fist(-1, .018)
    left = end("arm_l")
    # Right hand hooked on the string; its origin is the nock.
    begin()
    box((.012, .036), (-.075, -.012), (-.040, .036), "glove", .011)
    box((.034, .040), (-.066, -.022), (-.030, .026), "glove_d", .003)
    for i, z in enumerate((.022, -.012, -.031)):
        finger([(.020, -.020, z), (.016, .010, z), (-.004, .012, z), (-.012, -.008, z)], .0092, name="f%d" % i)
    finger([(.010, -.050, .022), (-.008, -.028, .026), (-.012, -.008, .020)], .0098, name="t")
    forearm((.026, -.095, -.010), (.150, -.42, -.150))
    return [left, end("arm_r")]


def arm_fist():
    begin()
    fist(1, .008)
    return [end("arm_r")]


# --- Supplies --------------------------------------------------------------

def wood():
    begin()
    for i, (x, z, r) in enumerate(((-.075, 0, .068), (.072, .004, .064), (.0, .112, .066))):
        L = .30 - i * .012
        rod((x, -L, z), (x, L, z), r, r * .96, "bark", 11)
        for s in (1, -1):
            rod((x, s * L, z), (x, s * (L + .004), z), r * .88, r * .87, "cut", 11)
            rod((x, s * (L + .004), z), (x, s * (L + .006), z), r * .45, r * .43, "haft", 11)
        rod((x + r * .6, .05 - i * .1, z + r * .6), (x + r * 1.2, .08 - i * .1, z + r * 1.1), .016, .013, "bark", 7)
    for y in (-.15, .15):
        pts = [(-.155, y, -.01), (-.12, y, -.066), (.115, y, -.066), (.150, y, .01), (.055, y, .160), (0, y, .184), (-.055, y, .160), (-.155, y, -.01)]
        path(pts, .0095, .0095, "rope", 7)
    return [end("body")]


def stone():
    begin()
    chunk((-.05, 0, .055), .085, "stone", 2, (1.1, .9, .85), .2)
    chunk((.075, -.03, .040), .062, "stone_d", 8, (1.1, 1, .8), .2)
    chunk((.02, .03, .135), .058, "stone", 14, (1.15, 1, .75), .2)
    return [end("body")]


def gold():
    begin()
    for i, (x, y, z, r) in enumerate(((-.045, 0, .036, .046), (.042, -.012, .032, .040), (.004, .010, .088, .037), (.010, -.060, .024, .028), (.070, -.055, .016, .018))):
        chunk((x, y, z), r, "gold", 20 + i, (1.15, .95, .85), .24)
    return [end("body")]


def drop_gold():
    begin()
    chunk((0, 0, 0), .10, "gold", 41, (1.2, .95, .8), .26)
    chunk((.075, -.03, -.03), .050, "gold", 42, (1.1, 1, .9), .24)
    return [end("body")]


def drop_health():
    """A rolled field dressing: cloth pack, tied, with a green pharmacy cross on both sides."""
    begin()
    box((-.15, .15), (-.055, .055), (-.10, .10), "label", .022)
    box((-.155, .155), (-.060, .060), (-.012, .012), "leather", .004)
    for x in (-.105, .105):
        box((x - .011, x + .011), (-.060, .060), (-.105, .105), "leather", .004)
    for y in (-.064, .064):
        box((-.048, .048), (y - .004, y + .004), (-.048, .048), "bone", .003)
        box((-.012, .012), (y - .007, y + .007), (-.038, .038), "greens", .002)
        box((-.038, .038), (y - .007, y + .007), (-.012, .012), "greens", .002)
    return [end("body")]


def scrap():
    begin()
    box((-.11, .10), (-.012, -.004), (-.07, .08), "iron", .003, (-14, 8, 18))
    box((-.05, .12), (.012, .020), (-.09, .05), "rusty", .003, (10, -20, -12))
    for x, z in ((-.08, .05), (.06, .06), (-.08, -.04)):
        ball((x, -.022, z), .008, "steel", n=1)
    rod((-.13, -.045, -.085), (.07, -.055, -.055), .012, .012, "worn", 10)      # bolt, nut and a cog
    rod((-.150, -.044, -.088), (-.128, -.045, -.085), .021, .021, "iron", 6)
    rod((.030, -.053, -.061), (.048, -.054, -.058), .020, .020, "rusty", 6)
    rod((.085, -.050, -.030), (.085, -.030, -.030), .044, .044, "rusty", 18)
    rod((.085, -.053, -.030), (.085, -.049, -.030), .017, .017, "black", 14)
    for k in range(9):
        a = k * math.tau / 9
        box((.085 + math.cos(a) * .048 - .009, .085 + math.cos(a) * .048 + .009), (-.049, -.031), (-.030 + math.sin(a) * .048 - .009, -.030 + math.sin(a) * .048 + .009), "rusty", .002, (0, -math.degrees(a), 0))
    return [end("body")]


def berry():
    begin()
    path([(0, 0, .12), (.004, 0, .08), (-.004, 0, .03)], .005, .003, "haft_d", 6)
    rnd = random.Random(3)
    for i, (x, y, z) in enumerate(((-.035, 0, .03), (.032, -.008, .035), (0, -.032, .018), (-.018, -.020, -.018), (.024, -.018, -.016), (.002, .02, .0), (.0, -.03, -.050))):
        ball((x, y, z), .0245, "berry", n=3)
        ball((x * 1.05, y - .0225, z - .006), .0045, "leather_d", n=1)
    for a, L in ((35, .085), (150, .075), (80, .06)):
        d = Vector((math.cos(math.radians(a)), -.35, math.sin(math.radians(a)))).normalized()
        w = Vector((-d.z, 0, d.x)) * L * .30
        o = Vector((0, 0, .085))
        bm = bmesh.new()
        c = [bm.verts.new(o + d * L * u + w * k + Vector((0, -.008 * abs(k), 0))) for u, k in ((0, 0), (.35, 1), (.7, .75), (1, 0), (.7, -.75), (.35, -1))]
        m = bm.verts.new(o + d * L * .5 + Vector((0, .008, 0)))
        for i in range(6):
            bm.faces.new((c[i], c[(i + 1) % 6], m))
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=.002)
        add(bm, "greens")
    return [end("body")]


def fish():
    begin()
    prof = [(-.150, .010, .011, .016), (-.125, .009, .013, .020), (-.07, .004, .022, .036), (0, 0, .031, .053), (.06, -.001, .033, .056), (.11, -.004, .028, .046), (.145, -.009, .019, .029), (.168, -.013, .009, .012)]
    tube([((0, y, z), a, b) for y, z, a, b in prof], "fish", 16)
    tube([((0, y, z - b * .33), a * 1.0, b * .70) for y, z, a, b in prof[1:-1]], "fish_b", 16)
    side([(-.145, .024), (-.215, .066), (-.196, .008), (-.215, -.044), (-.145, -.004)], .003, "fish_d", .001)
    side([(.045, .050), (.015, .092), (-.055, .070), (-.075, .034)], .003, "fish_d", .001)
    side([(-.035, -.040), (-.072, -.070), (-.092, -.022)], .003, "fish_d", .001)
    for s in (1, -1):
        rod((.0225 * s, .126, .006), (.0265 * s, .126, .006), .0105, .0095, "label", 12)
        rod((.026 * s, .126, .006), (.0275 * s, .126, .006), .0060, .0055, "black", 10)
        box((.0270 * s - .004, .0270 * s + .004), (.086, .090), (-.030, .026), "fish_d", .001, (12, 0, 0))
        box((.0335 * s - .002, .0335 * s + .002), (.030, .072), (-.022, -.008), "fish_d", .001, (28, 0, 0))
    return [end("body")]


def tonic():
    begin()
    rod((0, 0, 0), (0, 0, .135), .045, .045, "glass", 22)
    rod((0, 0, .135), (0, 0, .175), .045, .018, "glass", 22)
    rod((0, 0, .175), (0, 0, .215), .017, .017, "glass", 18)
    rod((0, 0, .206), (0, 0, .218), .021, .021, "glass", 18)
    rod((0, 0, .216), (0, 0, .240), .0145, .0165, "cut", 14)
    rod((0, 0, .030), (0, 0, .115), .0462, .0462, "label", 22)
    box((-.0055, .0055), (-.0475, -.044), (.045, .100), "greens", .001)   # a green pharmacy cross
    box((-.0220, .0220), (-.0475, -.041), (.067, .078), "greens", .001)
    return [end("body")]


def grog():
    begin()
    rod((0, 0, 0), (0, 0, .090), .043, .046, "enamel", 24)
    rod((0, 0, .086), (0, 0, .094), .0480, .0480, "enamel_d", 24)
    rod((0, 0, .0935), (0, 0, .0950), .0425, .0425, "drink", 24)
    path([(.043, 0, .076), (.066, 0, .078), (.078, 0, .060), (.076, 0, .036), (.062, 0, .018), (.042, 0, .016)], .0062, .0062, "enamel", 8)
    for x, z in ((-.022, .024), (.012, .012)):
        ball((x, -.041, z), .008, "enamel_d", (1.3, .35, .8), 1)
    return [end("body")]


# --- Clothing, armour and bags (character builder) ---------------------------

def cap():
    fur, hide = "6A543E", "4A3A2C"
    bc.hshell([1.70, 1.735, 1.765, 1.79, 1.805], [.014, .020, .026, .030, .030], hide, n=22, thick=.008, cap=(False, True), zfn=lambda d, t: .022 * t)
    rnd = random.Random(2)
    def tufts(points, r):
        for p in points:
            for _ in range(3):   # short overlapping locks rather than one bead
                q = Vector(p) + Vector((rnd.gauss(0, .007), rnd.gauss(0, .007), rnd.gauss(0, .008)))
                d = Vector((q.x, q.y, 0)).normalized() * r * .9 + Vector((rnd.gauss(0, .008), rnd.gauss(0, .008), -r * rnd.uniform(.7, 1.5)))
                bc.rod(q - d * .4, q + d, r * .62, r * .12, rnd.choice([fur, "705A44", "5E4A37"]), "head", 5)
    ring = lambda z, e, a: tuple(bc.ring_pt(bc.hring(z), a, 1, e))
    tufts([ring(1.725 + dz, .032, a) for a in range(0, 360, 14) for dz in (0, .024)], .021)
    tufts([ring(1.752, .038, a) for a in range(-48, 50, 12)], .021)
    for s in (1, -1):    # ear flaps
        bc.box((.022, .080, .115), (.098 * s, .010, 1.655), hide, "head", top=(1, 1.15), bevel=.010, rot=(0, -7 * s, 0))
        tufts([(.088 * s, .010 + dy, z) for z in (1.61, 1.64, 1.67, 1.70) for dy in (-.030, -.008, .015, .036)], .019)
        bc.rod((.100 * s, .0, 1.600), (.080 * s, -.022, 1.530), .005, .004, "2E241C", "head", 6)


def helmet():
    steel, dark = "55584F", "3B3E38"
    bc.hshell([1.700, 1.722, 1.750, 1.775, 1.795, 1.805], [.046, .036, .036, .040, .044, .040], steel, n=28, thick=.007, cap=(False, True), zfn=lambda d, t: .030 * t, kind="hard")
    bc.hshell([1.694, 1.704], .046, dark, n=28, thick=.009, kind="hard")
    bc.hshell([1.728, 1.744], .041, "4A4436", n=28, thick=.006, fold=.02)
    for a in (60, 120, 240, 300):
        bc.ball(.006, bc.ring_pt(bc.hring(1.716), a, 1, .044), dark, "head", kind="hard", sub=1)
    for s in (1, -1):
        bc.ribbon([((.104 * s, -.005, 1.700), (s, 0, 0)), ((.094 * s, -.022, 1.645), (s, 0, 0)), ((.066 * s, -.052, 1.588), (s, -.6, 0)), ((.0, -.072, 1.562), (0, -1, -.3))], .018, .004, "3A2F28", "head")
    bc.box((.020, .010, .024), (.074, -.050, 1.600), "6A6E73", "head", bevel=.003, rot=(0, 20, 40), kind="hard")
    bc.box((.030, .010, .034), (-.050, -.122, 1.760), "6B4632", "head", bevel=.004, rot=(-16, 0, -18), kind="hard")


def shoulders(color, x=.105, width=.06, lo=1.37):
    for s in (1, -1):
        bc.ribbon([((x * s, -.124, lo), (0, -1, 0)), ((x * s, -.118, 1.38), (0, -1, .3)), ((x * s, -.085, 1.46), (0, -.8, .8)), ((x * s, .0, 1.505), (0, 0, 1)), ((x * s, .085, 1.465), (0, .8, .8)), ((x * s, .120, 1.38), (0, 1, .3)), ((x * s, .124, lo), (0, 1, 0))], width, .014, color, "spine")


def hide_armor():
    bc.set_torso(1.04)
    hide, dark, fur = "6A4F39", "443325", "7A664E"
    bc.shell(.94, 1.40, .010, hide, a0=7, a1=353, n=30, thick=.014, fold=.015)
    shoulders(hide, .110, .085)
    bc.shell(.93, .965, .016, dark, a0=7, a1=353, n=30, thick=.012)
    rnd = random.Random(5)
    for k in range(64):
        a = 18 + 324 * k / 63
        p = bc.ring_pt((1.43, .172, .122, 0, .006), a)
        bc.ball(rnd.uniform(.022, .032), (p.x, p.y, 1.445 + .035 * bc.smooth((abs(180 - a) < 90) * 1.0) + rnd.uniform(-.012, .012)), rnd.choice([fur, "88735A", "655240"]), "spine", sub=1)
    for i in range(6):   # lacing down the front
        z = 1.02 + i * .062
        p, _ = bc.on_torso(0, z, .022)
        for s in (1, -1):
            bc.rod((-.026 * s, p.y, z), (.026 * s, p.y - .002, z + .040), .0042, .0042, "B0A07A", "spine", 6)
    for a in (44, -44):
        bc.box((.110, .012, .130), bc.on_torso(a, 1.27, .026)[0], dark, "spine", bevel=.010, rot=(0, 0, bc.on_torso(a, 1.27, .026)[1]))
    bc.belt("3A2F28", 1.0, "6A6E73", grow=.026)


def plate_armor():
    bc.set_torso(1.05)
    iron, dark, cloth, rust = "5E6164", "3F4245", "3B3A34", "6B4A36"
    bc.shell(1.00, 1.385, .014, cloth, n=28, thick=.014)
    shoulders(cloth, .108, .070)
    def plate(deg, z, size, col, grow, tilt=0):
        p, yaw = bc.on_torso(deg, z, grow)
        bc.box(size, p, col, "spine", top=(.88, 1) if size[2] > .18 else (1, 1), bevel=.012, segs=2, rot=(tilt, 0, yaw), kind="hard")
        for sx in (-1, 1):
            for sz in (-1, 1):
                o = Matrix.Rotation(math.radians(yaw), 3, 'Z') @ Vector((sx * size[0] * .38, -size[1] * .5, sz * size[2] * .40))
                bc.ball(.008, p + o, dark, "spine", sub=1, kind="hard")
    plate(0, 1.275, (.285, .026, .225), iron, .040)
    plate(0, 1.105, (.260, .024, .105), rust, .040)
    plate(180, 1.24, (.285, .026, .290), iron, .040)
    for a in (72, -72):
        plate(a, 1.20, (.130, .018, .190), dark, .034)
    for s in (1, -1):   # shoulder plates
        bc.loft([(1.525, .046, .070, .165 * s, .004), (1.505, .075, .092, .180 * s, .004), (1.455, .094, .102, .200 * s, .004)], iron, "spine", n=12, step=0, thick=.012, kind="hard")
        bc.loft([(1.462, .092, .100, .206 * s, .004), (1.400, .100, .106, .218 * s, .004)], dark, "spine", n=12, step=0, thick=.012, kind="hard")
    bc.belt("26262A", 1.005, "6A6E73", grow=.026)


def rig_vest():
    bc.set_torso(1.0)
    base, dark = "5A5843", "424131"
    bc.shell(1.09, 1.31, .010, base, n=28, thick=.012)
    shoulders(base, .098, .055, 1.27)
    for a in (-46, -16, 16, 46):
        bc.pouch(a, 1.175, (.074, .044, .145), dark, grow=.022, flap=base, w="spine", button="8C7B66")
    for a in (36, -36):
        bc.pouch(a, 1.315, (.080, .026, .065), dark, grow=.020, flap=base, w="spine")
    bc.ribbon([(bc.on_torso(a, 1.10, .016)[0], (math.sin(math.radians(a)), -math.cos(math.radians(a)), 0)) for a in range(-60, 61, 15)], .026, .008, "26262A", "spine")
    p, _ = bc.on_torso(0, 1.27, .026)
    bc.box((.040, .014, .030), p, "3A3A3E", "spine", bevel=.004, kind="hard")


def satchel():
    c, d = "7B6A4E", "57483A"
    bc.box((.300, .110, .215), (0, 0, .11), c, "spine", top=(.94, .82), bevel=.022, segs=3)
    bc.box((.312, .128, .130), (0, -.004, .172), d, "spine", top=(.95, .86), bevel=.020, segs=3)
    for s in (1, -1):
        bc.box((.026, .014, .120), (.078 * s, -.072, .125), "3A2F28", "spine", bevel=.004)
        bc.box((.034, .014, .028), (.078 * s, -.078, .092), "9A7B45", "spine", bevel=.004, kind="hard")
        bc.box((.050, .090, .120), (.160 * s, 0, .095), c, "spine", bevel=.014, segs=2)
    bc.ribbon([((.158, 0, .17), (1, 0, 0)), ((.150, .01, .27), (1, 0, .2)), ((.095, .02, .355), (.6, 0, 1)), ((0, .02, .385), (0, 0, 1)), ((-.095, .02, .355), (-.6, 0, 1)), ((-.150, .01, .27), (-1, 0, .2)), ((-.158, 0, .17), (-1, 0, 0))], .034, .008, "3A2F28", "spine")


def hiker():
    bc.backpack("5B614A", "42463A", roll="8A7B60")


def expedition():
    bc.backpack("6B6250", "3E3A33", size=1.12, tall=True, roll="5F4A3A")
    y, w = .205, "spine"
    for s in (1, -1):    # side bags, rope and a hatchet-sized tool loop
        bc.box((.085, .130, .200), (.232 * s, y, 1.375), "5A5243", w, top=(.9, .9), bevel=.020, segs=2)
        bc.box((.092, .138, .050), (.232 * s, y, 1.462), "3E3A33", w, bevel=.014, segs=2)
    bc.rod((-.17, y, 1.590), (.17, y, 1.590), .058, .058, "74342B", w, 14)
    for x in (-.10, .10):
        bc.rod((x - .012, y, 1.590), (x + .012, y, 1.590), .062, .062, "26262A", w, 14)
    bc.rod((-.13, y + .04, 1.60), (-.13, y + .04, 1.83), .004, .002, "26262A", w, 6)


# --- Build -----------------------------------------------------------------

def gear(fn):
    def f():
        bc.parts.clear()
        random.seed(11)
        fn()
        bc.group = "body"
        bpy.ops.object.select_all(action='DESELECT')
        obs = [p[0] for p in bc.parts]
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.object.join()
        me = obs[0]
        me.name = "body"
        for p in me.data.polygons:
            p.use_smooth = True
        me.data.set_sharp_from_angle(angle=math.radians(38))
        bc.bake_ao([me])
        return [me]
    return f


MODELS = [("%s_%d" % (n, t), f(t)) for n, f in (("sword", sword), ("axe", axe), ("pickaxe", pickaxe), ("bow", bow)) for t in (1, 2, 3)] + [
    ("arrow", arrow), ("arm_tool", arm_tool), ("arms_bow", arms_bow), ("arm_fist", arm_fist),
    ("drop_gold", drop_gold), ("drop_health", drop_health),
    ("wood", wood), ("stone", stone), ("gold", gold), ("scrap", scrap), ("berry", berry), ("fish", fish), ("tonic", tonic), ("grog", grog),
    ("cap", gear(cap)), ("helmet", gear(helmet)), ("hide", gear(hide_armor)), ("plate", gear(plate_armor)), ("rig", gear(rig_vest)),
    ("satchel", gear(satchel)), ("hiker", gear(hiker)), ("expedition", gear(expedition))]


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(g.OUT, exist_ok=True)
    bc.make_materials()
    for i, (name, build) in enumerate(MODELS):
        obs = build()
        g.pick(obs)
        bpy.ops.export_scene.gltf(filepath=os.path.join(g.OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE', export_animations=False)
        surfaces.finish(os.path.join(g.OUT, name + ".glb"), "items")
        print("BUILT", name, sum(len(p.vertices) - 2 for o in obs for p in o.data.polygons), "tris")
        g.file_away(name, obs, (i % 8 * .9, 0, -(i // 8) * 1.1))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "items.blend"))
    print("DONE")


HERE = os.path.dirname(os.path.abspath(__file__))
main()
