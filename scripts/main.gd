extends Node3D
## Builds the run: map, player, HUD, lighting. Drives the day/night cycle and night waves.

const World = preload("res://scripts/world.gd")
const Player = preload("res://scripts/player.gd")
const Enemy = preload("res://scripts/enemy.gd")
const Hud = preload("res://scripts/hud.gd")
const Menu = preload("res://scripts/menu.gd")
const Save = preload("res://scripts/save_game.gd")
const Missions = preload("res://scripts/missions.gd")
const Ambience = preload("res://scripts/ambience.gd")

const DAWN := 0.08          # time of day when a run starts
const DAY_LENGTH := 180.0   # seconds for a full day + night
const NIGHT_START := 0.55   # fraction of the cycle when night begins
const MAX_ENEMIES := 60
const BOSS_EVERY := 3       # a boss rises every Nth night

const SURVIVAL_DAY := 600.0 # Survival takes its time
const AUTOSAVE := 60.0
const SLEEP_SAFE := 25.0    # no sleeping with infected closer than this
const RAID_MAX := 12        # the most that come for your camp at once
const CAMP_REACH := 25.0    # this near to your bed, you're at home

const SKY_DAY := Color(0.42, 0.52, 0.62)
const SKY_NIGHT := Color(0.035, 0.05, 0.085)
const HORIZON_DAY := Color(0.80, 0.74, 0.66)
const HORIZON_DUSK := Color(0.86, 0.52, 0.36)
const HORIZON_NIGHT := Color(0.10, 0.125, 0.17)

var island: World
var player: Player
var hud: Hud
var menu: Menu
var sun: DirectionalLight3D
var env: Environment
var sky_mat: ProceduralSkyMaterial
var enemies: Node3D
var missions: Missions
var gone := false        # you've left the island, so there's nothing more to save
var raid_at := -1.0      # the time tonight when they may come for your camp, or -1 once that's settled

var time_of_day := DAWN
var is_night := false
var spawn_left := 0
var spawn_timer := 0.0
var roam_timer := 8.0
var save_timer := AUTOSAVE
var light_timer := 0.0


func _ready() -> void:
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF  # only moving things opt in
	_setup_environment()

	enemies = Node3D.new()
	enemies.name = "Enemies"
	add_child(enemies)

	island = World.new()
	add_child(island)
	island.generate(Game.run_seed, Game.loading.get("at", Vector3.ZERO))
	island.opened.connect(_on_chunk_opened)

	player = Player.new()
	add_child(player)
	player.global_position = island.spawn_point()
	player.died.connect(_on_player_died)

	missions = Missions.new()
	missions.main = self
	missions.process_mode = Node.PROCESS_MODE_PAUSABLE
	add_child(missions)

	var ambience := Ambience.new()
	ambience.main = self
	add_child(ambience)

	hud = Hud.new()
	hud.player = player
	hud.main = self
	add_child(hud)

	menu = Menu.new()
	menu.main = self
	add_child(menu)
	Icons.warm(player.Builder.Piece.all_models())
	if not Game.loading.is_empty():
		var data := Game.loading
		Game.loading = {}
		_resume(data)
	elif Game.skip_menu:
		Game.skip_menu = false
		menu.choose(Game.mode)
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
	add_child(sun)
	_apply_graphics()
	Settings.graphics_changed.connect(_apply_graphics)


func _apply_graphics() -> void:
	var g: Dictionary = Settings.look()
	sun.directional_shadow_max_distance = g["shadows"]
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS if g["splits"] == 4 else DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	env.glow_enabled = g["glow"]


