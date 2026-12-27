extends Node
## Loads and sizes the 3D models, and helps drive their animations. Autoloaded as "Models".

const LOOPING := ["idle", "walk", "sprint", "fall", "holding-right", "holding-both"]

var _scenes := {}
var _heights := {}


func ready_model(path: String) -> void:
	if not _scenes.has(path):
		_scenes[path] = load(path)


func spawn(path: String) -> Node3D:
	ready_model(path)
	var node: Node3D = _scenes[path].instantiate()
	if path.contains("/characters/") or path.contains("/enemies/") or path.contains("/items/") or path.contains("/structures/") or path.contains("/island/") or path.contains("/landmarks/"):
		_use_vertex_colors(node)
	var ap := anim_player(node)
	if ap:
		for n in LOOPING:
			if ap.has_animation(n):
				ap.get_animation(n).loop_mode = Animation.LOOP_LINEAR
	return node


var _leaf: ShaderMaterial

## One swaying material shared by everything leafy.
func leaf_mat() -> ShaderMaterial:
	if _leaf == null:
		_leaf = ShaderMaterial.new()
		_leaf.shader = load("res://shaders/leaf.gdshader")
	return _leaf


## The characters and scenery are coloured per vertex. Godot's importer leaves that switched off on
## the first material of each file, which would render it white.
func _use_vertex_colors(node: Node) -> void:
	for mi in node.find_children("*", "MeshInstance3D", true, false):
		for i in mi.mesh.get_surface_count():
			var m = mi.mesh.surface_get_material(i)
			if m is BaseMaterial3D:
				m.vertex_color_use_as_albedo = true
				if m.resource_name == "leaf":
					mi.mesh.surface_set_material(i, leaf_mat())
				elif m.resource_name == "t_glow":  # drone eyes and warning lights
					m.emission_enabled = true
					m.emission = Color(1, 0.12, 0.06)
					m.emission_energy_multiplier = 3.0
				elif m.resource_name == "gold":  # a faint shine, so ore stands out
					m.roughness = 0.6
					m.emission_enabled = true
					m.emission = Color(0.9, 0.6, 0.15)
					m.emission_energy_multiplier = 0.18


var _sparse := {}  # full mesh -> its lighter stand-in
const LEAVES_KEPT := 3     # one leaf in this many
const LEAF_GROWTH := 1.55  # and how much bigger those get, to fill the gaps

## Trees are thousands of loose leaves. Up close they show them all; further off, and in every
## shadow, a third as many bigger ones look the same for much less work.
func lighten_tree(tree: Node3D) -> void:
	for mi: MeshInstance3D in tree.find_children("*", "MeshInstance3D", true, false):
		if not _sparse.has(mi.mesh):
			_sparse[mi.mesh] = _thin_leaves(mi.mesh)
		var light: Mesh = _sparse[mi.mesh]
		if light == null:
			continue
		var far := MeshInstance3D.new()
		far.mesh = light
		far.transform = mi.transform
		far.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		far.add_to_group("tree_far")
		var shade := MeshInstance3D.new()
		shade.mesh = light
		shade.transform = mi.transform
		shade.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.add_to_group("tree_near")
		mi.get_parent().add_child(far)
		mi.get_parent().add_child(shade)
		set_tree_range(mi, far)


func set_tree_range(near: GeometryInstance3D, far: GeometryInstance3D) -> void:
	var reach: float = Settings.look()["leaves"]
	if near:
		near.visibility_range_end = reach
	if far:
		far.visibility_range_begin = reach


var _outlines := {}

## A tree for the horizon, as [mesh, where it sits on a tree 1 m tall]. Few and huge leaves, or plain
## cones for a pine.
func outline(path: String) -> Array:
	if not _outlines.has(path):
		var parts := []
		var tree := spawn_sized(path, 1.0)
		for mi: MeshInstance3D in tree.find_children("*", "MeshInstance3D", true, false):
			var at := mi.transform
			var up := mi.get_parent()
			while up is Node3D:
				at = up.transform * at
				up = up.get_parent()
			var thin := _cones(mi.mesh) if path.contains("pine") else _thin_leaves(mi.mesh, 22, 3.7)
			parts.append([thin if thin else mi.mesh, at])
		tree.free()
		_outlines[path] = parts
	return _outlines[path]


