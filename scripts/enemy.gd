extends CharacterBody3D
## Enemy types. The infected, raiders and drones are built by art/build_enemies.py.
##  grunt   - infected: walks at you and hits
##  runner  - sprinter: small, fast, lunges
##  brute   - enforcer with a sledgehammer: big, slow, hits hard
##  bomber  - fuel carrier: rushes you, arms a fuse and explodes (hurts other enemies too)
##  spitter - gunner: keeps its distance and shoots
##  wraith  - shock drone: flies straight at you, ignores terrain
##  knight  - riot trooper: the shield blocks hits from the front; flank it, crit it, or dash behind
##  vampire - stalker: slips behind you in a puff of smoke; its hits heal it
##  boss    - the Titan: telegraphed slams, leaps, throws boulders
##  colossus - armoured charger: charges in a line, stunned if it hits something
##  lich    - the Phantom, a gunship drone: rings of fire, and a siren that calls the infected

const Projectile = preload("res://scripts/projectile.gd")
const Pickup = preload("res://scripts/pickup.gd")
const Motion = preload("res://scripts/motion.gd")
const PoseTweaks = preload("res://scripts/pose_tweaks.gd")
const GRAVITY := 22.0

const DIR := "res://assets/enemies/"  # each model is named after its type
const TYPES := {
	"grunt": {"hp": 1.0, "dmg": 1.0, "speed": 1.0, "scale": 1.0, "gold": 1.0, "color": Color(0.34, 0.07, 0.06), "name": "Infected"},
	"runner": {"hp": 0.5, "dmg": 0.6, "speed": 1.7, "scale": 0.8, "gold": 0.8, "color": Color(0.34, 0.07, 0.06), "name": "Sprinter"},
	"brute": {"hp": 2.8, "dmg": 1.7, "speed": 0.7, "scale": 1.6, "gold": 3.0, "color": Color(0.38, 0.33, 0.28), "name": "Enforcer"},
	"bomber": {"hp": 0.45, "dmg": 2.6, "speed": 1.45, "scale": 0.85, "gold": 1.2, "color": Color(0.75, 0.5, 0.15), "name": "Fuel Carrier"},
	"spitter": {"hp": 0.7, "dmg": 0.8, "speed": 0.95, "scale": 1.0, "gold": 1.5, "color": Color(0.38, 0.33, 0.28), "name": "Gunner"},
	"wraith": {"hp": 0.6, "dmg": 0.8, "speed": 1.3, "scale": 1.0, "gold": 1.3, "color": Color(1.0, 0.72, 0.3), "name": "Shock Drone"},
	"knight": {"hp": 1.8, "dmg": 1.3, "speed": 0.85, "scale": 1.15, "gold": 2.5, "color": Color(0.38, 0.33, 0.28), "name": "Riot Trooper"},
	"vampire": {"hp": 1.0, "dmg": 1.1, "speed": 1.1, "scale": 1.05, "gold": 2.2, "color": Color(0.22, 0.2, 0.2), "name": "Stalker"},
	"boss": {"hp": 16.0, "dmg": 2.2, "speed": 0.9, "scale": 3.2, "gold": 15.0, "color": Color(0.34, 0.07, 0.06), "name": "TITAN"},
	"colossus": {"hp": 18.0, "dmg": 2.0, "speed": 0.8, "scale": 3.0, "gold": 15.0, "color": Color(0.5, 0.42, 0.36), "name": "IRON COLOSSUS"},
	"lich": {"hp": 12.0, "dmg": 1.5, "speed": 1.0, "scale": 2.6, "gold": 15.0, "color": Color(1.0, 0.72, 0.3), "name": "PHANTOM"},
}

static var FLASH_MAT: StandardMaterial3D
static var CRIT_MAT: StandardMaterial3D
static var ELITE_MAT: ShaderMaterial
static var EDGE_MAT: ShaderMaterial
static var DANGER_MAT: StandardMaterial3D
static var BLOCK_MAT: StandardMaterial3D
static var BAR_MAT: ShaderMaterial

var target = null  # the player
var type := "grunt"
var elite := false
var max_hp := 30.0
var hp := 30.0
var damage := 10.0
var speed := 3.8
var gold_drop := 2
var radius := 0.45
var height := 1.7
var attack_cd := 0.0
var shoot_cd := 2.0
var lunge_cd := 0.0
var slam_cd := 3.0
var leap_cd := 6.0
var blink_cd := 4.0
var telegraph := 0.0
var leaping := false
var strafe_dir := 1.0
var knock := Vector3.ZERO
var burn_time := 0.0
var burn_dps := 0.0
var burn_tick := 0.0
var fuse := -1.0
var model: Node3D
var model_scale := Vector3.ONE
var anim := ""
var anim_lock := 0.0
var styles := 0              # ways of moving this kind has, 0 if it only has the clips it came with
var style := 0
var tweaks: PoseTweaks       # head turning and hits, on top of the clips
var tweak_cd := 0.0
var alert := 0.0             # counts down while it howls at the sight of you
var last_push := Vector3.ZERO
var hp_bar: MeshInstance3D
var hover_phase := 0.0
var charge_time := 0.0
var charge_wind := 0.0
var charge_dir := Vector3.ZERO
var charge_hit := false
var stun := 0.0
var summon_cd := 5.0
var burst_cd := 2.5
const STEER_ANGLES := [0.4, 0.8, 1.25, 1.75, 2.3]
var steer_query: PhysicsShapeQueryParameters3D
var steer_angle := 0.0
var steer_side := 1.0
var steer_hold := 0.0   # keeps going round the same side while above zero
var steer_cd := 0.0
var stall_time := 0.0
var closest := 0.0
var route := PackedVector2Array()  # planned way out of a dead end, if any
var route_time := 0.0
var drive := Vector3.ZERO    # own movement, eased so they don't start and stop dead
var strike_t := 0.0          # counts down from the start of a swing to when it lands
var strike_reach := 0.0
var strike_drain := 0.0
var strike_piece = null      # the wall being hit, if it's not the player
var siege := 0.0             # above zero: something you built is in the way, so break it
var running := false
var pace := 0.0
var flinch := 0.0
var bar_time := 0.0
var bar_trail := 1.0
# Survival: they only come for you once they have seen or heard you.
const SIGHT_DAY := 28.0
const SIGHT_NIGHT := 14.0
const MEMORY := 6.0          # seconds they keep after you once you're out of sight
var state := "wander"        # wander | search | chase
var goal := Vector3.INF      # where a wander or a search is heading
# What it says. The infected have a voice; raiders only cry out.
const VOICES := {"grunt": 1.0, "runner": 1.28, "brute": 0.74, "boss": 0.55}  # how high
const GROAN_GAP := 450       # ms between groans, or a crowd is just a din
const SHOUT_GAP := 170       # and between howls or snarls
static var last_groan := 0
static var last_shout := 0
var tone := 1.0              # its own, a little higher or lower than the next one's
var groan_cd := 0.0
var cry_cd := 0.0
var tread := 0.0             # metres since its last footstep
var notice := 0.0            # 0 to 1, then the chase is on
var look_cd := 0.0
var lost := 0.0
var last_seen := Vector3.ZERO
var pause := 0.0
var search_left := 0.0
var give_up := 0.0
const IMPACT := 0.333        # seconds into a melee clip when the blow lands
const BUILD_LAYER := 16


