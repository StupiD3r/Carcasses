extends Node3D
## A thrown grenade: bounces, then explodes.

const FUSE := 1.7
const RADIUS := 6.5
const GRAVITY := 18.0

var velocity := Vector3.ZERO
var fuse := FUSE
var spin := Vector3(7, 3, 5)


func _ready() -> void:
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_ON
	reset_physics_interpolation.call_deferred()
	var m := Models.spawn("res://assets/guns/grenade.glb")
	m.scale = Vector3.ONE * 2.2  # easier to follow in the air
	add_child(m)


func _physics_process(delta: float) -> void:
	fuse -= delta
	if fuse <= 0.0:
		explode()
		return
	velocity.y -= GRAVITY * delta
	var to := global_position + velocity * delta
	var q := PhysicsRayQueryParameters3D.create(global_position, to + velocity.normalized() * 0.08, 1 | 4 | 16)  # world, enemies, buildings
	var r := get_world_3d().direct_space_state.intersect_ray(q)
	if r.is_empty():
		global_position = to
	else:
		var n: Vector3 = r["normal"]
		if n == Vector3.ZERO:
			n = Vector3.UP
		global_position = r["position"] + n * 0.08
		velocity = velocity.bounce(n) * 0.42
		spin *= 0.6
	rotation += spin * delta


func explode() -> void:
	var at := global_position + Vector3(0, 0.3, 0)
	Game.noise(global_position, 80.0, false)  # a way to draw them off
	var p = get_tree().get_first_node_in_group("player")
	Fx.ring(at, RADIUS, Color(1.0, 0.6, 0.2, 0.9))
	Fx.burst(at, Color(1.0, 0.6, 0.15), 40, 15.0, 0.2)
	Fx.burst(at, Color(0.25, 0.24, 0.23), 26, 8.0, 0.3)
	Fx.flash_light(at, Color(1.0, 0.7, 0.35), 14.0)
	var dmg := 55.0 * (1.0 + Game.day * 0.3) * Game.damage_mult()
	for e in get_tree().get_nodes_in_group("enemy"):
		if not is_instance_valid(e) or e.hp <= 0.0:
			continue
		var away: Vector3 = e.global_position + Vector3(0, e.height * 0.5, 0) - at
		var d: float = maxf(away.length() - e.radius, 0.0)
		if d > RADIUS:
			continue
		var push := Vector3(away.x, 0, away.z).normalized()
		# Not passed as a frontal hit, so shields don't stop it.
		e.take_damage(dmg * (1.0 - d / RADIUS * 0.6), Vector3.ZERO, false)
		Game.on_enemy_hit(e, dmg, 0.5)
		if is_instance_valid(e) and e.hp > 0.0 and not e.is_boss():
			e.launch(push * 11.0 + Vector3(0, 6.0, 0))
	if p:
		var d: float = p.global_position.distance_to(global_position)
		Fx.sound("explosion", -clampf(d * 0.35, 0.0, 18.0), randf_range(0.92, 1.05))
		Fx.shake(clampf(1.3 - d / 16.0, 0.2, 1.0))
		if d < 3.2:
			p.take_damage(24.0 * (1.0 - d / 4.0), global_position)
	queue_free()