func _process(delta: float) -> void:
	if player.dead:
		return
	_advance(delta / day_length())
	if Game.survival():
		_live(delta)
		if player.dead:
			return

	if is_night and spawn_left > 0:
		spawn_timer -= delta
		if spawn_timer <= 0.0:
			var pack := mini(randi_range(2, 4), spawn_left)
			if Game.survival():  # hordes drift your way at night, without knowing just where you are
				var near := player.global_position + Vector3(randf_range(-14, 14), 0, randf_range(-14, 14))
				for e in _spawn_pack(pack, 45.0, 65.0):
					e.hear(near)
			else:
				_spawn_pack(pack)
			spawn_left -= pack
			var night_len := day_length() * (1.0 - NIGHT_START)
			spawn_timer = clampf(night_len * 0.55 / float(night_wave_size() / 3.0), 2.0, 60.0 if Game.survival() else 8.0)

	# Something is always hunting you, even by day.
	if not is_night:
		roam_timer -= delta
		if roam_timer <= 0.0:
			roam_timer = randf_range(30.0, 50.0) if Game.survival() else randf_range(6.0, 10.0)
			if Game.survival():
				if enemies.get_child_count() < infected_count():
					_spawn_pack(randi_range(1, 3), 50.0, 90.0)
			elif enemies.get_child_count() < 3 + Game.day * 2:
				_spawn_pack(randi_range(1, 2))

	# The sun creeps, and every change means redrawing the sky, so a few times a second is plenty.
	light_timer -= delta
	if light_timer <= 0.0:
		light_timer = 0.2 if Game.survival() else 0.05
		if is_night and raid_at >= 0.0 and time_of_day >= raid_at:
			_raid_awake()
		_update_lighting()


func day_length() -> float:
	return SURVIVAL_DAY if Game.survival() else DAY_LENGTH


## Move the clock on by a fraction of a day.
func _advance(part: float) -> void:
	time_of_day += part
	if time_of_day >= 1.0:
		time_of_day -= 1.0
		is_night = false
		raid_at = -1.0
		Game.day += 1
		if Game.survival():
			island.restock()
		Game.inventory_changed.emit()
		Game.say("Day %d. You survived the night." % Game.day, Color(1, 0.95, 0.6))

	if time_of_day >= NIGHT_START and not is_night:
		_start_night()


func night_wave_size() -> int:
	return mini(3 + Game.day * 2, 40) if Game.survival() else 8 + Game.day * 5


func is_boss_night() -> bool:
	return Game.day % BOSS_EVERY == 0 and not Game.survival()


# --- Survival --------------------------------------------------------------

func _live(delta: float) -> void:
	var running: bool = Vector2(player.velocity.x, player.velocity.z).length() > player.WALK_SPEED * 1.1
	Game.needs.tick(delta / day_length(), running)
	player.wear(Game.needs.health_rate() * delta)
	save_timer -= delta
	if save_timer <= 0.0:
		save_run()


## A new Survival run, right after picking a survivor.
func begin_survival() -> void:
	roam_timer = 45.0
	_populate(island.tile_at(player.global_position.x, player.global_position.z))
	save_run()


## How many infected roam a chunk by day.
func infected_count() -> int:
	return mini(14 + Game.day * 2, 45)


## The first time you come near a chunk, it has infected of its own.
func _on_chunk_opened(tile: World.Island, fresh: bool) -> void:
	missions.dress(tile)
	if fresh and Game.survival():
		_populate(tile)


## Scatter them about, in ones and small groups, away from you.
func _populate(tile: World.Island) -> void:
	# Room is left for the night's hordes when two chunks are loaded at once.
	var full := mini(enemies.get_child_count() + infected_count(), MAX_ENEMIES - 12)
	for i in 60:
		if enemies.get_child_count() >= full:
			return
		var p := tile.random_land_point(1.0, 12.0, 0.6)
		if p == Vector3.INF:
			continue
		p += tile.position
		if p.distance_to(player.global_position) < 32.0:
			continue
		for k in [1, 1, 2, 4].pick_random():
			var at := island.land_point_near(p, 0.0, 3.0)
			if at != Vector3.INF:
				_spawn_at(_pick_type(), at)


