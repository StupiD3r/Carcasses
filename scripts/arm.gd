extends RefCounted
## An arm with a wrist, an elbow and a shoulder, put together from one of the arm models. Say where
## the hand is and how it's turned, and the rest follows.

const WRIST := Vector3(0.034, -0.055, 0.105)  # both from the fist, in the arm models
const ELBOW := Vector3(0.120, -0.235, 0.40)
const UPPER := 0.40                           # from the elbow to the shoulder

var hand := Node3D.new()
var _fore := Node3D.new()    # hangs from the wrist
var _upper := Node3D.new()   # hangs from the elbow
var _reach := (ELBOW - WRIST).length()
var _model_dir := (ELBOW - WRIST).normalized()

static var _split := {}      # arm model -> its hand and sleeve as meshes of their own


## `model` is the whole arm, already in its chosen colours. Its parts go under `parent` instead.
func _init(parent: Node3D, model: Node3D) -> void:
	var whole: MeshInstance3D = model.find_children("*", "MeshInstance3D", true, false)[0]
	var key := whole.mesh.get_rid()
	if not _split.has(key):
		_split[key] = [_only(whole.mesh, false), _only(whole.mesh, true)]
	var cloth: Material
	var glove: Material
	for i in whole.mesh.get_surface_count():
		var m := whole.mesh.surface_get_material(i)
		if m.resource_name == "sleeve":
			cloth = whole.get_active_material(i)
		elif glove == null:
			glove = m
	for n: Node3D in [hand, _fore, _upper]:
		parent.add_child(n)
	_add(hand, _split[key][0], null)
	_add(hand, _ball(0.030), glove).position = WRIST
	_add(_fore, _split[key][1], cloth).position = -WRIST
	_add(_upper, _ball(0.054), cloth)
	var tube := CylinderMesh.new()
	tube.bottom_radius = 0.053
	tube.top_radius = 0.074
	tube.height = UPPER
	tube.radial_segments = 14
	var t := _add(_upper, tube, cloth)
	t.rotation.x = PI / 2  # its length along z, thick end at the shoulder
	t.position.z = UPPER * 0.5
	model.free()


func _add(to: Node3D, mesh: Mesh, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = mat
	to.add_child(mi)
	return mi


func _ball(r: float) -> SphereMesh:
	var s := SphereMesh.new()
	s.radius = r
	s.height = r * 2.0
	s.radial_segments = 14
	s.rings = 7
	return s


static func _only(mesh: Mesh, sleeve: bool) -> ArrayMesh:
	var out := ArrayMesh.new()
	for i in mesh.get_surface_count():
		var m := mesh.surface_get_material(i)
		if (m.resource_name == "sleeve") == sleeve:
			out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, mesh.surface_get_arrays(i))
			out.surface_set_material(out.get_surface_count() - 1, m)
	return out


## Everything here is measured from the parent. The elbow bends towards `out`. A hand further off than
## the arm is long pulls the shoulder along, as leaning into it would.
func reach(fist: Transform3D, shoulder: Vector3, out: Vector3) -> void:
	hand.transform = fist
	var wrist := fist * WRIST
	var line := shoulder - wrist
	var far := clampf(line.length(), absf(_reach - UPPER) + 0.02, (_reach + UPPER) * 0.985)
	line = line.normalized()
	var along := (_reach * _reach - UPPER * UPPER + far * far) / (2.0 * far)
	var side := (out - line * out.dot(line)).normalized()
	var elbow := wrist + line * along + side * sqrt(maxf(_reach * _reach - along * along, 0.0))
	shoulder = wrist + line * far
	# The forearm turns about its length with the hand, but only half as much as that does.
	var back := (elbow - wrist).normalized()
	_fore.transform = Transform3D(_frame(back, fist.basis.y + Vector3.UP) * _frame(_model_dir, Vector3.UP).inverse(), wrist)
	_upper.transform = Transform3D(_frame(shoulder - elbow, side), elbow)


## Axes with z along one direction and y as near as it can be to another.
static func _frame(z: Vector3, y: Vector3) -> Basis:
	z = z.normalized()
	var x := y.cross(z)
	x = x.normalized() if x.length() > 0.001 else z.cross(Vector3.RIGHT).normalized()
	return Basis(x, z.cross(x), z)
