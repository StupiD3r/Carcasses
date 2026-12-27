"""Builds the mission landmarks: radio tower, relay, radar, signal fire and helicopter.

Run:  blender --background --factory-startup --python build_landmarks.py -- <glb output folder>
Writes landmarks.blend and preview_landmarks.png next to this file, and one .glb per model.

Each comes to 50-130 thousand triangles by way of fine.py, bar the small ones; SIZES says how many. The
lighter ones from before are in archive-landmarks, and in assets/landmarks/shapes, where they cast the
shadows: if a landmark changes shape, that wants changing too. Positions here are written the way the
game sees them, (x, up, towards you), because missions.gd puts collision boxes at the same places.
"""
import bpy, math, os, sys, random
import numpy as np
from mathutils import Vector, Matrix, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fine
from fine import Fine, box, plate, rod, pipe, lathe, dish, corrugated, bag, stone, loft, tuned
from pieces import g, sag, rusty, studio, STEEL, DARK, RUST, PALE, OLIVE, OLIVE_L, CONCRETE, TIMBER, TIMBER_D, ORANGE, GLASS, CABLE, LED
from build_island import col, mix, rnd, worn, OUT, HERE
from build_kit import log
import surfaces

SCREEN, YELLOW, CUT = "2E4A3C", "B79B45", "A58A63"
fine.BARE |= {CABLE, GLASS, LED, SCREEN}
fine.STONY |= {CONCRETE}

# Thousands of triangles to aim for.
SIZES = {"radio_tower": 120, "generator": 60, "relay_station": 90, "relay_console": 90, "field_radio": 50, "radar_plot": 15, "radar_parts": 50,
         "radar_base": 70, "radar_mast": 50, "radar_dish": 75, "signal_ring": 60, "signal_wood": 60, "marker_flag": 8, "helicopter": 110,
         "rotor_main": 12, "rotor_tail": 8}


def bolts(s, spots, r=.035, c=DARK, up=(0, 1, 0)):
    for p in spots:
        rod(s, p, Vector(p) + Vector(up) * .05, r, c, n=6)


# --- Mission 1: the radio tower --------------------------------------------

