"""Says what every part of every model is made of, so the game can put real grain, weave and grit on it.

Each corner gets four more numbers: where it sits on its own part, with the third running along the
grain, and which surface it is. shaders/surface.gdshader reads them. Shapes and colours are left alone.

Run on models already built:   blender --background --python art/surfaces.py -- FILES...
Paint the surfaces themselves: blender --background --python art/surfaces.py -- --paint OUT.png
The build scripts call finish() on each file they write.
"""
import colorsys, json, os, struct, sys, zlib
import numpy as np

BARK, WOOD, STONE, METAL, CLOTH, SKIN, LEATHER, GROUND = range(1, 9)   # the order they're painted in
PLAIN = 0
SIZE = 512

# Materials that are always one thing. "solid" can be anything, so that goes by colour.
NAMED = {
    "t_skin": SKIN, "t_cloth": CLOTH, "t_hard": METAL, "leaf_still": CLOTH, "gold": METAL,
    "glove": LEATHER, "glove_d": LEATHER, "sleeve": CLOTH, "leather": LEATHER, "leather_d": LEATHER,
    "steel": METAL, "black": METAL, "worn": METAL, "iron": METAL, "rusty": METAL, "rust": METAL, "brass": METAL, "copper": METAL,
    "tan": METAL, "tan_d": METAL, "olive": METAL, "olive_d": METAL, "slate": METAL, "enamel": METAL, "enamel_d": METAL,
    "wood": WOOD, "wood_d": WOOD, "haft": WOOD, "haft_d": WOOD, "cut": WOOD, "bark": BARK, "rope": CLOTH,
    "stone": STONE, "stone_d": STONE, "bone": STONE,
}
BARKY = ("oak", "pine", "scots", "windswept", "dead", "stump", "branch", "driftwood", "log")
ROCKY = ("rock", "ore", "pebbles")
SOFT = ("sack", "sandbags")
TIN = ("barrel", "case", "ammo_box", "lantern", "generator", "helicopter", "radar_base", "radar_dish", "radar_mast", "relay_console", "rotor", "radio_tower", "marker_flag")
PLANKED = ("watchtower", "sign", "tent", "camp_gear")   # greys here are weathered boards
SKIPPED = ("leaf", "t_glow", "water", "glass", "dot")
GREY = {"structures": STONE, "island": STONE}


def surface_of(folder, model, mat, rgb):
    """What a part is made of, from the file it's in, its material and its average colour."""
    if mat in NAMED:
        return NAMED[mat]
    if mat != "solid" or model in ("mushrooms", "bush", "shrub"):
        return PLAIN
    if model.startswith(ROCKY):
        return STONE
    if model.startswith(SOFT):
        return CLOTH
    srgb = np.where(rgb <= .0031308, rgb * 12.92, 1.055 * np.maximum(rgb, 1e-6) ** (1 / 2.4) - .055)
    hue, sat, _ = colorsys.rgb_to_hsv(*[float(c) for c in srgb])
    brown = .05 < hue < .14 and sat > .22
    if model.startswith(BARKY):
        return BARK
    if folder != "structures" and model.startswith(TIN):
        return METAL
    if brown:
        return WOOD
    if sat > .22 or srgb[2] >= srgb[0]:
        return METAL     # painted tin, rust, and bluish greys are iron
    if model.startswith("crate"):
        return METAL     # its brackets
    return WOOD if model.startswith(PLANKED) else GREY.get(folder, METAL)


# --- Parts -----------------------------------------------------------------

def loose_parts(pos, tri):
    """A number for each corner, the same for all corners of a part."""
    _, spot = np.unique(np.round(pos * 5000).astype(np.int64), axis=0, return_inverse=True)
    spot = spot.reshape(-1)
    label = np.arange(spot.max() + 1)
    t = spot[tri]
    a, b = np.concatenate([t[:, 0], t[:, 1]]), np.concatenate([t[:, 1], t[:, 2]])
    while True:
        low = np.minimum(label[a], label[b])
        new = label.copy()
        np.minimum.at(new, label[a], low)
        np.minimum.at(new, label[b], low)
        new = new[new]
        while (new != new[new]).any():
            new = new[new]
        if (new == label).all():
            return np.unique(label[spot], return_inverse=True)[1].reshape(-1)
        label = new


