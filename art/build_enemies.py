"""Builds Carcasses' enemies on the same body, rig and palette as the survivors.

Run:  blender --background --factory-startup --python build_enemies.py -- <glb output folder>
Set ONLY=grunt,runner to build some of them. Writes enemies.blend (full builds) and preview_enemies*.png.
File names are the game's enemy types: grunt, runner, brute, bomber, spitter, wraith, knight, vampire,
boss, colossus, lich. The two drones (wraith, lich) have their own small rig.
"""
import os, sys, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector, Matrix, Quaternion, noise
import build_characters as bc
from build_characters import *
import surfaces, flesh
import numpy as np

flesh.install(bc)          # the same building blocks, in high detail
from build_characters import *

SICK, SICK_D, GORE = "7C7860", "5E5B48", "3C1210"
IRON, IRON_D, RUSTY, HAZ = "5A5C5E", "3E4042", "6B4632", "8A7434"
BASE = {k: getattr(bc, k) for k in ("SH", "EL", "WR", "HIP", "KN", "AN")}


# --- Shared bits -----------------------------------------------------------

def grime(amount=.5, color=GORE, top=9.0, seed=0.0, scale=5.0):
    """Blotchy dirt or dried blood over everything built so far, below height `top`."""
    c = [srgb(int(color[i:i + 2], 16) / 255) for i in (0, 2, 4)]
    for ob, _, _ in bc.parts:
        n = len(ob.data.vertices)
        p, o = np.zeros(n * 3), np.zeros(n * 4)
        at = ob.data.color_attributes["Col"].data
        ob.data.vertices.foreach_get("co", p)
        at.foreach_get("color", o)
        p, o = p.reshape(-1, 3), o.reshape(-1, 4)
        k = flesh.cloud(p * scale + (seed, seed * 2, 0), 41) + .4 * flesh.cloud(p * scale * 3.1, 42) + .25 * flesh.cloud(p * scale * 11, 43)
        k = amount * flesh.ease((k - .20) / .45) * flesh.ease((top - p[:, 2]) / .10)
        o[:, :3] += (np.array(c) - o[:, :3]) * k[:, None]
        at.foreach_set("color", o.ravel())


def bulk_up(torso=1.0, arms=1.0, legs=1.0, head_=1.0):
    """Widen a finished body bone by bone, taking the skeleton along."""
    k = {"spine": torso, "hips": legs, "head": head_, "root": 1}
    for s in (".L", ".R"):
        for b in ("arm", "forearm", "hand", "fingers", "tips", "thumb"):
            k[b + s] = arms
        k["leg" + s] = k["shin" + s] = legs
    for i, (ob, w, g) in enumerate(bc.parts):
        ws = [w(v.co) if callable(w) else {w: 1.0} for v in ob.data.vertices]
        for v, d in zip(ob.data.vertices, ws):
            f = sum(k[b] * x for b, x in d.items()) / max(1e-6, sum(d.values()))
            v.co.x *= f
            v.co.y *= f
        ob.data.update()
        it = iter(ws)
        bc.parts[i] = (ob, lambda co, it=it: next(it), g)
    for n, p in BASE.items():
        f = arms if n in ("SH", "EL", "WR") else legs
        setattr(bc, n, (p[0] * f, p[1] * f, p[2]))


def quat(r):
    return Quaternion((0, 0, 1), math.radians(r[2])) @ Quaternion((0, 1, 0), math.radians(r[1])) @ Quaternion((1, 0, 0), math.radians(r[0]))


def fore_matrix(s, arm, fore):
    m = lambda p: Vector((p[0] * s, p[1], p[2]))
    at = lambda p, r: Matrix.Translation(m(p)) @ quat(r).to_matrix().to_4x4() @ Matrix.Translation(-m(p))
    return at(BASE["SH"], arm) @ at(BASE["EL"], fore)


def reach(s, target):
    """Arm angles that put the hand at `target`, elbow low."""
    hand, target = Vector((.328 * s, -.045, .862)), Vector(target)
    elbow = Vector((BASE["EL"][0] * s, BASE["EL"][1], BASE["EL"][2]))
    rnd = random.Random(5)
    lim = [(-120, 40), (-50, 50), (-140, -5), (-70, 70)]
    def cost(p):
        arm, fore = (p[0], p[1], 0), (p[2], 0, p[3])
        e = Matrix.Translation(Vector((BASE["SH"][0] * s, *BASE["SH"][1:]))) @ quat(arm).to_matrix().to_4x4() @ (elbow - Vector((BASE["SH"][0] * s, *BASE["SH"][1:])))
        return (fore_matrix(s, arm, fore) @ hand - target).length + .04 * max(0, e.z - 1.2) + .0002 * abs(p[3])
    best = min(([rnd.uniform(*l) for l in lim] for _ in range(1500)), key=cost)
    c, step = cost(best), 20.0
    while step > .2:
        better = False
        for _ in range(60):
            q = [max(l[0], min(l[1], a + rnd.gauss(0, step))) for a, l in zip(best, lim)]
            if cost(q) < c:
                best, c, better = q, cost(q), True
        if not better:
            step *= .6
    miss = (fore_matrix(s, (best[0], best[1], 0), (best[2], 0, best[3])) @ hand - target).length
    print("reach%s miss %.3f" % (sd(s), miss))
    return {"arm" + sd(s): (best[0], best[1], 0), "forearm" + sd(s): (best[2], 0, best[3])}


def held(s, hold, build):
    """Build an object as it sits in the held pose, then carry it back to the rest pose."""
    n = len(bc.parts)
    build("hand" + sd(s))
    inv = fore_matrix(s, hold["arm" + sd(s)], hold["forearm" + sd(s)]).inverted()
    for ob, _, _ in bc.parts[n:]:
        ob.data.transform(inv)


def sick_face(skin=SICK, bald=True, jaw=.0):
    head(skin, brow="4A4438" if not bald else None, iris="A6A68A", sick=True, jaw=jaw, gore=GORE)
    z, half = 1.622 - jaw * .6, .0085 + jaw * .62
    rnd = random.Random(3)
    for up in (1, -1):                      # gums, and crooked teeth with gaps
        flesh.tube([(.021 * math.sin(a), -.069 - .016 * math.cos(a), z + up * half) for a in (-1.3, -.9, -.45, 0, .45, .9, 1.3)], [.0050] * 7, "4A1C1A", "head", "skin")
        for k in range(8):
            if rnd.random() < .2:
                continue
            a, n = (k - 3.5) * .30, rnd.uniform(.0062, .0098)
            top_ = Vector((.0205 * math.sin(a), -.071 - .0165 * math.cos(a), z + up * (half - .001)))
            tip = top_ + Vector((rnd.uniform(-.0012, .0012), rnd.uniform(-.001, .001), -up * n))
            flesh.tube([top_, top_.lerp(tip, .5), top_.lerp(tip, .85), tip], [.0025, .0029, .0024, .0010], rnd.choice(["B5AA8C", "9E9070", "8A7A58"]), "head", "skin", 6, .7, (math.sin(a), -math.cos(a), 0))
    flesh.tube([(0, -.060, z - half * .5), (0, -.076, z - half * .3), (.002, -.086, z - half * .55)], [.011, .010, .004], "5A2624", "head", "skin", 9, .5)



def claws(s, color="3A342A"):
    x, y = arm_at(s, .935)
    for k in range(4):
        p = Vector((x - .008 * s, y - .052 + k * .0218, (.779, .773, .775, .783)[k]))
        flesh.tube([p, p + Vector((-.004 * s, -.004, -.010)), p + Vector((-.009 * s, -.005, -.019)), p + Vector((-.016 * s, -.005, -.026))], [.0056, .0050, .0034, .0004], color, "tips" + sd(s), "skin", 7)