func _resume(data: Dictionary) -> void:
	Save.apply_game(data)
	hud.start_run()
	Save.apply_world(self, data)
	missions.begin(data.get("missions", {}))
	if not data.has("infected"):
		_populate(island.tile_at(player.global_position.x, player.global_position.z))
	_update_lighting()
	player.refresh_weapon()
	Game.say("Day %d. Welcome back to your camp." % Game.day, Color(1, 0.9, 0.5))
	if Save.damaged:
		Game.say("Your last save was damaged, so this is the one before it.", Color(1, 0.75, 0.45))


func save_run() -> void:
	save_timer = AUTOSAVE
	if Game.survival() and not hud.choosing() and not player.dead and not gone:
		if not Save.write(self):
			Game.say("Couldn't save your camp!", Color(1, 0.5, 0.4))


func quit_game() -> void:
	save_run()
	get_tree().quit()


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST and hud and menu:
		save_run()


## Why you can't sleep now, or "".
func sleep_problem() -> String:
	if Game.needs.food <= 0.0 or Game.needs.water <= 0.0:
		return "You can't sleep this hungry or thirsty"
	if not is_night and Game.needs.rest > 60.0:
		return "You're not tired yet"
	for e in enemies.get_children():
		var d: float = e.global_position.distance_to(player.global_position)
		if e.hp > 0.0 and (d < 10.0 or (d < SLEEP_SAFE and e.state != "wander")):
			return "Not now. There are infected close by."
	return ""


func sleep(bed: Node3D) -> void:
	var problem := sleep_problem()
	if problem != "":
		Game.say(problem, Color(1, 0.6, 0.5))
		return
	hud.fade_out(_sleep_through.bind(sheltered(bed.global_position)))


## A roof overhead and walls most of the way round.
func sheltered(at: Vector3) -> bool:
	var space := get_world_3d().direct_space_state
	var from := at + Vector3(0, 1.1, 0)
	var hits := func(way: Vector3) -> bool:
		return not space.intersect_ray(PhysicsRayQueryParameters3D.create(from, from + way, 16)).is_empty()
	if not hits.call(Vector3(0, 7, 0)):
		return false
	var walls := 0
	for i in 8:
		if hits.call(Vector3(8, 0, 0).rotated(Vector3.UP, (i + 0.5) * TAU / 8.0)):
			walls += 1
	return walls >= 6


func _sleep_through(safe: bool) -> void:
	if player.dead:
		return
	var part := 1.0 - time_of_day + 0.001 if is_night else 0.25
	var woken := randf() < (raid_chance(safe) if is_night else 0.08)
	var night := is_night
	var first := raid_at >= 0.0
	if woken:
		part *= randf_range(0.3, 0.7)
	Game.needs.sleep(part)
	player.wear(part * 60.0)
	for b in get_tree().get_nodes_in_group("building") + get_tree().get_nodes_in_group("bush"):
		b.pass_time(part * day_length())
	island.skip_time(part * day_length())
	_advance(part)
	_update_lighting()
	if night:
		raid_at = -1.0
	if woken and night:
		_raid(first, 22.0, 32.0)
		Game.say("They've found your camp!" + ("" if safe else " Sleep behind walls and under a roof."), Color(1, 0.4, 0.35))
	elif woken:
		for e in _spawn_pack(randi_range(1, 3), 15.0, 22.0):
			e.hear(player.global_position)
		Game.say("Something woke you." + ("" if safe else " Sleep behind walls and under a roof."), Color(1, 0.5, 0.4))
	else:
		Game.say("You slept well." if safe else "You slept badly out in the open, but nothing found you.", Color(0.8, 0.95, 1.0))
	save_run()


## How likely the horde is to come for your camp. That's settled once a night, asleep or awake, and the
## rest of the night is quieter.
func raid_chance(safe: bool) -> float:
	if raid_at < 0.0:
		return 0.1 if safe else 0.4
	return minf(0.3 + (Game.day - 1) * 0.01, 0.5) if safe else 0.7


