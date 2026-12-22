extends Node3D
## Builds the run: island, player, HUD, lighting. Drives the day/night cycle and night waves.

const Island = preload("res://scripts/island.gd")
const Player = preload("res://scripts/player.gd")
const Enemy = preload("res://scripts/enemy.gd")
const Hud = preload("res://scripts/hud.gd")
const Menu = preload("res://scripts/menu.gd")

const DAWN := 0.08          # time of day when a run starts
const DAY_LENGTH := 180.0   # seconds for a full day + night
const NIGHT_START := 0.55   # fraction of the cycle when night begins
const MAX_ENEMIES := 60
const BOSS_EVERY := 3       # a boss rises every Nth night

const SKY_DAY := Color(0.42, 0.52, 0.62)
const SKY_NIGHT := Color(0.035, 0.05, 0.085)
const HORIZON_DAY := Color(0.80, 0.74, 0.66)
const HORIZON_DUSK := Color(0.86, 0.52, 0.36)
const HORIZON_NIGHT := Color(0.10, 0.125, 0.17)

var island: Island
var player: Player
var hud: Hud
var menu: Menu
var sun: DirectionalLight3D
var env: Environment
var sky_mat: ProceduralSkyMaterial
var enemies: Node3D

var time_of_day := DAWN
var is_night := false
var spawn_left := 0
var spawn_timer := 0.0
var roam_timer := 8.0


func _ready() -> void:
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF  # only moving things opt in
	_setup_environment()

	island = Island.new()
	add_child(island)
	island.generate(Game.run_seed)

	enemies = Node3D.new()
	enemies.name = "Enemies"
	add_child(enemies)

	player = Player.new()
	add_child(player)
	player.global_position = island.spawn_point()
	player.died.connect(_on_player_died)

	hud = Hud.new()
	hud.player = player
	hud.main = self
	add_child(hud)

	menu = Menu.new()
	menu.main = self
	add_child(menu)
	if Game.skip_menu:
		Game.skip_menu = false
		menu._on_play()
	else:
		menu.show_main()


func _setup_environment() -> void:
	sky_mat = ProceduralSkyMaterial.new()
	sky_mat.sky_top_color = SKY_DAY
	sky_mat.sky_horizon_color = HORIZON_DAY
	sky_mat.ground_horizon_color = HORIZON_DAY
	sky_mat.ground_bottom_color = Color(0.16, 0.2, 0.2)
	var sky := Sky.new()
	sky.sky_material = sky_mat

	env = Environment.new()
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.85, 0.82, 0.78)
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 1.0
	env.adjustment_enabled = true
	env.adjustment_saturation = 0.86
	env.fog_enabled = true
	env.fog_density = 0.0065
	env.fog_sky_affect = 0.25
	env.fog_sun_scatter = 0.15
	env.glow_enabled = true
	env.glow_intensity = 0.6
	env.glow_hdr_threshold = 1.2
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)

	sun = DirectionalLight3D.new()
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 90.0
	add_child(sun)


func _process(delta: float) -> void:
	if player.dead:
		return
	time_of_day += delta / DAY_LENGTH
	if time_of_day >= 1.0:
		time_of_day -= 1.0
		is_night = false
		Game.day += 1
		Game.inventory_changed.emit()
		Game.say("Day %d. You survived the night." % Game.day, Color(1, 0.95, 0.6))

	if time_of_day >= NIGHT_START and not is_night:
		_start_night()

	if is_night and spawn_left > 0:
		spawn_timer -= delta
		if spawn_timer <= 0.0:
			var pack := mini(randi_range(2, 4), spawn_left)
			_spawn_pack(pack)
			spawn_left -= pack
			var night_len := DAY_LENGTH * (1.0 - NIGHT_START)
			spawn_timer = clampf(night_len * 0.55 / float(night_wave_size() / 3.0), 2.0, 8.0)

	# Something is always hunting you, even by day.
	if not is_night:
		roam_timer -= delta
		if roam_timer <= 0.0:
			roam_timer = randf_range(6.0, 10.0)
			if enemies.get_child_count() < 3 + Game.day * 2:
				_spawn_pack(randi_range(1, 2))

	_update_lighting()


func night_wave_size() -> int:
	return 8 + Game.day * 5


func is_boss_night() -> bool:
	return Game.day % BOSS_EVERY == 0


func _start_night() -> void:
	is_night = true
	spawn_left = night_wave_size()
	spawn_timer = 1.0
	if is_boss_night():
		var kinds := ["boss", "colossus", "lich"]
		var kind: String = kinds[(Game.day / BOSS_EVERY - 1) % kinds.size()]
		Game.say("Night %d. The ground shakes... the %s rises!" % [Game.day, Enemy.TYPES[kind]["name"]], Color(1, 0.3, 0.25))
		Fx.shake(1.0)
		_spawn_enemy(kind, 35.0, 45.0)
	else:
		Game.say("Night %d falls... they're coming." % Game.day, Color(1, 0.4, 0.35))