func setup(day: int, kind: String, is_elite: bool = false) -> void:
	type = kind
	elite = is_elite and not kind in BOSSES
	var t: Dictionary = TYPES[type]
	var s: float = t["scale"] * (1.25 if elite else 1.0)
	max_hp = (22.0 + day * 12.0) * t["hp"] * (3.0 if elite else 1.0)
	damage = (8.0 + day * 3.0) * t["dmg"] * (1.3 if elite else 1.0)
	speed = (3.8 + minf(day * 0.25, 2.4)) * t["speed"] * (1.15 if elite else 1.0)
	if Game.survival():  # they shamble, and it's their numbers that grow
		var worse := minf(day - 1, 30.0)
		max_hp = (34.0 + worse * 2.0) * t["hp"]
		damage = (11.0 + worse * 0.4) * t["dmg"]
		speed = (2.3 + worse * 0.02) * t["speed"]
	gold_drop = maxi(1, roundi((1 + day) * t["gold"] * (4.0 if elite else 1.0)))
	hp = max_hp
	radius = 0.42 * s
	height = 1.7 * s
	strafe_dir = 1.0 if randf() < 0.5 else -1.0
	steer_side = strafe_dir
	shoot_cd = randf_range(1.0, 2.5)
	blink_cd = randf_range(3.0, 6.0)
	hover_phase = randf() * TAU
	tone = randf_range(0.9, 1.1)
	groan_cd = randf_range(1.0, 16.0)


const LootContainer = preload("res://scripts/loot_container.gd")
const LOOT_CHANCE := 0.18
const MAX_CORPSES := 16
static var corpses := []
const BOSSES := ["boss", "colossus", "lich"]


func is_boss() -> bool:
	return type in BOSSES


func flying() -> bool:
	return type == "wraith" or type == "lich"


func display_name() -> String:
	return TYPES[type].get("name", type.capitalize())


## Fade the pale outline in as it gets dark; by day enemies need no help.
static func set_darkness(k: float) -> void:
	_init_mats()
	EDGE_MAT.set_shader_parameter("color", Color(0.24, 0.30, 0.38) * k)


static func _init_mats() -> void:
	if FLASH_MAT:
		return
	FLASH_MAT = Models.overlay_mat(Color(1, 1, 1, 0.75), 2.0)
	CRIT_MAT = Models.overlay_mat(Color(1, 0.85, 0.2, 0.8), 2.5)
	ELITE_MAT = ShaderMaterial.new()
	ELITE_MAT.shader = load("res://shaders/rim.gdshader")
	EDGE_MAT = ELITE_MAT.duplicate()  # so dark clothes still read against a dark forest
	EDGE_MAT.set_shader_parameter("pulse", 0.0)
	DANGER_MAT = Models.overlay_mat(Color(1, 0.15, 0.1, 0.6), 2.5)
	BLOCK_MAT = Models.overlay_mat(Color(0.5, 0.7, 1.0, 0.6), 2.0)


static func overlays() -> Array:
	_init_mats()
	return [FLASH_MAT, CRIT_MAT, EDGE_MAT]


func _ready() -> void:
	_init_mats()
	add_to_group("enemy")
	if is_boss():
		add_to_group("boss")
	collision_layer = 4
	floor_max_angle = deg_to_rad(52)
	collision_mask = BUILD_LAYER if flying() else (1 | 4 | BUILD_LAYER)
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_ON
	reset_physics_interpolation.call_deferred()  # once it has been put in place

	var path := DIR + type + ".glb"
	if flying():
		model = Models.spawn(path)  # drones are built to sit mid-way up a 1.7 m frame
		model.scale = Vector3.ONE * (height / 1.7)
	else:
		model = Models.spawn_sized(path, height)
	model.rotation.y = PI  # the models face +Z; Godot's forward is -Z
	model_scale = model.scale
	Models.set_body_height(model, height)
	add_child(model)
	styles = Motion.equip(model, type)
	if styles > 0:
		style = randi() % styles
	if not flying():
		tweaks = PoseTweaks.new()
		model.find_children("*", "Skeleton3D", true, false)[0].add_child(tweaks)
	_base_glow()
	_loop("idle")

	if not is_boss():
		hp_bar = MeshInstance3D.new()
		var bar := QuadMesh.new()
		bar.size = Vector2(1.5, 0.15) if elite else Vector2(1.1, 0.12)
		hp_bar.mesh = bar
		if BAR_MAT == null:
			BAR_MAT = ShaderMaterial.new()
			BAR_MAT.shader = load("res://shaders/hp_bar.gdshader")
			BAR_MAT.render_priority = 10
		hp_bar.material_override = BAR_MAT
		hp_bar.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		hp_bar.set_instance_shader_parameter("elite", 1.0 if elite else 0.0)
		hp_bar.position.y = height * 0.8 if flying() else height + 0.3
		hp_bar.visible = elite
		add_child(hp_bar)

	var col := CollisionShape3D.new()
	var shape := CapsuleShape3D.new()
	# A drone is wide and flat, so it gets a ball around it instead of a standing capsule.
	shape.radius = height * 0.3 if flying() else radius
	shape.height = maxf(0.0 if flying() else height, shape.radius * 2.0)
	col.shape = shape
	col.position.y = height * 0.5
	add_child(col)


# --- Animation -------------------------------------------------------------

func _loop(name: String, spd := 1.0) -> void:
	if anim_lock > 0.0:
		return
	if anim != name:
		anim = name
		var clip := _clip(name)
		var ap := Models.anim_player(model)
		if ap.has_animation(clip):
			ap.play(clip, 0.3 if styles > 0 else 0.22)
			ap.seek(randf() * ap.get_animation(clip).length)  # so a crowd isn't all in step
	Models.anim_player(model).speed_scale = spd  # keeps pace even while a clip carries on


## This one's own version of a clip, if its kind has them.
func _clip(name: String) -> String:
	if styles == 0:
		return name
	match name:
		"idle", "walk", "chase", "alert", "stagger":
			return "m/%s_%d" % [name, style]
		"sprint":
			return "m/run_%d" % style
		"attack-melee-right":
			return "m/attack%d_%d" % [randi() % 3, style]
	return name


## Metres a second the feet cover in the clips that come with the models: [walk, sprint].
const STRIDES := {
	"bomber": [2.15, 5.75], "boss": [1.16, 3.65], "brute": [1.08, 5.17], "colossus": [1.08, 4.06],
	"knight": [1.09, 5.21], "spitter": [1.72, 5.21], "vampire": [2.32, 6.26],
}


## How fast to play a clip for its feet to keep up with the ground.
func _pace_of(name: String, usual: float) -> float:
	if STRIDES.has(type) and styles == 0:
		return STRIDES[type][1 if name == "sprint" else 0]
	return Motion.paces.get("%s/%s" % [type, _clip(name).trim_prefix("m/")], usual)