def radio_tower():
    random.seed(21)
    s = Fine()
    s.simple = True      # hundreds of thin bars
    high, wide, top, bays = 24.0, 1.7, .32, 8
    half = lambda y: wide + (top - wide) * y / high
    corner = lambda i, y: Vector((half(y) * (1, 1, -1, -1)[i % 4], y, half(y) * (1, -1, -1, 1)[i % 4]))
    levels = [high * (i / bays) ** .9 for i in range(bays + 1)]
    for b in range(bays):
        y0, y1 = levels[b], levels[b + 1]
        paint = RUST if b % 2 == 0 else PALE
        k = 1 - .45 * b / bays
        for i in range(4):
            sx, sz = (1, 1, -1, -1)[i], (1, -1, -1, 1)[i]
            a, c = corner(i, y0), corner(i, y1)
            # Angle iron: two flat bars meeting at the outer edge.
            plate(s, a - Vector((sx * .07 * k, 0, 0)), c - Vector((sx * .07 * k, 0, 0)), (1, 0, 0), .16 * k, .03, paint, rusty(paint, .3))
            plate(s, a - Vector((0, 0, sz * .07 * k)), c - Vector((0, 0, sz * .07 * k)), (0, 0, 1), .16 * k, .03, paint, rusty(paint, .3))
            out = (corner(i, 0) + corner(i + 1, 0)) * .5
            across = Vector((0, 1, 0))
            plate(s, corner(i, y1), corner(i + 1, y1), across, .10 * k, .03, paint)
            plate(s, corner(i, y0), corner(i + 1, y1), across, .075 * k, .02, paint)
            plate(s, corner(i + 1, y0), corner(i, y1), across, .075 * k, .02, paint)
            mid = (corner(i, y0) + corner(i + 1, y0) + corner(i, y1) + corner(i + 1, y1)) * .25
            n = out.normalized()
            if b < 5:  # gusset where the braces cross
                box(s, (.20 * k, .20 * k, .05), mid, paint, (0, math.atan2(n.x, n.z), math.pi / 4), 0)
    for x in (-wide, wide):  # feet
        for z in (-wide, wide):
            box(s, (.8, 2.4, .8), (x, -.95, z), CONCRETE, bevel=.05)
            box(s, (.5, .05, .5), (x, .27, z), STEEL, bevel=0)
            bolts(s, [(x + dx, .28, z + dz) for dx in (-.19, .19) for dz in (-.19, .19)])
    # A ladder up the front, with a locked plate over the bottom of it.
    foot = lambda y: half(y) + .16
    for x in (-.2, .2):
        for y0, y1 in ((.5, 8), (8, 16.2)):
            plate(s, (x, y0, foot(y0)), (x, y1, foot(y1)), (0, 0, 1), .06, .025, STEEL)
    y = .8
    while y < 16.1:
        rod(s, (-.2, y, foot(y)), (.2, y, foot(y)), .016, STEEL, n=4, caps=False)
        y += .36
    for i in range(10):  # safety cage
        y = 3.4 + i * 1.35
        pts = [Vector((math.cos(a) * .36, y, foot(y) + .04 + math.sin(a) * .62)) for a in [math.pi * k / 5 for k in range(6)]]
        for a, b in zip(pts, pts[1:]):
            plate(s, a, b, (0, 1, 0), .05, .015, STEEL)
    for a in (math.pi * .3, math.pi * .5, math.pi * .7):
        x, z = math.cos(a) * .36, math.sin(a) * .62 + .04
        plate(s, (x, 3.4, foot(3.4) + z), (x, 15.55, foot(15.55) + z), (1, 0, 0), .04, .012, STEEL)
    box(s, (.56, 1.9, .04), (0, 1.75, foot(1.75) + .08), RUST, (-.057, 0, 0), .01, rusty(RUST, .5))
    box(s, (.34, .34, .02), (0, 2.1, foot(2.1) + .115), YELLOW, (-.057, 0, 0), 0)
    box(s, (.05, .17, .02), (0, 2.13, foot(2.1) + .13), DARK, (-.057, 0, 0), 0)
    box(s, (.05, .04, .02), (0, 2.0, foot(2.1) + .135), DARK, (-.057, 0, 0), 0)
    # A platform to work from.
    deck, w = 16.4, 1.35
    for i in range(9):
        z = -w + .15 + i * .3
        gap = half(deck) + .05 if abs(z) < half(deck) else 0
        if gap:
            for sx in (-1, 1):
                box(s, (w - gap, .04, .26), (sx * (w + gap) / 2, deck, z), STEEL, bevel=0)
        else:
            box(s, (w * 2, .04, .26), (0, deck, z), STEEL, bevel=0)
    posts = [(-w, -w), (0, -w), (w, -w), (w, 0), (w, w), (-w, w), (-w, 0)]
    for x, z in posts:
        rod(s, (x, deck, z), (x, deck + 1.05, z), .025, RUST, n=5)
    for h in (.55, 1.05):
        for a, b in (((-w, -w), (w, -w)), ((w, -w), (w, w)), ((-w, w), (-w, -w)), ((-w, w), (-.4, w)), ((.4, w), (w, w))):
            rod(s, (a[0], deck + h, a[1]), (b[0], deck + h, b[1]), .02, RUST, n=5, caps=False)
    for i in range(4):
        plate(s, corner(i, deck - 1.1), Vector(((1, 1, -1, -1)[i] * w, deck - .04, (1, -1, -1, 1)[i] * w)), (0, 1, 0), .08, .03, STEEL)
    # What it is all for.
    for a, y, r in ((.5, 18.6, .75), (2.5, 17.9, .6), (4.4, 19.4, .65)):
        d = Vector((math.sin(a), 0, math.cos(a)))
        rod(s, d * .3 + Vector((0, y, 0)), d * 1.05 + Vector((0, y, 0)), .05, STEEL)
        dish(s, r, d * 1.05 + Vector((0, y, 0)), d, n=16)     # far enough out to clear the legs
    for i in range(4):  # upright panels
        a = i * math.pi / 2 + math.pi / 4
        d = Vector((math.sin(a), 0, math.cos(a)))
        box(s, (.24, 1.5, .10), d * .78 + Vector((0, 21.6, 0)), PALE, (0, a, 0), .02)
        for y in (21.1, 22.1):
            rod(s, d * .3 + Vector((0, y, 0)), d * .74 + Vector((0, y, 0)), .025, STEEL, n=5)
    box(s, (.8, .06, .8), (0, 24, 0), STEEL)
    rod(s, (0, 24, 0), (0, 28.95, 0), .06, PALE, .03)
    for y, l in ((25.2, .95), (26.2, .8), (27.2, .65), (28.0, .5)):
        rod(s, (-l, y, 0), (l, y, 0), .022, PALE, n=5)
        for x in (-l, l):
            rod(s, (x, y - .22, 0), (x, y + .22, 0), .016, PALE, n=4)
    # Cables down one leg, and guy wires out to their anchors.
    pipe(s, [(-half(y) + .1, y, -half(y) + .22) for y in (0, 8, 16, 23)], .04, CABLE, 5)
    for i in range(4):
        sx, sz = (1, 1, -1, -1)[i], (1, -1, -1, 1)[i]
        end = Vector((sx * 5.4, .35, sz * 5.4))
        for y in (11.5, 20):
            rod(s, corner(i, y), end, .016, CABLE, n=4, caps=False)
            rod(s, end, end.lerp(corner(i, y), .045 if y > 12 else .07), .035, STEEL, n=6)
        box(s, (.6, 1.7, .6), (sx * 5.55, -.62, sz * 5.55), CONCRETE, (0, math.pi / 4, 0), .05)
        rod(s, (sx * 5.5, .2, sz * 5.5), end, .04, STEEL, n=6)
    return s


