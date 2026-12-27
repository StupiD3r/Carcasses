"""Builds what's lying about: crates, drums, the supply case, tents and the rest of each camp.

Run:  blender --background --factory-startup --python build_props.py -- <glb output folder>
Writes props.blend and preview_props.png next to this file, and one .glb per model. The props these took
over from are kept in props.blend, in the hidden collection "_Backup" (taken from island.blend); the lighter
ones after those are in archive-props. Each comes to 50-100 thousand triangles, by way of fine.py.

What you bump into in a camp are still the light ones, in assets/island/shapes: if a tent, the tower, the
sandbags or the campfire changes shape, that wants changing too.

Positions are written the way the game sees them, (x, up, towards you). Anything that opens has a second
object called "lid", built around its hinge: the game turns it back about x. One called "soft" is seen but
never bumped into. The game sizes crates, drums,
the case and the bag by their height, and makes their collision box from their outline.
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import build_landmarks as L
import fine
from fine import Fine, box, plate, rod, pipe, lathe, bag, stone, canvas, corrugated, tuned
from build_landmarks import g, sag, rusty
from build_island import col, mix, rnd, worn, OUT, HERE, MOSS
import surfaces

STEEL, DARK, RUST, PALE = L.STEEL, L.DARK, L.RUST, L.PALE
OLIVE, OLIVE_D, OLIVE_L, PINEWOOD, PINEWOOD_D = "4F553F", "3B4030", "666B4C", "8A7252", "5F4C37"
TIMBER, TIMBER_D, CANVAS, CANVAS_B, SAND, SAND_D = L.TIMBER, L.TIMBER_D, "565B43", "6B6350", "93805A", "7A6C4C"
RED, RED_D, YELLOW, SLATE, OXIDE = "7E2E28", "5A221F", "A8873C", "46525A", "71402F"
STRAW, INSIDE, STONE, STONE_D, CHAR, ASH = "9A875C", "2B261F", "6F6D66", "4B4A46", "1F1C1A", "57544F"
UP = Vector((0, 1, 0))


def plain(c):
    c = col(c)
    return lambda p, n: c


def lid_at(s, y, z):
    o = s.build("lid")
    o.location = g((0, y, z))
    return o


# --- Things to search ------------------------------------------------------

def crate():
    """Army crate: olive planks, battens and rope handles."""
    random.seed(61)
    s = Fine("wood")
    for z in (-.325, .325):
        for i in range(3):
            box(s, (.98, .180, .03), (0, .118 + i * .185, z), OLIVE if i != 1 else OLIVE_L, bevel=.008)
        for x in (-.41, .41):
            box(s, (.10, .56, .025), (x, .31, z * 1.075), OLIVE_D, bevel=0)
            for y in (.12, .30, .48):
                box(s, (.02, .02, .008), (x, y, z * 1.12), STEEL, bevel=0)
    for x in (-.485, .485):
        for i in range(3):
            box(s, (.03, .180, .62), (x, .118 + i * .185, 0), OLIVE if i != 1 else OLIVE_L, bevel=0)
        box(s, (.035, .05, .34), (x * 1.05, .46, 0), OLIVE_D, bevel=0)
        pipe(s, sag((x * 1.075, .43, -.11), (x * 1.075, .43, .11), .10, 4), .016, SAND, 5)
    box(s, (.94, .03, .62), (0, .05, 0), INSIDE, bevel=0)
    box(s, (.93, .02, .60), (0, .24, 0), STRAW, bevel=0, paint=worn(STRAW, .5, 0))
    for x in (-.36, .36):
        box(s, (.11, .05, .66), (x, .02, 0), TIMBER_D, bevel=0)
    for x in (-.27, .27):
        box(s, (.06, .10, .02), (x, .52, .352), STEEL, bevel=0)
    # Lot marks: two stripes and a row of dashes.
    box(s, (.16, .03, .004), (.22, .33, .342), YELLOW, bevel=0)
    box(s, (.16, .03, .004), (.22, .28, .342), YELLOW, bevel=0)
    for i in range(5):
        box(s, (.028 if i % 2 else .045, .045, .004), (-.27 + i * .065, .30, .342), PALE, bevel=0)
    body = s.build("body")
    s = Fine("wood")
    for i in range(4):
        box(s, (1.02, .035, .164), (0, .018, .085 + i * .170), OLIVE if i % 3 else OLIVE_L, bevel=.008)
    for x in (-.36, .36):
        box(s, (.09, .02, .60), (x, -.01, .34), OLIVE_D, bevel=0)
        box(s, (.07, .012, .66), (x * .75, .040, .34), STEEL, bevel=0)
        box(s, (.05, .11, .015), (x * .75, -.02, .685), STEEL, bevel=0)
    return [body, lid_at(s, .584, -.342)]


def crate_b():
    """A farm crate knocked together from bare pine, one board split."""
    random.seed(62)
    s = Fine("wood")
    for z in (-.32, .32):
        for i in range(4):
            y = .10 + i * .138
            if z > 0 and i == 2:  # the split one
                box(s, (.52, .115, .025), (-.24, y, z), PINEWOOD, (0, 0, .02), .006)
                box(s, (.30, .115, .025), (.34, y - .015, z), PINEWOOD, (0, 0, -.06), .006)
            else:
                box(s, (.98, .118, .025), (0, y, z), PINEWOOD if (i + (z > 0)) % 3 else PINEWOOD_D, (0, 0, rnd(-.008, .008)), .006)
    for x in (-.475, .475):
        for i in range(4):
            box(s, (.025, .118, .62), (x, .10 + i * .138, 0), PINEWOOD_D if (i + (x > 0)) % 3 == 0 else PINEWOOD, bevel=0)
        plate(s, (x * 1.045, .06, -.27), (x * 1.045, .56, .27), (0, 1, 0), .07, .02, PINEWOOD_D)
        for z in (-.28, .28):
            box(s, (.05, .56, .05), (x * .92, .31, z), PINEWOOD_D, bevel=0)
    box(s, (.92, .03, .62), (0, .04, 0), INSIDE, bevel=0)
    box(s, (.91, .02, .60), (0, .20, 0), STRAW, bevel=0, paint=worn(STRAW, .5, 0))
    for z in (-.25, .25):
        box(s, (.98, .05, .09), (0, .015, z), PINEWOOD_D, bevel=0)
    body = s.build("body")
    s = Fine("wood")
    z = .055
    for i in range(5):
        box(s, (1.0, .028, .125), (0, .016 + (i % 2) * .003, z + i * .137), PINEWOOD if i % 3 else PINEWOOD_D, (0, rnd(-.01, .01), 0), .006)
    for x in (-.33, .33):
        box(s, (.09, .025, .66), (x, .042, .33), PINEWOOD_D, bevel=0)
        for i in range(5):
            box(s, (.018, .008, .018), (x, .058, z + i * .137), DARK, bevel=0)
    return [body, lid_at(s, .575, -.33)]


def ammo_box():
    """A steel ammunition chest."""
    random.seed(63)
    s = Fine()
    skin = rusty(OLIVE, .38, 2.8)
    for z in (-.29, .29):
        box(s, (.98, .46, .03), (0, .29, z), OLIVE, bevel=.012, paint=skin)
        for x in (-.30, 0, .30):
            box(s, (.05, .42, .02), (x, .28, z * 1.07), OLIVE, bevel=.008, paint=skin)
    for x in (-.475, .475):
        box(s, (.03, .46, .58), (x, .29, 0), OLIVE, bevel=.012, paint=skin)
        for z in (-.12, .12):
            box(s, (.03, .09, .04), (x * 1.05, .38, z), STEEL, bevel=0)
        rod(s, (x * 1.09, .35, -.14), (x * 1.09, .35, .14), .017, STEEL, n=6)
    box(s, (.94, .03, .56), (0, .075, 0), DARK, bevel=0)
    for i in range(4):  # tins of rounds left in it
        box(s, (.20, .16, .44), (-.34 + i * .225, .19, 0), OLIVE_D if i % 2 else SAND_D, bevel=.01)
    for z in (-.20, .20):
        box(s, (.92, .06, .07), (0, .03, z), DARK, bevel=0)
    for x in (-.15, .15):  # a yellow band, broken by the middle rib
        box(s, (.24, .055, .004), (x, .40, .307), YELLOW, bevel=0, paint=rusty(YELLOW, .22, 5))
    for i in range(4):
        box(s, (.03, .06, .004), (-.23 + i * .05, .25, .307), PALE, bevel=0)
    body = s.build("body")
    s = Fine()
    box(s, (1.02, .085, .66), (0, .035, .325), OLIVE_L, bevel=.022, paint=rusty(OLIVE_L, .40, 2.8))
    for x in (-.30, .30):
        box(s, (.06, .02, .60), (x, .085, .325), OLIVE, bevel=0, paint=skin)
        box(s, (.09, .15, .025), (x * .55, -.05, .665), STEEL, bevel=.006)
        box(s, (.10, .025, .045), (x * .55, -.10, .672), DARK, bevel=0)
    return [body, lid_at(s, .53, -.325)]


def drum(seed, c, band, rust, dent):
    random.seed(seed)
    s = Fine()
    r, h = .30, .90
    prof = [(0, .012), (r * .95, .012), (r, 0), (r, .15), (r, .29), (r * 1.045, .305), (r, .32), (r, .46), (r, .59), (r * 1.045, .605), (r, .62), (r, .76), (r, .885), (r * 1.03, h), (r * .95, h), (r * .95, h - .03), (0, h - .03)]
    if band != c:  # so the painted band has a sharp edge
        prof[6:9] = [(r, .345), (r, .355), (r, .46), (r, .555), (r, .565), (r, .59)]
    base, old, stripe = col(c), col("5A3524"), col(band)
    off = Vector((rnd(0, 50), rnd(0, 50), 0))

    def paint(p, nn):
        k = noise.noise(p * 2.4 + off) + .5 * noise.noise(p * 7 + off)
        under = stripe if .35 < p.z < .56 else base
        return mix(under, old, (k + rust) * 2.2 + .5 * max(0, 1 - p.z / .2)) * (.86 + .2 * k) * (.8 if p.z > h - .035 and nn.z > .5 else 1)

    def knock(p):   # a dent in the side
        far = np.linalg.norm(p - np.array(dent), axis=1)
        side = np.hypot(p[:, 0], p[:, 1])
        p[:, :2] *= (1 - .22 * np.clip(1 - far / .24, 0, 1) ** 1.4 * (side > .1))[:, None]
        return p
    lathe(s, prof, (0, 0, 0), UP, paint, 14, warp=knock)
    rod(s, (.17, h - .03, .05), (.17, h - .002, .05), .038, STEEL, n=8)
    rod(s, (-.18, h - .03, -.06), (-.18, h - .008, -.06), .022, STEEL, n=6)
    # A warning diamond, bent round the side.
    for k, (size, colour) in enumerate(((.125, DARK), (.105, YELLOW), (.03, DARK))):
        a, b = (q.ravel() for q in np.meshgrid(np.linspace(-1, 1, 25), np.linspace(-1, 1, 25), indexing="ij"))
        x, y = (a + b) / 2 * size, (a - b) / 2 * size
        out = r + .0015 * (k + 1)
        p = np.stack([x, -np.sqrt(out * out - x * x), .455 + y], 1)
        i, j = (q.ravel() for q in np.meshgrid(np.arange(24), np.arange(24), indexing="ij"))
        q = i * 25 + j
        t = np.concatenate([np.stack([q, q + 26, q + 25], 1), np.stack([q, q + 1, q + 26], 1)])
        s.mesh(p, t, rusty(colour, .22, 6))
    return [s.build("body")]


def case():
    """Red supply case with a white cross; the lid turns on its back edge."""
    random.seed(65)
    s = Fine()
    for z in (-.285, .285):
        box(s, (.96, .40, .03), (0, .23, z), RED, bevel=.012, paint=rusty(RED, .14))
    for x in (-.465, .465):
        box(s, (.03, .40, .58), (x, .23, 0), RED, bevel=.012, paint=rusty(RED, .14))
        box(s, (.02, .05, .24), (x * 1.045, .30, 0), DARK, bevel=0)
        rod(s, (x * 1.10, .25, -.10), (x * 1.10, .25, .10), .016, DARK, n=6)
    box(s, (.92, .03, .56), (0, .045, 0), DARK, bevel=0)
    box(s, (.90, .02, .54), (0, .30, 0), INSIDE, bevel=0)
    for i, c in enumerate((PALE, OLIVE_L, SAND, STEEL)):
        box(s, (.17, .10, .30 + .05 * (i % 2)), (-.32 + i * .215, .33, .02), c, (0, rnd(-.1, .1), 0), .012)
    for x in (-.30, .30):
        for z in (-.31, .31):
            box(s, (.07, .37, .02), (x, .22, z), RED_D, bevel=0)
        box(s, (.07, .03, .60), (x, .02, 0), RED_D, bevel=0)
    for z in (-.303, .303):
        box(s, (.98, .03, .02), (0, .425, z), DARK, bevel=0)
    body = s.build("body")
    s = Fine()
    box(s, (.98, .15, .62), (0, .085, .31), RED, bevel=.03, paint=rusty(RED, .14))
    box(s, (.99, .025, .63), (0, .012, .31), DARK, bevel=0)
    for x in (-.30, .30):
        box(s, (.07, .155, .645), (x, .088, .31), RED_D, bevel=.01)
        box(s, (.08, .13, .025), (x, .01, .635), STEEL, bevel=.005)
    rod(s, (-.12, .05, .665), (.12, .05, .665), .018, DARK, n=6)
    for x in (-.12, .12):
        rod(s, (x, .05, .61), (x, .05, .67), .014, DARK, n=5)
    for w, d in ((.24, .075), (.075, .24)):
        box(s, (w, .004, d), (0, .163, .31), "C9C4B8", bevel=0, paint=plain("C2BDB0"))
    return [body, lid_at(s, .44, -.31)]


def sack():
    """A dropped rucksack on its back, with a rolled blanket."""
    random.seed(66)
    s = Fine()
    bag(s, (0, .15, .02), (.30, .16, .20), 0, OLIVE)
    bag(s, (.02, .12, .20), (.17, .10, .08), 0, OLIVE_L)
    box(s, (.44, .035, .30), (0, .295, .01), OLIVE_D, (.06, 0, .03), .015, kind="cloth")
    for x in (-.13, .13):
        box(s, (.04, .29, .012), (x, .17, .215), SAND_D, (-.22, 0, 0), 0)
        box(s, (.05, .04, .016), (x, .19, .232), STEEL, (-.22, 0, 0), 0)
        pipe(s, [(x, .29, -.13), (x * 1.3, .22, -.24), (x * 1.3, .07, -.24), (x, .05, -.16)], .02, SAND_D, 4)
    lathe(s, [(0, -.30), (.055, -.30), (.07, -.28), (.07, .28), (.055, .30), (0, .30)], (0, .345, -.10), (1, 0, 0), worn(CANVAS_B, .2, 0), 8, 50, "cloth")
    for x in (-.17, .17):
        lathe(s, [(.074, -.015), (.074, .015)], (x, .345, -.10), (1, 0, 0), worn(TIMBER_D), 8, 50)
    return [s.build("body")]


# --- The camp --------------------------------------------------------------

def bedroll(s, at, turn, c=CANVAS_B):
    m = lambda x, y, z: (at[0] + x * math.cos(turn) + z * math.sin(turn), at[1] + y, at[2] - x * math.sin(turn) + z * math.cos(turn))
    box(s, (.62, .06, 1.65), m(0, .035, 0), c, (0, turn, 0), .02)
    box(s, (.64, .07, .95), m(.01, .06, .33), OLIVE_L, (0, turn + .04, 0), .025, kind="cloth")
    bag(s, m(0, .12, -.66), (.22, .07, .13), turn, SAND)


def tent():
    """An army pup tent, its front tied open."""
    random.seed(71)
    s, soft = Fine(), Fine()   # nothing in `soft` gets in your way
    w, l, h = 1.35, 1.7, 1.75
    for sx in (-1, 1):
        canvas(s, lambda u, v: (sx * w * u * 1.18, h * (1 - u * 1.18), l - 2 * l * v), 6, 6, CANVAS, (h * sx, w, 0),
            holes=[(4, 1)] if sx > 0 else [], patches=[(2, 4, SAND_D)] if sx < 0 else [(1, 3, OLIVE_L)], seed=sx + 2)
        # The front flap, rolled back to its edge, and half of the closed back.
        pts = [Vector((sx * w * t, h * (1 - t) - .02, l + .02)) for t in (.10, .4, .7, .96)]
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            rod(s, a, b, .045 + i * .016, CANVAS, .045 + (i + 1) * .016, 6, True)
        a = pts[2]
        box(s, (.03, .19, .19), a, SAND, (0, 0, sx * .9), 0)
    canvas(s, lambda u, v: ((u * 2 - 1) * w * (1.18 - 1.18 * v), h * (v * 1.18 - .18), -l), 4, 4, OLIVE_D, (0, 0, -1), .05, seed=5)
    for z in (-l, l):
        rod(s, (0, -.05, z), (0, h + .14, z), .028, TIMBER_D, n=6)
        end = (0, -.04, z * 1.62)
        rod(soft, (0, h + .06, z), end, .009, SAND, n=4, caps=False)
        rod(soft, (0, -.10, z * 1.60), (0, .10, z * 1.64), .018, TIMBER, n=5)
    rod(s, (0, h + .01, -l), (0, h + .01, l), .022, TIMBER_D, n=5)
    for sx in (-1, 1):
        for z in (-l * .96, 0, l * .96):
            rod(soft, (sx * w, .03, z), (sx * (w + .34), -.05, z * 1.06), .008, SAND, n=4, caps=False)
            rod(soft, (sx * (w + .30), -.10, z * 1.06), (sx * (w + .37), .10, z * 1.06), .016, TIMBER, n=5)
    box(s, (1.9, .02, 3.0), (0, .012, 0), SAND_D, bevel=0, paint=worn(SAND_D, .4, 0))
    bedroll(s, (-.52, .02, -.35), .05)
    box(s, (.34, .20, .26), (.62, .12, -1.15), TIMBER, (0, .3, 0), .01)
    return [s.build("body"), soft.build("soft")]


def tent_b():
    """A tarp slung from a pole between two forked sticks."""
    random.seed(72)
    s, soft = Fine(), Fine()
    w, front, back, h = 1.55, .95, -1.35, 1.85
    canvas(s, lambda u, v: ((u * 2 - 1) * w, h + (.12 - h) * v - .07 * math.sin(math.pi * u) * (1 - v), front + (back - front) * v), 7, 6, CANVAS_B, (0, 2.3, -1.73), .16,
        holes=[(5, 4)], patches=[(1, 2, OLIVE_L), (4, 1, SAND_D)], seed=9)
    pipe(s, [((u * 2 - 1) * w, h - .10 * math.sin(math.pi * u) + .02, front) for u in (0, .33, .66, 1)], .03, TIMBER_D, 6)
    for sx in (-1, 1):
        x = sx * (w - .06)
        rod(s, (x + sx * .06, -.2, front + .05), (x, h + .02, front), .045, TIMBER, .035, 6)
        rod(s, (x, h - .12, front), (x + sx * .13, h + .16, front + .02), .026, TIMBER, .014, 5)
        rod(s, (x, h - .12, front), (x - sx * .10, h + .14, front + .03), .024, TIMBER, .014, 5)
        rod(soft, (x, h, front), (sx * (w + .55), -.04, front + .95), .009, SAND, n=4, caps=False)
        rod(soft, (sx * (w + .53), -.10, front + .92), (sx * (w + .58), .10, front + 1.0), .016, TIMBER, n=5)
    for i, x in enumerate((-1.25, -.45, .4, 1.2)):  # held down with stones
        stone(s, (x, .08, back + rnd(-.06, .02)), (.17, .11, .13), moss=.5)
    box(s, (2.3, .02, 1.7), (0, .012, -.15), SAND_D, bevel=0, paint=worn(SAND_D, .4, 0))
    bedroll(s, (.25, .02, -.25), 1.45, OLIVE)
    lathe(s, [(0, 0), (.05, 0), (.05, .13), (0, .13)], (-1.0, .02, .25), UP, rusty(STEEL, .4, 6), 8, 40)
    return [s.build("body"), soft.build("soft")]


def sandbags():
    """A low curved wall of them, slumping at one end."""
    random.seed(73)
    s = Fine()
    for row in range(4):
        n = 6 - row % 2
        for i in range(n):
            if row == 3 and i == n - 1:
                continue
            x = (i - (n - 1) / 2) * .52
            slump = .035 * max(0, x) * row
            bag(s, (x + rnd(-.02, .02), .115 + row * .195 - slump, .28 * (x / 1.5) ** 2 + rnd(-.03, .03)), (.29, .125, .185), -x * .2 + rnd(-.09, .09), SAND_D if (i * 2 + row) % 5 == 0 else SAND, rnd(-.05, .05))
    bag(s, (1.38, .10, .62), (.27, .11, .18), .9, SAND)
    return [s.build("body")]


def campfire():
    """A ring of stones round cold ash, with a sooty pot left on the edge."""
    random.seed(74)
    s = Fine("wood")
    for i in range(9):
        a = math.tau * i / 9
        r = rnd(.13, .18)
        stone(s, (math.cos(a) * .53, .06, math.sin(a) * .53), (r, r * .85, r * .9), c1="35332F")
    lathe(s, [(.46, .012), (.30, .05), (0, .075)], (0, 0, 0), UP, lambda p, n: mix(col(CHAR), col(ASH), .55 + noise.noise(p * 9) - p.xy.length * .7), 9, 60)
    for i in range(5):
        a = math.tau * i / 5 + .3
        d = Vector((math.cos(a), 0, math.sin(a)))
        c = col(CHAR), col(TIMBER_D)
        rod(s, d * .40 + UP * .06, d * -.05 + UP * .27, .048, CHAR, .038, 6, paint=lambda p, n: mix(*c, max(0, p.xy.length - .16) * 3.2))
    at = (.36, .19, .33)
    lathe(s, [(0, 0), (.10, 0), (.125, .03), (.125, .14), (.135, .15), (.115, .15), (.11, .05), (0, .04)], at, (.08, 1, .05), worn(DARK, .3, 0), 10, 40)
    pipe(s, [(at[0] - .125, at[1] + .13, at[2]), (at[0] - .10, at[1] + .25, at[2]), (at[0] + .10, at[1] + .25, at[2]), (at[0] + .125, at[1] + .13, at[2])], .007, STEEL, 4)
    return [s.build("body")]


def watchtower():
    random.seed(75)
    s = Fine("wood")
    top, half, splay = 6.2, 1.35, .55
    at = lambda x, z, y: Vector((x * (half + splay * (1 - y / top)), y, z * (half + splay * (1 - y / top))))
    legs = [(-1, -1), (-1, 1), (1, 1), (1, -1)]
    for x, z in legs:
        rod(s, at(x, z, -.6), at(x, z, top + .1), .125, TIMBER_D, .10, 7)
        rod(s, (x * half, top, z * half), (x * half, top + 2.42 , z * half), .075, TIMBER_D, .065, 6)
    for k, (y0, y1) in enumerate(((.3, 2.2), (2.2, 4.1), (4.1, 6.0))):
        for i in range(4):
            a, b = legs[i], legs[(i + 1) % 4]
            plate(s, at(*a, y1), at(*b, y1), UP, .15, .07, TIMBER)
            plate(s, at(*a, y0), at(*b, y1), UP, .10, .05, TIMBER if (i + k) % 3 else PINEWOOD_D)
            if (k, i) != (0, 2):  # one brace has gone
                plate(s, at(*b, y0), at(*a, y1), UP, .10, .05, TIMBER_D)
            for q in (a, b):
                box(s, (.06, .06, .06), at(*q, y1) * 1.0 + Vector((q[0] * .11, 0, q[1] * .11)), STEEL, bevel=0)
    for z in (-1.2, 0, 1.2):
        box(s, (3.1, .14, .10), (0, top - .07, z), TIMBER_D, bevel=0)
    for i in range(12):
        box(s, (.25, .05, 3.2), (-1.46 + i * .265, top + .03 + rnd(-.012, .012), rnd(-.05, .05)), TIMBER if i % 3 else PINEWOOD_D, bevel=0)
    for sx, sz in ((1, 0), (-1, 0), (0, 1), (0, -1)):  # walls, one board missing and one hanging
        for j in range(4):
            if (sx, j) == (1, 2):
                continue
            tilt = .10 if (sz, j) == (1, 3) else rnd(-.012, .012)
            size = (.045, .20, 2.85) if sx else (2.85, .20, .045)
            box(s, size, (sx * 1.44, top + .22 + j * .235 - (.05 if tilt > .05 else 0), sz * 1.44), TIMBER if (j + sx) % 2 else TIMBER_D, (tilt if sx else 0, 0, 0 if sx else tilt), 0)
    for sg in (-1, 1):  # tin roof
        plate(s, (-1.6, top + 2.42, sg * half), (1.6, top + 2.42, sg * half), UP, .12, .07, TIMBER_D)
        for i in range(3):
            if (sg, i) == (1, 2):  # half a sheet left here
                corrugated(s, 1.2, 1.2, (-1.2 + i * 1.2, top + 2.82, .50), RUST, (sg * .36, 0, 0), 5, .028)
            else:
                corrugated(s, 1.24, 2.15, (-1.2 + i * 1.2, top + 2.64 + (i % 2) * .03, sg * .92), RUST if (i + sg) % 3 == 1 else STEEL, (sg * .36, 0, 0), 5, .028)
    for x in (-1.2, 0, 1.2):
        for sg in (-1, 1):
            plate(s, (x, top + 2.95, 0), (x, top + 2.95 - 1.9 * math.tan(.36), sg * 1.9), UP, .09, .05, TIMBER_D)
    for i in range(5, 15):  # a ladder, broken off above head height
        if i != 9:
            rod(s, (half + splay * (1 - i * .42 / top) + .16, i * .42, -.24), (half + splay * (1 - i * .42 / top) + .16, i * .42, .24), .022, TIMBER, n=5)
    for z in (-.25, .25):
        plate(s, (half + splay * .68 + .16, 2.0 + z * .4, z), (half + .16, top + .2, z), (0, 0, 1), .05, .08, TIMBER_D)
    # What the lookout left: bags on the rail, a lamp, and a strip of cloth.
    for i in range(4):
        bag(s, (-.75 + i * .5, top + 1.12, -1.44), (.27, .11, .17), rnd(-.12, .12), SAND_D if i == 1 else SAND)
    rod(s, (-1.44, top + 1.0, -1.0), (-1.44, top + 1.45, -1.0), .03, STEEL, n=6)
    lathe(s, [(0, -.16), (.10, -.14), (.17, .06), (.19, .08), (.16, .08), (.05, -.05), (0, -.05)], (-1.52, top + 1.55, -1.0), (-1, -.35, -.2), rusty(OLIVE, .3), 10, 40)
    canvas(s, lambda u, v: (1.47 + .05 * math.sin(v * 5), top + .95 - 1.25 * v, -.2 + .75 * u * (1 - .25 * v)), 3, 4, RED_D, (1, 0, 0), .05, holes=[(2, 3)], seed=3)
    return [s.build("body")]


def totem():
    """Old standing stone, cut with bands and marks."""
    random.seed(76)
    s = Fine()
    n = 7
    prof = [(-.25, .66), (.12, .62), (.62, .56), (.68, .49), (.80, .49), (.86, .54), (1.62, .47), (1.68, .41), (1.80, .41), (1.86, .46), (2.55, .40), (2.60, .46), (2.78, .47), (3.0, .33)]
    a, b, m = col(STONE), col(STONE_D), col(MOSS)
    lean = lambda y: Vector((.03 * math.sin(y * 1.3), 0, .05 * y * .4))
    # Seven worn sides all the way up; the profile's corners are rounded by blurring it a little.
    rows, sides = max(20, round(3.4 / (fine.STEP * 1.4))), max(28, round(3.0 / (fine.STEP * 1.4)))
    high = np.linspace(-.25, 3.0, rows)
    wide = sum(np.interp(high + d, *zip(*prof)) for d in (-.014, -.005, .005, .014)) / 4
    top = np.array([[y, k] for y, k in ((3.0, .985), (3.012, .93), (3.018, .5), (3.018, .001))])
    high, wide = np.concatenate([high, top[:, 0]]), np.concatenate([wide, wide[-1] * top[:, 1]])
    ang = np.linspace(0, math.tau, sides, endpoint=False)
    face = sum(np.maximum(np.cos(ang - math.tau * (k + .5) / n), 0) ** 60 for k in range(n)) ** (-1 / 60) * math.cos(math.pi / n)
    y, x = (np.repeat(high[:, None], sides, 1), np.repeat(ang[None], len(high), 0))
    r = wide[:, None] * face[None]
    p = np.stack([np.cos(x) * r * 1.12, np.sin(x) * r * .82, y], -1).reshape(-1, 3)
    out = np.stack([np.cos(x), np.sin(x), 0 * x], -1).reshape(-1, 3)
    grit, chips = fine.layers(p * 7, 5, 3), np.clip(fine.layers(p * 2.6, 9, 3) - .28, 0, 1)
    split = np.exp(-((fine.cracks(p * 1.5 + .2 * grit[:, None], 11)) / .035) ** 2) * np.clip(.2 + 2 * fine.lattice(p * 1.1, 13), 0, 1)
    calm = 1 - .85 * np.exp(-((p[:, 2] - 1.24) / .26) ** 4) - .85 * np.exp(-((p[:, 2] - 2.2) / .26) ** 4)   # where the marks are cut
    chips, split = chips * calm, split * calm
    p = p - out * (.010 * (1 + np.clip(grit, -1, 1)) + .075 * chips + .030 * split)[:, None]
    p[:, 0] += .03 * np.sin(p[:, 2] * 1.3)
    p[:, 1] -= .02 * p[:, 2]

    def shade(p, d):
        k = noise.noise(p * 1.6)
        c = mix(b, a, .55 + k * .6) * (.62 if .64 < p.z < .84 or 1.64 < p.z < 1.84 else 1)
        return mix(c, m, max(0, .55 - p.z * .35 + k * .8 + max(0, d.z) * .5))
    s.mesh(p, fine.skin(len(high), sides), shade, 1 + .12 * np.clip(grit, -1, 1) - .5 * split - .25 * np.clip(chips * 3, 0, 1), kind="stone")
    glow = plain("6B4C86")
    for f in range(n):  # marks on every other face
        if f % 2:
            continue
        ang = math.tau * (f + .5) / n
        for y, r, marks in ((1.24, .515, ((0, 0, .20, 0), (0, .13, .12, .7), (0, -.13, .12, -.7))), (2.2, .43, ((0, 0, .16, .8), (0, 0, .16, -.8), (0, .16, .10, 0)))):
            c_ = Vector((math.cos(ang) * r * 1.12, y, math.sin(ang) * r * .82)) + lean(y) * .5
            c_.y = y
            turn = math.atan2(math.cos(ang) / 1.12, math.sin(ang) / .82)
            out = np.array((math.sin(turn), -math.cos(turn), 0))
            for x, dy, wide, tilt in marks:
                # Sits just proud of the stone that's really there under it.
                at = c_ + UP * dy
                off = p - np.array(g(at))
                way = np.array((math.cos(turn) * math.cos(tilt), math.sin(turn) * math.cos(tilt), math.sin(tilt)))
                along, up = off @ way, off @ np.cross(out, way)
                under = (off @ out)[(np.abs(along) < wide / 2 + .02) & (np.abs(up) < .04) & (off @ out > -.3)]
                at += Vector((math.sin(turn), 0, math.cos(turn))) * (float(np.percentile(under, 90)) + .008 - .06)
                box(s, (wide, .035, .12), at, "6B4C86", (0, turn, tilt), 0, glow)
    for i in range(8):
        ang = math.tau * i / 8 + rnd(-.2, .2)
        r = rnd(.14, .24)
        stone(s, (math.cos(ang) * .80, .03, math.sin(ang) * .74), (r * 1.2, r, r), moss=.8)
    return [s.build("body")]


# --- Dressing --------------------------------------------------------------

def lantern():
    """A hurricane lamp on a crooked iron hook."""
    random.seed(81)
    s = Fine()
    pipe(s, [(0, -.25, 0), (.02, .8, 0), (0, 1.45, 0), (.06, 1.58, 0), (.18, 1.62, 0), (.28, 1.54, 0), (.27, 1.48, 0)], .018, DARK, 5)
    x = .265
    at = lambda y: (x, 1.06 + y, 0)
    lathe(s, [(0, 0), (.085, 0), (.09, .05), (.05, .075)], at(0), UP, rusty(RED_D, .35, 6), 9, 40)
    lathe(s, [(.045, .075), (.068, .13), (.062, .19), (.045, .235)], at(0), UP, plain("A9A68F"), 8, 60, "glass")
    lathe(s, [(.065, .23), (.075, .245), (.045, .28), (.05, .31), (0, .33)], at(0), UP, rusty(RED_D, .35, 6), 9, 40)
    for sx in (-1, 1):
        pipe(s, [at(.04)[:0] + (x + sx * .085, 1.10, 0), (x + sx * .105, 1.2, 0), (x + sx * .07, 1.32, 0)], .008, DARK, 4)
    pipe(s, [(x - .07, 1.32, 0), (x - .05, 1.45, 0), (x, 1.49, 0), (x + .05, 1.45, 0), (x + .07, 1.32, 0)], .005, STEEL, 4)
    return [s.build("body")]


def sign_a():
    """Road warning on a bent steel post."""
    random.seed(82)
    s = Fine()
    pipe(s, [(0, -.3, 0), (.02, .7, 0), (.10, 1.95, .03)], .03, STEEL, 6)
    c = Vector((.085, 1.60, .072))
    front = g((0, 0, 1))
    holes = ((.1, .02), (-.12, -.12), (.17, -.14))
    k = int(min(110, .8 / fine.STEP))
    at = [(i, j) for i in range(k + 1) for j in range(k + 1 - i)]
    row = {q: n for n, q in enumerate(at)}
    corner = np.array([(math.sin(q) * .46, math.cos(q) * .46) for q in (0, -math.tau / 3, math.tau / 3)])
    w = np.array([(k - i - j, i, j) for i, j in at]) / k
    flat = w @ corner
    rim = w.min(1) * .69                                 # how far in from the nearest edge
    flat *= (1 - .04 * np.clip(w.max(1) - .90, 0, 1) * 10 * (w.max(1) > .90))[:, None]      # blunt corners
    dent = sum(np.exp(-((flat[:, 0] - x) ** 2 + (flat[:, 1] - y) ** 2) / .0011) for x, y in holes)
    bend = .010 * fine.lattice(np.stack([flat[:, 0] * 4, flat[:, 1] * 4, 0 * rim], 1), 3)
    raised = .006 * np.exp(-((rim - .030) / .008) ** 2)
    tris = [(row[i, j], row[i + 1, j], row[i, j + 1]) for i in range(k) for j in range(k - i)] + [(row[i + 1, j], row[i + 1, j + 1], row[i, j + 1]) for i in range(k - 1) for j in range(k - 1 - i)]
    face, edge = rusty(YELLOW, .32, 3.5), rusty(DARK, .3, 5)
    for side, lift in ((1, 0), (-1, -.004)):
        p = np.stack([c.x + flat[:, 0], -(c.z + lift + bend + raised - .018 * dent), c.y + flat[:, 1]], 1)
        t = np.array(tris)
        if (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) @ np.array(front)).sum() * side < 0:
            t = t[:, ::-1]
        margin = iter(rim.tolist())
        back = rusty(STEEL, .35, 4)
        s.mesh(p, t, (lambda q, n: (edge if next(margin) < .034 else face)(q, n)) if side > 0 else back, 1 - .45 * np.clip(dent, 0, 1))
    s.flat([g(c + Vector(p)) for p in ((-.022, -.02, .015), (.022, -.02, .015), (.038, .21, .015), (-.038, .21, .015))], col(DARK), "solid", front)
    s.flat([g(c + Vector((math.cos(a) * .034, -.085 + math.sin(a) * .034, .015))) for a in [math.tau * k / 24 for k in range(24)]], col(DARK), "solid", front)
    for x, y in holes:  # shot through
        s.flat([g(c + Vector((x + math.cos(a) * .016, y + math.sin(a) * .016, -.006))) for a in [math.tau * k / 12 for k in range(12)]], col(CHAR), "solid", front)
    return [s.build("body")]


def sign_b():
    """Boards nailed to a post: a red cross, and an arrow away from here."""
    random.seed(83)
    s = Fine("wood")
    rod(s, (0, -.3, 0), (-.05, 1.75, 0), .05, TIMBER_D, .042, 7)
    for i, (y, w, a) in enumerate(((1.50, .92, .05), (1.32, .86, .03))):
        box(s, (w, .165, .03), (-.02 + i * .03, y, .06), PINEWOOD if i else TIMBER, (0, 0, a), .008)
    for a in (.62, -.62):
        box(s, (.40, .055, .006), (-.02, 1.42, .079), RED, (0, 0, a), 0, worn(RED, .4, 0))
    box(s, (.62, .14, .028), (.06, 1.02, .058), PINEWOOD_D, (0, 0, -.10), .008)
    m = Matrix.Rotation(-.10, 3, 'Z')
    tip = [Vector((.06, 1.02, .058)) + m @ Vector(p) for p in ((.30, .12, .012), (.30, -.12, .012), (.46, 0, .012))]
    back = [p - Vector((0, 0, .024)) for p in tip]
    s.flat([g(p) for p in tip[::-1]][::-1] if (g(tip[1]) - g(tip[0])).cross(g(tip[2]) - g(tip[0])).dot(g((0, 0, 1))) > 0 else [g(p) for p in tip[::-1]], col(PINEWOOD_D), "solid", g((0, 0, 1)))
    s.flat([g(p) for p in back], col(PINEWOOD_D) * .7, "solid", g((0, 0, -1)))
    for x, y in ((-.05, 1.52), (.0, 1.32), (-.03, 1.03), (.02, 1.02)):
        box(s, (.018, .018, .012), (x, y, .082), DARK, bevel=0)
    return [s.build("body")]


def camp_gear():
    """A rolled mat, a fuel can, and some empty tins."""
    random.seed(84)
    s = Fine()
    lathe(s, [(0, -.32), (.05, -.32), (.05, -.30), (.09, -.30), (.09, -.32), (.125, -.31), (.125, .31), (.09, .32), (0, .30)], (-.30, .125, .05), (1, 0, .25), worn(CANVAS_B, .2, .2), 9, 40, "cloth")
    for k in (-.18, .18):
        lathe(s, [(.130, -.018), (.130, .018)], (-.30 + k, .125, .05 + k * .25), (1, 0, .25), worn(TIMBER_D), 9, 60)
    x, z = .28, -.05
    can = rusty(RED_D, .32, 3)
    box(s, (.34, .40, .15), (x, .21, z), RED_D, (0, -.35, 0), .025, can)
    for sg in (-1, 1):
        plate(s, (x - .10, .10 if sg > 0 else .32, z + .045), (x + .12, .32 if sg > 0 else .10, z + .125), UP, .025, .015, RED_D, can)
    box(s, (.17, .02, .03), (x, .465, z), RED_D, (0, -.35, 0), 0, can)
    for d in (-.075, .075):
        box(s, (.02, .06, .03), (x + d * .94, .435, z + d * .34), RED_D, (0, -.35, 0), 0, can)
    rod(s, (x - .13, .40, z - .045), (x - .15, .46, z - .052), .026, DARK, n=6)
    tin = [(0, 0), (.04, 0), (.04, .10), (.034, .10), (.034, .02), (0, .02)]
    for p, d in (((.02, .0, .30), UP), ((.13, .04, .34), (1, .05, .6)), ((-.12, .04, .38), (-.6, .02, 1))):
        lathe(s, tin, p, d, rusty(STEEL, .42, 7), 8, 40)
    return [s.build("body")]


MODELS = [
    ("crate", crate), ("crate_b", crate_b), ("ammo_box", ammo_box),
    ("barrel", lambda: drum(64, SLATE, SLATE, .04, (-.2, -.22, .74))), ("barrel_b", lambda: drum(67, OXIDE, PALE, .02, (.24, -.18, .2))),
    ("case", case), ("sack", sack), ("campfire", campfire), ("sandbags", sandbags), ("totem", totem),
    ("lantern", lantern), ("sign_a", sign_a), ("sign_b", sign_b), ("camp_gear", camp_gear),
    ("tent", tent), ("tent_b", tent_b), ("watchtower", watchtower),
]
# Thousands of triangles to aim for.
SIZES = {"crate": 60, "crate_b": 60, "ammo_box": 55, "barrel": 50, "barrel_b": 50, "case": 55, "sack": 55, "campfire": 60, "sandbags": 85, "totem": 90,
         "lantern": 50, "sign_a": 50, "sign_b": 50, "camp_gear": 60, "tent": 90, "tent_b": 90, "watchtower": 85}
OPEN = ("crate", "crate_b", "ammo_box", "case")   # shown shut and open in the picture


def keep_old():
    """The originals, out of sight."""
    home = bpy.data.collections.new("_Backup")
    bpy.context.scene.collection.children.link(home)
    kept = ("crate", "barrel", "case", "sack", "watchtower", "tent", "sandbags", "campfire", "totem")
    with bpy.data.libraries.load(os.path.join(HERE, "island.blend")) as (src, dst):
        dst.objects = [n for n in src.objects if n.split("_")[0] in kept]
    for o in dst.objects:
        home.objects.link(o)
    home.hide_render = True
    bpy.context.view_layer.layer_collection.children["_Backup"].hide_viewport = True
    print("KEPT", len(dst.objects), "originals")


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(OUT, exist_ok=True)
    home = bpy.data.collections.new("Props")
    bpy.context.scene.collection.children.link(home)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children["Props"]
    x, row, spots = 0, 0, {}
    for name, build in MODELS:
        obs = tuned(build, SIZES[name] * 1000)
        bpy.ops.object.select_all(action='DESELECT')
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE')
        surfaces.finish(os.path.join(OUT, name + ".glb"), "island")
        print("BUILT %-12s %5d tris, a corner every %.1f mm" % (name, sum(len(p.vertices) - 2 for o in obs for p in o.data.polygons), fine.STEP * 1000))
        if name == "campfire":
            x, row = 0, -3.2
        if name == "tent":
            x, row = 1.2, -8.5
        wide = 4.8 if row < -8 else 3.0 if name in ("sandbags",) else 2.0
        if name == "sandbags":
            x += .8
        spots[name] = (x, 0, row)
        copies = [obs]
        if name in OPEN:
            again = [o.copy() for o in obs]
            for o in again:
                home.objects.link(o)
            again[1].rotation_euler.x = -1.85
            for o in again:
                o.location += g((1.5, 0, 0))
            copies.append(again)
            wide = 3.2
        for part in copies:
            for o in part:
                o.location += g((x, 0, row))
                o.name = name + "_" + o.name.split(".")[0]
        x += wide
    keep_old()
    look = L.studio()
    extra = os.environ.get("CLOSEUPS")
    if extra:
        def near(names, back, up, lens, file, aim=.35):
            pts = [Vector(spots[n]) for n in names]
            c = sum(pts, Vector()) / len(pts)
            look(c + Vector((.5, up, back)), c + UP * aim, lens, (1000, 520), os.path.join(extra, "pr_%s.png" % file))
        c = Vector(spots["crate"])
        look(c + Vector((3.2, 1.9, 4.6)), c + Vector((2.6, .35, 0)), 30, (1000, 520), os.path.join(extra, "pr_boxes.png"))
        c = Vector(spots["barrel"])
        look(c + Vector((2.6, 1.7, 4.4)), c + Vector((2.6, .4, 0)), 28, (1000, 520), os.path.join(extra, "pr_drums.png"))
        c = Vector(spots["campfire"])
        look(c + Vector((3.2, 2.0, 5.0)), c + Vector((3.0, .8, 0)), 26, (1000, 520), os.path.join(extra, "pr_fire.png"))
        c = Vector(spots["lantern"])
        look(c + Vector((3.2, 1.6, 4.4)), c + Vector((3.0, .8, 0)), 30, (1000, 520), os.path.join(extra, "pr_signs.png"))
        c = Vector(spots["tent"])
        look(c + Vector((2.8, 1.9, 6.2)), c + Vector((2.4, .8, 0)), 26, (1000, 520), os.path.join(extra, "pr_tents.png"))
        c = Vector(spots["watchtower"])
        look(c + Vector((8, 1.7, 11)), c + Vector((0, 4.8, 0)), 24, (760, 760), os.path.join(extra, "pr_tower.png"))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "props.blend"))
    look((8.6, 6.0, 14.5), (8.4, 2.9, -3.5), 25, (1800, 1000), os.path.join(HERE, "preview_props.png"))
    print("DONE")


if __name__ == "__main__":
    main()