## The head turns to you once it has noticed something, and blows show. Close by only.
func _tweak(delta: float) -> void:
	if tweaks == null:
		return
	tweak_cd -= delta
	if tweak_cd > 0.0:
		return
	tweak_cd = 0.1
	var near: bool = target != null and is_instance_valid(target) and global_position.distance_to(target.global_position) < 32.0
	tweaks.active = near
	if not near:
		return
	var aware: bool = not Game.survival() or state == "chase" or notice > 0.15
	var to := to_local(target.global_position + Vector3(0, 1.5, 0)) - Vector3(0, height * 0.9, 0)
	var left := atan2(-to.x, -to.z)
	if aware and not target.dead and absf(left) < 2.0:
		tweaks.look = Vector2(clampf(left, -1.0, 1.0), clampf(-atan2(to.y, Vector2(to.x, to.z).length()), -0.45, 0.45))
	else:
		tweaks.look = Vector2.ZERO


func _one_shot(name: String, spd := 1.0) -> void:
	anim = name
	var clip := _clip(name)
	anim_lock = Models.anim_length(model, clip) / spd * 0.8
	Models.anim_player(model).speed_scale = 1.0
	Models.anim_player(model).stop(true)  # so the same clip twice running starts again
	Models.play(model, clip, spd, 0.08)


## Legs that match the ground covered: walk when slow, run when fast.
func _locomotion(delta: float, on_floor: bool) -> void:
	var real := get_real_velocity()
	pace = lerpf(pace, Vector2(real.x, real.z).length(), minf(delta * 10.0, 1.0))
	var n := pace / (height / 1.7)  # as if everyone were the same size
	running = n > (2.0 if running else 2.6)
	if leaping or (not flying() and not on_floor and velocity.y > 2.0):
		_loop("jump")
	elif n < 0.35:
		_loop("idle")
	elif running:
		_loop("sprint", 1.0 if flying() else clampf(n / _pace_of("sprint", 3.9), 0.7, 1.7))
	else:
		# Arms out once it's after you, and a longer stride for anything quicker than a wander.
		var gait := "walk"
		if styles > 0 and (state == "chase" or not Game.survival() or n > (1.2 if anim == "chase" else 1.5)):
			gait = "chase"
		_loop(gait, 1.0 if flying() else clampf(n / _pace_of(gait, 1.5), 0.5, 1.8))
	if on_floor and n > 0.35 and not flying():
		tread += pace * delta
		if tread > height * (0.75 if running else 0.45):
			tread = 0.0
			Fx.at("step_grass", global_position, -7.0, randf_range(0.8, 0.92), 15.0, false)


# --- Voice -----------------------------------------------------------------

func _say(what: String, volume: float, reach: float, must := true) -> bool:
	if flying():
		return false
	if not VOICES.has(type):
		return Fx.at("hurt", _mouth(), volume, tone * 0.9, reach) if what in ["pain", "death"] else false
	if what in ["alert", "snarl"]:
		if Time.get_ticks_msec() - last_shout < SHOUT_GAP:
			return false
		last_shout = Time.get_ticks_msec()
	return Fx.at(what, _mouth(), volume - 3.0, VOICES[type] * tone, reach, must)


func _mouth() -> Vector3:
	return global_position + Vector3(0, height * 0.9, 0)


## A groan now and then, and more often the more it's after you.
func _mutter(delta: float) -> void:
	cry_cd -= delta
	groan_cd -= delta
	if groan_cd > 0.0 or not VOICES.has(type):
		return
	if Time.get_ticks_msec() - last_groan < GROAN_GAP:
		groan_cd = randf_range(0.3, 1.2)
		return
	var after := state == "chase" or not Game.survival()
	groan_cd = randf_range(3.0, 7.0) if after else (randf_range(4.0, 9.0) if state == "search" else randf_range(9.0, 24.0))
	if _say("groan", -3.0 if after else -6.0, 38.0, false):
		last_groan = Time.get_ticks_msec()


## Turn towards a direction at a believable speed instead of snapping round.
func _turn(dir: Vector3, delta: float) -> void:
	var rate := 4.0 if is_boss() else (5.5 if type in ["brute", "knight"] else 9.0)
	var diff := wrapf(atan2(-dir.x, -dir.z) - rotation.y, -PI, PI)
	var step := clampf(diff * minf(delta * 12.0, 1.0), -rate * delta, rate * delta)
	rotation.y += step
	# Lean into turns and speed changes, and rock back when hit.
	flinch = move_toward(flinch, 0.0, delta * 1.6)
	var ahead := drive.dot(-global_transform.basis.z) / maxf(speed, 0.1)
	model.rotation.x = lerpf(model.rotation.x, ahead * 0.07 - flinch, minf(delta * 14.0, 1.0))
	model.rotation.z = lerpf(model.rotation.z, clampf(-step / delta * 0.03, -0.14, 0.14), minf(delta * 8.0, 1.0))


# --- Melee -----------------------------------------------------------------

## Start a swing. It lands a moment later, and only if you are still there.
func _strike(clip: String, reach: float, drain := 0.0) -> void:
	strike_t = IMPACT / 1.25
	strike_reach = reach + 0.45
	strike_drain = drain
	strike_piece = null
	_one_shot(clip, 1.25)
	_say("snarl", -5.0, 30.0)


func _land_strike() -> void:
	if strike_piece != null:
		if is_instance_valid(strike_piece):
			strike_piece.take_damage(damage * (3.0 if is_boss() else (2.0 if type == "brute" else 1.0)))
		strike_piece = null
		return
	if target == null or not is_instance_valid(target) or target.dead:
		return
	var to: Vector3 = target.global_position - global_position
	var level := absf(to.y) < 2.4 if flying() else _target_level()
	to.y = 0.0
	if to.length() < strike_reach and level and _sees_target():
		target.take_damage(damage, global_position)
		hp = minf(hp + damage * strike_drain, max_hp)


## False when something you built stands between you and this enemy.
func _sees_target() -> bool:
	var from := global_position + Vector3(0, minf(height * 0.6, 1.4), 0)
	var q := PhysicsRayQueryParameters3D.create(from, target.global_position + Vector3(0, 1.0, 0), BUILD_LAYER)
	return get_world_3d().direct_space_state.intersect_ray(q).is_empty()


func _piece_ahead(dir: Vector3):
	var space := get_world_3d().direct_space_state
	for y: float in [minf(height * 0.55, 1.2), 0.3]:
		var from: Vector3 = global_position + Vector3(0, y, 0)
		var r := space.intersect_ray(PhysicsRayQueryParameters3D.create(from, from + dir * (radius + 1.1), BUILD_LAYER))
		if not r.is_empty() and r["collider"].has_method("take_damage"):
			return r["collider"]
	return null


func _hit_piece(p) -> void:
	if type == "bomber":
		if fuse < 0.0:
			_arm_fuse()
	elif attack_cd <= 0.0 and strike_t <= 0.0:
		attack_cd = 1.1
		_strike("attack-melee-left" if type == "wraith" else "attack-melee-right", 0.0)
		strike_piece = p


func _arm_fuse() -> void:
	fuse = 0.6
	Models.set_overlay(model, DANGER_MAT)
	create_tween().tween_property(model, "scale", model_scale * 1.4, 0.6)


# --- Behaviour -------------------------------------------------------------