def generator():
    random.seed(22)
    s = Fine()
    box(s, (2.2, 1.6, 1.3), (0, -.65, 0), CONCRETE, bevel=.05)
    for z in (-.36, .36):
        box(s, (1.95, .10, .10), (0, .20, z), DARK)
    body = rusty(OLIVE, .25, 1.8)
    box(s, (1.8, .82, .92), (0, .68, 0), OLIVE, bevel=.05, paint=body)
    box(s, (1.9, .07, 1.02), (0, 1.12, 0), OLIVE_L, bevel=.025, paint=rusty(OLIVE_L, .35))
    for x in (-.93, .93):  # end grilles
        for i in range(5):
            box(s, (.03, .05, .7), (x * .98, .42 + i * .13, 0), DARK, (0, 0, .5 if x > 0 else -.5), 0)
    box(s, (.78, .56, .03), (-.42, .68, .465), DARK, bevel=0)
    for i in range(6):  # louvres
        box(s, (.74, .06, .03), (-.42, .46 + i * .09, .485), OLIVE_L, (-.6, 0, 0), 0)
    box(s, (.62, .56, .05), (.5, .72, .475), STEEL, bevel=.015)
    for x, r in ((.34, .085), (.56, .085)):  # gauges
        rod(s, (x, .86, .49), (x, .86, .53), r, DARK, n=12)
        rod(s, (x, .86, .53), (x, .86, .535), r * .8, PALE, n=12)
        box(s, (.012, .06, .006), (x + .01, .88, .538), RUST, (0, 0, -.6), 0)
    rod(s, (.74, .86, .49), (.74, .86, .54), .035, RUST, n=8)
    for i in range(4):
        box(s, (.05, .10, .04), (.32 + i * .11, .62, .51), DARK, bevel=0)
        box(s, (.03, .05, .05), (.32 + i * .11, .64 if i % 2 else .60, .53), PALE, bevel=0)
    box(s, (.4, .05, .01), (.5, .51, .503), YELLOW, bevel=0)
    rod(s, (-.6, 1.12, -.2), (-.6, 1.62, -.2), .055, DARK, n=10, paint=rusty(DARK, .6))
    rod(s, (-.6, 1.30, -.2), (-.6, 1.52, -.2), .095, RUST, n=10, paint=rusty(RUST, .5))
    box(s, (.18, .015, .16), (-.66, 1.66, -.2), RUST, (0, 0, -.5), 0)
    rod(s, (.45, 1.14, -.15), (.45, 1.2, -.15), .08, DARK, n=10)
    pipe(s, [(-.75, 1.14, .3), (-.75, 1.26, .3), (.2, 1.26, .3), (.2, 1.14, .3)], .022, DARK)   # lifting bar
    # Fuel can and the cable to the tower.
    box(s, (.36, .46, .17), (.82, .38, .56), "6A3427", (0, .25, 0), .03, rusty("6A3427", .35))
    pipe(s, [(.9, .5, -.2), (1.15, .3, -.4), (1.35, .08, -.7), (1.7, -.1, -1.2)], .035, CABLE)
    return s


# --- Mission 2: the relay --------------------------------------------------

def relay_station():
    random.seed(23)
    s = Fine()
    box(s, (5.0, 1.8, 3.6), (0, -.8, 0), CONCRETE, bevel=.06)
    for x in (-2.2, 2.2):
        for z, h in ((-1.5, 2.6), (1.5, 2.95)):
            box(s, (.15, h, .15), (x, .1 + h / 2, z), TIMBER, bevel=.02)
            sx = -1 if x > 0 else 1
            plate(s, (x, h - .55, z), (x + sx * .5, h + .02, z), (0, 0, 1), .08, .06, TIMBER_D)
    for z, y in ((-1.5, 2.68), (1.5, 3.03)):
        box(s, (4.9, .13, .10), (0, y, z), TIMBER_D, bevel=.02)
    for x in (-1.1, 0, 1.1, 2.2, -2.2):
        plate(s, (x, 2.70, -1.85), (x, 3.12, 1.85), (0, 1, 0), .10, .06, TIMBER_D)
    for i, c in enumerate((RUST, STEEL, RUST)):   # three sheets of tin, overlapping
        corrugated(s, 1.82, 3.95, (-1.74 + i * 1.74, 2.98 + (i % 2) * .03, 0), c, (-.115, rnd(-.01, .01), 0), 7, .028)
    for i, c in enumerate((STEEL, RUST, STEEL)):   # and three more for the back wall
        corrugated(s, 1.52, 2.35, (-1.47 + i * 1.47, 1.32, -1.5 - (i % 2) * .03), c, (math.pi / 2, 0, 0), 6, .024)
    # Sandbags along one side, low.
    for row in range(3):
        for i in range(5 - row % 2):
            bag(s, (-2.42, .2 + row * .2, -1.0 + (i + (row % 2) * .5) * .54), (.275, .115, .15), math.pi / 2 + rnd(-.06, .06), "93805A")
    # The mast behind, with its dish, and a whip aerial.
    rod(s, (1.7, -.5, -1.85), (1.7, 6.25, -1.85), .065, PALE, .045, 8, paint=rusty(PALE, .25))
    for y in (1.0, 2.2):
        box(s, (.2, .06, .4), (1.7, y, -1.68), STEEL)
    rod(s, (1.7, 4.6, -1.85), (1.72, 4.65, -1.5), .05, STEEL)
    dish(s, 1.0, (1.75, 4.65, -1.48), (.42, .55, .75), ribs=6)
    for y in (5.4, 5.8):
        rod(s, (1.25, y, -1.85), (2.15, y, -1.85), .018, PALE, n=5)
    rod(s, (-1.8, 2.6, -1.62), (-1.8, 7.7, -1.62), .03, PALE, .008, 6)
    rod(s, (-1.8, 2.75, -1.62), (-1.8, 3.05, -1.62), .06, DARK, n=8)
    for e in ((3.6, 0, -3.4), (-.3, 0, -3.9)):
        rod(s, (1.7, 5.9, -1.85), (e[0], -.4, e[2]), .010, CABLE, n=4, caps=False)
    # A cable from the mast to the racks, and a lantern on the beam.
    pipe(s, sag((1.7, 4.2, -1.8), (1.25, 2.3, -1.4), .25), .022, CABLE, 5)
    rod(s, (0, 2.72, .6), (0, 2.45, .6), .008, DARK, n=4)
    lathe(s, [(0, 0), (.09, 0), (.09, .04), (.06, .06), (.075, .14), (.06, .22), (.09, .24), (.03, .30), (0, .30)], (0, 2.15, .6), (0, 1, 0), worn(RUST), 8, 30)
    # A board with what's left of a map.
    box(s, (.9, .62, .03), (0, 1.95, -1.42), TIMBER, bevel=.01)
    box(s, (.74, .48, .01), (.01, 1.95, -1.40), "B8AD8E", (0, 0, .03), 0, kind="cloth")
    for x, y in ((-.2, 2.05), (.1, 1.9), (.22, 2.08)):
        box(s, (.04, .04, .012), (x, y, -1.392), RUST, bevel=0)
    return s