## Your bed, if you're near it, or else something you built. Null when you're away from home.
func camp_near(at: Vector3) -> Node3D:
	var near: Array = get_tree().get_nodes_in_group("building").filter(func(b): return b.global_position.distance_to(at) < CAMP_REACH)
	for b in near:
		if b.id == "bed":
			return b
	return near[0] if near.size() >= 5 else null


## Staying up is no way round it: the time has come, and they come if you're home. If you aren't, it
## waits until you are.
func _raid_awake() -> void:
	var camp := camp_near(player.global_position)
	if camp == null:
		return
	var safe := sheltered(camp.global_position if camp.id == "bed" else player.global_position)
	var coming := randf() < raid_chance(safe)
	raid_at = -1.0
	if coming and _raid(true, 38.0, 52.0) > 0:  # from further off, where you don't see them appear
		Game.say("They've found your camp!", Color(1, 0.4, 0.35))


## Half of the night's horde from all sides at once, or of what's left of it if it has come before.
## Returns how many came.
func _raid(first: bool, min_r: float, max_r: float) -> int:
	var left := clampi(ceili((night_wave_size() if first else spawn_left) * 0.5), 2, RAID_MAX)
	spawn_left = maxi(spawn_left - left, 0)
	_make_room(left)
	var came := 0
	while left > 0:
		for e in _spawn_pack(mini(left, 3), min_r, max_r):
			e.besiege()
			came += 1
		left -= 3
	return came


## Strays far off make way, so a full map doesn't stop a raid.
func _make_room(count: int) -> void:
	var over := enemies.get_child_count() + count - MAX_ENEMIES
	if over <= 0:
		return
	var far := func(e) -> float: return e.global_position.distance_to(player.global_position)
	var strays := enemies.get_children().filter(func(e): return e.state == "wander" and far.call(e) > 60.0)
	strays.sort_custom(func(a, b): return far.call(a) > far.call(b))
	for e in strays.slice(0, over):
		enemies.remove_child(e)
		e.queue_free()


func _start_night() -> void:
	is_night = true
	spawn_left = night_wave_size()
	spawn_timer = 1.0
	if Game.survival():
		raid_at = NIGHT_START + (1.0 - NIGHT_START) * randf_range(0.1, 0.5)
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
	if Game.survival():
		pool = {"grunt": 80}
		if d >= 3:
			pool["runner"] = 10
		if d >= 6:
			pool["brute"] = 5
	elif d >= 2:
		pool.merge({"spitter": 14, "brute": 8, "wraith": 14})
	if d >= 3 and not Game.survival():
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
	if Game.survival():
		return 0.0
	return minf(0.04 + Game.day * 0.025, 0.3)


func _spawn_pack(count: int, min_r := 24.0, max_r := 40.0) -> Array:
	var out := []
	var center := island.land_point_near(player.global_position, min_r, max_r)
	if center == Vector3.INF:
		return out
	for i in count:
		var offset := Vector3(randf_range(-3, 3), 0, randf_range(-3, 3))
		var p := center + offset
		p.y = island.height_at(p.x, p.z)
		var e := _spawn_at(_pick_type(), p)
		if e:
			out.append(e)
	return out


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
		return (NIGHT_START - time_of_day) * day_length()
	return (1.0 - time_of_day) * day_length()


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


# --- Getting away ----------------------------------------------------------

## On board: the end, unless you'd rather stay.
func escape() -> void:
	player.invuln = 99999.0
	hud.fade_out(func(): hud.show_victory())


func stay() -> void:
	player.invuln = 3.0
	missions.wave_off()
	Game.say("You wave them off. The island is yours.", Color(1, 0.95, 0.7))
	save_run()


func leave_island() -> void:
	gone = true
	if Game.survival():
		Save.erase()  # that camp's story is over
	to_menu()


func _on_player_died() -> void:
	if Game.survival():
		Save.erase()  # one life
	hud.show_death(Game.day)


func restart() -> void:
	Game.skip_menu = true
	to_menu()


func to_menu() -> void:
	save_run()
	get_tree().paused = false
	Game.reset_run()
	get_tree().reload_current_scene()
