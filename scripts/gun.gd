extends Node3D
## The gun in the player's hands: firing, aiming, recoil, reloading and how it all looks.
## Lives under the camera. Each gun's numbers are in item_data.gd under "gun".

const RANGE := 150.0
const HEAD := 0.64           # part of an enemy's height above which a hit is a headshot
const DRAW_TIME := 0.35
const MASK := 1 | 4 | 16  # world, enemies

var player
var item = null              # the gun item being held, or null
var stats := {}
var aiming := false
var aim := 0.0               # 0 = hip, 1 = on the sights
var reload_t := -1.0         # seconds into the reload, or -1
var bloom := 0.0
var hit_t := 0.0             # hit marker time left
var hit_head := false

var _cd := 0.0
var _draw_t := 0.0
var _kick := 0.0             # how far the gun is pushed back, 0..1
var _pitch_todo := 0.0       # camera recoil still to apply
var _pitch_back := 0.0       # camera recoil to give back
var _slide := 0.0
var _cues := []              # reload sounds still to play
var _wall := 0.0
var _root: Node3D
var _mag: Node3D
var _slide_node: Node3D
var _arm_l: Node3D
var _flash: Node3D
var _light: OmniLight3D
var _flash_t := 0.0


func hold(new_item) -> void:
	if new_item == item:
		return
	item = new_item
	reload_t = -1.0
	aiming = false
	aim = 0.0
	bloom = 0.0
	if _root:
		_root.queue_free()
		_root = null
	if item == null:
		return
	stats = item.def()["gun"]
	_draw_t = DRAW_TIME
	_cd = 0.0
	_build()


func _build() -> void:
	_root = Node3D.new()
	add_child(_root)
	var body := Models.spawn(item.def()["model"])
	_root.add_child(body)
	_mag = body.find_child("mag", true, false)
	_slide_node = body.find_child("slide", true, false)
	var arms := Models.spawn(stats["arms"])
	_root.add_child(arms)
	_arm_l = arms.find_child("arm_l", true, false)
	tint_sleeves(arms)
	for mi in _root.find_children("*", "MeshInstance3D", true, false):
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	# Muzzle flash: a small glowing star and a light, shown for a moment per shot.
	_flash = Node3D.new()
	_flash.position = stats["muzzle"]
	_flash.visible = false
	_root.add_child(_flash)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.albedo_color = Color(1.0, 0.8, 0.4)
	m.emission_enabled = true
	m.emission = Color(1.0, 0.65, 0.2)
	m.emission_energy_multiplier = 3.0
	for i in 4:
		var mi := MeshInstance3D.new()
		var prism := PrismMesh.new()
		prism.size = Vector3(0.05, 0.24 if i == 0 else 0.15, 0.02)
		mi.mesh = prism
		mi.material_override = m
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		if i == 0:
			mi.rotation.x = -PI / 2
			mi.position.z = -0.12
		else:
			mi.rotation.z = TAU * i / 3.0
			mi.position = Vector3(-sin(TAU * i / 3.0), cos(TAU * i / 3.0), 0) * 0.07
		_flash.add_child(mi)
	_light = OmniLight3D.new()
	_light.light_color = Color(1.0, 0.75, 0.4)
	_light.light_energy = 0.8
	_light.omni_range = 7.0
	_flash.add_child(_light)
	_pose(0.0)


func tint_sleeves(arms: Node) -> void:
	var sleeve: Color = Game.CLASSES[Game.player_class]["sleeve"]
	for mi in arms.find_children("*", "MeshInstance3D", true, false):
		for i in mi.mesh.get_surface_count():
			var m = mi.mesh.surface_get_material(i)
			if m and m.resource_name == "sleeve":
				var mine = m.duplicate()
				mine.albedo_color = sleeve
				mi.set_surface_override_material(i, mine)


# --- Firing ----------------------------------------------------------------

