extends Node3D
## The gun in the player's hands: firing, aiming, recoil, reloading and how it all looks.
## Lives under the camera. Each gun's numbers are in item_data.gd under "gun".

const Arm = preload("res://scripts/arm.gd")
const RANGE := 150.0
const LONG_MAG := 1.42       # how much longer an extended magazine is
const CAN_LENGTH := 0.19     # how far a suppressor sticks out
const DRAW_TIME := 0.35
const MASK := 1 | 4 | 16  # world, enemies

var player
var item = null              # the gun item being held, or null
var stats := {}
var tilt := 0.0             # how far the view rolls with a reload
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
var _arm_l: Arm
var _arm_r: Arm
var _mag_top := Vector3.ZERO  # where the magazine meets the gun
var _dry := false            # reloading from empty, so it needs racking too
var _flash: Node3D
var _light: OmniLight3D
var _flash_t := 0.0
var _parts := {}             # what was fitted when it was last put together


func hold(new_item) -> void:
	if new_item == item and (item == null or item.parts == _parts):
		return
	item = new_item
	reload_t = -1.0
	tilt = 0.0
	aiming = false
	aim = 0.0
	bloom = 0.0
	if _root:
		_root.queue_free()
		_root = null
	if item == null:
		return
	stats = item.gun()
	_parts = item.parts.duplicate()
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
	_arm_l = Arm.new(arms.find_child("arm_l", true, false))
	_arm_r = Arm.new(arms.find_child("arm_r", true, false))
	if _mag is MeshInstance3D:
		var box: AABB = _mag.get_aabb()
		_mag_top = Vector3(0, box.end.y, box.get_center().z)
	tint_sleeves(arms)
	_fit_parts(body)
	for mi in _root.find_children("*", "MeshInstance3D", true, false):
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	# Muzzle flash: a small glowing star and a light, shown for a moment per shot.
	_flash = Node3D.new()
	_flash.position = _muzzle()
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
	if _parts.has("muzzle"):
		_flash.scale = Vector3.ONE * 0.35
		_light.light_energy = 0.15
	_flash.add_child(_light)
	_pose(0.0)


## Show the attachments on it.
func _fit_parts(body: Node3D) -> void:
	if _parts.has("mag") and _mag is MeshInstance3D:
		# Longer from where it meets the gun. It goes in a holder, as reloading moves _mag about.
		var holder := Node3D.new()
		body.add_child(holder)
		_mag.reparent(holder, false)
		var stretch := Basis.from_scale(Vector3(1, LONG_MAG, 1))
		_mag.transform = Transform3D(stretch, _mag_top - stretch * _mag_top)
		_mag = holder
	if _parts.has("muzzle"):
		var can := Models.spawn(item.Data.DEFS[_parts["muzzle"]]["model"])
		can.position = stats["muzzle"]
		body.add_child(can)
	if _parts.has("sight"):
		if stats.has("scope_clears"):
			var frame := body.find_child("body", true, false) as MeshInstance3D
			var region: AABB = stats["scope_clears"]
			frame.mesh = Models.take_apart(frame.mesh, func(box: AABB) -> int: return int(region.encloses(box)))[0]
		var scope := Models.spawn(item.Data.DEFS[_parts["sight"]]["model"])
		scope.position = stats["scope_at"]
		body.add_child(scope)


## The very end of the barrel, or of the suppressor on it.
func _muzzle() -> Vector3:
	return stats["muzzle"] - Vector3(0, 0, CAN_LENGTH if _parts.has("muzzle") else 0.0)


## Looking through a scope, when the gun itself is out of the way.
func scoped() -> bool:
	return item != null and stats.has("zoom") and aim > 0.85


func aim_fov() -> float:
	return stats.get("zoom", 56.0)


func tint_sleeves(arms: Node) -> void:
	var sleeve: Color = Game.CLASSES[Game.player_class]["sleeve"]
	for mi in arms.find_children("*", "MeshInstance3D", true, false):
		for i in mi.mesh.get_surface_count():
			var m = mi.mesh.surface_get_material(i)
			if m and m.resource_name == "sleeve":
				var mine = m.duplicate()
				Models.tint(mine, sleeve)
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
	Fx.tracer(_root.to_global(_muzzle()), _trace(cam.global_position, dir))

	if _parts.has("muzzle"):
		Fx.sound(stats["sound"], -15.0, randf_range(1.35, 1.45))
	else:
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
	var head: bool = e.is_headshot(at, dir)
	var crit := randf() < Game.crit_chance()
	var dmg: float = stats["damage"] * Game.damage_mult() * Game.combo_damage_mult()
	dmg *= (Game.HEADSHOT if head else 1.0) + (1.0 if crit else 0.0)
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
	_dry = item.rounds <= 0
	_cues = [[0.18, "mag_out"], [0.57, "mag_in"]]
	if _dry:
		_cues.append([0.79, "bolt"])


## How far through the motions a reload is. With a round still in the gun there's nothing to rack, so
## changing the magazine gets nearly all the time.
func _stage() -> float:
	var p := reload_t / reload_time()
	return p if _dry else p * 0.72