func _physics_process(delta: float) -> void:
	var on_floor := is_on_floor()
	if not flying() and not on_floor:
		velocity.y -= GRAVITY * delta
	stun -= delta
	attack_cd -= delta
	anim_lock -= delta
	_tick_burn(delta)
	if hp <= 0.0:
		return
	_mutter(delta)
	if fuse >= 0.0:
		_tick_fuse(delta)
		if fuse < 0.0:
			return
	shoot_cd -= delta
	lunge_cd -= delta
	slam_cd -= delta
	leap_cd -= delta
	blink_cd -= delta
	siege -= delta
	alert -= delta
	_tweak(delta)
	if strike_t > 0.0:
		strike_t -= delta
		if strike_t <= 0.0 and stun <= 0.0:
			_land_strike()
	if hp_bar and hp_bar.visible:
		bar_time -= delta
		bar_trail = move_toward(maxf(bar_trail, hp / max_hp), hp / max_hp, delta * 0.7)
		hp_bar.set_instance_shader_parameter("trail", bar_trail)
		hp_bar.set_instance_shader_parameter("fade", 1.0 if elite else clampf(bar_time, 0.0, 1.0))
		hp_bar.visible = elite or bar_time > 0.0

	var alive_target: bool = target != null and is_instance_valid(target) and not target.dead
	var hunting := alive_target and _knows(delta)
	if _idling(hunting, on_floor):
		pause -= delta
		return
	var to := Vector3.ZERO
	var dist := INF
	if alive_target:
		to = _goal() - global_position
		to.y = 0
		dist = to.length()
	var dir := to.normalized() if dist > 0.01 and dist != INF else Vector3.ZERO
	var move := Vector3.ZERO

	if stun > 0.0:
		alive_target = false  # stunned: stand still
		_loop("idle")
	if alive_target and not hunting:
		move = _roam(dir, dist, delta)
	elif alive_target:
		match type:
			"colossus":
				move = _colossus_move(dir, dist, on_floor)
			"lich":
				move = _lich_move(dir, dist, delta)
			"spitter":
				move = _spitter_move(dir, dist)
			"boss":
				move = _boss_move(dir, dist, on_floor)
			"bomber":
				if dist < 2.6 and fuse < 0.0:
					_arm_fuse()
				move = dir * speed * (0.4 if fuse >= 0.0 else 1.0)
			"wraith":
				move = _wraith_move(dir, dist, delta)
			"vampire":
				move = _vampire_move(dir, dist)
			_:
				move = _melee_move(dir, dist, on_floor)

	if hunting and stun <= 0.0 and dir != Vector3.ZERO and not leaping and charge_time <= 0.0 and charge_wind <= 0.0 and telegraph <= 0.0:
		if dist < radius + 3.0 and siege < 0.5 and not _sees_target():
			siege = 2.0
		if siege > 0.0 or flying():
			var piece = _piece_ahead(dir)
			if piece:
				_hit_piece(piece)
				move = Vector3.ZERO
	if alert > 0.0:
		move = Vector3.ZERO
	if move != Vector3.ZERO and not flying() and not leaping and charge_time <= 0.0:
		move = _steer(move, dist, delta)  # a Colossus mid-charge is meant to crash into things
	knock = knock.move_toward(Vector3.ZERO, 30.0 * delta)
	if not leaping:
		if strike_t > 0.0:
			move *= 0.35  # plant the feet to swing
		drive = move if charge_time > 0.0 else drive.move_toward(move, speed * (3.0 if is_boss() else 5.0) * delta)
		velocity.x = drive.x + knock.x
		velocity.z = drive.z + knock.z
	if not leaping and charge_time <= 0.0 and stun <= 0.0 and dir != Vector3.ZERO and (hunting or not alive_target or dist > 2.0):
		var face := dir
		if drive.length() > 0.8 and dist > 5.0 and not flying() and not type in ["knight", "spitter"]:
			face = drive.normalized()  # look where you're going, not through the trees at the player
		_turn(face, delta)
	if not flying() and charge_time <= 0.0 and on_floor and is_on_wall() and move != Vector3.ZERO and velocity.y <= 0.0 and (stall_time > 0.7 or _can_hop(move)):
		velocity.y = 7.0

	move_and_slide()

	_locomotion(delta, on_floor)

	if leaping and is_on_floor() and velocity.y <= 0.0:
		leaping = false
		_slam(7.5, 1.0)

	if global_position.y < -30.0:
		queue_free()


## Standing about well away from you: only its senses need to keep working.
func _idling(hunting: bool, on_floor: bool) -> bool:
	return Game.survival() and not hunting and state == "wander" and pause > 0.0 and on_floor and pace < 0.1 and stun <= 0.0 \
			and knock == Vector3.ZERO and drive == Vector3.ZERO and anim_lock <= 0.0 \
			and target != null and is_instance_valid(target) and global_position.distance_to(target.global_position) > 20.0


# --- Senses (Survival) -----------------------------------------------------

func _goal() -> Vector3:
	return target.global_position if not Game.survival() or state == "chase" else goal


## Look around now and then. True while it knows where you are.
func _knows(delta: float) -> bool:
	if not Game.survival():
		return true
	if goal == Vector3.INF:
		goal = global_position
	look_cd -= delta
	if look_cd <= 0.0:
		var step := randf_range(0.2, 0.3)
		look_cd = step
		var clear := _spots()
		if state == "chase":
			if clear > 0.0:
				lost = minf(lost, 0.0)
				last_seen = target.global_position
			else:
				lost += step
				if lost > MEMORY:
					_look_into(last_seen)
		elif clear > 0.0:
			notice += (0.35 + clear * 2.0) * step * (2.0 if state == "search" else 1.0)
			if notice >= 1.0 or global_position.distance_to(target.global_position) < 4.0:
				_start_chase()
		else:
			notice = maxf(notice - step * 0.3, 0.0)
	return state == "chase"


## How plainly it sees you: 0 is not at all, 1 is right in front of it.
func _spots() -> float:
	var to: Vector3 = target.global_position - global_position
	var reach := SIGHT_NIGHT if get_tree().current_scene.is_night else SIGHT_DAY
	if target.sneaking:
		reach *= 0.5
	var d := to.length()
	if d > reach:
		return 0.0
	to.y = 0.0
	if d > (0.9 if target.sneaking else 2.0) and to.normalized().dot(-global_transform.basis.z) < 0.25:
		return 0.0  # behind it, or well off to the side
	var eyes := global_position + Vector3(0, height * 0.9, 0)
	var you: Vector3 = target.global_position + Vector3(0, 0.7 if target.sneaking else 1.4, 0)
	var q := PhysicsRayQueryParameters3D.create(eyes, you, 1 | BUILD_LAYER)
	if not get_world_3d().direct_space_state.intersect_ray(q).is_empty():
		return 0.0
	return 1.0 - d / reach


## Something made a noise. `yours` is false for sounds that don't give you away, like others at a wall.
func hear(at: Vector3, yours := true) -> void:
	if state == "chase":
		if yours:
			lost = minf(lost, 0.0)
			last_seen = at
		return
	var off := global_position.distance_to(at) * 0.12  # the further off, the vaguer
	_look_into(at + Vector3(randf_range(-off, off), 0, randf_range(-off, off)))