## A copy with its needles as three stacked cones.
func _cones(mesh: Mesh) -> ArrayMesh:
	var out := ArrayMesh.new()
	for s in mesh.get_surface_count():
		var arrays := mesh.surface_get_arrays(s)
		if mesh.surface_get_material(s) == leaf_mat():
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			var box := AABB(verts[0], Vector3.ZERO)
			for v in verts:
				box = box.expand(v)
			var tint := Color(0.2, 0.27, 0.15)
			if arrays[Mesh.ARRAY_COLOR] != null:
				tint = Color(0, 0, 0, 0)
				for c: Color in arrays[Mesh.ARRAY_COLOR]:
					tint += c / arrays[Mesh.ARRAY_COLOR].size()
			var mid := box.get_center()
			var v := PackedVector3Array()
			var nn := PackedVector3Array()
			var cc := PackedColorArray()
			for k in 3:
				var low := box.position.y + box.size.y * k * 0.28
				var top := Vector3(mid.x, minf(low + box.size.y * 0.5, box.end.y), mid.z)
				var wide := maxf(box.size.x, box.size.z) * 0.45 * (1.0 - k * 0.28)
				for i in 7:
					var a := Vector3(cos(i * TAU / 7.0), 0, sin(i * TAU / 7.0))
					var b := Vector3(cos((i + 1) * TAU / 7.0), 0, sin((i + 1) * TAU / 7.0))
					v.append_array([Vector3(mid.x, low, mid.z) + a * wide, Vector3(mid.x, low, mid.z) + b * wide, top])
					nn.append_array([(a + Vector3.UP * 0.4).normalized(), (b + Vector3.UP * 0.4).normalized(), (a + b + Vector3.UP).normalized()])
					cc.append_array([tint, tint, tint])
			arrays = []
			arrays.resize(Mesh.ARRAY_MAX)
			arrays[Mesh.ARRAY_VERTEX] = v
			arrays[Mesh.ARRAY_NORMAL] = nn
			arrays[Mesh.ARRAY_COLOR] = cc
		out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
		out.surface_set_material(s, mesh.surface_get_material(s))
	return out


## A copy with fewer, larger leaves, or null if it has none to spare.
func _thin_leaves(mesh: Mesh, kept := LEAVES_KEPT, growth := LEAF_GROWTH) -> ArrayMesh:
	var out := ArrayMesh.new()
	var thinned := false
	for s in mesh.get_surface_count():
		var arrays := mesh.surface_get_arrays(s)
		if mesh.surface_get_material(s) == leaf_mat() and arrays[Mesh.ARRAY_INDEX] != null:
			arrays = _fewer_leaves(arrays, kept, growth)
			thinned = true
		out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
		out.surface_set_material(s, mesh.surface_get_material(s))
	return out if thinned else null


## The separate parts a surface is made of, each as a list of where its triangles start in the index.
## Triangles that share a corner belong to the same part.
func _loose_parts(verts: PackedVector3Array, index: PackedInt32Array) -> Dictionary:
	var spot := {}
	var root := PackedInt32Array()
	root.resize(verts.size())
	for i in verts.size():
		var key := Vector3i((verts[i] * 2000.0).round())
		root[i] = spot.get_or_add(key, i)
	var find := func(i: int) -> int:
		while root[i] != i:
			root[i] = root[root[i]]
			i = root[i]
		return i
	for t in range(0, index.size(), 3):
		var a: int = find.call(index[t])
		for k in [1, 2]:
			root[find.call(index[t + k])] = a
	var parts := {}
	for t in range(0, index.size(), 3):
		parts.get_or_add(find.call(index[t]), []).append(t)
	return parts