def relay_console():
    random.seed(24)
    s = Fine()
    for x in (-1.25, 1.25):
        box(s, (.75, 1.9, .55), (x, .95, -.02), DARK, bevel=.02)
        for sx in (-.355, .355):
            box(s, (.04, 1.86, .05), (x + sx, .95, .275), STEEL, bevel=0)
        for i in range(5):
            y = .28 + i * .35
            box(s, (.66, .30, .05), (x, y, .27), OLIVE if (i + (x > 0)) % 3 else STEEL, bevel=.012)
            kind = (i + (2 if x > 0 else 0)) % 3
            if kind == 0:   # a meter and knobs
                box(s, (.2, .14, .02), (x - .17, y + .03, .30), PALE, bevel=0)
                box(s, (.01, .1, .01), (x - .15, y + .02, .314), RUST, (0, 0, -.5), 0)
                for k in range(3):
                    rod(s, (x + .04 + k * .1, y, .295), (x + .04 + k * .1, y, .335), .03, DARK, n=8)
            elif kind == 1:   # vents and lamps
                for k in range(4):
                    box(s, (.36, .018, .012), (x - .1, y - .07 + k * .045, .30), DARK, bevel=0)
                for k in range(3):
                    box(s, (.03, .03, .02), (x + .17 + k * .055, y + .06, .30), (LED, RUST, LED)[k], bevel=0)
            else:   # plugs with leads hanging between them
                for k in range(6):
                    rod(s, (x - .24 + k * .095, y + .05, .295), (x - .24 + k * .095, y + .05, .315), .018, DARK, n=6)
                pipe(s, sag((x - .24, y + .05, .32), (x + .14, y + .05, .32), .15, 4), .009, RUST, 4)
                pipe(s, sag((x - .05, y + .05, .33), (x + .23, y + .05, .33), .11, 4), .009, PALE, 4)
    box(s, (1.74, .07, .78), (0, .855, .05), TIMBER, bevel=.015)
    for x in (-.8, .8):
        for z in (-.25, .36):
            box(s, (.06, .82, .06), (x, .41, z), TIMBER_D, bevel=0)
    box(s, (1.2, .5, .4), (0, 1.14, -.08), OLIVE, bevel=.03, paint=rusty(OLIVE, .2))
    box(s, (1.1, .42, .02), (0, 1.14, .125), OLIVE_L, bevel=0)
    box(s, (.46, .28, .03), (-.27, 1.17, .14), DARK, bevel=.01)
    box(s, (.38, .20, .012), (-.27, 1.17, .16), SCREEN, bevel=0)
    for i in range(3):
        rod(s, (.10 + i * .15, 1.24, .13), (.10 + i * .15, 1.24, .175), .045, DARK, n=10)
        box(s, (.05, .07, .02), (.10 + i * .15, 1.06, .145), (RUST, PALE, PALE)[i], bevel=0)
    pipe(s, [(-.5, 1.39, -.08), (-.5, 1.46, -.08), (.5, 1.46, -.08), (.5, 1.39, -.08)], .016, DARK, 5)
    # A microphone, headphones and a mug.
    rod(s, (.35, .89, .3), (.35, .92, .3), .07, DARK, n=10)
    rod(s, (.35, .9, .3), (.35, 1.08, .34), .012, STEEL, n=5)
    rod(s, (.35, 1.06, .33), (.35, 1.14, .37), .032, DARK, n=8)
    pts = [Vector((-.45 + math.cos(a) * .1, .92, .3 + math.sin(a) * .1)) for a in [math.pi * k / 6 for k in range(7)]]
    pipe(s, pts, .012, DARK, 5)
    for p in (pts[0], pts[-1]):
        rod(s, p - Vector((.02, 0, 0)), p + Vector((.02, 0, 0)), .045, DARK, n=8)
    rod(s, (.68, .89, .2), (.68, .99, .2), .045, PALE, n=8)
    for x in (-.9, .9):
        pipe(s, sag((x, .5, -.1), (x * .3, .75, -.2), .25, 4), .02, CABLE, 5)
    return s