def grain(p, w=None, clear=3.0):
    """Axes for a part, the third along its length. Roundish parts stand upright: those not `clear` times
    longer than wide, squared. w: how much each corner counts."""
    w = np.full(len(p), 1 / len(p)) if w is None else w / max(w.sum(), 1e-12)
    c = p - w @ p
    size, axes = np.linalg.eigh((c * w[:, None]).T @ c)
    if size[2] > clear * max(size[1], 1e-12):
        z = axes[:, 2] * (1 if axes[np.abs(axes[:, 2]).argmax(), 2] > 0 else -1)
        y = axes[:, 1]
        return np.stack([np.cross(y, z), y, z])
    return np.array([[1., 0, 0], [0, 0, 1], [0, 1, 0]])


def place(pos, tri, colour, folder, model, mat, told=None):
    out = np.zeros((len(pos), 4), np.float32)
    upright = np.array([[1., 0, 0], [0, 0, 1], [0, 1, 0]])
    if told is None and mat in ("glove", "glove_d", "sleeve", "leaf_still") or mat.startswith("t_"):   # one skin all over
        out[:, :3] = pos @ upright.T
        out[:, 3] = NAMED.get(mat, PLAIN)
        return out
    if told is None:
        part = loose_parts(pos, tri)
    else:   # finely made pieces share their corners already, and lie so close that some would be taken for one
        part = loose_parts(np.repeat(np.arange(len(pos), dtype=float)[:, None], 3, 1), tri)
        area = np.linalg.norm(np.cross(pos[tri[:, 1]] - pos[tri[:, 0]], pos[tri[:, 2]] - pos[tri[:, 0]]), axis=1)
        weight = np.bincount(tri.ravel(), np.repeat(area, 3), len(pos))
    order = np.argsort(part, kind="stable")
    cuts = np.flatnonzero(np.diff(part[order])) + 1
    for i, who in enumerate(np.split(order, cuts)):
        p = pos[who]
        kind = told[who[0]] if told is not None else surface_of(folder, model, mat, colour[who].mean(0) if colour is not None else np.zeros(3))
        axes = upright if kind not in (BARK, WOOD, METAL) else grain(p) if told is None else grain(p, weight[who], 1.25)
        shift = np.array([(i * .618) % 1, (i * .414) % 1, (i * .732) % 1]) * 3.0   # so no two planks match
        out[who, :3] = (p - p.mean(0)) @ axes.T + shift
        out[who, 3] = kind
    return out


# --- The files -------------------------------------------------------------

def finish(path, folder=None):
    """`folder` is where the model lives under assets/, for when it's being written somewhere else first."""
    return stamp(path, folder or os.path.basename(os.path.dirname(path)), os.path.basename(path)[:-4])