func _look_into(at: Vector3) -> void:
	_forget_way()
	state = "search"
	goal = at
	notice = minf(notice, 0.5)
	search_left = randf_range(7.0, 12.0)
	give_up = 12.0 + global_position.distance_to(at) / speed * 2.0


func _start_chase() -> void:
	if state == "chase":
		return
	_forget_way()
	state = "chase"
	notice = 1.0
	lost = 0.0
	last_seen = target.global_position
	if styles > 0 and anim_lock <= 0.0 and stun <= 0.0 and hp == max_hp and global_position.distance_to(target.global_position) > 7.0:
		alert = 0.5  # a moment's howl before it comes for you
		_say("alert", -1.0, 60.0)
		groan_cd = randf_range(2.0, 4.0)
		_one_shot("alert", randf_range(1.0, 1.35))
	Game.noise(global_position, 9.0, false)  # its groan stirs those around it


## Come for the camp itself: it knows you're in there, and keeps at the walls for a good while
## once it has got there.
func besiege() -> void:
	_start_chase()
	lost = -45.0 - global_position.distance_to(target.global_position) / speed


func _forget_way() -> void:
	route = PackedVector2Array()
	stall_time = 0.0
	closest = INF
	siege = 0.0


func _wander_on() -> void:
	_forget_way()
	state = "wander"
	pause = randf_range(3.0, 12.0)
	var island = get_tree().current_scene.island
	for i in 6:
		var at := global_position + Vector3(randf_range(-14, 14), 0, randf_range(-14, 14))
		if island.loaded(at.x, at.z) and island.height_at(at.x, at.z) > 0.8:
			goal = at
			return
	goal = global_position


## Shuffle about, or go and see what that noise was.
func _roam(dir: Vector3, dist: float, delta: float) -> Vector3:
	if state == "search":
		give_up -= delta
		if dist < 2.0:
			search_left -= delta
			rotation.y += delta * 0.9 * strafe_dir  # looking round
		if search_left <= 0.0 or give_up <= 0.0:
			_wander_on()
		return dir * speed * 0.85 if dist >= 2.0 else Vector3.ZERO
	if pause > 0.0:
		pause -= delta
		return Vector3.ZERO
	if dist < 1.2:
		_wander_on()
		return Vector3.ZERO
	return dir * speed * 0.45


## Only hop up things low enough to land on, not against walls and trunks.
func _can_hop(move: Vector3) -> bool:
	var ball := SphereShape3D.new()
	ball.radius = radius * 0.6
	var q := PhysicsShapeQueryParameters3D.new()
	q.shape = ball
	q.collision_mask = 1 | BUILD_LAYER
	q.transform.origin = global_position + Vector3(0, 1.0 + ball.radius, 0)
	q.motion = move.normalized() * (radius + 0.5)
	return get_world_3d().direct_space_state.cast_motion(q)[0] > 0.98


## Turn `move` towards the clearest way around trees, rocks and camps.
func _steer(move: Vector3, dist: float, delta: float) -> Vector3:
	steer_hold -= delta
	var at := _goal()
	var to: Vector3 = at - global_position
	var chasing := move.x * to.x + move.z * to.z > 0.0
	if not chasing:
		route = PackedVector2Array()
	elif not route.is_empty():
		return _follow_route(delta) * move.length()

	if chasing and strike_t <= 0.0 and pace < speed * 0.25 and drive.length() > speed * 0.6:
		steer_hold = maxf(steer_hold, 0.3)  # pushing against something the look-ahead missed

	# Blocked and getting no closer: a dead end, so plan a proper way round.
	if dist < closest - 0.5 or steer_hold <= 0.0 or not chasing:
		closest = dist
		stall_time = 0.0
	stall_time += delta
	if stall_time > 1.2 and siege <= 0.0:
		if Game.survival() and state == "wander":  # not worth going round for
			_wander_on()
			return Vector3.ZERO
		var found = get_tree().current_scene.island.find_route(global_position, at, radius)
		if found != null:  # null: another enemy is planning this frame
			route = found
			route_time = 6.0
			stall_time = 0.0
			closest = dist
			var there := Vector2(at.x, at.z)
			if dist < 21.0 and (route.is_empty() or route[-1].distance_to(there) > 1.5 + radius) \
					and (not Game.survival() or state == "chase") and not get_tree().get_nodes_in_group("building").is_empty():
				siege = 7.0  # no way in: go through the wall
				route = PackedVector2Array()

	steer_cd -= delta
	if steer_cd <= 0.0:
		steer_cd = randf_range(0.10, 0.15)
		steer_angle = _clear_angle(move.normalized(), clampf(dist - radius - 0.4, 0.6, 1.8 + radius * 1.6))
	return move.rotated(Vector3.UP, steer_angle)


func _follow_route(delta: float) -> Vector3:
	var here := Vector2(global_position.x, global_position.z)
	route_time -= delta
	steer_cd -= delta
	if steer_cd <= 0.0:
		steer_cd = randf_range(0.10, 0.15)
		# Cut corners: make for the furthest point with nothing in between.
		for i in range(mini(route.size() - 1, 6), 0, -1):
			var way := route[i] - here
			if _clearance(Vector3(way.x, 0, way.y).normalized(), way.length()) > 0.98:
				route = route.slice(i)
				break
		var to := _goal() - global_position
		to.y = 0.0
		if to.length() < 9.0 and _clearance(to.normalized(), maxf(to.length() - radius - 0.4, 0.1)) > 0.98:
			route_time = 0.0  # nothing in the way any more
	while not route.is_empty() and here.distance_to(route[0]) < 0.6:
		route.remove_at(0)
	# Finished, given up on, or left behind by a leap or a charge.
	if route.is_empty() or route_time <= 0.0 or here.distance_to(route[0]) > 5.0:
		route = PackedVector2Array()
		steer_cd = 0.0
		return _goal().direction_to(global_position) * Vector3(-1, 0, -1)
	var d := (route[0] - here).normalized()
	return Vector3(d.x, 0, d.y)


func _clear_angle(dir: Vector3, look: float) -> float:
	if _clearance(dir, look) > 0.98:
		return 0.0
	# Blocked. Fan out, and once a side is chosen stick with it rather than dithering.
	var best := 0.0
	var best_score := -1.0
	for side: float in [steer_side, -steer_side]:
		for a: float in STEER_ANGLES:
			var free := _clearance(dir.rotated(Vector3.UP, a * side), look)
			var score := free - a * 0.12 - (0.35 if side != steer_side and steer_hold > 0.0 else 0.0)
			if score > best_score:
				best_score = score
				best = a * side
			if free > 0.98:
				break
	if best != 0.0:
		if signf(best) != steer_side:
			steer_side = signf(best)
		steer_hold = maxf(steer_hold, 1.0)
	return best


