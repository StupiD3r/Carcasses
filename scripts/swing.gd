extends Node3D
## What's in your right hand and how it moves when you swing it. Each blow is a few poses, run through
## in one smooth curve from wherever the hand is, so quick blows flow into one another. The arm behind
## it bends at the wrist, elbow and shoulder to follow.

const Arm = preload("res://scripts/arm.gd")

const HOME := Vector3(0.45, -0.35, -0.6)
const GRIP := Vector3(-0.17, 0.05, 0.08)      # the fist, from there
const GRIP_TURN := Vector3(-0.35, 0.18, 0.22)  # leaning forward and in towards the middle of the view
const SHOULDER := Vector3(0.25, -0.42, 0.02)   # from the eyes
const LANDS := 0.36   # how far into a swing it connects
const FORGET := 0.5   # seconds after which the next blow is the first of the set again
const RECOVER := 0.30 # seconds to come back to rest once you stop
const REST := [Vector3.ZERO, Vector3.ZERO, 0.0]

## [when (1 is when you can swing again), where the hand goes, how the weapon turns, how the view rolls].
## Turns are in radians: x tips it forward when minus, y points it to the left, z lays it over to the left.
const MOVES := {
	"sword": [
		[[0.24, Vector3(0.08, 0.14, 0.06), Vector3(0.30, -0.30, -0.65), -0.012],
			[LANDS, Vector3(-0.20, 0.12, -0.14), Vector3(-0.80, 0.15, 0.25), 0.010],
			[0.56, Vector3(-0.44, 0.00, -0.06), Vector3(-0.85, 1.05, 0.50), 0.024],
			[1.0, Vector3(-0.46, -0.05, -0.02), Vector3(-0.75, 1.20, 0.50), 0.010]],
		[[0.24, Vector3(-0.46, 0.06, -0.02), Vector3(-0.45, 1.20, 0.35), 0.012],
			[LANDS, Vector3(-0.18, 0.11, -0.16), Vector3(-0.85, 0.05, 0.0), -0.010],
			[0.56, Vector3(0.10, 0.06, -0.06), Vector3(-0.80, -0.95, -0.35), -0.024],
			[1.0, Vector3(0.12, 0.02, -0.02), Vector3(-0.65, -1.00, -0.35), -0.010]],
		[[0.26, Vector3(-0.08, 0.27, 0.10), Vector3(0.70, 0.05, -0.10), 0.0],
			[LANDS, Vector3(-0.18, 0.16, -0.16), Vector3(-0.55, 0.05, -0.05), 0.0],
			[0.54, Vector3(-0.20, -0.03, -0.14), Vector3(-1.45, 0.10, 0.0), 0.014],
			[1.0, Vector3(-0.18, -0.08, -0.08), Vector3(-1.30, 0.10, 0.0), 0.0]],
	],
	"axe": [
		[[0.25, Vector3(0.06, 0.20, 0.10), Vector3(0.45, -0.25, -0.55), -0.012],
			[LANDS, Vector3(-0.20, 0.13, -0.16), Vector3(-0.70, 0.15, 0.20), 0.012],
			[0.56, Vector3(-0.36, -0.02, -0.10), Vector3(-1.15, 0.65, 0.40), 0.022],
			[1.0, Vector3(-0.32, -0.06, -0.04), Vector3(-0.95, 0.60, 0.35), 0.006]],
	],
	"pickaxe": [
		[[0.26, Vector3(-0.06, 0.27, 0.12), Vector3(0.70, 0.0, -0.15), 0.0],
			[LANDS, Vector3(-0.18, 0.16, -0.18), Vector3(-0.60, 0.05, -0.05), 0.0],
			[0.54, Vector3(-0.20, -0.04, -0.14), Vector3(-1.35, 0.10, 0.0), 0.012],
			[1.0, Vector3(-0.16, -0.08, -0.06), Vector3(-1.05, 0.08, 0.0), 0.0]],
	],
	"mallet": [
		[[0.22, Vector3(-0.02, 0.10, 0.06), Vector3(0.50, 0.0, 0.0), 0.0],
			[0.45, Vector3(-0.16, 0.05, -0.12), Vector3(-0.90, 0.10, 0.0), 0.0],
			[0.70, Vector3(-0.14, 0.05, -0.08), Vector3(-0.60, 0.10, 0.0), 0.0]],
	],
	"fist": [
		[[0.20, Vector3(0.02, 0.0, 0.14), Vector3(0.20, 0.0, -0.10), -0.008],
			[LANDS, Vector3(-0.22, 0.20, -0.30), Vector3(0.05, 0.0, 0.70), 0.014],
			[0.52, Vector3(-0.22, 0.18, -0.27), Vector3(0.05, 0.0, 0.75), 0.010]],
		[[0.22, Vector3(0.16, 0.08, 0.06), Vector3(0.10, -0.30, 0.20), -0.014],
			[LANDS, Vector3(-0.18, 0.20, -0.24), Vector3(0.0, 0.50, 0.90), 0.018],
			[0.56, Vector3(-0.42, 0.12, -0.14), Vector3(0.0, 1.00, 0.90), 0.022]],
	],
}