def stamp(path, folder, model):
    raw = open(path, "rb").read()
    n = struct.unpack_from("<I", raw, 12)[0]
    j = json.loads(raw[20:20 + n])
    bin_ = bytearray(raw[28 + n:28 + n + struct.unpack_from("<I", raw, 20 + n)[0]])

    def read(i):
        a = j["accessors"][i]
        v = j["bufferViews"][a["bufferView"]]
        kind = {5126: "<f4", 5123: "<u2", 5125: "<u4", 5121: "u1"}[a["componentType"]]
        wide = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        d = np.frombuffer(bytes(bin_[at:at + a["count"] * wide * np.dtype(kind).itemsize]), kind)
        return d if wide == 1 else d.reshape(-1, wide)

    said = {}
    for mesh in j["meshes"]:
        for p in mesh["primitives"]:
            at = p["attributes"]
            mat = j["materials"][p["material"]]["name"].split(".")[0] if "material" in p else ""
            if mat in SKIPPED or mesh["name"].startswith("far"):
                continue
            pos = read(at["POSITION"]).astype(np.float64)
            colour = told = None
            if "COLOR_0" in at:
                colour = read(at["COLOR_0"]).astype(np.float64) / 65535
                if colour[:, 3].max() < .9:   # the pieces say what they are (see fine.py): note it, and clear it
                    told = np.round(colour[:, 3] * 20).astype(int) - 1
                    a = j["accessors"][at["COLOR_0"]]
                    start = j["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)
                    whole = read(at["COLOR_0"]).copy()
                    whole[:, 3] = 65535
                    bin_[start:start + whole.nbytes] = whole.tobytes()
                colour = colour[:, :3]
            spots = place(pos, read(p["indices"]).reshape(-1, 3).astype(np.int64), colour, folder, model, mat, told)
            for k in np.unique(spots[:, 3]):
                said[int(k)] = said.get(int(k), 0) + int((spots[:, 3] == k).sum())
            for name, two in (("TEXCOORD_2", spots[:, :2]), ("TEXCOORD_3", spots[:, 2:])):
                data = two.astype("<f4").tobytes()
                if name in at:   # done before: write over it
                    v = j["bufferViews"][j["accessors"][at[name]]["bufferView"]]
                    bin_[v["byteOffset"]:v["byteOffset"] + len(data)] = data
                    continue
                bin_.extend(b"\0" * (-len(bin_) % 4))
                j["bufferViews"].append({"buffer": 0, "byteOffset": len(bin_), "byteLength": len(data), "target": 34962})
                bin_ += data
                j["accessors"].append({"bufferView": len(j["bufferViews"]) - 1, "componentType": 5126, "count": len(two), "type": "VEC2"})
                at[name] = len(j["accessors"]) - 1
    bin_.extend(b"\0" * (-len(bin_) % 4))
    j["buffers"][0]["byteLength"] = len(bin_)
    head = json.dumps(j, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(bin_)))
        f.write(struct.pack("<I4s", len(head), b"JSON") + head)
        f.write(struct.pack("<I4s", len(bin_), b"BIN\0") + bytes(bin_))
    return said


# --- Painting --------------------------------------------------------------

def cloud(seed, across, along=None, rough=1.0):
    """Noise that repeats at the edges, with lumps this many to a tile each way."""
    along = along or across
    f = np.fft.fft2(np.random.default_rng(seed).standard_normal((SIZE, SIZE)))
    fy, fx = np.meshgrid(np.fft.fftfreq(SIZE, 1 / SIZE), np.fft.fftfreq(SIZE, 1 / SIZE), indexing="ij")
    r = np.sqrt((fx / across) ** 2 + (fy / along) ** 2)
    n = np.real(np.fft.ifft2(f / (1 + r ** 2) ** (.5 + rough)))
    n -= n.mean()
    return n / n.std()