## How much of the next `look` metres this body could walk, 0 to 1. The ground itself doesn't count.
func _clearance(dir: Vector3, look: float) -> float:
	if steer_query == null:
		var ball := SphereShape3D.new()
		ball.radius = radius * 0.92
		steer_query = PhysicsShapeQueryParameters3D.new()
		steer_query.shape = ball
		steer_query.exclude = [get_tree().get_first_node_in_group("terrain").get_rid()]
	steer_query.collision_mask = 1 if siege > 0.0 else (1 | BUILD_LAYER)
	steer_query.transform.origin = global_position + Vector3(0, radius * 0.92 + 0.3, 0)
	steer_query.motion = dir * look
	return get_world_3d().direct_space_state.cast_motion(steer_query)[0]


func _melee_move(dir: Vector3, dist: float, on_floor: bool) -> Vector3:
	var reach := radius + 1.3
	if type == "runner" and on_floor and lunge_cd <= 0.0 and dist < 6.0 and dist > 2.5:
		lunge_cd = 2.5
		velocity.y = 5.0
		knock = dir * 14.0
	if dist < reach and attack_cd <= 0.0 and _target_level():
		attack_cd = 1.1
		_strike("attack-melee-right", reach)
	return dir * speed if dist > reach * 0.8 else Vector3.ZERO


func _wraith_move(dir: Vector3, dist: float, delta: float) -> Vector3:
	# Fly toward the player's chest, bobbing, ignoring terrain.
	hover_phase += delta * 3.0
	var goal_y: float = target.global_position.y + 0.6 + sin(hover_phase) * 0.4
	var scene := get_tree().current_scene
	if scene and "island" in scene and scene.island:
		goal_y = maxf(goal_y, scene.island.height_at(global_position.x, global_position.z) + 0.6)
	velocity.y = (goal_y - global_position.y) * 3.0
	var reach := radius + 1.2
	if dist < reach and attack_cd <= 0.0 and absf(target.global_position.y + 0.9 - global_position.y - height * 0.5) < 2.0:
		attack_cd = 1.0
		_strike("attack-melee-left", reach)
	return dir * speed if dist > reach * 0.7 else Vector3.ZERO


func _vampire_move(dir: Vector3, dist: float) -> Vector3:
	if blink_cd <= 0.0 and dist > 5.0 and dist < 30.0:
		blink_cd = randf_range(4.5, 6.5)
		var behind: Vector3 = target.global_position + target.global_transform.basis.z * 2.5
		var scene := get_tree().current_scene
		if scene and "island" in scene and scene.island:
			var h: float = scene.island.height_at(behind.x, behind.z)
			if h > 0.0 and scene.island.loaded(behind.x, behind.z) and scene.island.has_room(behind.x, behind.z, radius):
				Fx.burst(global_position + Vector3(0, height * 0.5, 0), Color(0.3, 0.29, 0.28), 22, 4.0, 0.22)
				global_position = Vector3(behind.x, h + 0.3, behind.z)
				Fx.burst(global_position + Vector3(0, height * 0.5, 0), Color(0.3, 0.29, 0.28), 22, 4.0, 0.22)
				reset_physics_interpolation()
				drive = Vector3.ZERO
				rotation.y = target.rotation.y
				attack_cd = 0.45  # brief window to react
				return Vector3.ZERO
	var reach := radius + 1.3
	if dist < reach and attack_cd <= 0.0 and _target_level():
		attack_cd = 1.0
		_strike("attack-melee-right", reach, 0.5)  # drains health
	return dir * speed if dist > reach * 0.8 else Vector3.ZERO


func _colossus_move(dir: Vector3, dist: float, on_floor: bool) -> Vector3:
	var delta := get_physics_process_delta_time()
	# Wind-up, then a straight-line charge. Hitting a wall stuns it.
	if charge_wind > 0.0:
		charge_wind -= delta
		if charge_wind <= 0.0:
			_base_glow()
			charge_time = 1.3
			charge_hit = false
			Fx.shake(0.4)
		return Vector3.ZERO
	if charge_time > 0.0:
		charge_time -= delta
		_loop("sprint", 1.6)
		if not charge_hit and dist < radius + 1.4:
			charge_hit = true
			target.take_damage(damage * 1.5, global_position)
			Fx.hitstop(0.08)
		if charge_time < 1.1 and is_on_wall():
			charge_time = 0.0
			stun = 2.0
			_slam(4.0, 0.5)
			Game.say("The Colossus is STUNNED — hit it!", Color(0.7, 0.85, 1.0))
		if charge_time > 0.0:
			look_at(global_position + charge_dir, Vector3.UP)
			return charge_dir * 20.0
		return Vector3.ZERO
	if telegraph > 0.0:
		telegraph -= delta
		if telegraph <= 0.0:
			_base_glow()
			model.scale = model_scale
			_one_shot("attack-melee-right", 2.0)
			_slam(6.0, 1.0)
		return Vector3.ZERO
	if dist < 5.5 and slam_cd <= 0.0:
		slam_cd = 3.0
		telegraph = 0.7
		Models.set_overlay(model, DANGER_MAT)
		Fx.ring(global_position, 6.0, Color(1, 0.2, 0.1, 0.5))
		return Vector3.ZERO
	if dist > 7.0 and dist < 30.0 and leap_cd <= 0.0 and on_floor:
		leap_cd = 5.0
		charge_wind = 0.7
		charge_dir = dir
		Models.set_overlay(model, DANGER_MAT)
		Game.say("The Colossus lowers its head...", Color(1, 0.5, 0.4))
		return Vector3.ZERO
	return dir * speed if dist > radius + 1.5 else Vector3.ZERO


func _lich_move(dir: Vector3, dist: float, delta: float) -> Vector3:
	hover_phase += delta * 1.5
	var goal_y: float = target.global_position.y + 2.0 + sin(hover_phase) * 0.6
	var scene := get_tree().current_scene
	if scene and "island" in scene and scene.island:
		goal_y = maxf(goal_y, scene.island.height_at(global_position.x, global_position.z) + 1.0)
	velocity.y = (goal_y - global_position.y) * 2.0
	summon_cd -= delta
	burst_cd -= delta
	if summon_cd <= 0.0 and scene:
		summon_cd = 9.0
		Game.say("The Phantom's siren calls the infected!", Color(1, 0.6, 0.4))
		for i in 4:
			var ang := i * TAU / 4.0
			var p := global_position + Vector3(cos(ang) * 4.0, 0, sin(ang) * 4.0)
			p.y = scene.island.height_at(p.x, p.z)
			if p.y > 0.2:
				Fx.burst(p + Vector3(0, 0.5, 0), Color(0.36, 0.3, 0.22), 12, 5.0, 0.1)
				scene._spawn_at("runner", p)
	if burst_cd <= 0.0:
		burst_cd = 3.0
		_one_shot("holding-both-shoot", 1.5)
		var from := global_position + Vector3(0, height * 0.5, 0)
		var drop: float = (target.global_position.y + 1.0 - from.y) / maxf(dist, 1.0)
		var n := 10
		for i in n:
			var ang := i * TAU / n + hover_phase
			var d := Vector3(cos(ang), drop, sin(ang)).normalized()
			_bolt(from, d * 11.0, damage * 0.6, Color(1.0, 0.5, 0.2))
		var aim: Vector3 = (target.global_position + Vector3(0, 1.0, 0) - from).normalized()
		for k in [-0.12, 0.0, 0.12]:
			_bolt(from, aim.rotated(Vector3.UP, k) * 16.0, damage * 0.8, Color(1.0, 0.75, 0.4))
	# Keep a mid-range distance and circle the player.
	if dist > 16.0:
		return dir * speed
	if dist < 9.0:
		return -dir * speed
	return dir.cross(Vector3.UP) * strafe_dir * speed


