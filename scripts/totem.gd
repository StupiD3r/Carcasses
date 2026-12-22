extends StaticBody3D
## Challenge totem: activate to unleash a burst of enemies (with elites) around it.
## Kill them all for a free power-up and a gold shower.

const Pickup = preload("res://scripts/pickup.gd")

var state := "idle"   # idle | active | done
var spawned: Array = []
var to_spawn := 0
var spawn_timer := 0.0
var gem: MeshInstance3D
var gem_mat: StandardMaterial3D


func _ready() -> void:
	add_to_group("totem")
	var pillar := Models.spawn_sized("res://assets/island/totem.glb", 3.0)
	add_child(pillar)

	gem = MeshInstance3D.new()
	var gm := SphereMesh.new()
	gm.radius = 0.35
	gm.height = 0.7
	gm.radial_segments = 4
	gm.rings = 2
	gem.mesh = gm
	gem_mat = StandardMaterial3D.new()
	gem_mat.albedo_color = Color(0.8, 0.4, 1.0)
	gem_mat.emission_enabled = true
	gem_mat.emission = Color(0.7, 0.3, 1.0)
	gem_mat.emission_energy_multiplier = 1.2
	gem.material_override = gem_mat
	gem.position.y = 3.6
	add_child(gem)

	var light := OmniLight3D.new()
	light.light_color = Color(0.7, 0.4, 1.0)
	light.light_energy = 1.5
	light.omni_range = 6.0
	light.position.y = 3.6
	add_child(light)

	var col := CollisionShape3D.new()
	var shape := CylinderShape3D.new()
	shape.radius = 0.7
	shape.height = 3.4
	col.shape = shape
	col.position.y = 1.7
	add_child(col)


func get_prompt() -> String:
	match state:
		"idle": return "[E] Activate challenge totem  (fight a wave for a power-up)"
		"active": return "Challenge: %d enemies left" % remaining()
	return ""


func interact(_player: Node) -> void:
	if state != "idle":
		return
	state = "active"
	to_spawn = 10 + Game.day * 4
	spawn_timer = 0.0
	gem_mat.emission = Color(1, 0.2, 0.2)
	Game.say("CHALLENGE STARTED! Kill %d enemies." % to_spawn, Color(0.9, 0.5, 1.0))
	Fx.ring(global_position, 15.0, Color(0.8, 0.3, 1.0, 0.8))
	Fx.shake(0.6)


func remaining() -> int:
	var alive := 0
	for e in spawned:
		if is_instance_valid(e) and e.hp > 0.0:
			alive += 1
	return alive + to_spawn


func _physics_process(delta: float) -> void:
	gem.rotation.y += delta * (5.0 if state == "active" else 1.0)
	gem.position.y = 3.6 + sin(Time.get_ticks_msec() * 0.003) * 0.15
	if state != "active":
		return
	var main := get_tree().current_scene
	spawn_timer -= delta
	if to_spawn > 0 and spawn_timer <= 0.0:
		spawn_timer = 0.6
		var n := mini(3, to_spawn)
		for i in n:
			var ang := randf() * TAU
			var r := randf_range(7.0, 13.0)
			var p := global_position + Vector3(cos(ang) * r, 0, sin(ang) * r)
			p.y = main.island.height_at(p.x, p.z)
			if p.y < 0.3:
				p = global_position + Vector3(randf_range(-2, 2), 0.5, randf_range(-2, 2))
			Fx.burst(p + Vector3(0, 0.5, 0), Color(0.7, 0.3, 1.0), 10, 5.0, 0.12)
			var e = main._spawn_at(main._pick_type(), p, randf() < 0.25)
			if e:
				spawned.append(e)
		to_spawn -= n
	if to_spawn <= 0 and remaining() == 0:
		_complete()


func _complete() -> void:
	state = "done"
	gem_mat.emission = Color(0.3, 1.0, 0.4)
	gem_mat.albedo_color = Color(0.4, 1.0, 0.5)
	Game.say("CHALLENGE COMPLETE!", Color(0.5, 1.0, 0.6))
	Game.add_powerup(Game.roll_powerup())
	Pickup.drop(get_tree().current_scene, global_position + Vector3(0, 3, 0), 10 + Game.day * 8, 25)
	Fx.ring(global_position, 8.0, Color(0.4, 1.0, 0.5, 0.8))
	Fx.burst(global_position + Vector3(0, 3, 0), Color(0.5, 1.0, 0.6), 40, 10.0, 0.15)
	Fx.hitstop(0.1)
