extends Node3D
## Gold nugget or field dressing dropped by enemies. Pops out, bounces, then gets pulled into the player.

const GRAVITY := 20.0
const BASE_MAGNET := 9.0

var kind := "gold"   # gold | health
var value := 1
var velocity := Vector3.ZERO
var age := 0.0
var homing := false
var mesh: Node3D
static var glints := {}  # a soft glowing edge per kind, so drops show up in tall grass


func _ready() -> void:
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_ON
	reset_physics_interpolation.call_deferred()
	velocity = Vector3(randf_range(-4, 4), randf_range(5, 8), randf_range(-4, 4))
	mesh = Models.spawn("res://assets/items/drop_%s.glb" % kind)
	mesh.scale = Vector3.ONE * (clampf(1.0 + value * 0.08, 1.0, 2.0) if kind == "gold" else 1.35)
	mesh.rotation = Vector3(0.25, randf() * TAU, 0)
	if not glints.has(kind):
		var m := ShaderMaterial.new()
		m.shader = load("res://shaders/rim.gdshader")
		m.set_shader_parameter("color", Color(1.0, 0.66, 0.2) if kind == "gold" else Color(0.45, 0.9, 0.45))
		m.set_shader_parameter("pulse", 0.35)
		glints[kind] = m
	for part in mesh.find_children("*", "MeshInstance3D", true, false):
		part.material_overlay = glints[kind]
	add_child(mesh)


func _physics_process(delta: float) -> void:
	age += delta
	mesh.rotation.y += delta * 2.0
	var player := get_tree().get_first_node_in_group("player")
	if player == null or player.dead:
		return
	var target: Vector3 = player.global_position + Vector3(0, 1.0, 0)
	var dist := global_position.distance_to(target)
	if not homing and age > 0.35 and dist < BASE_MAGNET * Game.magnet_mult() \
			and (kind != "gold" or Game.has_room("gold", value)):
		homing = true
	if homing:
		var speed := 8.0 + age * 14.0
		global_position = global_position.move_toward(target, speed * delta)
		if global_position.distance_to(target) < 0.6:
			_collect(player)
		return

	velocity.y -= GRAVITY * delta
	global_position += velocity * delta
	var scene := get_tree().current_scene
	if scene and "island" in scene and scene.island:
		var ground: float = maxf(scene.island.height_at(global_position.x, global_position.z), -0.5) + 0.38
		if global_position.y < ground:
			global_position.y = ground
			velocity.y = absf(velocity.y) * 0.35
			velocity.x *= 0.6
			velocity.z *= 0.6
	if age > 40.0:
		queue_free()


func _collect(player: Node) -> void:
	if kind == "gold":
		Game.add_item("gold", value, true)
	else:
		player.heal(value)
		Fx.damage_number(player.global_position + Vector3(0, 2.0, 0) - player.global_transform.basis.z * 1.5, value, Color(0.4, 1.0, 0.5))
	queue_free()


## Spawn gold split into a handful of nuggets, plus an optional field dressing.
static func drop(parent: Node, pos: Vector3, gold: int, health := 0) -> void:
	var script: Script = load("res://scripts/pickup.gd")
	var pieces := clampi(gold, 1, 6)
	var remaining := gold
	for i in pieces:
		var v := remaining / (pieces - i)
		remaining -= v
		if v <= 0:
			continue
		var p: Node3D = script.new()
		p.kind = "gold"
		p.value = v
		parent.add_child(p)
		p.global_position = pos
	if health > 0:
		var h: Node3D = script.new()
		h.kind = "health"
		h.value = health
		parent.add_child(h)
		h.global_position = pos