func _bolt(from: Vector3, vel: Vector3, dmg: float, color: Color) -> void:
	var p := Projectile.new()
	p.velocity = vel
	p.damage = dmg
	p.target = target
	p.color = color
	p.life = 3.5
	get_tree().current_scene.add_child(p)
	p.global_position = from


func _spitter_move(dir: Vector3, dist: float) -> Vector3:
	if shoot_cd <= 0.0 and dist < 28.0:
		shoot_cd = randf_range(2.0, 2.8)
		var from := global_position + Vector3(0, height * 0.65, 0) - global_transform.basis.z * (radius + 0.3)
		var aim: Vector3 = target.global_position + Vector3(0, 1.0, 0) + target.velocity * 0.25
		var p := Projectile.new()
		p.velocity = (aim - from).normalized() * 17.0
		p.damage = damage
		p.target = target
		p.color = Color(1.0, 0.62, 0.25)
		get_tree().current_scene.add_child(p)
		p.global_position = from
		_one_shot("holding-right-shoot", 1.5)
		Fx.at("shot_ak", _mouth(), -1.0, randf_range(0.86, 0.94), 110.0)
	if dist > 15.0:
		return dir * speed
	if dist < 9.0:
		return -dir * speed
	return dir.cross(Vector3.UP) * strafe_dir * speed * 0.6


func _boss_move(dir: Vector3, dist: float, on_floor: bool) -> Vector3:
	if leaping:
		return Vector3.ZERO
	if telegraph > 0.0:
		telegraph -= get_physics_process_delta_time()
		if telegraph <= 0.0:
			_base_glow()
			model.scale = model_scale
			_one_shot("attack-kick-right", 2.0)
			_slam(7.0, 1.0)
		return Vector3.ZERO
	if dist < 6.5 and slam_cd <= 0.0:
		slam_cd = 3.5
		telegraph = 0.75
		Models.set_overlay(model, DANGER_MAT)
		create_tween().tween_property(model, "scale", model_scale * Vector3(1.15, 0.85, 1.15), 0.7)
		Fx.ring(global_position, 7.0, Color(1, 0.2, 0.1, 0.5))
		return Vector3.ZERO
	if dist > 18.0 and leap_cd <= 0.0 and on_floor:
		leap_cd = 7.0
		leaping = true
		var air := 1.3
		velocity = dir * (dist - 3.0) / air
		velocity.y = GRAVITY * air * 0.5
		Game.say("The Titan leaps!", Color(1, 0.4, 0.3))
		return Vector3.ZERO
	if shoot_cd <= 0.0 and dist > 8.0 and dist < 32.0:
		shoot_cd = 3.0
		_one_shot("holding-both-shoot", 1.5)
		var from := global_position + Vector3(0, height + 0.5, 0)
		var aim: Vector3 = target.global_position + target.velocity * 0.8
		var flight := 1.0
		var p := Projectile.new()
		p.velocity = (aim - from) / flight + Vector3(0, 0.5 * Projectile.LOB_GRAVITY * flight, 0)
		p.gravity = Projectile.LOB_GRAVITY
		p.damage = damage * 0.8
		p.target = target
		p.radius = 0.7
		p.color = Color(0.45, 0.4, 0.35)
		p.splash = 3.0
		get_tree().current_scene.add_child(p)
		p.global_position = from
	return dir * speed if dist > radius + 1.5 else Vector3.ZERO


func _slam(range_: float, dmg_mult: float) -> void:
	_smash_pieces(range_ * 0.7, damage * dmg_mult * 2.0)
	Fx.ring(global_position, range_, Color(1, 0.85, 0.6, 0.8))
	Fx.burst(global_position + Vector3(0, 0.3, 0), Color(0.6, 0.5, 0.4), 30, 10.0, 0.3)
	Fx.shake(0.9)
	if target and is_instance_valid(target) and not target.dead:
		var d: float = target.global_position.distance_to(global_position)
		if d < range_ and target.is_on_floor():
			target.take_damage(damage * dmg_mult, global_position)


func _smash_pieces(range_: float, dmg: float) -> void:
	for p in get_tree().get_nodes_in_group("building"):
		if p.global_position.distance_to(global_position) < range_ + 1.2:
			p.take_damage(dmg)


func _target_level() -> bool:
	return absf(target.global_position.y - global_position.y) < height + 1.0


func _tick_fuse(delta: float) -> void:
	fuse -= delta
	if fuse < 0.0:
		hp = 0.0  # dead before the blast, so a carrier it sets off can't set this one off again
		explode(4.5, damage)
		queue_free()


## Blast that hurts the player and other enemies alike.
func explode(radius_: float, dmg: float) -> void:
	var center := global_position + Vector3(0, height * 0.5, 0)
	Fx.at("explosion", center, 0.0, randf_range(1.05, 1.15), 110.0)
	Fx.ring(global_position, radius_, Color(1, 0.55, 0.1, 0.9))
	Fx.burst(center, Color(1, 0.6, 0.1), 30, 11.0, 0.2)
	Fx.burst(center, Color(0.2, 0.2, 0.2), 16, 6.0, 0.3)
	Fx.shake(0.8)
	_smash_pieces(radius_, dmg * 2.0)
	if target and is_instance_valid(target) and not target.dead:
		if target.global_position.distance_to(global_position) < radius_:
			target.take_damage(dmg, global_position)
	for e in get_tree().get_nodes_in_group("enemy"):
		if e != self and is_instance_valid(e) and e.hp > 0.0 and e.global_position.distance_to(global_position) < radius_:
			e.take_damage(dmg * 0.8, e.global_position - global_position, true)


func ignite(dps: float, duration: float) -> void:
	burn_dps = maxf(burn_dps, dps)
	burn_time = maxf(burn_time, duration)


func _tick_burn(delta: float) -> void:
	if burn_time <= 0.0 or hp <= 0.0:
		return
	burn_time -= delta
	burn_tick -= delta
	if burn_tick <= 0.0:
		burn_tick = 0.5
		var head := global_position + Vector3(0, height * 0.6, 0)
		Fx.burst(head, Color(1, 0.45, 0.1), 5, 3.0, 0.1)
		take_damage(burn_dps * 0.5, Vector3.ZERO, false, true)
	if burn_time <= 0.0:
		burn_dps = 0.0


## Knock the enemy into the air (shockwave).
func launch(push: Vector3) -> void:
	velocity.y = push.y
	knock = Vector3(push.x, 0, push.z)


func _base_glow() -> void:
	Models.set_overlay(model, ELITE_MAT if elite else EDGE_MAT)