var tilt := 0.0        # how far the view rolls with the blow
var _arm: Arm
var _held: Node3D      # the tool in the fist, if any
var _held_rest := Basis.IDENTITY
var _now := REST
var _speed := [Vector3.ZERO, Vector3.ZERO, 0.0]  # how fast each part of the pose is changing
var _keys := []        # [seconds, pose, speed there] being gone through, the first where it began
var _t := 0.0
var _idle := 9.0
var _count := 0
var _drawn := 1.0
var _squeeze := 0.0    # how hard the fist is closed


## Take hold of a freshly made arm, and the tool in its fist.
func grip(holder: Node3D, arm: Node3D, tool: Node3D) -> void:
	holder.position = GRIP
	holder.rotation = GRIP_TURN
	arm.reparent(self, false)
	_arm = Arm.new(arm.find_child("arm_r", true, false))
	_held = tool
	if tool:
		_held_rest = tool.basis
	for mi: MeshInstance3D in find_children("*", "MeshInstance3D", true, false):
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF  # no axe-shaped shadow with nobody holding it
	_place()


func let_go() -> void:
	_arm = null
	_held = null


## Bring something new up into view.
func draw() -> void:
	_drawn = 0.0
	_keys = []
	_now = REST
	_count = 0


func start(kind: String, secs: float) -> void:
	if _idle > FORGET:
		_count = 0
	var moves: Array = MOVES[kind]
	var keys := []
	for k in moves[_count % moves.size()]:
		keys.append([k[0] * secs, k.slice(1)])
	keys.append([keys[-1][0] + RECOVER, REST])
	_count += 1
	_go(keys, _speed.duplicate() if not _keys.is_empty() else STILL)
	_idle = 0.0


## It struck wood or stone: stick for a moment, then come free.
func bite() -> void:
	var stuck := [_now[0] + Vector3(0.0, -0.02, -0.03), _now[1], _now[2]]
	var free := [_now[0] * 0.6 + Vector3(0.02, 0.05, 0.08), _now[1] * 0.5, 0.0]
	_go([[0.02, stuck], [0.09, stuck], [0.18, free], [0.18 + RECOVER, REST]], STILL)


const STILL := [Vector3.ZERO, Vector3.ZERO, 0.0]

