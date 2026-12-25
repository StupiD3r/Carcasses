"""Creates the action "Knife_Slash_Light": a 30-frame, 60 FPS, right-to-left first-person knife slash.

For Blender 4.x. Open your viewmodel .blend, put the rig in its idle pose, then run this from the
Scripting tab. Whatever pose TARGET has on frame 0 is taken as the idle, and the slash starts and ends
exactly there. Running it again replaces the action.
"""
import bpy
from math import radians
from mathutils import Matrix, Quaternion, Vector

# --- Change these to suit your rig -----------------------------------------

TARGET = "Knife_Root"         # a bone (in any armature) or an object
ARMATURE = ""                 # only needed if several armatures have a bone called that
ACTION = "Knife_Slash_Light"
FPS = 60
FORWARD = "-Y"                # the way the player looks: "-Y" or "+Y"
REACH = 1.0                   # scales the movement (poses are in metres)
TWIST = 1.0                   # scales the turning
# Only if the rig isn't already posed at the lower right: (right, forward, up), (pitch, yaw, roll)
IDLE_SHIFT = ((0.0, 0.0, 0.0), (0, 0, 0))

# --- The animation ---------------------------------------------------------
# Offsets from idle as the player sees them.
#   move: right, forward, up, in metres
#   turn: pitch (+ tips up), yaw (+ turns left), roll (+ leans right), in degrees
# The last column is how it travels from this key to the next: LINEAR, or the two handles of a
# curve as (x1, y1, x2, y2), the same numbers as a CSS cubic-bezier.

LINEAR = "LINEAR"
SNAP_OUT = (0.10, 0.75, 0.35, 1.0)    # leaves fast, arrives soft
BRAKE = (0.10, 0.85, 0.30, 1.0)       # nearly all the travel at once, then stops dead
SETTLE = (0.40, 0.0, 0.60, 1.0)
WEIGHTED = (0.50, 0.0, 0.25, 1.0)     # slow to get going, long soft landing

KEYS = [
    # frame  move                    turn             to the next key
    (0,  (0.000,  0.000,  0.000), (0,    0,    0), SNAP_OUT),   # idle
    (6,  (0.070, -0.050,  0.080), (18, -28,   35), LINEAR),     # wound up, edge rolled out
    (7,  (0.040, -0.015,  0.062), (13, -16,   29), LINEAR),     # slash starts
    (9,  (-0.120, 0.080,  0.015), (-4,   8,    8), LINEAR),     # contact: furthest forward
    (11, (-0.330, 0.050, -0.055), (-6,  40,  -14), BRAKE),      # the wrist snaps through late
    (14, (-0.375, 0.025, -0.080), (-9,  47,  -18), SETTLE),     # overshoot
    (16, (-0.360, 0.018, -0.073), (-8,  45,  -17), WEIGHTED),   # stopped
    (30, (0.000,  0.000,  0.000), (0,    0,    0), LINEAR),     # idle again
]


def find_target():
    """The bone or object to animate, and the object that will hold the action."""
    rigs = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE' and TARGET in o.pose.bones
            and (not ARMATURE or o.name == ARMATURE)]
    if len(rigs) > 1:
        raise RuntimeError("Several armatures have a bone '%s'. Set ARMATURE to one of: %s"
                           % (TARGET, ", ".join(o.name for o in rigs)))
    if rigs:
        bone = rigs[0].pose.bones[TARGET]
        if bone.bone.use_connect:
            raise RuntimeError("Bone '%s' is connected to its parent, so it can't move. Untick Connected in Edit Mode." % TARGET)
        return bone, rigs[0]
    ob = bpy.context.scene.objects.get(TARGET)
    if ob is None:
        raise RuntimeError("No bone or object called '%s'. Change TARGET at the top of the script." % TARGET)
    return ob, ob


def view_axes():
    forward = Vector((0, 1 if FORWARD == "+Y" else -1, 0))
    up = Vector((0, 0, 1))
    return forward.cross(up), forward, up


