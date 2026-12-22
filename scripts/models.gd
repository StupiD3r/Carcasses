extends Node
## Loads and sizes the 3D models, and helps drive their animations. Autoloaded as "Models".

const LOOPING := ["idle", "walk", "sprint", "fall", "holding-right", "holding-both"]

var _scenes := {}
var _heights := {}


func spawn(path: String) -> Node3D:
	if not _scenes.has(path):
		_scenes[path] = load(path)
	var node: Node3D = _scenes[path].instantiate()
	if path.contains("/characters/") or path.contains("/enemies/") or path.contains("/items/") or path.contains("/structures/") or path.contains("/island/"):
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