def gas_mask(color=BLACK, lens="2B3A36", filters=1):
    hshell([1.575, 1.60, 1.64, 1.68, 1.715, 1.735], [.012, .016, .018, .018, .016, .012], color, a0=-88, a1=88, n=18, thick=.008)
    for s in (L, R):
        rod((.036 * s, -.098, 1.688), (.040 * s, -.124, 1.688), .030, .027, IRON_D, "head", 14, "hard")
        rod((.040 * s, -.122, 1.688), (.0405 * s, -.1265, 1.688), .022, .021, lens, "head", 14, "hard")
        hshell([1.695, 1.712], .012, color, a0=min(80 * s, 175 * s), a1=max(80 * s, 175 * s), n=8, thick=.004)
    rod((0, -.095, 1.615), (0, -.145, 1.600), .026, .024, IRON_D, "head", 12, "hard")
    for s in ((L, R) if filters == 2 else (L,)):
        rod((.040 * s, -.092, 1.605), (.085 * s, -.140, 1.580), .030, .032, OLIVE_D, "head", 14, "hard")
        rod((.085 * s, -.140, 1.580), (.089 * s, -.145, 1.578), .024, .022, BLACK, "head", 12, "hard")


def crown(color):
    ball(.046, (0, .006, 1.791), color, "head", (1, 1.3, .42))


def club(length, head_size, head_color, shaft=BROWN_D, s=R, r=.017):
    """A weapon in the resting fist, pointing forward and a little down."""
    b = "hand" + sd(s)
    x, y = arm_at(s, .935)
    p = Vector((x + .002 * s, y - .012, .845))
    d = Vector((0, -.96, -.18)).normalized()
    rod(p - d * .14, p + d * length, r, r, shaft, b, 8, "hard")
    if head_size:
        box(head_size, p + d * length, head_color, b, bevel=.012, rot=(-10, 0, 0), kind="hard")
    return p, d, b


def plate(deg, z, size, color, grow=.03, w="spine", tilt=0):
    p, yaw = on_torso(deg, z, grow)
    box(size, p, color, w, bevel=.008, rot=(tilt, 0, yaw), kind="hard")
    for sx in (-1, 1):
        for sz in (-1, 1):
            o = Matrix.Rotation(math.radians(yaw), 3, 'Z') @ Vector((sx * size[0] * .42, -size[1] * .55, 0))
            ball(.008, p + o + Vector((0, 0, sz * size[2] * .42)), IRON_D, w, sub=1, kind="hard")


# --- Infected --------------------------------------------------------------

def grunt():
    flesh.BODY.update(ribs=.35, muscle=.2)
    set_torso(.97)
    sick_face()
    hair("3A332A", wild=True)
    jacket("6C6A5E", "504E45", zip_=False, pockets=False, a0=8, a1=352)
    loft([tring(z) for z in (.93, 1.0, 1.1, 1.2, 1.3, 1.4, 1.46)], "8C8570", w_torso, n=20, a0=-24, a1=24, sq=SQ, grow=.001)
    sleeves("6C6A5E", "504E45", "rolled", skin=SICK, sides=(L,))
    sleeves("6C6A5E", "504E45", "none", skin=SICK, sides=(R,))
    hands(SICK, SICK_D, skin=SICK, cuff=False)
    trousers("46474B", "38393C", cargo=False)
    boots("3C332C")
    belt(BROWN_D, .955, grow=.010)
    grime(.75, GORE, 1.5, 2.0, 6)
    grime(.5, "2E2A22", 9, 9.0, 4)
    return dict(bare=True, hold={"arm.L": (-58, 6, 0), "forearm.L": (-24, 0, 0), "arm.R": (-30, 8, 0), "forearm.R": (-46, 0, 0)},
                spine=(12, 6, 0), head=(-4, -14, 0), stride=17, knee=26, drag=True, attack="claw", die="crumple")


def runner():
    flesh.BODY.update(ribs=1.0, muscle=.15)
    set_torso(.88)
    skin = "857A66"
    sick_face(skin, jaw=.012)
    flesh.bare_body(skin, .92)
    shell(.90, 1.36, .015, "4F3B38", n=26, thick=.007, fold=.02, zfn=lambda d, t: (.035 * math.sin(math.radians(d) * 5) + .02 * math.sin(math.radians(d) * 13)) * (1 - t))
    for s in (L, R):
        ribbon([((.075 * s, -.112, 1.36), (0, -1, .2)), ((.085 * s, -.080, 1.45), (0, -.8, .8)), ((.088 * s, .0, 1.500), (0, 0, 1)), ((.085 * s, .075, 1.45), (0, .8, .8)), ((.078 * s, .105, 1.36), (0, 1, .3))], .045, .008, "4F3B38", w_torso)
        for z in (1.03, .99, .95):
            loft([(z + .022, .046, .050, *arm_at(s, z + .022)), (z - .020, .042, .046, *arm_at(s, z - .020))], "8F846C", w_arm(s), n=12, step=0, thick=.006, fold=.04, seed=z * 40)

    hands(skin, SICK_D, skin=skin, cuff=False)
    claws(L), claws(R)
    trousers("55524A", "403E38", bulk=.93, cargo=False)
    boots("33302D", high=.19)
    grime(.8, GORE, 1.66, 5.0, 7)
    grime(.4, "2E2A22", 9, 3.0, 4)
    return dict(bare=True, hold={"arm.L": (-20, -14, 0), "forearm.L": (-70, 0, 0), "arm.R": (-20, 14, 0), "forearm.R": (-70, 0, 0)}, swing=26,
                spine=(24, 0, 0), head=(-20, 0, 6), stride=30, run=54, run_lean=36, attack="claw", die="flop")


def boss():
    flesh.BODY.update(ribs=.15, muscle=1.0)
    set_torso(1.0)
    skin = "5C5845"
    sick_face(skin, jaw=.018)
    def swellings():           # muscle, spine ridges and growths, melted into one skin
        for s in (L, R):
            ball(.085, (.078 * s, -.070, 1.345), skin, "spine", (1, .62, .72), "skin")
            ball(.080, (.105 * s, .020, 1.470), skin, "spine", (1.15, .9, .62), "skin")
            ball(.075, (.085 * s, .080, 1.36), skin, "spine", (1, .55, 1.2), "skin")
            for z in (1.09, 1.15, 1.21):
                ball(.030, (.034 * s, -.106, z), skin, w_torso, (1.05, .5, .9), "skin", 1)
        for k in range(9):
            z = 1.06 + k * .048
            ball(.024, (0, .112 + .012 * math.sin(k * .5), z), "6E674F", w_torso, (.8, 1, .8), "skin", 1)
        rnd = random.Random(4)
        for k in range(26):
            a = rnd.uniform(0, 6.28)
            ball(rnd.uniform(.014, .040), (-.150 + .06 * math.cos(a), .035 + .055 * math.sin(a), 1.455 + rnd.uniform(-.03, .035)), rnd.choice(["6E4A40", "7D5B4C", "8B6F5C"]), "spine", kind="skin", sub=2)
    flesh.bare_body(skin, 1.06, swellings)
    hands(skin, SICK_D, skin=skin, cuff=False)
    claws(L), claws(R)
    for s in (L, R):
        # Broken manacles.
        loft([(1.0, .050, .054, *arm_at(s, 1.0)), (.955, .047, .051, *arm_at(s, .955))], IRON, "forearm" + sd(s), n=12, step=0, thick=.014, kind="hard")
        x, y = arm_at(s, .97)
        for k in range(5 if s == L else 3):
            box((.012, .026, .036) if k % 2 else (.026, .012, .036), (x + .058 * s, y, .955 - k * .030), IRON_D, "forearm" + sd(s), bevel=.004, kind="hard")
    # Harness torn from a restraint rig.
    straps("3B302A", sternum=False, width=.036)
    belt("3B302A", 1.0, IRON, grow=.012)
    trousers("4A463D", "39362F", cargo=False)
    boots("3A322B")
    grime(.7, GORE, 1.62, 1.0, 5)
    grime(.5, "3A3A2C", 9, 6.0, 3.5)
    bulk_up(1.5, 1.62, 1.28, 1.12)
    return dict(bare=True, hold={"arm.L": (-14, -13, 0), "forearm.L": (-32, 0, 0), "arm.R": (-14, 13, 0), "forearm.R": (-32, 0, 0)}, swing=20,
                spine=(17, 0, 0), head=(-13, 0, 0), stride=22, run=34, attack="smash", die="flop")