## A mesh taken apart: `sort` is given the box around each loose part and says which pile it goes on.
## Returns pile -> mesh.
func take_apart(mesh: Mesh, sort: Callable) -> Dictionary:
	var out := {}
	for s in mesh.get_surface_count():
		var arrays := mesh.surface_get_arrays(s)
		var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var index: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
		var piles := {}
		var parts := _loose_parts(verts, index)
		for r in parts:
			var box := AABB(verts[index[parts[r][0]]], Vector3.ZERO)
			for t: int in parts[r]:
				for k in 3:
					box = box.expand(verts[index[t + k]])
			var pile: PackedInt32Array = piles.get_or_add(sort.call(box), PackedInt32Array())
			for t: int in parts[r]:
				pile.append_array([index[t], index[t + 1], index[t + 2]])
			piles[sort.call(box)] = pile
		for key in piles:
			var part := arrays.duplicate()
			part[Mesh.ARRAY_INDEX] = piles[key]
			var m: ArrayMesh = out.get_or_add(key, ArrayMesh.new())
			m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, part)
			m.surface_set_material(m.get_surface_count() - 1, mesh.surface_get_material(s))
	return out


func _fewer_leaves(arrays: Array, kept: int, growth: float) -> Array:
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var index: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var leaves := _loose_parts(verts, index)
	var keep := PackedInt32Array()
	var n := 0
	for r in leaves:
		n += 1
		if leaves.size() > 30 and n % kept != 0:
			continue
		for t: int in leaves[r]:
			keep.append_array([index[t], index[t + 1], index[t + 2]])
		if leaves.size() > 30:
			var mine := {}
			var mid := Vector3.ZERO
			for t: int in leaves[r]:
				for k in 3:
					mine[index[t + k]] = true
			for i: int in mine:
				mid += verts[i] / mine.size()
			for i: int in mine:
				verts[i] = mid + (verts[i] - mid) * growth
	# Only the corners still in use.
	var moved := {}
	var order := PackedInt32Array()
	for i in keep.size():
		if not moved.has(keep[i]):
			moved[keep[i]] = order.size()
			order.append(keep[i])
		keep[i] = moved[keep[i]]
	var out := []
	out.resize(Mesh.ARRAY_MAX)
	out[Mesh.ARRAY_INDEX] = keep
	var v := PackedVector3Array()
	var nn := PackedVector3Array()
	var c := PackedColorArray()
	for i in order:
		v.append(verts[i])
		nn.append(arrays[Mesh.ARRAY_NORMAL][i])
		if arrays[Mesh.ARRAY_COLOR] != null:
			c.append(arrays[Mesh.ARRAY_COLOR][i])
	out[Mesh.ARRAY_VERTEX] = v
	out[Mesh.ARRAY_NORMAL] = nn
	if not c.is_empty():
		out[Mesh.ARRAY_COLOR] = c
	return out


## Spawn and uniformly scale a model so it is `height` metres tall.
func spawn_sized(path: String, height: float) -> Node3D:
	var node := spawn(path)
	if not _heights.has(path):
		var a := aabb(node)
		_heights[path] = maxf(a.size.y + a.position.y, 0.01)
	node.scale = Vector3.ONE * (height / _heights[path])
	return node


func aabb(node: Node) -> AABB:
	var acc := [null]
	_collect(node, Transform3D.IDENTITY, acc)
	return acc[0] if acc[0] != null else AABB()


func _collect(n: Node, xf: Transform3D, acc: Array) -> void:
	var t := xf
	if n is Node3D:
		t = xf * (n as Node3D).transform
	if n is MeshInstance3D and (n as MeshInstance3D).mesh:
		var a: AABB = t * (n as MeshInstance3D).mesh.get_aabb()
		acc[0] = a if acc[0] == null else (acc[0] as AABB).merge(a)
	for c in n.get_children():
		_collect(c, t, acc)


func anim_player(node: Node) -> AnimationPlayer:
	return node.find_child("AnimationPlayer", true, false) as AnimationPlayer


func play(node: Node, anim: String, speed := 1.0, blend := 0.12) -> void:
	var ap := anim_player(node)
	if ap and ap.has_animation(anim):
		ap.play(anim, blend, speed)


func anim_length(node: Node, anim: String) -> float:
	var ap := anim_player(node)
	if ap and ap.has_animation(anim):
		return ap.get_animation(anim).length
	return 0.5


## Overlay material on every mesh (hit flash, elite glow). Pass null to clear.
func set_overlay(node: Node, mat: Material) -> void:
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).material_overlay = mat
	for c in node.get_children():
		set_overlay(c, mat)


func overlay_mat(color: Color, energy := 1.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.emission_enabled = true
	m.emission = Color(color.r, color.g, color.b)
	m.emission_energy_multiplier = energy
	return m