def field_radio():
    random.seed(25)
    s = Fine()
    tilt = (.06, 0, .05)
    for y in (-.15, .13, .41):   # a slatted crate, half sunk
        for z in (-.33, .33):
            box(s, (1.0, .24, .04), (0, y, z), TIMBER, tilt)
        for x in (-.48, .48):
            box(s, (.04, .24, .66), (x, y, 0), TIMBER_D, tilt)
    box(s, (1.02, .04, .70), (0, .54, 0), TIMBER, tilt)
    for x in (-.42, .42):
        for z in (-.36, .36):
            box(s, (.09, .92, .03), (x, .1, z), TIMBER_D, tilt)
    turn = (0, .2, .05)
    at = lambda x, y, z: Vector((x * math.cos(.2) + z * math.sin(.2) - (y - .77) * .05, y + x * .05, -x * math.sin(.2) + z * math.cos(.2)))
    box(s, (.72, .44, .42), at(0, .79, 0), OLIVE, turn, .03, rusty(OLIVE, .3))
    box(s, (.64, .36, .02), at(0, .79, .215), DARK, turn, 0)
    box(s, (.2, .13, .02), at(-.18, .87, .23), PALE, turn, 0)
    box(s, (.01, .1, .01), at(-.16, .86, .243), RUST, (0, .2, -.6), 0)
    for i in range(3):
        rod(s, at(.02 + i * .12, .88, .22), at(.02 + i * .12, .88, .265), .037, PALE, n=8)
    for i in range(5):
        box(s, (.03, .05, .02), at(-.05 + i * .07, .72, .23), STEEL, turn, 0)
    for x in (-.36, .36):
        pipe(s, [at(x, .9, -.1), at(x * 1.12, .9, -.1), at(x * 1.12, .9, .1), at(x, .9, .1)], .013, DARK, 5)
    # Its handset, off the hook, and a bent aerial.
    pipe(s, sag(at(.3, .68, .23), Vector((.42, .60, .46)), .12, 4), .010, DARK, 4)
    rod(s, (.30, .61, .42), (.48, .60, .30), .028, DARK, n=6)
    pipe(s, [at(-.28, 1.0, 0), at(-.36, 1.55, -.04), at(-.55, 2.2, -.12)], .012, PALE, 5)
    rod(s, at(-.28, .99, 0), at(-.29, 1.07, 0), .03, DARK, n=8)
    return s


# --- Mission 3: the radar --------------------------------------------------

def radar_plot():
    """What is there before you build: stakes, string and a crate of parts."""
    random.seed(26)
    s = Fine()
    ends = [(-2, -2), (2, -2), (2, 2), (-2, 2)]
    for x, z in ends:
        rod(s, (x, -.6, z), (x + rnd(-.04, .04), 1.1, z), .045, TIMBER, .035, 6)
        box(s, (.32, .18, .012), (x + .18, .98, z), ORANGE, (0, rnd(-.3, .3), -.05), 0, kind="cloth")
    for (x0, z0), (x1, z1) in zip(ends, ends[1:] + ends[:1]):
        pipe(s, sag((x0, .62, z0), (x1, .62, z1), .06, 3), .008, PALE, 4)
    return s


def radar_parts():
    random.seed(27)
    s = Fine()
    t = (0, .3, 0)
    at = lambda x, y, z: (x * math.cos(.3) + z * math.sin(.3), y, -x * math.sin(.3) + z * math.cos(.3))
    for y in (-.2, .06, .32, .58):
        for z in (-.53, .53):
            box(s, (1.5, .23, .05), at(0, y, z), TIMBER, t)
        for x in (-.73, .73):
            box(s, (.05, .23, 1.06), at(x, y, 0), TIMBER_D, t)
    for x in (-.66, .66):
        for z in (-.57, .57):
            box(s, (.12, 1.05, .04), at(x, .18, z), TIMBER_D, t)
    box(s, (1.4, .05, 1.0), at(0, .45, 0), TIMBER_D, t, 0)
    for i in range(3):   # pipes and a folded dish sticking out
        rod(s, at(-.5 + i * .1, .5, -.35 + i * .08), at(.75 + i * .07, .86 + i * .05, -.3 + i * .1), .045, STEEL, n=8)
    lathe(s, [(0, 0), (.2, .03), (.4, .12), (.42, .10), (.2, 0), (0, -.03)], at(-.2, .66, .02), (.2, 1, .3), rusty(PALE, .3), 14, 40)
    box(s, (.4, .22, .3), at(.4, .6, .28), OLIVE, (0, .5, 0), .02)
    return s


def radar_base():
    random.seed(28)
    s = Fine()
    box(s, (3.6, 1.7, 3.6), (0, -.6, 0), CONCRETE, bevel=.06)
    box(s, (1.9, 1.36, 1.7), (0, .98, 0), OLIVE, bevel=.05, paint=rusty(OLIVE, .2, 1.4))
    for x in (-.8, .8):
        box(s, (.16, .10, 1.8), (x, .29, 0), DARK)
    box(s, (2.0, .08, 1.8), (0, 1.73, 0), STEEL, bevel=.02)
    bolts(s, [(x, 1.77, z) for x in (-.85, .85) for z in (-.75, .75)], .05)
    # Front: a door with a handle, a panel and a warning plate.
    box(s, (.72, 1.12, .04), (-.42, .96, .86), OLIVE_L, bevel=.015)
    box(s, (.04, .16, .05), (-.14, .98, .895), DARK)
    for y in (.6, 1.3):
        rod(s, (-.78, y - .06, .88), (-.78, y + .06, .88), .02, DARK, n=6)
    box(s, (.62, .5, .05), (.46, 1.18, .865), DARK, bevel=.015)
    box(s, (.26, .20, .02), (.33, 1.24, .895), SCREEN, bevel=0)
    for i in range(3):
        rod(s, (.54 + i * .09, 1.28, .89), (.54 + i * .09, 1.28, .92), .028, PALE, n=8)
        box(s, (.04, .05, .02), (.54 + i * .09, 1.12, .895), (RUST, LED, PALE)[i], bevel=0)
    box(s, (.3, .22, .015), (.46, .72, .858), YELLOW, bevel=0)
    box(s, (.03, .11, .012), (.46, .74, .868), DARK, bevel=0)
    for sx in (-1, 1):   # louvred sides
        box(s, (.03, .62, .9), (sx * .955, 1.0, 0), DARK, bevel=0)
        for i in range(6):
            box(s, (.04, .07, .86), (sx * .975, .76 + i * .1, 0), OLIVE_L, (0, 0, -sx * .6), 0)
    # A cable drum and the cable.
    for z in (1.15, 1.45):
        rod(s, (1.25, .62, z), (1.25, .62, z + .04), .34, TIMBER, n=12)
    rod(s, (1.25, .62, 1.19), (1.25, .62, 1.45), .22, CABLE, n=12)
    pipe(s, [(1.25, .40, 1.3), (.95, .28, 1.15), (.7, .30, .9)], .03, CABLE)
    return s