# --- Raiders ---------------------------------------------------------------

def brute():
    flesh.BODY.update(hidden=True)
    set_torso(1.04)
    head(SKIN_D)
    # Welded faceplate with a slit.
    mask("3A342F", full=True)
    crown("3A342F")
    hshell([1.575, 1.61, 1.66, 1.715, 1.76, 1.79], [.020, .026, .030, .030, .026, .012], IRON, a0=-80, a1=80, n=10, thick=.010, kind="hard")
    hshell([1.680, 1.700], .0312, "0B0B0C", a0=-36, a1=36, thick=.002)
    for a in (-17, 0, 17):
        hshell([1.600, 1.640], .0295, "0B0B0C", a0=a - 3, a1=a + 3, thick=.002)
    hshell([1.700, 1.722], .010, RUSTY, a0=78, a1=282, n=12, thick=.005)
    coat, dark = "5A4636", "3F3229"
    jacket(coat, dark, pockets=False)
    sleeves(coat, dark, "rolled", skin=SKIN_D, bulk=1.08)
    hands(BLACK, SKIN_D)
    shell(1.06, 1.38, .018, dark, n=28, thick=.012)
    plate(0, 1.27, (.24, .022, .22), IRON, .046)
    plate(0, 1.105, (.20, .020, .09), RUSTY, .044)
    plate(180, 1.24, (.25, .020, .27), RUSTY, .044)
    for s in (L, R):
        ribbon([((.100 * s, -.140, 1.37), (0, -1, .3)), ((.106 * s, -.088, 1.47), (0, -.8, .8)), ((.106 * s, .0, 1.512), (0, 0, 1)), ((.106 * s, .085, 1.475), (0, .8, .8)), ((.100 * s, .140, 1.37), (0, 1, .3))], .05, .014, BROWN_D, "spine")
        # Shoulder guards cut from a tyre.
        for k in range(3):
            x, y = arm_at(s, 1.44 - k * .05)
            loft([(1.475 - k * .050, .082 + k * .004, .088, x, y), (1.425 - k * .050, .090, .096, x + .006 * s, y)], "232325", "arm" + sd(s), n=14, step=0, thick=.014)
    trousers("4B443A", "3A342D", bulk=1.06, pads=IRON_D)
    boots("33291F")
    belt(BROWN_D, .985, STEEL, grow=.014)
    pouch(50, .965, (.085, .045, .10), dark, grow=.024, flap=coat)
    p, d, b = club(.62, (.105, .110, .20), IRON, "5B4632", r=.019)
    box((.112, .030, .206), p + d * .62, RUSTY, b, bevel=.006, rot=(-10, 0, 0), kind="hard")
    grime(.5, "2B241D", 9, 3.0, 4.5)
    bulk_up(1.24, 1.26, 1.14, 1.06)
    return dict(hold={"arm.L": (-6, -10, 0), "forearm.L": (-34, 0, 0), "arm.R": (-4, 12, 0), "forearm.R": (-16, 0, 0)}, swing=12,
                spine=(8, 0, 0), head=(-5, 0, 0), stride=20, attack="swing", die="flop")


def bomber():
    flesh.BODY.update(hidden=True)
    set_torso(1.0)
    head(SKIN)
    mask("3A342F", full=True)
    crown("3A342F")
    gas_mask(filters=2)
    suit, dark = HAZ, "66562B"
    jacket(suit, dark, pockets=False)
    sleeves(suit, dark, "long", bulk=1.08)
    hands(BLACK)
    trousers(suit, dark, bulk=1.05, pads="3A3630")
    boots("26241F")
    loft([(1.845, .010, .012, 0, .035), (1.838, .055, .062, 0, .028), (1.805, .090, .106, 0, .018), (1.75, .104, .122, 0, .010), (1.69, .108, .124, 0, .008), (1.62, .104, .118, 0, .010), (1.56, .102, .108, 0, .008), (1.49, .122, .108, 0, .006)],
         suit, "head", n=26, a0=50, a1=310, thick=.010, step=.03, fold=.02)
    straps(BLACK, sternum=True)
    belt(BLACK, .985, grow=.012)
    # Fuel tanks on the back, one more across the chest, and an armed light.
    for s in (L, R):
        x = .078 * s
        loft([(.98, .040, .040, x, .215), (1.0, .068, .068, x, .215), (1.44, .068, .068, x, .215), (1.475, .050, .050, x, .215), (1.49, .018, .018, x, .215)], "7E2A20", "spine", n=16, step=0, cap=(True, True), kind="hard")
        rod((x, .215, 1.485), (x, .215, 1.53), .014, .018, STEEL, "spine", 8, "hard")
        for z in (1.09, 1.35):
            loft([(z + .012, .072, .072, x, .215), (z - .012, .072, .072, x, .215)], BLACK, "spine", n=16, step=0, thick=.004)
        ribbon([((x, .215, 1.525), (0, 0, 1)), ((.13 * s, .12, 1.545), (0, 0, 1)), ((.125 * s, -.03, 1.52), (0, 0, 1)), ((.09 * s, -.135, 1.40), (0, -1, .3)), ((.05 * s, -.165, 1.28), (0, -1, 0))], .018, .014, BLACK, "spine")
    rod((-.105, -.165, 1.20), (.105, -.165, 1.20), .050, .050, "7E2A20", "spine", 14, "hard")
    for x in (-.06, .06):
        rod((x - .010, -.165, 1.20), (x + .010, -.165, 1.20), .054, .054, BLACK, "spine", 14)
    box((.075, .040, .060), (0, -.160, 1.285), IRON_D, "spine", bevel=.006, kind="hard")
    ball(.014, (0, -.184, 1.29), "FF3020", "spine", kind="glow")
    grime(.55, "2E2716", 9, 4.0, 5)
    return dict(hold={"arm.L": (-34, 0, 0), "forearm.L": (-84, 0, -22), "arm.R": (-34, 0, 0), "forearm.R": (-84, 0, 22)}, swing=8,
                spine=(10, 0, 0), head=(-6, 0, 0), stride=28, run=44, attack="claw", die="flop")


