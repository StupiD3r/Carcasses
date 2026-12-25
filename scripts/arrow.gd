extends Node3D
## Player arrow. Flies with light gravity, can pierce enemies (Narwhal Horn power-up).

var velocity := Vector3.ZERO
var damage := 10.0
var crit := false
var pierce := 0
var life := 3.0
var hit := {}


func _ready() -> void:
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_ON
	reset_physics_interpolation.call_deferred()
	var model := Models.spawn("res://assets/items/arrow.glb")
	model.scale = Vector3(1.6, 1.6, 1.1)  # a little oversized, to follow it in flight
	add_child(model)
	if crit:
		var m := StandardMaterial3D.new()
		m.albedo_color = Color(1, 0.85, 0.5)
		m.emission_enabled = true
		m.emission = Color(1, 0.7, 0.25)
		(model.find_child("head", true, false) as MeshInstance3D).material_override = m


func _physics_process(delta: float) -> void:
	life -= delta
	if life <= 0.0:
		queue_free()
		return
	# Sub-step so fast arrows don't skip through small enemies.
	var steps := 3
	for i in steps:
		var dt := delta / steps
		velocity.y -= 9.0 * dt
		var from := global_position
		global_position += velocity * dt
		# Scenery and buildings stop it.
		if not get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(from, global_position, 1 | 16)).is_empty():
			Fx.burst(from, Color(0.5, 0.4, 0.28), 5, 2.5, 0.06)
			queue_free()
			return
		if _check_hits():
			return
	if velocity.length() > 0.1:
		look_at(global_position + velocity, Vector3.UP if absf(velocity.normalized().y) < 0.99 else Vector3.RIGHT)
	var scene := get_tree().current_scene
	if scene and "island" in scene and scene.island:
		if global_position.y < scene.island.height_at(global_position.x, global_position.z):
			Fx.burst(global_position, Color(0.7, 0.6, 0.45), 5, 2.5, 0.06)
			queue_free()


func _check_hits() -> bool:
	for e in get_tree().get_nodes_in_group("enemy"):
		if not is_instance_valid(e) or e.hp <= 0.0 or hit.has(e.get_instance_id()):
			continue
		var base: Vector3 = e.global_position
		var flat := Vector2(global_position.x - base.x, global_position.z - base.z)
		if flat.length() > e.radius + 0.3:
			continue
		if global_position.y < base.y - 0.2 or global_position.y > base.y + e.height + 0.2:
			continue
		hit[e.get_instance_id()] = true
		var head: bool = e.is_headshot(global_position, velocity)
		var dmg := damage * (Game.HEADSHOT if head else 1.0)
		e.take_damage(dmg, velocity, crit or head)
		Game.on_enemy_hit(e, dmg)
		if head:
			Fx.sound("headshot", -10.0, randf_range(0.95, 1.08))
		var p := get_tree().get_first_node_in_group("player")
		if p:
			p.heal(Game.lifesteal() * 0.5)
		if crit:
			Fx.hitstop(0.03)
		if pierce <= 0:
			queue_free()
			return true
		pierce -= 1
	return false