def cells(seed, count):
    """Distance to the nearest and next nearest of some scattered points, wrapping round."""
    pts = np.random.default_rng(seed).random((count, 2)) * SIZE
    y, x = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)
    one, two = np.full((SIZE, SIZE), 1e9, np.float32), np.full((SIZE, SIZE), 1e9, np.float32)
    for px, py in pts:
        dx, dy = np.abs(x - px), np.abs(y - py)
        d = np.hypot(np.minimum(dx, SIZE - dx), np.minimum(dy, SIZE - dy))
        two = np.minimum(two, np.maximum(one, d))
        one = np.minimum(one, d)
    return one, two


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def painted():
    """[tone, height] for each surface. Tone is about 0 with a spread of about 1."""
    y, x = np.mgrid[0:SIZE, 0:SIZE] / SIZE
    out = []
    ridge = 1 - np.abs(cloud(1, 9, 1.6, .9))                       # bark: long plates with deep cracks between
    ridge = step(-.6, .9, ridge + .25 * cloud(2, 30, 8))
    out.append([1.6 * (ridge - .6) + .3 * cloud(3, 40, 14), 5 * ridge + .5 * cloud(4, 60, 25)])
    warp = .035 * cloud(5, 2, .8, 1.5)                             # wood: fine lines, drifting
    rings = np.sin(2 * np.pi * (14 * x + 14 * warp * 2))
    pores = step(1.0, 2.4, cloud(6, 120, 3, .8))
    out.append([.45 * rings + .55 * cloud(7, 50, 1.2, .8) - 1.4 * pores, .7 * rings + .5 * cloud(7, 50, 1.2, .8) - 2 * pores])
    a, b = cells(8, 26)                                            # stone: grit, pits and a few hairline cracks
    crack = (1 - step(0, 3.5, b - a + 1.5 * cloud(9, 18))) * step(-.2, .8, cloud(10, 3))
    grit, pit = cloud(11, 50, rough=.4), step(1.2, 2.2, cloud(12, 34))
    out.append([.55 * cloud(13, 5) + .45 * grit - 1.3 * crack - .8 * pit, 2.2 * cloud(14, 9) + .8 * grit - 4 * crack - 2.5 * pit])
    scratch = step(1.9, 3.0, cloud(15, 160, 4, .8)) + step(2.1, 3.0, cloud(16, 5, 160, .8))   # metal: scuffs and stains
    out.append([.6 * cloud(17, 4) + .2 * cloud(18, 90, rough=.4) + 1.3 * scratch, .25 * cloud(19, 30) - 1.2 * scratch])
    n = 64                                                         # cloth: over and under
    over = (np.floor(x * n) + np.floor(y * n)) % 2
    bump = np.where(over > 0, np.sin(np.pi * (x * n % 1)), np.sin(np.pi * (y * n % 1)))
    out.append([.8 * (bump - .64) + .22 * cloud(20, 5) + .25 * cloud(21, 70, rough=.4), 2.0 * bump + .6 * cloud(22, 14)])
    a, b = cells(23, 900)                                          # skin: blotches, veins and pores
    vein = 1 - step(.0, .16, np.abs(cloud(24, 5, rough=1.3)))
    out.append([.7 * cloud(25, 6) - .5 * vein + .25 * step(0, 5, b - a), .8 * step(0, 6, b - a) + .5 * vein])
    a, b = cells(26, 1100)                                         # leather: pebbled
    out.append([.8 * step(0, 5, b - a) - .5 + .45 * cloud(27, 7), 2.2 * step(0, 6, b - a)])
    a, b = cells(28, 420)                                          # ground: crumbs of soil and small stones
    lump = np.sqrt(np.clip(1 - (a / 11) ** 2, 0, 1)) * step(.1, .9, cloud(29, 9))
    out.append([.6 * cloud(30, 24, rough=.5) + .9 * lump - .3, 3.0 * lump + 1.6 * cloud(31, 24, rough=.5)])
    return out


def paint(path):
    """All eight in a column: red is the tone, green and blue how steeply the surface rises each way."""
    rows = []
    for tone, high in painted():
        tone = (tone - tone.mean()) / max(tone.std(), 1e-6)
        gx = (np.roll(high, -1, 1) - np.roll(high, 1, 1)) / 2
        gy = (np.roll(high, -1, 0) - np.roll(high, 1, 0)) / 2
        rows.append(np.stack([.5 + tone * .17, .5 + gx * .22, .5 + gy * .22], -1))
    img = (np.clip(np.concatenate(rows), 0, 1) * 255 + .5).astype(np.uint8)
    lines = b"".join(b"\0" + r.tobytes() for r in img)

    def chunk(kind, d): return struct.pack(">I", len(d)) + kind + d + struct.pack(">I", zlib.crc32(kind + d))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, len(img), 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(lines, 9)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    names = "plain bark wood stone metal cloth skin leather ground".split()
    if args[0] == "--paint":
        paint(args[1])
    else:
        for f in args:
            said = finish(f)
            print("SURFACES %-28s %s" % ("/".join(f.replace("\\", "/").split("/")[-2:]), ", ".join("%s %d" % (names[k], v) for k, v in sorted(said.items()))))