def spitter():
    set_torso(1.0)
    head(SKIN, iris="4B3A2C")
    mask("8A2F28", full=False, fold=.02)
    hshell([1.708, 1.73, 1.755, 1.782, 1.798], [.008, .010, .012, .014, .014], "2F2D2B", n=20, thick=.005, cap=(False, True), zfn=lambda d, t: .010 * t)
    hshell([1.702, 1.726], .013, "242322", n=20, thick=.005)
    hair("241B15")
    base, dark = "55584A", "3E4136"
    jacket(base, dark, pockets=False)
    sleeves(base, dark, "rolled", patch="6E2D25")
    hands(BLACK, SKIN)
    shell(1.09, 1.30, .012, BROWN_D, n=26, thick=.010)
    for a in (-44, -15, 15, 44):
        pouch(a, 1.175, (.066, .040, .135), "4B3D30", grow=.022, flap="3A2F26", w="spine")
    straps("3A2F26", sternum=False, grow=.010)
    trousers("5C5344", "463F34", pads=dark)
    boots()
    belt(BROWN_D, .975, grow=.012)
    pouch(-112, .960, (.085, .045, .095), "4B3D30", grow=.022, flap="3A2F26")
    gx, gz = -.085, 1.225
    hold = {**reach(R, (gx - .012, -.30, gz)), **reach(L, (gx + .030, -.49, gz + .045))}
    def rifle(b):
        z = gz + .065
        box((.042, .25, .066), (gx, -.30, z), IRON_D, b, bevel=.006, kind="hard")
        box((.034, .20, .022), (gx, -.30, z + .040), BLACK, b, bevel=.005, kind="hard")
        box((.030, .05, .10), (gx, -.27, z - .070), "5A3A25", b, bevel=.008, rot=(-16, 0, 0))
        extrude_x([(-.19, z + .022), (-.01, z + .006), (-.01, z - .085), (-.05, z - .080), (-.19, z - .025)], gx, .034, "5A3A25", b, bevel=.006)
        for k in range(4):
            box((.026, .052, .050), (gx, -.365 - k * k * .0055, z - .055 - k * .040), "2E2A28", b, bevel=.005, rot=(-6 - 8 * k, 0, 0), kind="hard")
        box((.044, .17, .052), (gx, -.51, z + .002), "5A3A25", b, bevel=.010, segs=2)
        rod((gx, -.42, z + .012), (gx, -.80, z + .012), .011, .010, BLACK, b, 8, "hard")
        rod((gx, -.42, z + .034), (gx, -.60, z + .034), .009, .009, IRON_D, b, 8, "hard")
        box((.010, .014, .045), (gx, -.745, z + .035), BLACK, b, bevel=.002, kind="hard")
        rod((gx, -.80, z + .012), (gx, -.85, z + .012), .015, .015, BLACK, b, 8, "hard")
    held(R, hold, rifle)
    grime(.4, "2B241D", 9, 8.0, 4.5)
    return dict(hold=hold, swing=0, spine=(6, 0, 0), head=(-3, 0, 0), stride=24, attack="shoot", die="flop")


def knight():
    flesh.BODY.update(hidden=True, wear=.2)
    set_torso(1.06)
    head(SKIN)
    mask(BLACK, full=True)
    base, dark, gear = "3B3F45", "2C2F34", "25272B"
    # Riot helmet with a scratched visor.
    hshell([1.655, 1.70, 1.735, 1.765, 1.79, 1.80], [.026, .032, .038, .044, .048, .048], gear, n=24, a0=72, a1=288, thick=.008, kind="hard", zfn=lambda d, t: .012 * t ** 3)
    hshell([1.728, 1.750, 1.772, 1.79, 1.80], [.036, .040, .044, .048, .048], gear, n=24, thick=.008, cap=(False, True), kind="hard", zfn=lambda d, t: .012 * t ** 3)
    hshell([1.580, 1.62, 1.67, 1.735], [.044, .050, .052, .050], "525C60", a0=-74, a1=74, n=14, thick=.004, kind="hard")
    hshell([1.728, 1.748], .056, BLACK, a0=-80, a1=80, n=14, thick=.006, kind="hard")
    jacket(base, dark, pockets=False)
    sleeves(base, dark, "long", bulk=1.08, pad=gear)
    hands(BLACK)
    shell(1.05, 1.40, .022, gear, n=28, thick=.014)
    plate(0, 1.28, (.245, .030, .20), dark, .040)
    plate(0, 1.13, (.225, .026, .085), dark, .042)
    plate(180, 1.25, (.25, .030, .26), dark, .038)
    for s in (L, R):
        loft([(1.505, .040, .070, .175 * s, .005), (1.485, .078, .092, .186 * s, .005), (1.44, .092, .100, .200 * s, .006), (1.38, .094, .102, .212 * s, .008)], gear, "arm" + sd(s), n=14, step=0, thick=.012, kind="hard")
        x, y = leg_at(s, .33)
        box((.112, .040, .24), (x, y - .078, .335), gear, "shin" + sd(s), top=(1.08, 1), bevel=.018, segs=2, kind="hard")
        x, y = leg_at(s, .72)
        box((.125, .036, .22), (x, y - .098, .725), gear, "leg" + sd(s), bevel=.018, segs=2, kind="hard")
    trousers(base, dark, bulk=1.06, pads=gear)
    boots("232224", "121213")
    belt(BLACK, .985, grow=.014)
    for a in (55, -55, 110):
        pouch(a, .965, (.075, .042, .092), gear, grow=.024, flap=dark)
    p, d, b = club(.50, None, None, "1E1F21", r=.017)
    rod(p + d * .02, p + d * .02 + Vector((-.12, 0, 0)), .013, .013, "1E1F21", b, 8, "hard")
    hold = {**reach(L, (.075, -.33, 1.17)), "arm.R": (-24, 10, 0), "forearm.R": (-52, 0, 10)}
    def shield(b):
        ry = lambda z: (z, .44, .22, .07, -.215)
        loft([ry(z) for z in (.56, .59, .85, 1.18, 1.36, 1.52, 1.55)], "33383D", b, n=14, a0=-42, a1=42, step=0, thick=.014, kind="hard")
        for z0, z1 in ((.555, .60), (1.515, 1.56)):
            loft([(z0, .448, .232, .07, -.215), (z1, .448, .232, .07, -.215)], BLACK, b, n=14, a0=-43, a1=43, step=0, thick=.020)
        loft([(1.33, .444, .226, .07, -.215), (1.45, .444, .226, .07, -.215)], "7F8C8E", b, n=8, a0=-24, a1=24, step=0, thick=.010, kind="hard")
        loft([(.90, .448, .230, .07, -.215), (.955, .448, .230, .07, -.215)], "8C7B40", b, n=14, a0=-41, a1=41, step=0, thick=.008)
        rod((.0, -.365, 1.17), (.15, -.365, 1.17), .013, .013, BLACK, b, 8, "hard")
    held(L, hold, shield)
    grime(.45, "4A4438", 9, 7.0, 5)
    return dict(hold=hold, swing=0, spine=(8, 0, 0), head=(-4, 0, 0), stride=20, attack="baton", die="flop")