## Called by the player every physics frame.
func tick(delta: float, controls: bool) -> void:
	hit_t -= delta
	bloom = move_toward(bloom, 0.0, delta * 0.07)
	if item == null:
		return
	_draw_t = maxf(_draw_t - delta, 0.0)
	_cd = maxf(_cd - delta, -delta)
	aiming = controls and Input.is_action_pressed("aim") and reload_t < 0.0 and player.dash_time <= 0.0
	if reload_t >= 0.0:
		_tick_reload(delta)
		return
	if not controls or _draw_t > 0.0:
		return
	if Input.is_action_just_pressed("reload"):
		start_reload()
		return
	var pulled := Input.is_action_just_pressed("attack")
	if item.rounds <= 0:
		if pulled:
			Fx.sound("dry", -6.0)
			start_reload()
		return
	if (pulled or (stats["auto"] and Input.is_action_pressed("attack"))) and _cd <= 0.0:
		_cd += 1.0 / (stats["rate"] * Game.attack_speed_mult())
		fire()


func spread() -> float:
	var moving: float = minf(Vector2(player.velocity.x, player.velocity.z).length() / 10.0, 1.0)
	var hip: float = stats["spread"] * (1.0 + 0.6 * moving) + bloom
	return lerpf(hip, stats["aim_spread"] + bloom * 0.25, aim)


func fire() -> void:
	item.rounds -= 1
	Game.noise(player.global_position, stats["noise"])
	var cam: Camera3D = player.cam
	var basis := cam.global_transform.basis
	var s := spread() * sqrt(randf())
	var a := randf() * TAU
	var dir := (-basis.z + basis.x * cos(a) * s + basis.y * sin(a) * s).normalized()
	var muzzle := _root.to_global(stats["muzzle"])
	Fx.tracer(muzzle, _trace(cam.global_position, dir))

	Fx.sound(stats["sound"], -4.0, randf_range(0.95, 1.05))
	Fx.shake(stats["kick"] * 9.0)
	bloom = minf(bloom + stats["bloom"], 0.06)
	_kick = 1.0
	_slide = 1.0
	var up: float = stats["kick"] * lerpf(1.0, 0.65, aim)
	_pitch_todo += up
	_pitch_back += up * 0.6
	player.rotation.y += randf_range(-0.35, 0.35) * up
	_flash_t = 0.045
	_flash.rotation.z = randf() * TAU
	Fx.burst(_root.to_global(Vector3(0.03, 0.05, -0.08)), Color(0.85, 0.65, 0.25), 1, 2.5, 0.014)


## Follow the bullet, hurting what it meets. Returns where it stopped.
func _trace(from: Vector3, dir: Vector3) -> Vector3:
	var space: PhysicsDirectSpaceState3D = player.get_world_3d().direct_space_state
	var skip: Array[RID] = [player.get_rid()]
	var pierce := Game.stacks("pierce")
	var to := from + dir * RANGE
	while true:
		var q := PhysicsRayQueryParameters3D.create(from, to, MASK, skip)
		var r := space.intersect_ray(q)
		if r.is_empty():
			return to
		var e = r["collider"]
		if not e.is_in_group("enemy"):
			Fx.burst(r["position"], Color(0.7, 0.62, 0.5), 4, 2.5, 0.05)
			return r["position"]
		skip.append(r["rid"])
		if e.hp > 0.0:
			_hit(e, r["position"], dir)
			if pierce <= 0:
				return r["position"]
			pierce -= 1
	return to


func _hit(e, at: Vector3, dir: Vector3) -> void:
	var head: bool = at.y > e.global_position.y + e.height * HEAD
	var crit := randf() < Game.crit_chance()
	var dmg: float = stats["damage"] * Game.damage_mult() * Game.combo_damage_mult()
	dmg *= 1.0 + (1.0 if head else 0.0) + (1.0 if crit else 0.0)
	var knock: Vector3 = e.knock
	e.take_damage(dmg, dir, head or crit)
	Game.on_enemy_hit(e, dmg, 0.35)
	if is_instance_valid(e):
		# A stream of bullets should slow enemies, not pin them in place.
		e.knock = knock.lerp(e.knock, 0.25)
	player.heal(Game.lifesteal() * 0.25)
	hit_t = 0.14
	hit_head = head
	Fx.sound("headshot" if head else "hit", -10.0, randf_range(0.95, 1.08))


# --- Reloading -------------------------------------------------------------

func reload_time() -> float:
	return stats["reload"] / Game.attack_speed_mult()


func start_reload() -> void:
	if item == null or reload_t >= 0.0 or item.rounds >= stats["mag"]:
		return
	if Game.count(stats["ammo"]) <= 0:
		Game.say("No %s. Craft some with TAB." % Game.item_name(stats["ammo"]), Color(1, 0.6, 0.5))
		return
	reload_t = 0.0
	_cues = [[0.18, "mag_out"], [0.58, "mag_in"], [0.82, "bolt"]]