## Did a shot that met it here, going this way, strike the head? They stoop and sway, so this goes by
## where the head really is. Drones have none, so the top of one counts.
func is_headshot(at: Vector3, dir: Vector3) -> bool:
	var bones: Skeleton3D = tweaks.get_skeleton() if tweaks else null
	var bone := bones.find_bone("head") if bones else -1
	if bone < 0:
		return at.y > global_position.y + height * 0.64
	var pose := bones.global_transform * bones.get_bone_global_pose(bone)
	var size := height / 1.7
	var middle := pose.origin + pose.basis.y.normalized() * 0.11 * size
	dir = dir.normalized()
	var along := maxf((middle - at).dot(dir), 0.0)
	return (at + dir * along).distance_to(middle) < 0.19 * size


func take_damage(amount: float, push: Vector3, crit: bool = false, is_burn: bool = false) -> void:
	if hp <= 0.0:
		return
	# Riot shield: blocks most damage from the front unless it's a crit.
	var blocked := false
	if type == "knight" and not crit and not is_burn and push.length() > 0.01:
		var facing := -global_transform.basis.z
		var incoming := Vector3(push.x, 0, push.z).normalized()
		if incoming.dot(facing) < -0.3:
			amount *= 0.2
			blocked = true
	if stun > 0.0:
		amount *= 1.5
	hp -= amount
	if Game.survival() and push.length() > 0.01 and hp > 0.0 and target and is_instance_valid(target):
		_start_chase()
	push.y = 0
	if push.length() > 0.01:
		last_push = push.normalized()
		if tweaks:
			tweaks.hit(model.global_transform.basis.orthonormalized().inverse() * last_push, 4.5 if not is_boss() else 1.2)
		if styles > 0 and hp > 0.0 and strike_t <= 0.0 and anim_lock <= 0.0 and amount > max_hp * 0.22:
			_one_shot("stagger", 1.2)
		var push_force := 8.0
		match type:
			"brute", "knight": push_force = 3.5
			"boss", "colossus", "lich": push_force = 0.6
			"runner", "wraith": push_force = 12.0
		if elite:
			push_force *= 0.5
		knock = push.normalized() * push_force
		flinch = minf(flinch + push_force * 0.035, 0.32)
	if telegraph <= 0.0 and charge_wind <= 0.0 and fuse < 0.0 and not is_burn:
		Models.set_overlay(model, BLOCK_MAT if blocked else (CRIT_MAT if crit else FLASH_MAT))
		get_tree().create_timer(0.08).timeout.connect(_end_flash)
	if hp_bar:
		hp_bar.visible = true
		bar_time = 6.0
		hp_bar.set_instance_shader_parameter("fill", clampf(hp / max_hp, 0.0, 1.0))
	var head := global_position + Vector3(0, height + 0.4, 0)
	var num_color := Color.WHITE
	if blocked:
		num_color = Color(0.55, 0.7, 1.0)
	elif crit:
		num_color = Color(1, 0.85, 0.2)
	elif is_burn:
		num_color = Color(1, 0.5, 0.15)
	Fx.damage_number(head, amount, num_color, crit)
	if blocked:
		Fx.burst(global_position + Vector3(0, height * 0.6, 0) - global_transform.basis.z * 0.5, Color(0.7, 0.85, 1.0), 8, 5.0, 0.07)
	elif not is_burn:
		Fx.burst(global_position + Vector3(0, height * 0.5, 0), TYPES[type]["color"], 6, 4.0, 0.1)
		if hp > 0.0 and cry_cd <= 0.0:
			cry_cd = 0.5
			_say("pain", -4.0, 35.0)
	if hp <= 0.0:
		_die()


func _die() -> void:
	var center := global_position + Vector3(0, height * 0.5, 0)
	_say("death", -4.0, 40.0)
	Fx.burst(center, TYPES[type]["color"], 40 if is_boss() else 18, 12.0 if is_boss() else 7.0, 0.35 if is_boss() else 0.16)
	var gold := roundi(randi_range(gold_drop, gold_drop + 2) * Game.gold_mult() * Game.combo_gold_mult())
	var health := 0
	if elite or is_boss():
		health = 30
	elif randf() < 0.1:
		health = 8
	var world := get_tree().current_scene if get_tree().current_scene else get_parent()
	if not Game.survival():
		Pickup.drop(world, center, gold, health)
	if is_boss():
		LootContainer.spawn_bag(world, center, "%s's hoard" % display_name(), "boss")
	elif elite:
		LootContainer.spawn_bag(world, center, "Elite's pack", "elite")
	elif randf() < LOOT_CHANCE:
		LootContainer.spawn_bag(world, center, "Loot bag", "bag")
	if elite:
		Game.say("Elite slain!", Color(1, 0.85, 0.3))
	if type == "bomber":
		explode(3.0, damage * 0.6)  # popping a bomber still blows up, but weaker
	Game.on_enemy_killed(self, center)
	_leave_corpse(world)
	queue_free()


func _leave_corpse(world: Node) -> void:
	if type == "bomber":
		return
	var xf := model.global_transform
	remove_child(model)
	world.add_child(model)
	model.global_transform = xf
	Models.set_overlay(model, null)
	if tweaks:
		tweaks.active = false
	var ap := Models.anim_player(model)
	ap.speed_scale = 1.0
	if styles > 0:
		ap.play("m/die_" + _fall_way(), 0.08, randf_range(0.95, 1.15))
	else:
		Models.play(model, "die", 1.0 if type == "brute" or is_boss() else 1.2, 0.08)
	var t := model.create_tween()
	if flying():
		t.tween_interval(1.0)
		t.tween_property(model, "scale", model.scale * 0.01, 0.35)
		t.tween_callback(model.queue_free)
		return
	# Settle onto the slope, lie there a while, then sink into the ground.
	var under := get_world_3d().direct_space_state.intersect_ray(
			PhysicsRayQueryParameters3D.create(xf.origin + Vector3(0, 0.6, 0), xf.origin - Vector3(0, 8, 0), 1 | BUILD_LAYER))
	if not under.is_empty() and under["normal"].y > 0.5:
		var lie := Basis(Quaternion(Vector3.UP, under["normal"])) * Basis(Vector3.UP, xf.basis.get_euler().y)
		t.tween_property(model, "global_transform", Transform3D(lie.scaled_local(model_scale), under["position"]), 0.6)
	corpses = corpses.filter(func(c): return is_instance_valid(c))
	corpses.append(model)
	if corpses.size() > MAX_CORPSES:
		corpses.pop_front().queue_free()
	t.tween_interval(20.0 if Game.survival() else 5.0)
	t.tween_property(model, "position:y", -0.9 * height / 1.7, 2.5).as_relative().set_ease(Tween.EASE_IN)
	t.tween_callback(model.queue_free)


## Which way the last blow sends it, as it sees things.
func _fall_way() -> String:
	if last_push == Vector3.ZERO:
		return ["front", "back", "left", "right"].pick_random()
	var p := global_transform.basis.orthonormalized().inverse() * last_push
	if absf(p.x) > absf(p.z) * 1.2:
		return "left" if p.x < 0.0 else "right"
	if p.z > 0.0:  # driven back from the front; now and then the knees just go
		return "back" if randf() < 0.75 else "front"
	return "front"


func _end_flash() -> void:
	if is_instance_valid(self) and telegraph <= 0.0 and charge_wind <= 0.0 and fuse < 0.0 and hp > 0.0:
		_base_glow()
