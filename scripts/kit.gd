extends RefCounted
## Builds a structure out of boxes and rods as a single mesh, so a whole tower costs one drawing.

var _tools := {}     # material -> SurfaceTool
var _solid := []     # [shape, transform] of the parts you can't walk through


func _add(mesh: PrimitiveMesh, at: Transform3D, mat: Material) -> void:
	if not _tools.has(mat):
		_tools[mat] = SurfaceTool.new()
	_tools[mat].append_from(mesh, 0, at)


func box(size: Vector3, at: Vector3, color: Color, turn := Vector3.ZERO, solid := false) -> void:
	var m := BoxMesh.new()
	m.size = size
	var place := Transform3D(Basis.from_euler(turn), at)
	_add(m, place, Game.mat(color))
	if solid:
		var shape := BoxShape3D.new()
		shape.size = size
		_solid.append([shape, place])


## A round bar from a to b, which can taper.
func rod(a: Vector3, b: Vector3, r: float, color: Color, end := -1.0, sides := 6) -> void:
	var m := CylinderMesh.new()
	m.bottom_radius = r
	m.top_radius = r if end < 0.0 else end
	m.height = a.distance_to(b)
	m.radial_segments = sides
	m.rings = 1
	_add(m, Transform3D(Basis(Quaternion(Vector3.UP, (b - a).normalized())), (a + b) * 0.5), Game.mat(color))


func ball(r: float, at: Vector3, color: Color, stretch := Vector3.ONE) -> void:
	var m := SphereMesh.new()
	m.radius = r
	m.height = r * 2.0
	m.radial_segments = 16
	m.rings = 8
	_add(m, Transform3D(Basis.from_scale(stretch), at), Game.mat(color))


## A shallow dish, open towards +Z.
func dish(r: float, at: Transform3D, color: Color) -> void:
	for ring in [[0.0, 0.5], [0.5, 1.0]]:
		for side in [1.0, -1.0]:  # the front and the back of it
			var st := SurfaceTool.new()
			st.begin(Mesh.PRIMITIVE_TRIANGLES)
			var spot := func(k: float, i: int) -> Vector3:
				return Vector3(cos(i * TAU / 20.0) * r * k, sin(i * TAU / 20.0) * r * k, r * 0.35 * k * k - 0.02 * (1.0 - side))
			for i in 20:
				var quad := [spot.call(ring[0], i), spot.call(ring[1], i), spot.call(ring[1], i + 1), spot.call(ring[0], i + 1)]
				for k in ([0, 2, 1, 0, 3, 2] if side > 0.0 else [0, 1, 2, 0, 2, 3]):
					st.add_vertex(quad[k])
			st.generate_normals()
			var mat := Game.mat(color)
			if not _tools.has(mat):
				_tools[mat] = SurfaceTool.new()
			_tools[mat].append_from(st.commit(), 0, at)


## Hand over the finished mesh.
func finish(parent: Node3D) -> MeshInstance3D:
	var mesh: ArrayMesh = null
	for mat in _tools:
		_tools[mat].set_material(mat)
		mesh = _tools[mat].commit(mesh)
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	parent.add_child(mi)
	if parent is CollisionObject3D:
		for s in _solid:
			var col := CollisionShape3D.new()
			col.shape = s[0]
			col.transform = s[1]
			parent.add_child(col)
	return mi