## Set off through some poses. Each is passed through at a speed that suits the ones either side, so the
## hand never jerks from one to the next, and never swings wider than the poses say.
func _go(keys: Array, speed: Array) -> void:
	_t = 0.0
	_keys = [[0.0, _now, speed]]
	for k in keys:
		_keys.append([k[0], k[1], STILL])
	for i in range(1, _keys.size() - 1):
		var a: Array = _keys[i - 1]
		var b: Array = _keys[i]
		var c: Array = _keys[i + 1]
		var through := []
		for part in 3:
			var before = (b[1][part] - a[1][part]) / maxf(b[0] - a[0], 0.001)
			var after = (c[1][part] - b[1][part]) / maxf(c[0] - b[0], 0.001)
			if part == 2:
				through.append(_pass(before, after))
			else:
				through.append(Vector3(_pass(before.x, after.x), _pass(before.y, after.y), _pass(before.z, after.z)))
		b[2] = through


## Speed through a point, given the speed coming in and going out: none if it turns back there.
func _pass(before: float, after: float) -> float:
	return 2.0 * before * after / (before + after) if before * after > 0.0 else 0.0


## Called every frame with the sway of walking.
func pose(delta: float, bob: Vector3) -> void:
	_drawn = minf(_drawn + delta / 0.22, 1.0)
	if _keys.is_empty():
		_idle += delta
	else:
		_t += delta
		_follow_keys()
		if _t >= _keys[-1][0]:
			_keys = []
	var low := (1.0 - _drawn) * (1.0 - _drawn)
	position = HOME + _now[0] + bob + Vector3(0.0, -0.32 * low, 0.05 * low)
	rotation = Vector3(-0.5 * low, 0.0, 0.0)
	tilt = _now[2]
	_place()


## Put the tool and every joint of the arm where the pose wants them.
func _place() -> void:
	if _arm == null or not is_instance_valid(_arm.node):
		return
	var grip_turn := Basis.from_euler(GRIP_TURN)
	var move := Basis.from_euler(_now[1])
	if is_instance_valid(_held):
		_held.basis = grip_turn.inverse() * move * grip_turn * _held_rest
	# A wrist only gives so far, so the hand goes most of the way with the tool.
	var hand := (Basis.IDENTITY.slerp(move, 0.8 if is_instance_valid(_held) else 0.45)) * grip_turn
	var across := clampf(-_now[0].x / 0.45, 0.0, 1.0)
	var up := clampf(_now[0].y / 0.25, 0.0, 1.0)
	var out := Vector3(0.75, -0.75 + 1.05 * across + 0.45 * up, 0.0)  # the elbow lifts as you reach over
	_arm.reach(Transform3D(hand, GRIP), transform.affine_inverse() * SHOULDER, transform.basis.inverse() * out)
	# Fingers clench as the blow goes in, and loosen a little between blows.
	var speed: float = (_speed[0] as Vector3).length() if not _keys.is_empty() else 0.0
	_squeeze = lerpf(_squeeze, clampf(speed / 3.0, 0.0, 1.0), 0.25)
	_arm.open_hand(0.05 - 0.09 * _squeeze)


func _follow_keys() -> void:
	for i in range(1, _keys.size()):
		var a: Array = _keys[i - 1]
		var b: Array = _keys[i]
		if _t >= b[0] and i < _keys.size() - 1:
			continue
		var span := maxf(b[0] - a[0], 0.001)
		var k := clampf((_t - a[0]) / span, 0.0, 1.0)
		var there := []
		for part in 3:
			there.append(_curve(a[1][part], a[2][part] * span, b[1][part], b[2][part] * span, k))
			_speed[part] = (_curve(a[1][part], a[2][part] * span, b[1][part], b[2][part] * span, k + 0.01) - there[part]) / (0.01 * span)
		_now = there
		return


## From a to b in a curve that leaves and arrives at the given speeds.
func _curve(a: Variant, a_speed: Variant, b: Variant, b_speed: Variant, k: float) -> Variant:
	var k2 := k * k
	var k3 := k2 * k
	return a * (2.0 * k3 - 3.0 * k2 + 1.0) + a_speed * (k3 - 2.0 * k2 + k) + b * (3.0 * k2 - 2.0 * k3) + b_speed * (k3 - k2)