def vampire():
    flesh.BODY.update(hidden=True)
    set_torso(.95)
    head("8E7A6A", iris="B0A070")
    coat, dark, wrap = "35302C", "26221F", "5A2822"
    mask(wrap, full=True, fold=.03)
    jacket("2B2826", dark, collar=False, pockets=False, zip_=False)
    sleeves("2B2826", dark, "long", bulk=.94)
    for s in (L, R):
        for z in (1.07, 1.03, .99, .95):
            loft([(z + .022, .054, .058, *arm_at(s, z + .022)), (z - .020, .050, .054, *arm_at(s, z - .020))], "4B4038", w_arm(s), n=12, step=0, thick=.005, fold=.04, seed=z * 30)
    hands("1C1A1A")
    trousers("2F2C2B", "242221", bulk=.95, cargo=False)
    boots("27221F", "141212", high=.30)
    # Ragged half-cloak and deep hood.
    rag = lambda d, t: t ** 2 * (.060 * math.sin(math.radians(d) * 7) + .045 * math.sin(math.radians(d) * 17))
    loft([(1.505, .112, .100, 0, .006), (1.47, .176, .128, 0, .006), (1.42, .224, .150, 0, .008), (1.34, .246, .166, 0, .012), (1.24, .252, .178, 0, .020), (1.12, .250, .186, 0, .030), (1.02, .244, .190, 0, .038)], coat,
         lambda v: {"spine": 1 - .4 * smooth((abs(v.x) - .15) / .08), "arm" + (".L" if v.x > 0 else ".R"): .4 * smooth((abs(v.x) - .15) / .08)},
         n=44, a0=48, a1=312, sq=.85, step=.03, fold=.035, thick=.008, zfn=rag)
    loft([(1.868, .008, .010, 0, .030), (1.855, .046, .058, 0, .024), (1.815, .090, .110, 0, .016), (1.755, .110, .130, 0, .010), (1.69, .114, .132, 0, .010), (1.62, .110, .126, 0, .012), (1.56, .110, .116, 0, .010), (1.49, .130, .116, 0, .006)],
         coat, "head", n=26, a0=38, a1=322, thick=.012, step=.03, fold=.02)
    loft([(1.869, .008, .010, 0, .030), (1.856, .047, .066, 0, .018), (1.818, .094, .130, 0, .000), (1.780, .108, .152, 0, -.016), (1.742, .114, .162, 0, -.024)], coat, "head", n=12, a0=-52, a1=52, thick=.012, step=0, zfn=lambda d, t: t * .010 * (1 - abs(d) / 52))
    belt(BROWN_D, 1.0, grow=.014)
    ribbon([(on_torso(a, z, .014)[0], (math.sin(math.radians(a)), -math.cos(math.radians(a)), .1)) for a, z in [(-46, 1.40), (-28, 1.31), (-8, 1.22), (12, 1.14), (32, 1.06)]], .040, .010, BROWN_D, w_torso)
    for k in range(3):   # throwing knives on the strap
        p, yaw = on_torso(-26 + k * 18, 1.30 - k * .075, .034)
        box((.014, .010, .085), p, STEEL, "spine", bevel=.003, rot=(0, 18, yaw), kind="hard")
    for s in (L, R):
        p, d, b = club(.055, (.050, .012, .016), IRON_D, "1A1717", s=s, r=.013)
        for q0, q1, h0, h1 in ((.06, .27, .034, .030), (.27, .36, .030, .004)):
            box((.007, q1 - q0, h1 if False else (h0 + h1) / 2), p + d * ((q0 + q1) / 2), "8B9094", b, bevel=.002, rot=(10.6, 0, 0), kind="hard")
    grime(.45, "191614", 9, 2.0, 5)
    return dict(hold={"arm.L": (-26, -12, 0), "forearm.L": (-46, 0, 8), "arm.R": (-26, 12, 0), "forearm.R": (-46, 0, -8)}, swing=14,
                spine=(20, 0, 0), head=(-15, 0, 0), stride=30, run=48, run_lean=30, attack="stab", die="crumple")


def colossus():
    flesh.BODY.update(hidden=True)
    set_torso(1.06)
    head(SKIN_D)
    mask(BLACK, full=True)
    # Bucket helm welded from plate.
    loft([(1.545, .118, .128, 0, -.004), (1.60, .122, .136, 0, -.006), (1.72, .122, .138, 0, -.004), (1.80, .114, .128, 0, 0), (1.835, .080, .092, 0, .004)], IRON, "head", n=10, step=0, thick=.012, cap=(False, True), kind="hard")
    box((.026, .020, .230), (0, -.140, 1.665), RUSTY, "head", bevel=.006, kind="hard")
    for z, tall, a, b in ((1.700, .010, 4, 36), (1.60, .004, 14, 33), (1.625, .004, 14, 33), (1.65, .004, 14, 33)):
        for s in (L, R):
            loft([(z - tall, .1232, .1392, 0, -.005), (z + tall, .1232, .1392, 0, -.005)], "070708", "head", n=-10, a0=min(a * s, b * s), a1=max(a * s, b * s), step=0, kind="hard")
    base, dark = "3E3A35", "2C2926"
    jacket(base, dark, pockets=False, collar=False)
    sleeves(base, dark, "long", bulk=1.06)
    hands(BLACK)
    trousers(base, dark, bulk=1.08, cargo=False)
    boots("2A2522", "141212")
    shell(1.03, 1.42, .024, IRON_D, n=16, thick=.016)
    plate(0, 1.31, (.30, .030, .19), IRON, .050)
    plate(0, 1.13, (.26, .026, .14), RUSTY, .050)
    plate(180, 1.30, (.30, .030, .22), IRON, .048)
    plate(180, 1.11, (.26, .026, .15), IRON_D, .048)
    for a in (72, -72):
        plate(a, 1.19, (.15, .020, .20), IRON_D, .040)
    # Collar, pauldrons, arm and leg plates.
    loft([(1.44, .176, .150, 0, .006), (1.545, .162, .150, 0, .004)], IRON_D, "spine", n=14, step=0, thick=.014, kind="hard")
    for s in (L, R):
        for k, (c, g) in enumerate(((IRON, 0), (RUSTY if s == L else IRON, .008), (IRON_D, .014))):
            x, y = arm_at(s, 1.44 - k * .06)
            loft([(1.500 - k * .062, .074 + g + (.02 if k else 0), .092 + g, x + .008 * s, y), (1.425 - k * .062, .100 + g, .108 + g, x + .014 * s, y)], c, "arm" + sd(s), n=10, step=0, thick=.014, kind="hard")
        x, y = arm_at(s, 1.03)
        loft([(1.13, .076, .080, *arm_at(s, 1.13)), (.945, .062, .066, *arm_at(s, .945))], IRON, "forearm" + sd(s), n=8, step=0, thick=.012, kind="hard")
        for k in range(3):   # spikes of rebar on the forearms
            rod((x + .060 * s, y, 1.09 - k * .05), (x + .115 * s, y - .01, 1.10 - k * .05), .012, .003, RUSTY, "forearm" + sd(s), 6, "hard")
        x, y = leg_at(s, .72)
        box((.150, .040, .25), (x + .01 * s, y - .108, .72), IRON, "leg" + sd(s), bevel=.012, rot=(3, 0, 0), kind="hard")
        x, y = leg_at(s, .50)
        ball(.066, (x, y - .070, .52), RUSTY, "shin" + sd(s), (1, .7, 1), "hard")
        loft([(.45, .096, .102, *leg_at(s, .45)), (.17, .080, .088, *leg_at(s, .17))], IRON_D, "shin" + sd(s), n=8, step=0, thick=.012, kind="hard")
    belt(BROWN_D, .985, IRON, grow=.018)
    for a in (-20, 0, 20):
        p, yaw = on_torso(a, .90, .040)
        box((.062, .014, .19), p, IRON_D if a else RUSTY, "hips", bevel=.006, rot=(0, 0, yaw), kind="hard")
    grime(.42, "5A4030", 9, 4.0, 4.5)
    grime(.45, "1D1B19", 9, 11.0, 4)
    bulk_up(1.38, 1.44, 1.24, 1.18)
    return dict(hold={"arm.L": (-10, -10, 0), "forearm.L": (-34, 0, 0), "arm.R": (-10, 10, 0), "forearm.R": (-34, 0, 0)}, swing=16,
                spine=(9, 0, 0), head=(-6, 0, 0), stride=20, run=36, run_lean=38, attack="smash", die="flop")


# --- Drones ----------------------------------------------------------------
# Origin at the ground, body centred 0.85 m up, to sit in the middle of the enemy's 1.7 m frame.

def rotor(name, x, y, z, r, guard=True):
    if guard:
        loft([(z - .022, r * 1.10, r * 1.10, x, y), (z + .022, r * 1.10, r * 1.10, x, y)], CHAR, "body", n=22, step=0, thick=.010, kind="hard")
        for a in (45, 135):
            d = Vector((math.cos(math.radians(a)), math.sin(math.radians(a)), 0)) * r * 1.10
            rod(Vector((x, y, z - .022)) - d, Vector((x, y, z - .022)) + d, .005, .005, CHAR, "body", 5, "hard")
    rod((x, y, z - .055), (x, y, z), .026, .022, IRON_D, "body", 10, "hard")
    rod((x, y, z), (x, y, z + .016), .014, .010, STEEL, name, 8, "hard")
    for s in (1, -1):
        box((r * .92, r * .15, .005), (x + s * r * .50, y, z + .008), "17181A", name, bevel=.001, rot=(9 * s, 0, 0), kind="hard")
    return (name, (x, y, z), (x, y, z + .1), "body")