def offset(move, turn, scale=True):
    """A pose from the table as a world-space shift and rotation."""
    right, forward, up = view_axes()
    reach, twist = (REACH, TWIST) if scale else (1.0, 1.0)
    shift = (right * move[0] + forward * move[1] + up * move[2]) * reach
    pitch, yaw, roll = (radians(a * twist) for a in turn)
    return shift, Quaternion(up, yaw) @ Quaternion(right, pitch) @ Quaternion(forward, roll)


def curves_of(owner, action):
    """An action's F-curves, in both the older and the newer (slotted) layout."""
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    bag = action.layers[0].strips[0].channelbag(owner.animation_data.action_slot)
    return list(bag.fcurves)


def shape(curve):
    """Set how the curve travels between each pair of keys."""
    points = curve.keyframe_points
    for p in points:
        p.handle_left_type = p.handle_right_type = 'FREE'
        p.handle_left = (p.co.x - 1, p.co.y)
        p.handle_right = (p.co.x + 1, p.co.y)
    for a, b, key in zip(points, points[1:], KEYS):
        if key[3] == LINEAR:
            a.interpolation = 'LINEAR'
            continue
        a.interpolation = 'BEZIER'
        x1, y1, x2, y2 = key[3]
        dt, dv = b.co.x - a.co.x, b.co.y - a.co.y
        a.handle_right = (a.co.x + dt * x1, a.co.y + dv * y1)
        b.handle_left = (a.co.x + dt * x2, a.co.y + dv * y2)
    curve.update()


def main():
    scene = bpy.context.scene
    if bpy.context.object and bpy.context.object.mode == 'EDIT':
        bpy.ops.object.mode_set(mode='OBJECT')
    target, owner = find_target()

    scene.render.fps, scene.render.fps_base = FPS, 1.0
    scene.frame_start, scene.frame_end = KEYS[0][0], KEYS[-1][0]
    scene.frame_set(KEYS[0][0])

    # Where it is now, and what turns that into the values you see in the N panel. Bones are measured in
    # their armature's space, objects in the world's.
    is_bone = target is not owner
    if target.rotation_mode != 'QUATERNION':
        print("Note: %s now uses quaternion rotation. Older clips keyed in Euler need converting to match." % TARGET)
        target.rotation_mode = 'QUATERNION'
    bpy.context.view_layer.update()
    idle = (target.matrix if is_bone else target.matrix_world).copy()
    to_basis = target.matrix_basis @ idle.inverted()
    to_space = owner.matrix_world.inverted() if is_bone else Matrix.Identity(4)
    turn_space = to_space.to_quaternion()

    def posed(start, move, turn, scale=True):
        shift, spin = offset(move, turn, scale)
        loc, rot, size = start.decompose()
        return Matrix.LocRotScale(loc + to_space.to_3x3() @ shift,
                                  (turn_space @ spin @ turn_space.inverted()) @ rot, size)

    idle = posed(idle, *IDLE_SHIFT, scale=False)

    # Work out every pose before the old action goes, so a rerun starts from the same idle.
    poses = [(frame, (to_basis @ posed(idle, move, turn)).decompose()) for frame, move, turn, _ in KEYS]

    old = bpy.data.actions.get(ACTION)
    if old:
        bpy.data.actions.remove(old)
    action = bpy.data.actions.new(ACTION)
    action.use_fake_user = True  # saved with the file even when another action is active
    owner.animation_data_create().action = action

    last = None
    for frame, (loc, rot, _) in poses:
        if last:
            rot.make_compatible(last)  # never the long way round
        last = rot.copy()
        target.location = loc
        target.rotation_quaternion = rot
        target.keyframe_insert("location", frame=frame, group=TARGET)
        target.keyframe_insert("rotation_quaternion", frame=frame, group=TARGET)

    for curve in curves_of(owner, action):
        shape(curve)
    action.use_frame_range = True
    action.frame_start, action.frame_end = KEYS[0][0], KEYS[-1][0]
    scene.frame_set(KEYS[0][0])
    print("Made %s on %s: frames %d-%d at %d FPS" % (ACTION, TARGET, KEYS[0][0], KEYS[-1][0], FPS))


main()