func _tick_reload(delta: float) -> void:
	reload_t += delta
	var p := reload_t / reload_time()
	while not _cues.is_empty() and p >= _cues[0][0]:
		Fx.sound(_cues.pop_front()[1], -6.0)
	if p < 1.0:
		return
	reload_t = -1.0
	var n := mini(stats["mag"] - item.rounds, Game.count(stats["ammo"]))
	if n > 0 and Game.spend({stats["ammo"]: n}):
		item.rounds += n


# --- Look ------------------------------------------------------------------

func _process(delta: float) -> void:
	if item == null or _root == null:
		return
	# Camera recoil: snaps up, then settles most of the way back.
	var up := _pitch_todo * minf(delta * 28.0, 1.0)
	_pitch_todo -= up
	var down := 0.0
	if _pitch_todo < 0.002:
		down = _pitch_back * minf(delta * 7.0, 1.0)
		_pitch_back -= down
	player.cam.rotation.x = clampf(player.cam.rotation.x + up - down, -1.5, 1.5)

	aim = move_toward(aim, 1.0 if aiming else 0.0, delta * 6.5)
	_kick = move_toward(_kick, 0.0, delta * 9.0)
	_slide = move_toward(_slide, 0.0, delta * 14.0)
	_flash_t -= delta
	_flash.visible = _flash_t > 0.0
	_pose(delta)


func _pose(delta: float) -> void:
	var k := smoothstep(0.0, 1.0, aim)
	var sight := Vector3(0, -stats["sight"], stats["aim_z"])
	var pos: Vector3 = (stats["hip"] as Vector3).lerp(sight, k)
	var rot := Vector3(0, 0.04, 0).lerp(Vector3.ZERO, k)

	# Walking bob, much smaller on the sights.
	var flat := Vector2(player.velocity.x, player.velocity.z).length()
	var amount: float = minf(flat / 6.5, 1.5) * lerpf(1.0, 0.12, k)
	pos += Vector3(cos(player.bob_time) * 0.010, -absf(sin(player.bob_time)) * 0.012, 0) * amount

	# Recoil.
	pos.z += _kick * 0.035
	rot.x += _kick * stats["kick"] * lerpf(2.2, 0.35, k)

	# Raise when drawn, tuck in against walls so the barrel doesn't poke through.
	var d := _draw_t / DRAW_TIME
	pos.y -= d * d * 0.25
	rot.x -= d * d * 0.7
	var near := 0.0
	if player.ray.is_colliding():
		near = clampf(1.3 - player.ray.get_collision_point().distance_to(player.cam.global_position), 0.0, 0.6) / 0.6
	_wall = move_toward(_wall, near, delta * 5.0)
	pos += Vector3(0, -0.05, 0.12) * _wall * (1.0 - k)
	rot.x += _wall * 0.55 * (1.0 - k)

	# Reload: tip the gun, drop the magazine, bring in a new one, rack it.
	var pull := 0.0
	if reload_t >= 0.0:
		var p := reload_t / reload_time()
		var tip := smoothstep(0.0, 0.16, p) * (1.0 - smoothstep(0.84, 1.0, p))
		rot += Vector3(0.22, 0.12, -0.42) * tip
		pos += Vector3(-0.03, 0.02, 0.0) * tip
		pull = smoothstep(0.16, 0.36, p) * (1.0 - smoothstep(0.42, 0.60, p))
		_slide = maxf(_slide, smoothstep(0.76, 0.82, p) * (1.0 - smoothstep(0.86, 0.90, p)))
		pos.z += 0.02 * smoothstep(0.76, 0.82, p) * (1.0 - smoothstep(0.86, 0.92, p))
	_root.position = pos
	_root.rotation = rot
	if _mag:
		_mag.position = Vector3(0, -0.34, 0.06) * pull
	if _arm_l:
		# The left hand goes with the magazine.
		var reach := 0.0
		if reload_t >= 0.0:
			var p := reload_t / reload_time()
			reach = smoothstep(0.05, 0.16, p) * (1.0 - smoothstep(0.62, 0.74, p))
		_arm_l.position = (stats["to_mag"] as Vector3) * reach + Vector3(0, -0.34, 0.06) * pull
	if _slide_node:
		_slide_node.position.z = _slide * 0.032