def radar_mast():
    random.seed(29)
    s = Fine()
    rod(s, (0, 1.72, 0), (0, 5.2, 0), .22, STEEL, .16, 12, paint=rusty(STEEL, .3))
    for y, r in ((1.82, .42), (3.4, .27), (5.12, .27)):
        rod(s, (0, y - .05, 0), (0, y + .05, 0), r, DARK, n=12)
    for i in range(4):
        a = math.tau * i / 4 + math.pi / 4
        d = Vector((math.sin(a), 0, math.cos(a)))
        rod(s, d * 1.12 + Vector((0, 1.78, 0)), d * .18 + Vector((0, 3.95, 0)), .045, STEEL, n=6)
        box(s, (.2, .04, .2), d * 1.12 + Vector((0, 1.79, 0)), DARK, (0, a, 0), 0)
        plate(s, d * .22 + Vector((0, 1.9, 0)), d * .19 + Vector((0, 2.5, 0)), d, .22, .03, STEEL)
    for i in range(8):   # rungs
        y = 2.0 + i * .38
        r = .22 - .06 * (y - 1.72) / 3.48
        pipe(s, [(-.16, y, r * .6), (-.16, y, r + .13), (.16, y, r + .13), (.16, y, r * .6)], .014, PALE, 4)
    pipe(s, [(-.24, 1.75, -.05), (-.21, 3.4, -.05), (-.19, 5.1, -.05)], .03, CABLE, 5)
    return s


def radar_dish():
    """Turns about its own origin, which goes on top of the mast."""
    random.seed(30)
    s = Fine()
    s.mottle = .025
    rod(s, (0, 0, 0), (0, .14, 0), .36, DARK, n=14)
    rod(s, (0, .14, 0), (0, .40, 0), .28, OLIVE, .24, 14)
    for x in (-.34, .34):   # the fork that holds it
        plate(s, (x * .8, .30, 0), (x, 1.5, .02), (0, 0, 1), .26, .07, OLIVE)
    box(s, (.7, .10, .34), (0, .40, 0), OLIVE, bevel=.02)
    rod(s, (-.42, 1.5, .02), (.42, 1.5, .02), .08, DARK, n=10)
    face = (0, .19, 1)
    dish(s, 2.1, (0, 1.5, .14), face, PALE, 26, 10)
    lathe(s, [(0, -.30), (.32, -.26), (.34, .02), (0, .02)], (0, 1.48, .10), face, worn(STEEL), 12, 30)
    for x in (-.34, .34):   # counterweights
        plate(s, (x, 1.5, 0), (x, 1.16, -.95), (0, 1, 0), .14, .05, OLIVE)
    box(s, (.86, .34, .34), (0, 1.12, -1.0), DARK, (.33, 0, 0), .03)
    box(s, (.44, .42, .36), (0, .68, -.34), OLIVE, bevel=.03)
    pipe(s, [(0, .85, -.4), (.1, 1.15, -.45), (.05, 1.42, -.2)], .03, CABLE, 5)
    return s


# --- Mission 4: the way home -----------------------------------------------

def signal_ring():
    random.seed(31)
    s = Fine()
    for i in range(11):
        a = math.tau * i / 11
        r = rnd(.20, .27)
        stone(s, (math.sin(a) * .98, .06, math.cos(a) * .98), (r, r * .75, r))
    lathe(s, [(0, .05), (.5, .045), (.85, .0), (.9, -.2)], (0, 0, 0), (0, 1, 0), worn("2A2624", .4, 0), 12, 40, "stone")
    return s


def signal_wood():
    """A crib of split logs with poles leaning over it."""
    random.seed(32)
    s = Fine()
    for row in range(4):
        for sd in (-1, 1):
            o, l = sd * (.44 - row * .03), .66 - row * .04
            y = .13 + row * .145
            a, b = ((-l, y, o), (l, y, o)) if row % 2 == 0 else ((o, y, -l), (o, y, l))
            log(s, a, b, .082, TIMBER, 7, r2=.072, cut=CUT)
    for i in range(9):
        a = math.tau * i / 9 + rnd(-.12, .12)
        lo, hi = Vector((math.sin(a) * .74, .02, math.cos(a) * .74)), Vector((-math.sin(a) * .10, rnd(1.5, 1.75), -math.cos(a) * .10))
        r = rnd(.055, .075)
        log(s, lo, hi, r, TIMBER, 6, r2=r * .88, cut=CUT)
    for i in range(14):   # kindling
        a = rnd(0, math.tau)
        c = Vector((math.sin(a) * rnd(0, .25), rnd(.1, .5), math.cos(a) * rnd(0, .25)))
        d = Vector((rnd(-1, 1), rnd(-.3, .6), rnd(-1, 1))).normalized() * rnd(.12, .24)
        rod(s, c - d, c + d, .016, TIMBER, .008, 4)
    return s