def wraith():
    bones = [("root", (0, 0, 0), (0, 0, .2), None), ("body", (0, 0, .85), (0, 0, .97), "root")]
    hull, dark = "4B4F48", "2C2E2E"
    box((.20, .34, .105), (0, 0, .86), hull, "body", top=(.76, .82), bevel=.022, segs=2, kind="hard")
    box((.13, .20, .040), (0, .02, .925), dark, "body", top=(.8, .8), bevel=.010, kind="hard")
    box((.150, .11, .012), (0, .02, .946), "8C7B40", "body", bevel=.003, kind="hard")
    for i, (x, y) in enumerate(((.34, -.28), (-.34, -.28), (.34, .28), (-.34, .28))):
        rod((x * .22, y * .4, .865), (x, y, .895), .020, .015, dark, "body", 6, "hard")
        bones.append(rotor("rotor%d" % i, x, y, .945, .20))
    # Camera eye, shock prongs, landing skids, battery.
    ball(.055, (0, -.165, .815), BLACK, "body", kind="hard")
    rod((0, -.205, .812), (0, -.222, .811), .030, .028, IRON_D, "body", 12, "hard")
    ball(.021, (0, -.216, .811), "FF3020", "body", (1, .6, 1), "glow")
    for s in (L, R):
        rod((.055 * s, -.12, .80), (.055 * s, -.36, .755), .010, .006, STEEL, "body", 6, "hard")
        rod((.055 * s, -.17, .791), (.055 * s, -.22, .781), .016, .016, "8A5A2A", "body", 8, "hard")
        rod((.085 * s, -.05, .82), (.13 * s, -.05, .70), .008, .008, dark, "body", 6, "hard")
        rod((.085 * s, .10, .82), (.13 * s, .10, .70), .008, .008, dark, "body", 6, "hard")
        rod((.13 * s, -.13, .70), (.13 * s, .18, .70), .009, .009, dark, "body", 6, "hard")
    rod((.06, .15, .91), (.06, .19, 1.06), .004, .002, BLACK, "body", 5, "hard")
    grime(.5, "3A3226", 9, 3.0, 9)
    return dict(bones=bones, tilt=14, drop=-.72)


def lich():
    bones = [("root", (0, 0, 0), (0, 0, .2), None), ("body", (0, 0, .85), (0, 0, .97), "root")]
    hull, dark, trim = "4A4C4A", "2A2C2E", "6A2A22"
    loft([(.76, .16, .26, 0, 0), (.80, .21, .33, 0, 0), (.88, .22, .35, 0, 0), (.95, .17, .28, 0, .02), (.985, .10, .18, 0, .03)], hull, "body", n=8, step=0, cap=(True, True), kind="hard")
    box((.17, .28, .050), (0, .07, .99), dark, "body", top=(.8, .85), bevel=.012, kind="hard")
    for s in (L, R):
        box((.018, .40, .050), (.212 * s, .0, .865), trim, "body", bevel=.006, kind="hard")
        # Gun pods.
        box((.085, .27, .085), (.150 * s, -.08, .715), dark, "body", bevel=.014, segs=2, kind="hard")
        rod((.150 * s, -.05, .760), (.150 * s, -.05, .80), .022, .022, IRON_D, "body", 8, "hard")
        for dx in (-.018, .018):
            rod((.150 * s + dx, -.20, .712), (.150 * s + dx, -.39, .712), .011, .010, BLACK, "body", 8, "hard")
        # Siren horns.
        rod((.055 * s, .02, 1.03), (.120 * s, -.06, 1.055), .016, .046, "8A8F92", "body", 12, "hard")
    for i, a in enumerate((35, 90, 145, 215, 270, 325)):
        x, y = .56 * math.cos(math.radians(a)), .56 * math.sin(math.radians(a))
        y -= 0
        rod((x * .36, y * .5, .87), (x, y, .915), .030, .022, dark, "body", 6, "hard")
        bones.append(rotor("rotor%d" % i, x, y, .965, .225))
    ball(.085, (0, -.29, .775), BLACK, "body", kind="hard")
    rod((0, -.355, .768), (0, -.378, .766), .048, .045, IRON_D, "body", 14, "hard")
    ball(.036, (0, -.366, .766), "FF3020", "body", (1, .6, 1), "glow")
    for x in (-.07, .07):
        ball(.013, (x, -.335, .86), "FF3020", "body", kind="glow")
    rod((0, .20, 1.0), (0, .26, 1.24), .006, .003, BLACK, "body", 5, "hard")
    grime(.55, "2A2621", 9, 6.0, 7)
    return dict(bones=bones, tilt=9, drop=-.66)


# --- Animation -------------------------------------------------------------

def make_clips(ob, frames):
    ad = ob.animation_data_create()
    acts = {}
    for name, keys in frames.items():
        ad.action = bpy.data.actions.new(name + "|" + ob.name)
        ad.action.use_fake_user = True
        for k in keys:
            pose(ob, *k)
        acts[name] = ad.action
    return acts


def add(a, b): return tuple(p + q for p, q in zip(a, b))


