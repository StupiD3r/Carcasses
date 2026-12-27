extends Node
## Loads and sizes the 3D models, and helps drive their animations. Autoloaded as "Models".

const LOOPING := ["idle", "walk", "sprint", "fall", "holding-right", "holding-both"]

var _scenes := {}
var _heights := {}


func _ready() -> void:
	Settings.graphics_changed.connect(func():
		for part in get_tree().get_nodes_in_group("body_part"):
			_set_body_range(part))


func ready_model(path: String) -> void:
	if not _scenes.has(path):
		_scenes[path] = load(path)


func spawn(path: String) -> Node3D:
	ready_model(path)
	var node: Node3D = _scenes[path].instantiate()
	if path.contains("/characters/") or path.contains("/enemies/") or path.contains("/items/") or path.contains("/structures/") or path.contains("/island/") or path.contains("/landmarks/"):
		_use_vertex_colors(node)
	_use_surfaces(node, HELD if path.contains("/guns/") or path.contains("/items/") else 1.0)
	if path.contains("/enemies/") or path.contains("/characters/"):
		_lighten_body(node)
	var ap := anim_player(node)
	if ap:
		for n in LOOPING:
			if ap.has_animation(n):
				ap.get_animation(n).loop_mode = Animation.LOOP_LINEAR
	return node


const HELD := 2.2  # how much finer the grain is on things you hold

var _surfaces: TextureLayered
var _made_of := {}

## The eight surfaces: bark, wood, stone, metal, cloth, skin, leather and ground.
func surfaces() -> TextureLayered:
	if _surfaces == null:
		_surfaces = load("res://assets/textures/surfaces.png")
	return _surfaces


## Swap plain materials for ones with grain and weave, on every surface that says what it's made of.
func _use_surfaces(node: Node, fine: float) -> void:
	for mi in node.find_children("*", "MeshInstance3D", true, false):
		for i in mi.mesh.get_surface_count():
			var m = mi.mesh.surface_get_material(i)
			if m is BaseMaterial3D and mi.mesh is ArrayMesh and mi.mesh.surface_get_format(i) & Mesh.ARRAY_FORMAT_CUSTOM0:
				mi.mesh.surface_set_material(i, _made(m, fine))


func _made(from: BaseMaterial3D, fine: float) -> ShaderMaterial:
	var glow := Vector3.ZERO
	if from.emission_enabled:
		glow = _linear(from.emission) * from.emission_energy_multiplier
	var key := [from.resource_name, from.albedo_color, from.roughness, from.metallic, glow, fine]
	if not _made_of.has(key):
		var m := ShaderMaterial.new()
		m.resource_name = from.resource_name
		m.shader = load("res://shaders/surface.gdshader")
		m.set_shader_parameter("surfaces", surfaces())
		m.set_shader_parameter("roughness", from.roughness)
		m.set_shader_parameter("metallic", from.metallic)
		m.set_shader_parameter("glow", glow)
		m.set_shader_parameter("fine", fine)
		tint(m, from.albedo_color)
		_made_of[key] = m
	return _made_of[key]


func tint(m: Material, color: Color) -> void:
	if m is ShaderMaterial:
		m.set_shader_parameter("tint", _linear(color))
	else:
		m.albedo_color = color


func _linear(c: Color) -> Vector3:
	c = c.srgb_to_linear()
	return Vector3(c.r, c.g, c.b)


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


const FULL_DETAIL := 0.35  # of the distance where trees turn simple: closer than this you see every leaf

## Trees come drawn three times over: "body" with every leaf, "mid" with about a tenth of that, and
## "far" with next to nothing. You see one at a time, by distance; "far" always casts the shadow.
func lighten_tree(tree: Node3D) -> void:
	var far: MeshInstance3D = tree.find_child("far", true, false)
	if far == null:
		return
	var shade: MeshInstance3D = far.duplicate()
	shade.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
	for part: MeshInstance3D in [tree.find_child("body", true, false), tree.find_child("mid", true, false), far]:
		part.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		part.add_to_group("tree_part")
		set_tree_range(part)
	far.get_parent().add_child(shade)


## From how near to how far one of those three shows, as the player's settings ask for.
func set_tree_range(part: GeometryInstance3D) -> void:
	var simple: float = Settings.look()["leaves"]
	match String(part.name):
		"body":
			part.visibility_range_end = simple * FULL_DETAIL
		"mid":
			part.visibility_range_begin = simple * FULL_DETAIL
			part.visibility_range_end = simple
		"far":
			part.visibility_range_begin = simple


const BODY_DETAIL := 0.22  # of the distance where trees turn simple, for each metre of height

## People and enemies come drawn three times over on the same bones: in full detail for up close, "mid" for further
## off, and "far", which is only ever seen as the shadow.
func _lighten_body(node: Node3D) -> void:
	var mid: MeshInstance3D = node.find_child("mid", true, false)
	if mid == null:
		return
	for part: MeshInstance3D in node.find_children("*", "MeshInstance3D", true, false):
		if part.name == "far":
			part.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
			continue
		part.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		part.add_to_group("body_part")
	set_body_height(node, 1.8)


## How tall it stands decides from how far off its finer points still show.
func set_body_height(node: Node3D, height: float) -> void:
	for part: MeshInstance3D in node.find_children("*", "MeshInstance3D", true, false):
		if part.is_in_group("body_part"):
			part.set_meta("height", height)
			_set_body_range(part)


func _set_body_range(part: MeshInstance3D) -> void:
	var near: float = Settings.look()["leaves"] * BODY_DETAIL * float(part.get_meta("height"))
	if part.name == "mid":
		part.visibility_range_begin = near
	else:
		part.visibility_range_end = near


## Let a plain stand-in, from shapes/ beside the model, cast the shadow. Shadows are drawn several times
## over and don't show fine detail, so this saves a lot. The model itself also thins out sooner.
func light_shadow(node: Node3D, path: String) -> void:
	var plain := path.get_base_dir() + "/shapes/" + path.get_file()
	if not ResourceLoader.exists(plain):
		return
	for mi: MeshInstance3D in node.find_children("*", "MeshInstance3D", true, false):
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.lod_bias = BUILT_DETAIL
	var shade := spawn(plain)
	for mi: MeshInstance3D in shade.find_children("*", "MeshInstance3D", true, false):
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
	node.add_child(shade)


const BUILT_DETAIL := 0.35  # how eagerly things you build keep their fine detail as you step back; 1 is Godot's own

var _outlines := {}

## A tree for the horizon, as [mesh, where it sits on a tree 1 m tall]: the simple copy, if it has one.
func outline(path: String) -> Array:
	if not _outlines.has(path):
		var tree := spawn_sized(path, 1.0)
		var mi: MeshInstance3D = tree.find_child("far", true, false)
		if mi == null:
			mi = tree.find_children("*", "MeshInstance3D", true, false)[0]
		var at := mi.transform
		var up := mi.get_parent()
		while up is Node3D:
			at = up.transform * at
			up = up.get_parent()
		_outlines[path] = [mi.mesh, at]
		tree.free()
	return _outlines[path]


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
			# Say how the corners' surface numbers are stored, or they'd be read as bytes.
			m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, part, [], {}, mesh.surface_get_format(s) & (Mesh.ARRAY_FORMAT_CUSTOM_MASK << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT))
			m.surface_set_material(m.get_surface_count() - 1, mesh.surface_get_material(s))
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