func _pick_type() -> String:
	# Weighted pool that widens as the days go on.
	var d := Game.day
	var pool := {"grunt": 30, "runner": 25, "bomber": 12}
	if d >= 2:
		pool.merge({"spitter": 14, "brute": 8, "wraith": 14})
	if d >= 3:
		pool.merge({"knight": 10, "vampire": 10})
	var total := 0
	for k in pool:
		total += pool[k]
	var r := randi() % total
	for k in pool:
		r -= pool[k]
		if r < 0:
			return k
	return "grunt"


func elite_chance() -> float:
	return minf(0.04 + Game.day * 0.025, 0.3)


func _spawn_pack(count: int) -> void:
	var center := island.land_point_near(player.global_position, 24.0, 40.0)
	if center == Vector3.INF:
		return
	for i in count:
		var offset := Vector3(randf_range(-3, 3), 0, randf_range(-3, 3))
		var p := center + offset
		p.y = island.height_at(p.x, p.z)
		_spawn_at(_pick_type(), p)


func _spawn_enemy(kind: String, min_r: float, max_r: float) -> void:
	var p := island.land_point_near(player.global_position, min_r, max_r)
	if p != Vector3.INF:
		_spawn_at(kind, p)


func _spawn_at(kind: String, p: Vector3, force_elite := false) -> Node3D:
	if enemies.get_child_count() >= MAX_ENEMIES and not kind in Enemy.BOSSES:
		return null
	var e := Enemy.new()
	e.setup(Game.day, kind, force_elite or randf() < elite_chance())
	e.target = player
	enemies.add_child(e)
	# Never inside a tent, tower or tree.
	for i in 24:
		if e.flying() or island.has_room(p.x, p.z, e.radius * 1.1):
			break
		var near: Vector3 = island.land_point_near(p, 1.0, 2.0 + i * 0.25)
		if near != Vector3.INF:
			p = near
	e.global_position = p + Vector3(0, 0.5, 0)
	return e


func boss():
	return get_tree().get_first_node_in_group("boss")


## 0..1 progress through daytime, or -1 at night.
func day_progress() -> float:
	return time_of_day / NIGHT_START if time_of_day < NIGHT_START else -1.0


## Seconds until the next phase change (night or morning).
func time_to_next_phase() -> float:
	if time_of_day < NIGHT_START:
		return (NIGHT_START - time_of_day) * DAY_LENGTH
	return (1.0 - time_of_day) * DAY_LENGTH


func _update_lighting() -> void:
	var p: float
	var daylight: float
	if time_of_day < NIGHT_START:
		p = time_of_day / NIGHT_START
		daylight = clampf(sin(p * PI) * 3.0, 0.0, 1.0)
	else:
		p = (time_of_day - NIGHT_START) / (1.0 - NIGHT_START)
		daylight = 0.0
	# Sun arcs east to west by day; the dim blue "moon" does the same by night.
	# It stays fairly low, for long shadows and warm light.
	sun.rotation = Vector3(-(0.07 + sin(p * PI) * 0.75), lerpf(-1.3, 1.3, p) + 0.7, 0.0)
	Enemy.set_darkness(1.0 - daylight)
	sun.light_specular = lerpf(0.06, 0.5, daylight)  # keeps the moon's reflection on the sea from glaring
	var dusk := 1.0 - absf(daylight * 2.0 - 1.0)  # peaks at sunrise/sunset
	if time_of_day < NIGHT_START:
		sun.light_energy = lerpf(0.05, 1.35, daylight)
		sun.light_color = Color(1, 0.9, 0.74).lerp(Color(1, 0.6, 0.35), dusk * 0.7)
	else:
		sun.light_energy = 0.75 * clampf(sin(p * PI) * 3.0, 0.5, 1.0)
		sun.light_color = Color(0.62, 0.74, 1.0)

	var horizon := HORIZON_NIGHT.lerp(HORIZON_DAY, daylight).lerp(HORIZON_DUSK, dusk * 0.6)
	sky_mat.sky_top_color = SKY_NIGHT.lerp(SKY_DAY, daylight)
	sky_mat.sky_horizon_color = horizon
	sky_mat.ground_horizon_color = horizon
	env.ambient_light_energy = lerpf(0.62, 0.5, daylight)
	env.ambient_light_color = Color(0.42, 0.52, 0.72).lerp(Color(0.78, 0.82, 0.86), daylight)
	env.fog_light_color = horizon


func _on_player_died() -> void:
	hud.show_death(Game.day)


func restart() -> void:
	Game.skip_menu = true
	to_menu()


func to_menu() -> void:
	get_tree().paused = false
	Game.reset_run()
	get_tree().reload_current_scene()