def body_clips(st):
    hold, sp, hd = st["hold"], st.get("spine", (4, 0, 0)), st.get("head", (0, 0, 0))
    swing = st.get("swing", 6)
    rest = {**hold, "spine": sp, "head": hd, "leg.L": (-3, 0, 0), "leg.R": (3, 0, 0), "shin.L": (6, 0, 0), "shin.R": (5, 0, 0)}
    if st.get("bare"):         # nothing in its hands, so they can claw at you
        rest.update(curl(32), **{"hand.L": (14, 0, 0), "hand.R": (10, 0, 0)})
    with_ = lambda **k: {**rest, **{b.replace("_", "."): add(rest.get(b.replace("_", "."), (0, 0, 0)), v) for b, v in k.items()}}
    c = {"idle": [(0, rest), (24, with_(spine=(2.5, 0, 2), head=(-2, 0, 6), arm_L=(-3, 0, 0), arm_R=(2, 0, 0))), (48, with_(spine=(0, 0, -2), head=(1, 0, -5))), (64, rest)]}

    claw = st["attack"] == "claw"
    def gait(a, extra, knee, dur, bob, sw, run):
        """One stride, sampled eight times. The left foot lands at t = 0, the right half a cycle later."""
        drag = .62 if st.get("drag") else 1
        wave = lambda t: math.sin(t * math.tau)
        keys = []
        for i in range(9):
            t = i / 8
            p = {"hips": (0, 0, 5 * math.cos(t * math.tau))}
            for side, u in (("L", t % 1), ("R", (t + .5) % 1)):
                k = drag if side == "R" else 1
                lift = max(0, wave(u - .5)) ** 1.2
                p["leg." + side] = (-a * k * math.cos(u * math.tau) - (12 if run else 6) * lift - (4 if run else 0), 0, 0)
                p["shin." + side] = (5 + knee * k * lift + (14 if run else 7) * max(0, wave(u)), 0, 0)
                swing_ = sw * math.cos((u - .04) * math.tau)
                p["arm." + side] = add(hold["arm." + side], (swing_ + (5 * wave(2 * u + .2) if claw else 0), 0, 0))
                p["forearm." + side] = add(hold["forearm." + side], (-.55 * abs(swing_) * (1.4 if run else .8), 0, 0))
            lurch = (7 if claw else 3) * wave(t + .08)
            if st.get("bare"):
                for side in ("L", "R"):
                    p["hand." + side] = (16 + 8 * wave(t + .2), 0, 0)
                    p["fingers." + side] = (0, (34 + 12 * wave(2 * t)) * (1 if side == "L" else -1), 0)
            p["spine"] = add(sp, (extra + (3 if run else 1.5) * math.cos(2 * t * math.tau), lurch, -(9 if run else 6) * math.cos(t * math.tau)))
            p["head"] = add(hd, (-extra * .7 - 2 * math.cos(2 * t * math.tau), -lurch * .5 + (8 * wave(t - .15) if claw else 0), 5 * math.cos(t * math.tau)))
            keys.append((dur * t, p, (0, 0, -bob * math.cos(2 * t * math.tau) - bob * .6)))
        return keys
    c["walk"] = gait(st.get("stride", 24), 2, st.get("knee", 44), 32, .022, swing, False)
    c["sprint"] = gait(st.get("run", 40), st.get("run_lean", 18) - 6, 84, 20, .042, swing * 1.6 + 6, True)
    c["jump"] = [(0, rest), (6, with_(spine=(10, 0, 0), arm_L=(-70, -10, 0), arm_R=(-70, 10, 0), leg_L=(-46, 0, 0), leg_R=(-20, 0, 0), shin_L=(64, 0, 0), shin_R=(52, 0, 0)))]

    up, down = {}, {}
    k = st["attack"]
    both = lambda x, f, y=0: {"arm.L": (x, -y, 0), "arm.R": (x, y, 0), "forearm.L": (f, 0, 0), "forearm.R": (f, 0, 0)}
    if k == "claw":
        up, down = {**both(-138, -46, 16), "spine": (-6, 0, -14)}, {**both(-100, -14, -6), "spine": (sp[0] + 20, 0, 14), "leg.L": (-18, 0, 0), "leg.R": (14, 0, 0)}
    elif k == "smash":
        up, down = {**both(-165, -34, 10), "spine": (-12, 0, 0), "head": (-6, 0, 0)}, {**both(-92, -10, 0), "spine": (40, 0, 0), "head": (-24, 0, 0), "leg.L": (-30, 0, 0), "shin.L": (40, 0, 0), "leg.R": (-6, 0, 0), "shin.R": (34, 0, 0)}
    elif k == "swing":
        up, down = {"arm.R": (-150, 8, 0), "forearm.R": (-52, 0, 0), "arm.L": (-50, -10, 0), "spine": (-8, 0, -26)}, {"arm.R": (-84, -14, 0), "forearm.R": (6, 0, 0), "arm.L": (16, -12, 0), "spine": (26, 0, 28), "leg.L": (-20, 0, 0), "leg.R": (16, 0, 0)}
    elif k == "baton":
        up, down = {"arm.R": (-150, 10, 0), "forearm.R": (-60, 0, 0), "spine": (2, 0, -20)}, {"arm.R": (-88, -12, 0), "forearm.R": (4, 0, 0), "spine": (16, 0, 24), "leg.L": (-18, 0, 0), "leg.R": (14, 0, 0)}
    elif k == "stab":
        up, down = {"arm.R": (-20, 26, 0), "forearm.R": (-120, 0, 0), "arm.L": (-60, -6, 0), "spine": (10, 0, -30)}, {"arm.R": (-112, -4, 0), "forearm.R": (-6, 0, 0), "arm.L": (10, -10, 0), "spine": (24, 0, 30), "leg.L": (-30, 0, 0), "shin.L": (26, 0, 0), "leg.R": (18, 0, 0)}
    if st.get("bare"):
        up.update(curl(-16))
        down.update(curl(62))
    if k == "shoot":
        kick = with_(spine=(-7, 0, -3), head=(3, 0, 0))
        c["holding-right-shoot"] = [(0, rest), (2, kick), (5, with_(spine=(-2, 0, 0))), (7, kick), (14, rest)]
        c["attack-melee-right"] = c["holding-right-shoot"]
    else:
        c["attack-melee-right"] = [(0, rest), (5, {**rest, **up}), (7, {**rest, **up}), (10, {**rest, **down}), (14, {**rest, **down}), (25, rest)]
    if k == "smash":
        c["attack-kick-right"] = c["attack-melee-right"]
        throw = {**both(-112, -6, 0), "spine": (28, 0, 0), "head": (-16, 0, 0), "leg.L": (-24, 0, 0), "leg.R": (12, 0, 0)}
        c["holding-both-shoot"] = [(0, {**rest, **up}), (4, {**rest, **up}), (9, {**rest, **throw}), (13, {**rest, **throw}), (24, rest)]

    flop = {"root": (88, 0, 0), "arm.L": (-15, -50, 0), "arm.R": (-15, 50, 0), "forearm.L": (-14, 0, 0), "forearm.R": (-14, 0, 0), "leg.L": (-8, -7, 0), "leg.R": (4, 7, 0), "shin.L": (14, 0, 0), "head": (-6, 0, 24)}
    lift = .15
    if st["die"] == "crumple":   # knees first, then onto the back
        knees = {**rest, "spine": (30, 0, 8), "head": (26, 0, 0), "leg.L": (-14, 0, 0), "leg.R": (-8, 0, 0), "shin.L": (98, 0, 0), "shin.R": (92, 0, 0), **both(-10, -20, 6)}
        face = {"root": (-88, 0, 0), "arm.L": (6, -58, 0), "arm.R": (6, 40, 0), "forearm.L": (-8, 0, 0), "forearm.R": (-10, 0, 0), "leg.L": (0, -8, 0), "leg.R": (4, 8, 0), "shin.R": (22, 0, 0), "head": (-14, 0, -30)}
        c["die"] = [(0, rest), (8, knees, (0, 0, -.42)), (19, face, (0, .35, .15)), (26, face, (0, .35, .15))]
    else:
        c["die"] = [(0, rest), (6, {**rest, "spine": (-14, 0, 0), "head": (-16, 0, 0), "leg.L": (-14, 0, 0), "leg.R": (-14, 0, 0), "shin.L": (34, 0, 0), "shin.R": (34, 0, 0)}, (0, 0, -.03)),
                    (18, flop, (0, 0, lift)), (22, {**flop, "root": (86, 0, 0)}, (0, 0, lift + .02)), (26, flop, (0, 0, lift))]
    return c


def drone_clips(st):
    n = len(st["bones"]) - 2
    def clip(length, tilt):
        out = []
        for f in range(length + 1):
            t = f / length
            r = {"rotor%d" % i: (0, 0, (60 if i % 2 else -60) * (f % 6)) for i in range(n)}
            rx, ry = tilt(t)
            r["body"] = (rx, ry, 0)
            out.append((f, r, (0, 0, .015 * math.sin(t * 6.2832))))
        return out
    wave = lambda t: math.sin(t * 6.2832)
    tl = st["tilt"]
    die = []
    for f in range(0, 25):
        t = f / 24
        fall = min(1, (t / .62) ** 2)
        r = {"rotor%d" % i: (0, 0, (40 if i % 2 else -40) * min(f, 14) * (1 - f * .02)) for i in range(n)}
        r["body"] = (-32 * fall, 58 * fall, 70 * min(1, t * 1.5))
        die.append((f, r, (0, 0, st["drop"] * fall + .10 * math.sin(max(0, (t - .62) / .38) * math.pi))))
    return {"idle": clip(48, lambda t: (1.5 * wave(t), 2 * wave(t + .25))), "walk": clip(48, lambda t: (tl + 2 * wave(t), 3 * wave(t + .25))),
            "sprint": clip(48, lambda t: (tl * 1.7 + 2 * wave(t), 3 * wave(t + .25))), "die": die,
            "attack-melee-left": clip(18, lambda t: (tl + 26 * math.sin(t * math.pi), 0)), "holding-both-shoot": clip(18, lambda t: (-9 * math.sin(t * math.pi), 2 * math.sin(t * 25)))}