def marker_flag():
    random.seed(33)
    s = Fine()
    rod(s, (0, -.5, 0), (0, 1.35, 0), .042, TIMBER, .03, 6)
    for y in (.82, 1.22):
        rod(s, (0, y - .03, 0), (0, y + .03, 0), .05, PALE, n=6)
    # The cloth: a wave down its length, small creases, and a frayed end.
    nx, ny = 34, 26
    x, y = (k.ravel() for k in np.meshgrid(np.linspace(0, 1, nx), np.linspace(0, 1, ny), indexing="ij"))
    flat = np.stack([x * .5, y * .45, 0 * x], 1)
    small = fine.layers(flat * 14, 3, 2)
    wave = np.sin(x * 5 + .5 * y) * .05 * (.3 + x) + .006 * small * (.3 + x)
    reach = 1 - .05 * np.clip(fine.lattice(flat * (0, 60, 1) + .5, 4), 0, 1) * (x > .97)
    p = np.stack([.03 + x * .5 * reach, -wave, 1.26 - x * x * .07 - y * (.46 - .12 * x)], 1)
    i, j = (k.ravel() for k in np.meshgrid(np.arange(nx - 1), np.arange(ny - 1), indexing="ij"))
    q = i * ny + j
    t = np.concatenate([np.stack([q, q + ny, q + ny + 1], 1), np.stack([q, q + ny + 1, q + 1], 1)])
    hem = 1 - .18 * ((y < .06) | (y > .94) | (x > .93))
    s.mesh(p, t, np.repeat(np.array(col(ORANGE))[None], len(p), 0), hem * (1 + .22 * np.sin(x * 5 + 1) + .12 * np.clip(small, -1, 1)), mat="leaf_still", kind="cloth")
    return s


def helicopter():
    random.seed(34)
    s = Fine()
    shape = [(-2.98, 1.42, .16, .13), (-2.80, 1.45, .48, .36), (-2.35, 1.58, .80, .60), (-1.75, 1.74, .99, .80), (-1.05, 1.80, 1.06, .88), (-.45, 1.80, 1.07, .89),
             (.85, 1.80, 1.07, .89), (1.45, 1.85, 1.00, .82), (2.05, 2.05, .74, .60), (2.8, 2.22, .44, .40), (5.0, 2.42, .27, .26), (6.9, 2.56, .16, .17)]
    def paint(i, t):   # t: 0 right, .25 up, .5 left, .75 down
        side = min(abs(t - 0), abs(t - .5), abs(t - 1))
        up = .02 < t < .48
        if i in (1, 2) and up and abs(t - .25) > .03:
            return GLASS
        if i == 3 and up and side < .17:
            return GLASS
        if i == 5 and side < .13:
            return "1B1C1E"
        if i == 10:
            return ORANGE
        return OLIVE if t < .56 or t > .94 else "454A38"
    loft(s, shape, paint, sunk={GLASS: .012, "1B1C1E": .07})
    # Frames round the glass and the open doors.
    for sx in (-1, 1):
        for z in (-1.02, -.46, .86):
            pts = [(sx * w, y, z) for y, w in ((1.02, .99), (1.45, 1.075), (2.1, 1.075), (2.52, .93))]
            for a, b in zip(pts, pts[1:]):
                plate(s, a, b, (0, 0, 1), .07, .03, OLIVE_L)
        box(s, (.05, .06, 2.7), (sx * 1.04, 2.40, .45), STEEL, bevel=0)           # rail the door slides on
        box(s, (.05, 1.15, 1.0), (sx * 1.10, 1.78, 1.42), OLIVE, (0, sx * .06, 0), .02)   # the door, slid back
        box(s, (.02, .40, .5), (sx * 1.13, 2.02, 1.42), GLASS, (0, sx * .06, 0), 0)
        box(s, (.22, .05, 1.25), (sx * .92, .98, .2), STEEL, bevel=0)            # step
        # Skids: curled up at the front, on bent legs.
        pipe(s, [(sx * 1.2, .42, -2.75), (sx * 1.2, .16, -2.5), (sx * 1.2, .07, -2.15), (sx * 1.2, .07, 1.95)], .055, DARK, 7)
        rod(s, (sx * 1.2, .07, 1.9), (sx * 1.2, .07, 2.0), .06, DARK, n=7)
        for z in (-1.3, 1.05):
            pipe(s, [(sx * 1.2, .08, z), (sx * 1.08, .55, z), (sx * .6, 1.0, z)], .045, DARK, 6)
        # Tailplane.
        plate(s, (0, 2.52, 6.0), (sx * 1.15, 2.52, 6.1), (0, 0, 1), .48, .06, OLIVE)
        box(s, (.04, .42, .42), (sx * 1.16, 2.56, 6.12), ORANGE, bevel=.01)

    # Engine housing, intakes and exhaust.
    loft(s, [(-1.0, 2.70, .22, .10), (-.75, 2.82, .50, .24), (.2, 2.92, .62, .34), (1.2, 2.90, .58, .32), (1.9, 2.72, .36, .20)], lambda i, t: "454A38", 14, 3.0)
    for sx in (-1, 1):
        box(s, (.05, .26, .42), (sx * .57, 2.94, -.15), DARK, bevel=0)
        rod(s, (sx * .32, 2.92, 1.5), (sx * .44, 3.0, 2.1), .11, DARK, .13, 10, paint=rusty(DARK, .6))
    rod(s, (0, 3.15, .2), (0, 3.56, .2), .10, STEEL, .07, 10)
    # Fin, tail light and guard.
    plate(s, (0, 2.5, 6.7), (0, 3.75, 7.25), (0, 0, 1), .62, .08, OLIVE)
    plate(s, (0, 3.45, 7.10), (0, 3.80, 7.27), (0, 0, 1), .63, .085, ORANGE)
    plate(s, (0, 2.5, 6.8), (0, 2.02, 7.05), (0, 0, 1), .30, .06, OLIVE)
    rod(s, (0, 3.1, 7.1), (.18, 3.1, 7.1), .05, STEEL, n=8)
    # Nose light and aerial.
    rod(s, (0, 1.10, -2.45), (0, 1.04, -2.62), .11, PALE, .12, 10)
    rod(s, (0, 2.62, -.85), (0, 3.0, -.7), .012, DARK, n=4)
    return s


