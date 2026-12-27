extends SkeletonModifier3D
## Laid over whatever clip is playing: the head follows something, and hits rock the body.

var look := Vector2.ZERO        # where the head should turn, in radians: left, and down
var _look := Vector2.ZERO
var jolt := Vector3.ZERO        # forward tip, sideways tip and twist
var _spin := Vector3.ZERO
var spine := -1
var chest := -1
var head := -1


## Knocked by a blow, given in the body's own directions (z is forward).
func hit(push: Vector3, strength: float) -> void:
	_spin += Vector3(push.z, -push.x, randf_range(-0.7, 0.7)) * strength


func _process_modification_with_delta(delta: float) -> void:
	var s := get_skeleton()
	if s == null:
		return
	if spine < 0:
		spine = s.find_bone("spine")
		chest = s.find_bone("chest")
		head = s.find_bone("head")
		if spine < 0 or chest < 0 or head < 0:
			active = false
			return
	delta = minf(delta, 0.033)
	_look = _look.lerp(look, minf(delta * 6.0, 1.0))
	_spin += (-jolt * 190.0 - _spin * 15.0) * delta  # a stiff spring, soon still
	jolt += _spin * delta
	if jolt.length_squared() > 0.00001:
		for bone in [spine, chest]:
			_add(s, bone, Basis.from_euler(Vector3(jolt.x, jolt.z, jolt.y) * 0.5))
		_add(s, head, Basis.from_euler(Vector3(jolt.x, jolt.z, jolt.y) * 0.8))
	if _look.length_squared() > 0.0001:
		_add(s, head, Basis.from_euler(Vector3(_look.y, _look.x, 0.0)))


func _add(s: Skeleton3D, bone: int, turn: Basis) -> void:
	var up := s.get_bone_global_pose(s.get_bone_parent(bone)).basis.orthonormalized()
	s.set_bone_pose_rotation(bone, ((up.inverse() * turn * up) * Basis(s.get_bone_pose_rotation(bone))).get_rotation_quaternion())