func _tick_reload(delta: float) -> void:
	reload_t += delta
	var p := reload_t / reload_time()
	while not _cues.is_empty() and _stage() >= _cues[0][0]:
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

	tilt = 0.0
	var fist_l := Transform3D.IDENTITY
	var fist_r := Transform3D.IDENTITY
	if reload_t >= 0.0:
		var move := _pose_reload()
		pos += move[0]
		rot += move[1]
		fist_l = move[2]
		fist_r = move[3]
	else:
		if _mag:
			_mag.transform = Transform3D.IDENTITY
		_arm_l.open_hand(0.0)
		_arm_r.open_hand(0.0)
		_arm_r.open("f0", -0.35 * _slide)  # the trigger finger
	_root.position = pos
	_root.rotation = rot
	# The shoulders stay with you, wherever the gun goes.
	var back := _root.transform.affine_inverse()
	_arm_l.reach(fist_l, back * (stats["hip"] + _arm_l.shoulder))
	_arm_r.reach(fist_r, back * (stats["hip"] + _arm_r.shoulder))
	_root.visible = not scoped()
	if _slide_node:
		# A pistol's slide stays back once it's empty.
		var locked: bool = item.rounds <= 0 and not (reload_t >= 0.0 and _stage() > 0.80)
		_slide_node.position.z = 0.032 if locked else _slide * 0.032


## Up from a to b, then down again from c to d.
func _hump(x: float, a: float, b: float, c: float, d: float) -> float:
	return smoothstep(a, b, x) * (1.0 - smoothstep(c, d, x))


## The shudder after something knocks the gun at a given point in the reload.
func _jolt(p: float, at: float) -> float:
	var t := (p - at) * reload_time()
	return exp(-t * 13.0) * sin(t * 42.0) if t > 0.0 else 0.0


## Roll the gun over, swap the magazine and, if it ran dry, rack it. Places the magazine and fingers,
## and returns how far the whole gun moves and turns, and where the left and right hands go.
func _pose_reload() -> Array:
	var p := _stage()
	var pistol := _slide_node != null
	var done := smoothstep(0.86, 1.0, reload_t / reload_time())
	var rack := _dry and not pistol
	var over := smoothstep(0.0, 0.14, p) * (1.0 - (smoothstep(0.60, 0.70, p) if rack else done))
	var back := smoothstep(0.60, 0.70, p) * (1.0 - done) if rack else 0.0

	# The magazine rocks out and goes down with the hand; a pistol's drops out by itself.
	var off := Vector3.ZERO
	var rock := 0.0
	var hand := Vector3.ZERO
	var reach := _hump(p, 0.04, 0.15, 0.61, 0.70)
	var away := Vector3(-0.10, -0.42, 0.14)
	if p < 0.38:
		if pistol:
			var t := maxf(p - 0.17, 0.0) / 0.21
			off = Vector3(0, -0.75 * t * t, 0.06 * t)
			rock = -0.5 * t * t
			hand = away * smoothstep(0.08, 0.30, p)
		else:
			rock = 0.38 * smoothstep(0.15, 0.21, p)
			off = away * pow(clampf((p - 0.19) / 0.16, 0.0, 1.0), 1.6)
			hand = off
	else:
		# In at an angle, a moment to line it up, then home with a shove.
		var near := Vector3(-0.004, -0.055, 0.006)
		off = away.lerp(near, 1.0 - pow(1.0 - clampf((p - 0.38) / 0.14, 0.0, 1.0), 2.0))
		off = off.lerp(Vector3.ZERO, pow(clampf((p - 0.535) / 0.035, 0.0, 1.0), 2.0))
		rock = (0.0 if pistol else 0.32) * (1.0 - smoothstep(0.50, 0.57, p))
		hand = off
	var swing := Transform3D(Basis(Vector3.RIGHT, rock), _mag_top - Basis(Vector3.RIGHT, rock) * _mag_top)
	if _mag:
		_mag.transform = Transform3D(Basis.IDENTITY, off) * swing
	var palm := Transform3D.IDENTITY if pistol else swing
	var left := Transform3D(Basis.IDENTITY, hand) * Transform3D.IDENTITY.interpolate_with(palm, reach) \
			* Transform3D(Basis.IDENTITY, (stats["to_mag"] as Vector3) * reach)
	# It lets go of the gun, closes on the magazine, and lets go of that once it's home.
	_arm_l.open_hand(0.9 * _hump(p, 0.01, 0.06, 0.12, 0.16) + 0.9 * _hump(p, 0.575, 0.61, 0.66, 0.71), 0.6)

	# The right hand leaves the grip to haul the bolt back and let it fly.
	var haul := _hump(p, 0.735, 0.785, 0.80, 0.825) if rack else 0.0
	var right := Vector3.ZERO
	if rack:
		right = (stats["to_bolt"] as Vector3) * _hump(p, 0.62, 0.72, 0.84, 0.94) + Vector3(0, 0, 0.075) * haul
		_arm_r.open_hand(0.8 * _hump(p, 0.60, 0.65, 0.70, 0.735) + 0.8 * _hump(p, 0.80, 0.825, 0.90, 0.95), 0.6)
	else:
		_arm_r.open_hand(0.0)
	_arm_r.open("f0", 0.7 * _hump(p, 0.0, 0.06, 0.92, 1.0))  # off the trigger while the gun's open

	var shove := _jolt(p, 0.57)
	var clack := _jolt(p, 0.80) if _dry else 0.0
	var tug := _jolt(p, 0.17)
	tilt = 0.022 * over - 0.018 * back + 0.006 * shove
	return [
		Vector3(-0.035, 0.035, 0.01) * over + Vector3(-0.05, 0.03, 0.03) * back
			+ Vector3(0, 0.020 * shove - 0.012 * tug, 0.020 * haul - 0.018 * clack),
		Vector3(0.26, 0.16, -0.46) * over + Vector3(0.12, 0.10, 0.34) * back
			+ Vector3(0.07 * shove - 0.04 * tug + 0.05 * haul - 0.06 * clack, 0, -0.05 * shove),
		left, Transform3D(Basis.IDENTITY, right)]
