extends Node3D
## Enemy projectile: tracer round (straight) or boulder (lobbed, splash damage). Dodge it or dash through it.

const LOB_GRAVITY := 20.0

var velocity := Vector3.ZERO
var gravity := 0.0
var damage := 10.0
var radius := 0.25
var splash := 0.0
var color := Color(1.0, 0.62, 0.25)
var target = null
var life := 4.0


func _ready() -> void:
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_ON
	reset_physics_interpolation.call_deferred()
	var mi := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = radius
	sm.height = radius * 2.0
	sm.radial_segments = 8
	sm.rings = 4
	mi.mesh = sm
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	if splash <= 0.0:
		m.emission_enabled = true
		m.emission = color
		m.emission_energy_multiplier = 2.0
	mi.material_override = m
	add_child(mi)
	if splash <= 0.0 and velocity.length() > 0.1:  # drawn out into a streak along its path
		mi.basis = Basis.looking_at(velocity, Vector3.RIGHT if absf(velocity.normalized().y) > 0.99 else Vector3.UP).scaled_local(Vector3(0.4, 0.4, 2.4))


func _physics_process(delta: float) -> void:
	velocity.y -= gravity * delta
	var from := global_position
	global_position += velocity * delta
	# Scenery and walls you build stop shots.
	var r := get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(from, global_position, 1 | 16))
	if not r.is_empty():
		global_position = r["position"]
		if r["collider"].has_method("take_damage"):
			r["collider"].take_damage(damage)
		else:
			_splash()  # a wall you built shields you from this; a rock or the ground does not
		_pop()
		return
	life -= delta

	if target and is_instance_valid(target) and not target.dead:
		var chest: Vector3 = target.global_position + Vector3(0, 0.9, 0)
		if global_position.distance_to(chest) < radius + 0.6:
			target.take_damage(damage, global_position)
			_pop()
			return

	var scene := get_tree().current_scene
	var ground := -100.0
	if scene and "island" in scene and scene.island:
		ground = scene.island.height_at(global_position.x, global_position.z)
	if global_position.y < ground or life <= 0.0:
		_splash()
		_pop()


func _splash() -> void:
	if splash > 0.0 and target and is_instance_valid(target) and not target.dead:
		if target.global_position.distance_to(global_position) < splash:
			target.take_damage(damage, global_position)


func _pop() -> void:
	Fx.burst(global_position, color, 16 if splash > 0.0 else 8, 6.0, 0.15 if splash > 0.0 else 0.08)
	if splash > 0.0:
		Fx.ring(global_position, splash, Color(0.8, 0.7, 0.5, 0.7))
		Fx.shake(0.4)
	queue_free()