def rotor(length, wide, hub):
    s = Fine()
    rod(s, (0, -.06, 0), (0, .08, 0), hub, DARK, hub * .7, 10)
    for sx in (-1, 1):
        for along, across in (((1, 0, 0), (0, 0, 1)), ((0, 0, 1), (1, 0, 0))):
            d = Vector(along) * sx
            plate(s, d * hub * .5, d * length * .14, across, wide * .5, .05, STEEL)
            plate(s, d * length * .12, d * length * .93, across, wide, .028, DARK)
            plate(s, d * length * .93, d * length, across, wide, .03, YELLOW)
    return s


def rotor_main():
    random.seed(35)
    return rotor(5.2, .27, .17)


def rotor_tail():
    random.seed(36)
    return rotor(.95, .13, .06)


MODELS = [radio_tower, generator, relay_station, relay_console, field_radio, radar_plot, radar_parts, radar_base, radar_mast, radar_dish,
          signal_ring, signal_wood, marker_flag, helicopter, rotor_main, rotor_tail]


def make(build):
    """A landmark as one object, in a list, brought to its number of triangles."""
    return tuned(lambda: [build().build(build.__name__)], SIZES[build.__name__] * 1000)


# --- Out -------------------------------------------------------------------

def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    os.makedirs(OUT, exist_ok=True)
    home = bpy.data.collections.new("Landmarks")
    bpy.context.scene.collection.children.link(home)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children["Landmarks"]
    made = {}
    for build in MODELS:
        o = make(build)[0]
        made[o.name] = o
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, o.name + ".glb"), export_format='GLB', use_selection=True, export_yup=True, export_vertex_color='ACTIVE')
        surfaces.finish(os.path.join(OUT, o.name + ".glb"), "landmarks")
        print("BUILT %-14s %5d tris" % (o.name, sum(len(p.vertices) - 2 for p in o.data.polygons)))
    # Stand them together the way the game does, for the .blend and the picture.
    sites = {"radio_tower": (0, 0, 0), "generator": (3.6, 0, 2.6), "relay_station": (11.5, 0, 0), "relay_console": (11.5, .1, -1.0), "field_radio": (8.2, 0, 4.5),
             "radar_plot": (20, 0, 0), "radar_base": (20, 0, 0), "radar_mast": (20, 0, 0), "radar_dish": (20, 5.25, 0), "radar_parts": (16.2, 0, 4),
             "signal_ring": (24.5, 0, 4.5), "signal_wood": (24.5, 0, 4.5), "marker_flag": (27, 0, 5.5), "helicopter": (31, 0, 0), "rotor_main": (31, 3.6, .2), "rotor_tail": (31.18, 3.1, 7.1)}
    for name, at in sites.items():
        made[name].location = g(at)
    made["rotor_tail"].rotation_euler = (0, math.pi / 2, 0)
    heli = [made[n] for n in ("helicopter", "rotor_main", "rotor_tail")]
    turn = Matrix.Translation(g((31, 0, 0))) @ Matrix.Rotation(2.3, 4, 'Z') @ Matrix.Translation(-g((31, 0, 0)))
    bpy.context.view_layer.update()
    for o in heli:
        o.matrix_world = turn @ o.matrix_world
    stage()


def stage():
    look = studio()
    extra = os.environ.get("CLOSEUPS")   # a folder for close-ups, while working on them
    if extra:
        for name, at, to, lens in (("tower", (9, 6, 22), (0, 13, 0), 26), ("gen", (4.6, 1.7, 6.2), (3.6, .7, 2.6), 35), ("relay", (12.6, 2.0, 7.2), (11.6, 2.3, 0), 28), ("console", (11.6, 1.7, 2.0), (11.5, 1.1, -1), 28),
                                    ("fieldradio", (8.7, 1.3, 6.4), (8.1, .8, 4.5), 35), ("radar", (24, 3, 8.5), (20, 3.4, 0), 28), ("fire", (25.5, 1.7, 8), (24.8, .7, 4.5), 35), ("heli", (25, 2.2, 7), (30.5, 1.9, 0), 28), ("heliside", (37, 3, 7), (31, 2, 0), 28)):
            look(at, to, lens, (960, 640), os.path.join(extra, "lm_%s.png" % name))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "landmarks.blend"))
    look((15, 8, 39), (15.5, 8.5, 0), 30, (1800, 1100), os.path.join(HERE, "preview_landmarks.png"))
    print("DONE")


if __name__ == "__main__":
    main()