# --- Build -----------------------------------------------------------------

CAST = [("grunt", grunt), ("runner", runner), ("brute", brute), ("bomber", bomber), ("spitter", spitter), ("knight", knight), ("vampire", vampire),
        ("wraith", wraith), ("boss", boss), ("colossus", colossus), ("lich", lich)]
GAME_SCALE = {"runner": .8, "brute": 1.6, "bomber": .85, "knight": 1.15, "vampire": 1.05, "boss": 3.2, "colossus": 3.0, "lich": 2.6}


# Triangles wanted for each, in thousands. The bosses fill the screen; the small drone comes in swarms.
SIZES = {"grunt": 75, "runner": 75, "brute": 85, "bomber": 80, "spitter": 80, "knight": 85, "vampire": 80, "wraith": 30, "boss": 85, "colossus": 85, "lich": 60}
MID, FAR = 9000, 2600      # the copy seen from further off, and the one that casts the shadow


def count(meshes): return sum(len(p.vertices) - 2 for m in meshes for p in m.data.polygons)


def start(name, fn):
    for ob, _, _ in bc.parts:
        bpy.data.objects.remove(ob)
    bc.parts.clear()
    flesh.SKINS.clear()
    random.seed(sum(map(ord, name)))
    for k, v in BASE.items():
        setattr(bc, k, v)
    flesh.BODY.update(flesh.PLAIN)
    return fn()


def tuned(name, fn):
    """Build it at whatever fineness gives the triangles wanted."""
    flesh.STEP = .011
    for _ in range(3):
        st = start(name, fn)
        n = count([ob for ob, _, _ in bc.parts])
        if abs(n / (SIZES[name] * 1000) - 1) < .06:
            break
        flesh.STEP = max(.004, min(.028, flesh.STEP * (n / (SIZES[name] * 1000)) ** .62))
    return st


def soften(me):
    """Skin has no hard edges, and cloth only where it's cut."""
    me.set_sharp_from_angle(angle=math.radians(60))
    skin = {i for i, m in enumerate(me.materials) if m.name == "t_skin"}
    smooth_ = {k for p in me.polygons if p.material_index in skin for k in p.edge_keys}
    for e in me.edges:
        if e.use_edge_sharp and e.key in smooth_:
            e.use_edge_sharp = False


def thinner(body, name, wanted):
    """A copy with about `wanted` triangles on the same bones."""
    m = body.copy()
    m.data = body.data.copy()
    m.name = m.data.name = name
    bpy.context.collection.objects.link(m)
    if name == "far":
        bm = bmesh.new()
        bm.from_mesh(m.data)
        trim = bm.verts.layers.float["trim"]
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v[trim] > .5], context='VERTS')
        bm.to_mesh(m.data)
        bm.free()
    d = m.modifiers.new("Slim", 'DECIMATE')
    d.ratio = wanted / count([m])
    bpy.context.view_layer.objects.active = m
    bpy.ops.object.modifier_move_to_index(modifier="Slim", index=0)
    bpy.ops.object.modifier_apply(modifier="Slim")
    soften(m.data)
    if name == "far":          # just inside the body, or its shadow would fall on the body itself
        n = [v.normal.copy() for v in m.data.vertices]
        for v, q in zip(m.data.vertices, n):
            v.co -= q * .012
    return m


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    scene = bpy.context.scene
    scene.render.fps = 30
    os.makedirs(bc.OUT, exist_ok=True)
    make_materials()
    g = bpy.data.materials.new("t_glow")
    g.use_nodes = True
    p = next(n for n in g.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    p.inputs["Base Color"].default_value = (1, .05, .02, 1)
    p.inputs["Emission Color"].default_value = (1, .05, .02, 1)
    p.inputs["Emission Strength"].default_value = 3
    bc.MATS["glow"] = g
    only = [x for x in os.environ.get("ONLY", "").split(",") if x]
    built = []
    for name, fn in CAST:
        if only and name not in only:
            continue
        st = tuned(name, fn)
        ob, meshes = rig(name, st.get("bones"))
        bc.parts.clear()
        body = meshes[0]
        if "bones" not in st:
            soften(body.data)
        meshes = [body, thinner(body, "mid", MID), thinner(body, "far", FAR)]
        acts = make_clips(ob, drone_clips(st) if "bones" in st else body_clips(st))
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
        bpy.ops.export_scene.gltf(filepath=os.path.join(bc.OUT, name + ".glb"), export_format='GLB', use_selection=True,
                                  export_animations=True, export_animation_mode='NLA_TRACKS', export_yup=True, export_vertex_color='ACTIVE')
        surfaces.finish(os.path.join(bc.OUT, name + ".glb"), "enemies")
        zs = [v.co.z for m in meshes for v in m.data.vertices]
        print("BUILT %-9s tris=%s step=%.1f mm z=%.2f..%.2f" % (name, " ".join(str(count([m])) for m in meshes), flesh.STEP * 1000, min(zs), max(zs)))
        for m in meshes[1:]:
            m.hide_render = True
            m.name = name + "_" + m.name      # frees the plain name, which the game goes by, for the next one
        built.append(ob)
    if os.environ.get("QUICK"):      # just the models
        return
    n = len(built)
    for i, ob in enumerate(built):
        ob.location.x = (i - (n - 1) / 2) * 1.25

    def light(loc, energy, size, col):
        d = bpy.data.lights.new("light", 'AREA')
        d.energy, d.size, d.color = energy, size, col
        o = bpy.data.objects.new("light", d)
        o.location = loc
        o.rotation_euler = (Vector((0, 0, 1)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(o)
    light((-3, -7, 4.5), 1100, 6, (1, .96, .9))
    light((5, -3.5, 2.5), 260, 5, (.8, .88, 1))
    light((0, 5.5, 4.5), 560, 7, (.95, .97, 1))
    scene.world = bpy.data.worlds.new("w")
    scene.world.use_nodes = True
    bg = next(q for q in scene.world.node_tree.nodes if q.type == 'BACKGROUND')
    bg.inputs[0].default_value = (.06, .063, .067, 1)
    bg.inputs[1].default_value = 3.0
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cd.type = 'ORTHO'
    cd.ortho_scale = max(n * 1.27, 2.4)
    cam.location = (0, -12, 2.4)
    cam.rotation_euler = (Vector((0, 0, .95)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.taa_render_samples = 8
    scene.view_settings.view_transform = 'Standard'
    scene.render.resolution_x = 1800
    scene.render.resolution_y = int(1800 * 2.15 / cd.ortho_scale)
    scene.frame_set(0)

    tag = "_" + only[0] if only else ""
    for view, clip, frame, yaw in (("front", "idle", 0, -24), ("back", "walk", 0, 150), ("attack", "attack", 8, -40), ("die", "die", 26, -30)):
        for ob in built:
            ob.rotation_euler.z = math.radians(yaw)
            names = [t.name for t in ob.animation_data.nla_tracks]
            want = clip if clip in names else next(x for x in ("attack-melee-right", "attack-melee-left", "idle") if x in names)
            for tr in ob.animation_data.nla_tracks:
                tr.mute = tr.name != want
                s0 = tr.strips[0]
                ln = s0.action.frame_range[1]
                s0.frame_start = -min(frame, ln - .01) if tr.name == want else 0
                s0.frame_end = s0.frame_start + ln
        scene.render.filepath = os.path.join(HERE, "preview_enemies_%s%s.png" % (view, tag))
        bpy.ops.render.render(write_still=True)
    if not only:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "enemies.blend"))
    print("DONE")


main()
