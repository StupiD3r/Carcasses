extends RefCounted
## One of your arms: a skeleton with a shoulder, an elbow, a wrist and every joint of the fingers. Say
## where the hand is and the rest follows. The arm models rest with the hand gripping whatever they're for.

const FINGERS := ["f0", "f1", "f2", "f3", "t"]  # first finger to little finger, and the thumb
const JOINTS := 4
const SPREAD := 0.5     # how far an opened finger swings back at the knuckle, in radians

var node: Node3D        # the arm as it came, left where it is
var shoulder: Vector3   # where it rests, measured like the hand from the node's parent
var _skel: Skeleton3D
var _upper := -1
var _fore := -1
var _hand := -1
var _joints := {}       # finger -> its bones, from the knuckle out
var _elbow: Vector3
var _wrist: Vector3
var _out: Vector3       # which way the elbow points at rest
var _held := {}         # finger -> how open it is, so nothing is worked out twice


func _init(arm: Node3D) -> void:
	node = arm
	_skel = arm.find_children("*", "Skeleton3D", true, false)[0]
	_upper = _skel.find_bone("upper")
	_fore = _skel.find_bone("fore")
	_hand = _skel.find_bone("hand")
	for f: String in FINGERS:
		_joints[f] = []
		for j in JOINTS:
			var b := _skel.find_bone("%s_%d" % [f, j])
			if b >= 0:
				_joints[f].append(b)
	shoulder = _skel.get_bone_global_rest(_upper).origin
	_elbow = _skel.get_bone_global_rest(_fore).origin
	_wrist = _skel.get_bone_global_rest(_hand).origin
	var line := (shoulder - _wrist).normalized()
	_out = (_elbow - _wrist) - line * (_elbow - _wrist).dot(line)
	for mi: MeshInstance3D in arm.find_children("*", "MeshInstance3D", true, false):
		mi.extra_cull_margin = 1.0  # it bends a long way from where it was modelled


## Move the hand by `fist`, from where it rests, with the shoulder at `from`. The elbow bends towards
## `out`, or the way it rests. A hand further off than the arm is long pulls the shoulder along, as
## leaning into it would.
func reach(fist: Transform3D, from: Vector3, out := Vector3.ZERO) -> void:
	var fore_long := (_elbow - _wrist).length()
	var upper_long := (shoulder - _elbow).length()
	var wrist := fist * _wrist
	var line := from - wrist
	var far := clampf(line.length(), absf(fore_long - upper_long) + 0.02, (fore_long + upper_long) * 0.995)
	line = line.normalized()
	if out == Vector3.ZERO:
		out = _out
	var along := (fore_long * fore_long - upper_long * upper_long + far * far) / (2.0 * far)
	var side := (out - line * out.dot(line)).normalized()
	var elbow := wrist + line * along + side * sqrt(maxf(fore_long * fore_long - along * along, 0.0))
	from = wrist + line * far
	# The forearm turns about its length with the hand, but only half as much, and the sleeve with it.
	var turn := _frame(elbow - wrist, fist.basis.y + Vector3.UP) * _frame(_elbow - _wrist, Vector3.UP).inverse()
	var turn_up := _frame(from - elbow, turn * Vector3.UP) * _frame(shoulder - _elbow, Vector3.UP).inverse()
	_put(_upper, turn_up, from)
	_put(_fore, turn, elbow)
	_put(_hand, fist.basis.orthonormalized(), wrist)


## Everything as it was modelled.
func rest() -> void:
	reach(Transform3D.IDENTITY, shoulder)
	for f: String in FINGERS:
		open(f, 0.0)


## Open a finger: 0 grips as modelled, 1 is straight, and less than nothing squeezes.
func open(finger: String, k: float) -> void:
	if is_equal_approx(_held.get(finger, 0.0), k):
		return
	_held[finger] = k
	var bones: Array = _joints[finger]
	for j in bones.size():
		var shut := _skel.get_bone_rest(bones[j]).basis.get_rotation_quaternion()
		if j == 0:  # each joint bends about its own z
			_skel.set_bone_pose_rotation(bones[j], shut * Quaternion(Vector3(0, 0, 1), -SPREAD * k))
		else:
			_skel.set_bone_pose_rotation(bones[j], shut * Quaternion(Vector3(0, 0, 1), -2.0 * atan2(shut.z, shut.w) * k * 0.85))


func open_hand(k: float, thumb := 1.0) -> void:
	for f: String in FINGERS:
		open(f, k * (thumb if f == "t" else 1.0))


## Turn a bone from how it rests, and put it somewhere.
func _put(bone: int, turn: Basis, at: Vector3) -> void:
	_skel.set_bone_global_pose(bone, Transform3D(turn * _skel.get_bone_global_rest(bone).basis, at))


## Axes with z along one direction and y as near as it can be to another.
static func _frame(z: Vector3, y: Vector3) -> Basis:
	z = z.normalized()
	var x := y.cross(z)
	x = x.normalized() if x.length() > 0.001 else z.cross(Vector3.RIGHT).normalized()
	return Basis(x, z.cross(x), z)
