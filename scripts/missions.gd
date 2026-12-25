extends Node3D
## The way off the island: three jobs in three far corners of the map, then holding out at home until
## the helicopter comes. The places are picked anew each run and kept in the save.

const Kit = preload("res://scripts/kit.gd")
const Prop = preload("res://scripts/mission_prop.gd")
const Flame = preload("res://scripts/flame.gd")
const DIR := "res://assets/island/"

## `stages` are done in turn: `cost` is what it takes, `hold` how many seconds to keep the infected off.
## `clear` is how much room the place needs.
const STEPS := [
	{"name": "Activate the radio tower", "clear": 7.0, "reward": "suppressor", "stages": [
		{"goal": "Repair the generator", "use": "Repair the generator", "cost": {"scrap": 6, "wood": 6}},
		{"goal": "Start the generator", "use": "Start the generator", "hold": 45.0, "during": "Defend the tower while it powers up"}],
		"done": "The tower is live, but nobody can hear it yet."},
	{"name": "Rebuild communications", "clear": 7.0, "reward": "extmag", "stages": [
		{"goal": "Salvage circuits from the old radios", "find": 3},
		{"goal": "Repair the relay", "use": "Repair the relay", "cost": {"scrap": 8, "gold": 5}}],
		"done": "A voice on the radio: \"Get a radar up and we can find you.\""},
	{"name": "Build the radar", "clear": 9.5, "reward": "scope", "stages": [
		{"goal": "Lay the base", "use": "Lay the base", "cost": {"wood": 12, "stone": 15}},
		{"goal": "Raise the mast", "use": "Raise the mast", "cost": {"wood": 6, "scrap": 10}},
		{"goal": "Mount the dish", "use": "Mount the dish", "cost": {"scrap": 10, "gold": 10}}],
		"done": "The radar is turning. Head home and call for a pickup."},
	{"name": "Get rescued", "clear": 11.0, "reward": "", "stages": [
		{"goal": "Build a signal fire", "use": "Build the signal fire", "cost": {"wood": 15}},
		{"goal": "Light it and call the helicopter", "use": "Light the fire and call for pickup", "hold": 90.0, "during": "Hold the landing zone until they arrive"},
		{"goal": "Get on the helicopter", "use": "Get on board"}],
		"done": ""},
]
const RING: Array[Vector2i] = [Vector2i(0, -1), Vector2i(1, -1), Vector2i(1, 0), Vector2i(1, 1), Vector2i(0, 1), Vector2i(-1, 1), Vector2i(-1, 0), Vector2i(-1, -1)]
const HOLD_RANGE := 30.0     # stay this close while holding out
const FLY_IN := 14.0         # seconds the helicopter takes to land

const IRON := Color("5B5A55")
const DARK := Color("33343A")
const RUST := Color("7A3F30")
const PALE := Color("A39C8B")
const OLIVE := Color("4F553F")
const CONCRETE := Color("77746B")
const TIMBER := Color("65503A")
const LIVE := Color(0.45, 1.0, 0.55)

var main
var step := 0                # which of STEPS; past the last once you've got away
var stage := 0
var found := []              # which old radios have been stripped
var sites: Array[Vector3] = []
var turns: Array[float] = []
var on := false
var hold := 0.0              # seconds still to hold out, 0 when not
var wave := 0.0
var warned := 0.0

var roots: Array[Node3D] = []
var props := {}              # name -> Prop
var lamps: Array[Array] = [] # [light, bulb] that blink once a site is working
var radar_parts: Array[Node3D] = []
var radar_solid: Array[CollisionShape3D] = []
var spinner: Node3D          # the radar's head
var fire: Node3D
var heli: Node3D
var rotors: Array[Node3D] = []
var hum: AudioStreamPlayer3D
var blades: AudioStreamPlayer3D
var clock := 0.0


# --- Setting out -----------------------------------------------------------

## The run begins, with what a save remembers or from the first mission.
func begin(saved := {}) -> void:
	if saved.is_empty():
		_pick_sites()
	else:
		step = saved["step"]
		stage = saved["stage"]
		found = saved["found"].duplicate()
		sites.assign(saved["sites"])
		turns.assign(saved["turns"])
	for i in STEPS.size():
		var root := Node3D.new()
		root.position = sites[i]
		root.rotation.y = turns[i]
		add_child(root)
		roots.append(root)
	_build_tower(roots[0])
	_build_relay(roots[1])
	_build_radar(roots[2])
	on = true
	for t in main.island.tiles.values():
		dress(t)
	_refresh()


func to_save() -> Dictionary:
	return {"step": step, "stage": stage, "found": found, "sites": sites, "turns": turns} if on else {}


## Three areas spread around the outside, and a landing zone near where you started.
func _pick_sites() -> void:
	var dice := RandomNumberGenerator.new()
	dice.seed = hash([Game.run_seed, "missions"])
	var first := dice.randi() % 8
	for k in [first, first + dice.randi_range(2, 3), first + dice.randi_range(5, 6)]:
		_pick_site(main.island.tiles[RING[k % 8]], dice, STEPS[sites.size()]["clear"])
	_pick_site(main.island.tiles[Vector2i.ZERO], dice, STEPS[3]["clear"])


## The flattest dry ground in a chunk, away from camps and from anything you've built.
func _pick_site(t, dice: RandomNumberGenerator, room: float) -> void:
	t.find_camps()
	var best := INF
	var spot := Vector3.ZERO
	for i in 260:
		var p := Vector2.from_angle(dice.randf() * TAU) * 72.0 * sqrt(dice.randf())
		var h: float = t.height_at(p.x, p.y)
		if h < 1.6 or h > 12.0:
			continue
		var score := 0.0
		for k in 8:
			var o := p + Vector2.from_angle(k * TAU / 8.0) * room * 0.85
			score = maxf(score, absf(t.height_at(o.x, o.y) - h))
		var at := Vector3(p.x, h, p.y)
		if t.camps.any(func(c): return Vector2(c.x - p.x, c.z - p.y).length() < room + 10.0):
			score += 10.0
		if t.start != Vector3.INF and at.distance_to(t.start) < 25.0:
			score += 10.0
		if get_tree().get_nodes_in_group("building").any(func(b): return b.global_position.distance_to(at + t.position) < room + 5.0):
			score += 20.0
		if score < best:
			best = score
			spot = at
	sites.append(spot + t.position)
	turns.append(dice.randf() * TAU)


## A chunk has just been built: stand its site on the real ground, and clear what grew there.
func dress(t) -> void:
	if not on or not t.built:
		return
	for i in sites.size():
		if main.island.tile_at(sites[i].x, sites[i].z) != t or (i == 3 and step < 3):
			continue
		sites[i].y = main.island.ground_at(sites[i].x, sites[i].z)
		roots[i].position.y = sites[i].y
		if i == 1 or i == 2:  # a slab, which sits on the highest ground under it
			for x in [-2.5, 0.0, 2.5]:
				for z in [-1.8, 0.0, 1.8]:
					roots[i].position.y = maxf(roots[i].position.y, sites[i].y + _rise(i, x, z))
		for c in t.all_props():
			var gap: Vector3 = c.position + t.position - sites[i]
			if Vector2(gap.x, gap.z).length() < STEPS[i]["clear"] or (i == 1 and _on_radio(c.position + t.position)):
				c.queue_free()
		if i < 3:
			t.clear_grass(Transform3D(Basis(Vector3.UP, turns[i]), sites[i] - t.position), 3.4)
		else:
			t.clear_grass(Transform3D(Basis(Vector3.UP, turns[i]), sites[i] - t.position), 4.5)
		if i == 1:
			for k in 3:
				var radio: Node3D = props["radio%d" % k]
				radio.global_position.y = main.island.ground_at(radio.global_position.x, radio.global_position.z)
	main.island.forget_solid()


func _rise(i: int, x: float, z: float) -> float:
	var p := roots[i].transform * Vector3(x, 0, z)
	return main.island.ground_at(p.x, p.z) - sites[i].y


func _on_radio(at: Vector3) -> bool:
	for k in 3:
		var p: Vector3 = props["radio%d" % k].global_position
		if Vector2(p.x - at.x, p.z - at.z).length() < 2.5:
			return true
	return false


# --- What to do now --------------------------------------------------------

func finished() -> bool:
	return step >= STEPS.size()


func now() -> Dictionary:
	return STEPS[step]["stages"][stage]


## The lines on the HUD.
func title() -> String:
	return "Mission %d / %d\n%s" % [step + 1, STEPS.size(), STEPS[step]["name"]]


func detail() -> String:
	var s := now()
	if hold > 0.0:
		return "%s\n%d:%02d" % [s["during"], int(hold) / 60, int(hold) % 60]
	if s.has("find"):
		return "%s  %d / %d" % [s["goal"], found.size(), s["find"]]
	if s.has("cost"):
		return "%s\nNeeds %s" % [s["goal"], _bill(s["cost"])]
	return s["goal"]


func _bill(cost: Dictionary) -> String:
	var parts: PackedStringArray = []
	for id in cost:
		parts.append("%s %d/%d" % [Game.item_name(id), mini(Game.count(id), cost[id]), cost[id]])
	return ", ".join(parts)


## Where the marker points: the site, or the nearest radio still to strip once you're close.
func target() -> Vector3:
	var at := sites[step] + Vector3(0, 2.0, 0)
	if not now().has("find"):
		return at
	var from: Vector3 = main.player.global_position
	if from.distance_to(at) > 70.0:
		return at
	var best := INF
	for k in 3:
		var p: Vector3 = props["radio%d" % k].global_position + Vector3(0, 1.0, 0)
		if not k in found and p.distance_to(from) < best:
			best = p.distance_to(from)
			at = p
	return at


func prompt_for(p: Prop) -> String:
	if p.what.begins_with("radio"):
		if p.index in found:
			return "Old radio  (stripped)"
		return "[E] Salvage the circuits" if step == 1 else "Old radio"
	if finished() or p.index != step:
		return {"gen": "Generator", "relay": "Radio relay", "radar": "Radar", "fire": "Signal fire", "heli": "Helicopter"}[p.what]
	if hold > 0.0:
		return "Hold out  %d s" % ceili(hold)
	var s := now()
	if s.has("find"):
		return "Radio relay   needs %d circuits" % (s["find"] - found.size())
	return "[E] %s%s" % [s["use"], "   " + _bill(s["cost"]) if s.has("cost") else ""]


func use(p: Prop) -> void:
	if finished() or p.index != step and not p.what.begins_with("radio") or hold > 0.0:
		return
	var s := now()
	if p.what.begins_with("radio"):
		if step == 1 and s.has("find") and not p.index in found:
			found.append(p.index)
			Fx.sound("mag_out", -4.0, 0.7)
			Fx.burst(p.global_position + Vector3(0, 0.4, 0), Color(0.9, 0.8, 0.4), 10, 3.0, 0.04)
			Game.say("Circuits  %d / %d" % [found.size(), s["find"]], LIVE)
			if found.size() >= s["find"]:
				_advance()
		return
	if s.has("find"):
		Game.say("Strip the old radios nearby first", Color(1, 0.6, 0.5))
		return
	if s.has("cost") and not Game.spend(s["cost"]):
		Game.say("Need %s" % Game.cost_text(s["cost"]), Color(1, 0.6, 0.5))
		return
	if s.has("hold"):
		_start_hold(s)
		return
	Fx.sound("hit", -4.0, 0.65)
	Fx.burst(p.global_position + Vector3(0, 1, 0), Color(0.6, 0.5, 0.36), 16, 4.0, 0.08)
	_advance()


## On to the next stage, or the next mission.
func _advance() -> void:
	stage += 1
	if stage < STEPS[step]["stages"].size():
		_refresh()
		main.save_run()
		return
	var s: Dictionary = STEPS[step]
	step += 1
	stage = 0
	if finished():
		main.escape()
		return
	Game.say("Mission complete: %s" % s["name"], LIVE)
	Game.say(s["done"], Color(1, 0.95, 0.7))
	if s["reward"] != "":
		Game.add_item(s["reward"], 1)
		Game.add_item("grenade", 2)
	Fx.sound("bolt", -2.0, 0.6)
	_refresh()
	main.save_run()


# --- Holding out -----------------------------------------------------------

func _start_hold(s: Dictionary) -> void:
	hold = s["hold"]
	wave = 4.0
	Fx.sound("bolt", -2.0, 0.5)
	Game.say("%s. They'll hear this!" % s["during"], Color(1, 0.6, 0.4))
	_refresh()


func _process(delta: float) -> void:
	if not on:
		return
	clock += delta
	for i in lamps.size():
		var lit := i < step and fmod(clock + i * 0.4, 1.6) < 0.8
		lamps[i][0].visible = lit
		lamps[i][1].visible = lit
	if spinner and step > 2:
		spinner.rotation.y += delta * 0.9
	for r in rotors:
		r.rotate_object_local(Vector3.UP, delta * 28.0)
	if hold > 0.0 and not main.player.dead:
		_hold_out(delta)


func _hold_out(delta: float) -> void:
	var at := sites[step]
	if main.player.global_position.distance_to(at) > HOLD_RANGE:
		warned -= delta
		if warned <= 0.0:
			warned = 5.0
			Game.say("Get back to the site!", Color(1, 0.5, 0.4))
		return
	warned = 0.0
	hold = maxf(hold - delta, 0.0)
	wave -= delta
	if wave <= 0.0:
		wave = 9.0
		for e in main._spawn_pack(mini(2 + Game.day / 3, 4), 26.0, 40.0):
			if Game.survival():
				e.hear(at)
	if step == 3:
		if heli == null and hold < FLY_IN:
			_build_heli()
		if heli:
			_fly(1.0 - hold / FLY_IN)
	if hold <= 0.0:
		_advance()


## In over the treetops, then straight down.
func _fly(k: float) -> void:
	var left := 1.0 - smoothstep(0.0, 0.65, k)
	heli.position = Vector3(0, 0.12 + 18.0 * (1.0 - smoothstep(0.55, 1.0, k)) + 25.0 * left, -130.0 * left)
	heli.rotation = Vector3(0.22 * sin(clampf(k, 0.0, 1.0) * PI), PI, 0.05 * sin(k * 9.0) * left)
	if k < 1.0 and k > 0.5:
		Fx.shake(0.12)
		# The wind of it keeps everyone out from underneath.
		var away: Vector3 = main.player.global_position - roots[3].global_position
		away.y = 0.0
		if away.length() < 6.0:
			main.player.knock = (away.normalized() if away.length() > 0.1 else Vector3.RIGHT) * 9.0


## Show each place as far along as it is.
func _refresh() -> void:
	for k in radar_parts.size():
		radar_parts[k].visible = step > 2 or (step == 2 and stage > k)
	for c in radar_solid:
		c.disabled = not radar_parts[0].visible
	if hum:
		hum.playing = step > 0 or hold > 0.0
	if step >= 3 and fire == null:
		_build_landing(roots[3])
		dress(main.island.tile_at(sites[3].x, sites[3].z))
	if fire:
		fire.get_node("wood").visible = step > 3 or stage > 0
		fire.get_node("flame").visible = step > 3 or stage > 1 or hold > 0.0
	if step == 3 and stage == 2 and heli == null:
		_build_heli()
	if heli and hold <= 0.0:
		_fly(1.0)
	main.island.forget_solid()


## Gone for good: they leave without you if you choose to stay.
func wave_off() -> void:
	if heli == null:
		return
	props["heli"].collision_layer = 0
	var t := create_tween().set_ease(Tween.EASE_IN).set_trans(Tween.TRANS_SINE)
	t.tween_property(heli, "position:y", 20.0, 3.5)  # clear of the trees first
	t.tween_property(heli, "position", Vector3(0, 60, 180), 5.5)
	t.parallel().tween_property(heli, "rotation:x", 0.2, 2.0)
	t.tween_callback(func():
		rotors.clear()
		heli.queue_free()
		heli = null)


# --- The places ------------------------------------------------------------

func _prop(root: Node3D, what: String, index: int, at: Vector3, turn := 0.0) -> Prop:
	var p := Prop.new()
	p.missions = self
	p.what = what
	p.index = index
	p.position = at
	p.rotation.y = turn
	root.add_child(p)
	props[what] = p
	return p


func _body(root: Node3D) -> StaticBody3D:
	var b := StaticBody3D.new()
	root.add_child(b)
	return b


## Borrowed from the camps, for looks.
func _set_down(root: Node3D, model: String, at: Vector3, turn: float, height: float) -> void:
	var m := Models.spawn_sized(DIR + model + ".glb", height)
	m.position = at
	m.rotation.y = turn
	root.add_child(m)


func _lamp(root: Node3D, at: Vector3, color: Color) -> void:
	var light := OmniLight3D.new()
	light.light_color = color
	light.light_energy = 3.0
	light.omni_range = 14.0
	light.position = at
	root.add_child(light)
	var bulb := MeshInstance3D.new()
	var ball := SphereMesh.new()
	ball.radius = 0.22
	ball.height = 0.44
	bulb.mesh = ball
	bulb.material_override = Models.overlay_mat(color, 5.0)
	bulb.position = at
	root.add_child(bulb)
	lamps.append([light, bulb])


## Four legs drawing in to a point, laced with braces.
func _lattice(kit: Kit, high: float, wide: float, top: float, bays: int, thick: float) -> void:
	var corner := func(i: int, y: float) -> Vector3:
		var w := lerpf(wide, top, y / high)
		return Vector3(w * [1, 1, -1, -1][i % 4], y, w * [1, -1, -1, 1][i % 4])
	for b in bays:
		var y0 := high * b / bays
		var y1 := high * (b + 1) / bays
		var paint := RUST if b % 2 == 0 else PALE
		for i in 4:
			kit.rod(corner.call(i, y0), corner.call(i, y1), thick, paint)
			kit.rod(corner.call(i, y1), corner.call(i + 1, y1), thick * 0.55, paint, -1.0, 4)
			kit.rod(corner.call(i, y0), corner.call(i + 1, y1), thick * 0.45, paint, -1.0, 4)
			kit.rod(corner.call(i + 1, y0), corner.call(i, y1), thick * 0.45, paint, -1.0, 4)


func _build_tower(root: Node3D) -> void:
	var kit := Kit.new()
	_lattice(kit, 24.0, 1.7, 0.32, 9, 0.085)
	for x in [-1.7, 1.7]:
		for z in [-1.7, 1.7]:
			kit.box(Vector3(0.8, 2.4, 0.8), Vector3(x, -0.95, z), CONCRETE, Vector3.ZERO, true)
	kit.rod(Vector3(0, 24, 0), Vector3(0, 29, 0), 0.06, PALE, 0.025)
	for y in [25.2, 26.4, 27.6]:
		kit.rod(Vector3(-0.8, y, 0), Vector3(0.8, y, 0), 0.025, PALE, -1.0, 4)
	for i in 3:
		var a := i * TAU / 3.0 + 0.4
		kit.dish(0.7, Transform3D(Basis(Vector3.UP, a), Vector3(sin(a), 0, cos(a)) * 0.75 + Vector3(0, 19.0 - i * 1.3, 0)), PALE)
	# Something to walk into where the legs are.
	var body := _body(root)
	for x in [-1.55, 1.55]:
		for z in [-1.55, 1.55]:
			kit.box(Vector3(0.22, 2.6, 0.22), Vector3(x, 1.2, z), RUST, Vector3.ZERO, true)
	kit.finish(body)
	_lamp(root, Vector3(0, 29.1, 0), Color(1, 0.15, 0.08))

	var gen := _prop(root, "gen", 0, Vector3(3.6, 0, 2.6), 0.5)
	kit = Kit.new()
	kit.box(Vector3(2.2, 1.6, 1.3), Vector3(0, -0.65, 0), CONCRETE, Vector3.ZERO, true)
	kit.box(Vector3(1.8, 0.95, 0.95), Vector3(0, 0.66, 0), OLIVE, Vector3.ZERO, true)
	kit.box(Vector3(1.9, 0.07, 1.05), Vector3(0, 1.16, 0), DARK)
	for i in 5:
		kit.box(Vector3(0.05, 0.5, 0.02), Vector3(-0.72 + i * 0.13, 0.7, 0.48), DARK)
	kit.box(Vector3(0.55, 0.42, 0.05), Vector3(0.5, 0.78, 0.48), IRON)
	kit.box(Vector3(0.12, 0.06, 0.03), Vector3(0.38, 0.88, 0.515), RUST)
	kit.box(Vector3(0.12, 0.06, 0.03), Vector3(0.60, 0.88, 0.515), PALE)
	kit.rod(Vector3(-0.6, 1.15, -0.2), Vector3(-0.6, 1.75, -0.2), 0.06, DARK, -1.0, 8)
	kit.rod(Vector3(0.95, 0.5, 0), Vector3(1.5, 0.06, -0.8), 0.035, DARK)
	kit.finish(gen)
	hum = _noise_maker(gen, 24, 0.75, -6.0, 22.0)
	_set_down(root, "sandbags", Vector3(4.6, _dip(root, 4.6, 5.4), 5.4), 0.3, 0.75)


## How far the ground drops away at a place in a site.
func _dip(root: Node3D, x: float, z: float) -> float:
	var p := root.transform * Vector3(x, 0, z)
	return main.island.ground_at(p.x, p.z) - root.position.y


func _build_relay(root: Node3D) -> void:
	var kit := Kit.new()
	kit.box(Vector3(5.0, 1.8, 3.6), Vector3(0, -0.8, 0), CONCRETE, Vector3.ZERO, true)
	for x in [-2.2, 2.2]:
		kit.box(Vector3(0.14, 2.6, 0.14), Vector3(x, 1.4, -1.5), TIMBER, Vector3.ZERO, true)
		kit.box(Vector3(0.14, 2.95, 0.14), Vector3(x, 1.55, 1.5), TIMBER, Vector3.ZERO, true)
	kit.box(Vector3(5.2, 0.07, 3.9), Vector3(0, 2.92, 0), RUST, Vector3(-0.115, 0, 0), true)
	for i in 13:
		kit.box(Vector3(0.05, 0.05, 3.9), Vector3(-2.4 + i * 0.4, 2.97, 0), RUST, Vector3(-0.115, 0, 0))
	kit.box(Vector3(4.4, 2.4, 0.06), Vector3(0, 1.3, -1.5), IRON, Vector3.ZERO, true)
	kit.rod(Vector3(1.7, 2.9, -1.0), Vector3(1.7, 6.2, -1.0), 0.06, PALE, 0.04)
	kit.dish(1.0, Transform3D(Basis.from_euler(Vector3(-0.6, 0.5, 0)), Vector3(1.75, 4.6, -0.8)), PALE)
	kit.rod(Vector3(-1.8, 2.8, -1.0), Vector3(-1.8, 7.6, -1.0), 0.035, PALE, 0.012)
	kit.finish(_body(root))
	_lamp(root, Vector3(1.7, 6.3, -1.0), LIVE)

	var desk := _prop(root, "relay", 1, Vector3(0, 0.1, -1.0))
	kit = Kit.new()
	for x in [-1.25, 1.25]:
		kit.box(Vector3(0.75, 1.9, 0.6), Vector3(x, 0.95, 0), DARK, Vector3.ZERO, true)
		for i in 5:
			kit.box(Vector3(0.65, 0.28, 0.04), Vector3(x, 0.3 + i * 0.34, 0.31), IRON)
			for k in 3:
				kit.box(Vector3(0.05, 0.05, 0.03), Vector3(x - 0.2 + k * 0.13, 0.33 + i * 0.34, 0.34), [LIVE.darkened(0.45), RUST, PALE][(i + k) % 3])
	kit.box(Vector3(1.7, 0.08, 0.75), Vector3(0, 0.85, 0.05), TIMBER, Vector3.ZERO, true)
	kit.box(Vector3(1.2, 0.5, 0.4), Vector3(0, 1.14, -0.08), OLIVE, Vector3.ZERO, true)
	kit.box(Vector3(0.5, 0.3, 0.03), Vector3(-0.25, 1.17, 0.13), Color("22302A"))
	for i in 3:
		kit.rod(Vector3(0.18 + i * 0.13, 1.1, 0.12), Vector3(0.18 + i * 0.13, 1.1, 0.17), 0.04, PALE, -1.0, 10)
	kit.finish(desk)
	for k in 3:
		_build_radio(root, k)


## An old field radio lying about, with what's needed inside.
func _build_radio(root: Node3D, k: int) -> void:
	var a := k * TAU / 3.0 + 0.6
	var at := Vector3.ZERO
	for r: float in [22.0 + k * 5.0, 17.0, 13.0, 9.0]:  # nearer, if that would be in the sea
		at = Vector3(sin(a), 0, cos(a)) * r
		at.y = _dip(root, at.x, at.z)
		if at.y + root.position.y > 1.2:
			break
	var p := _prop(root, "radio%d" % k, k, at, k * 2.1)
	var kit := Kit.new()
	kit.box(Vector3(1.0, 0.9, 0.7), Vector3(0, 0.1, 0), TIMBER, Vector3(0.06, 0, 0.05), true)
	kit.box(Vector3(0.72, 0.44, 0.42), Vector3(0, 0.77, 0), OLIVE, Vector3(0.0, 0.2, 0.05), true)
	kit.box(Vector3(0.6, 0.32, 0.02), Vector3(0.045, 0.77, 0.215), DARK, Vector3(0, 0.2, 0.05))
	for i in 3:
		kit.rod(Vector3(-0.1 + i * 0.15, 0.72, 0.2), Vector3(-0.09 + i * 0.15, 0.72, 0.26), 0.035, PALE, -1.0, 8)
	kit.rod(Vector3(-0.28, 0.98, 0), Vector3(-0.5, 2.3, -0.1), 0.014, PALE, 0.006, 5)
	kit.finish(p)


func _build_radar(root: Node3D) -> void:
	# Marked out from the start; the rest appears as you build it.
	var plot := _prop(root, "radar", 2, Vector3.ZERO)
	var kit := Kit.new()
	for x in [-2.0, 2.0]:
		for z in [-2.0, 2.0]:
			kit.rod(Vector3(x, -0.6, z), Vector3(x, 1.1, z), 0.045, TIMBER)
			kit.box(Vector3(0.3, 0.18, 0.02), Vector3(x + 0.17, 0.98, z), RUST)
	kit.box(Vector3(1.5, 1.2, 1.1), Vector3(0, 0.2, 0), TIMBER, Vector3(0, 0.3, 0), true)  # a crate of parts, until it's used
	kit.box(Vector3(1.56, 0.1, 1.16), Vector3(0, 0.55, 0), IRON, Vector3(0, 0.3, 0))
	kit.finish(plot)
	for b in [[Vector3(3.6, 1.7, 3.6), Vector3(0, -0.6, 0)], [Vector3(1.9, 1.5, 1.7), Vector3(0, 0.95, 0)]]:
		var col := CollisionShape3D.new()
		var shape := BoxShape3D.new()
		shape.size = b[0]
		col.shape = shape
		col.position = b[1]
		plot.add_child(col)
		radar_solid.append(col)

	kit = Kit.new()
	kit.box(Vector3(3.6, 1.7, 3.6), Vector3(0, -0.6, 0), CONCRETE)
	kit.box(Vector3(1.9, 1.5, 1.7), Vector3(0, 0.95, 0), OLIVE)
	kit.box(Vector3(0.7, 0.6, 0.05), Vector3(0.3, 1.1, 0.87), DARK)
	kit.box(Vector3(2.0, 0.08, 1.8), Vector3(0, 1.73, 0), DARK)
	radar_parts.append(kit.finish(root))
	kit = Kit.new()
	kit.rod(Vector3(0, 1.7, 0), Vector3(0, 5.2, 0), 0.24, IRON, 0.17, 10)
	for i in 4:
		var a := i * TAU / 4.0 + 0.78
		kit.rod(Vector3(sin(a) * 1.0, 1.7, cos(a) * 0.9), Vector3(0, 4.0, 0), 0.05, IRON)
	radar_parts.append(kit.finish(root))
	spinner = Node3D.new()
	spinner.position.y = 5.25
	root.add_child(spinner)
	kit = Kit.new()
	kit.rod(Vector3(0, 0, 0), Vector3(0, 0.35, 0), 0.32, DARK, -1.0, 12)
	kit.dish(2.1, Transform3D(Basis.from_euler(Vector3(-0.18, 0, 0)), Vector3(0, 1.5, 0.1)), PALE)
	kit.rod(Vector3(0, 0.3, 0), Vector3(0, 1.5, 0.05), 0.1, IRON)
	kit.box(Vector3(0.5, 0.5, 0.9), Vector3(0, 0.75, -0.55), OLIVE)
	kit.rod(Vector3(0, 0.6, 0.5), Vector3(0, 1.75, 1.75), 0.035, IRON)
	kit.box(Vector3(0.22, 0.22, 0.3), Vector3(0, 1.8, 1.75), DARK)
	kit.finish(spinner)
	radar_parts.append(spinner)
	_lamp(root, Vector3(1.6, 1.4, 1.6), LIVE)


func _build_landing(root: Node3D) -> void:
	root.position.y = main.island.ground_at(root.position.x, root.position.z)
	var kit := Kit.new()
	for i in 8:
		var a := i * TAU / 8.0
		var at := Vector3(sin(a) * 8.0, _dip(root, sin(a) * 8.0, cos(a) * 8.0), cos(a) * 8.0)
		kit.rod(at - Vector3(0, 0.4, 0), at + Vector3(0, 1.2, 0), 0.05, TIMBER)
		kit.box(Vector3(0.42, 0.24, 0.02), at + Vector3(0.22, 1.05, 0), Color("B4562F"))
	kit.finish(_body(root))
	fire = _prop(root, "fire", 3, Vector3(6.2, _dip(root, 6.2, 0), 0))
	kit = Kit.new()
	for i in 10:
		var a := i * TAU / 10.0
		kit.box(Vector3(0.34, 0.34, 0.3), Vector3(sin(a) * 0.95, 0.06, cos(a) * 0.95), CONCRETE, Vector3(0.2 * i, a, 0.1 * i))
	kit.finish(fire)
	var reach := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(1.8, 1.4, 1.8)
	reach.shape = box
	reach.position.y = 0.5
	fire.add_child(reach)
	var wood := Node3D.new()
	wood.name = "wood"
	fire.add_child(wood)
	kit = Kit.new()
	for i in 8:
		var a := i * TAU / 8.0
		kit.rod(Vector3(sin(a) * 0.7, 0, cos(a) * 0.7), Vector3(-sin(a) * 0.1, 1.5, -cos(a) * 0.1), 0.075, TIMBER, 0.06)
	kit.finish(wood)
	var flame := Flame.new()
	flame.name = "flame"
	flame.position.y = 0.5
	flame.scale = Vector3.ONE * 2.2
	fire.add_child(flame)


func _build_heli() -> void:
	heli = Node3D.new()
	roots[3].add_child(heli)
	var body := _prop(heli, "heli", 3, Vector3.ZERO)
	var kit := Kit.new()
	kit.ball(1.15, Vector3(0, 1.75, -1.5), Color("22302E"), Vector3(1.0, 0.92, 1.25))   # the windows
	kit.box(Vector3(2.1, 1.75, 3.4), Vector3(0, 1.75, 0.2), OLIVE, Vector3.ZERO, true)
	kit.ball(1.17, Vector3(0, 1.42, -1.45), OLIVE, Vector3(0.9, 0.62, 1.3))              # the nose under them
	kit.box(Vector3(1.4, 0.7, 1.6), Vector3(0, 1.45, -1.7), OLIVE, Vector3.ZERO, true)
	kit.box(Vector3(1.3, 0.55, 2.4), Vector3(0, 2.85, 0.4), DARK)
	kit.box(Vector3(2.14, 1.25, 1.3), Vector3(0, 1.75, 0.2), DARK)                      # open doors
	kit.box(Vector3(2.16, 0.12, 3.0), Vector3(0, 2.52, 0.2), PALE)
	kit.rod(Vector3(0, 2.1, 1.7), Vector3(0, 2.5, 7.0), 0.55, OLIVE, 0.17, 10)
	kit.box(Vector3(0.12, 1.7, 0.8), Vector3(0, 3.1, 7.0), OLIVE, Vector3(0.35, 0, 0))
	kit.box(Vector3(2.2, 0.08, 0.55), Vector3(0, 2.5, 6.3), OLIVE)
	for x in [-1.15, 1.15]:
		kit.rod(Vector3(x, 0.08, -2.3), Vector3(x, 0.08, 2.0), 0.06, DARK)
		for z in [-1.2, 1.1]:
			kit.rod(Vector3(x, 0.08, z), Vector3(x * 0.75, 1.0, z), 0.05, DARK)
	kit.rod(Vector3(0, 3.1, 0.2), Vector3(0, 3.6, 0.2), 0.1, IRON, -1.0, 8)
	kit.finish(body)
	rotors.clear()
	for r in [[Vector3(0, 3.6, 0.2), Vector3.ZERO, 5.2, 0.26], [Vector3(0.18, 3.1, 7.1), Vector3(0, 0, PI / 2), 0.95, 0.12]]:
		var hub := Node3D.new()
		hub.position = r[0]
		hub.rotation = r[1]
		heli.add_child(hub)
		kit = Kit.new()
		for i in 2:
			kit.box(Vector3(r[2] * 2.0, 0.04, r[3]), Vector3.ZERO, DARK, Vector3(0, i * PI / 2, 0))
		kit.finish(hub)
		rotors.append(hub)
	blades = _noise_maker(heli, 11, 0.35, 8.0, 90.0)
	blades.playing = true
	_fly(0.0)


## A second of muffled noise that beats so many times, looped: an engine, or rotor blades.
func _noise_maker(parent: Node3D, beats: int, bright: float, volume: float, reach: float) -> AudioStreamPlayer3D:
	const RATE := 11025
	var dice := RandomNumberGenerator.new()
	dice.seed = beats
	var bytes := PackedByteArray()
	bytes.resize(RATE * 2)
	var low := 0.0
	for i in RATE:
		var beat := fmod(float(i) * beats / RATE, 1.0)
		low = lerpf(low, dice.randf_range(-1.0, 1.0), 0.25 * bright)
		var thump := sin(beat * TAU * 2.0) * exp(-beat * 6.0)
		bytes.encode_s16(i * 2, int(clampf((low * 1.6 * exp(-beat * 3.0) + thump * 0.6), -1.0, 1.0) * 20000.0))
	var wav := AudioStreamWAV.new()
	wav.format = AudioStreamWAV.FORMAT_16_BITS
	wav.mix_rate = RATE
	wav.data = bytes
	wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
	wav.loop_end = RATE
	var player := AudioStreamPlayer3D.new()
	player.stream = wav
	player.volume_db = volume
	player.unit_size = reach * 0.12
	player.max_distance = reach * 2.0
	parent.add_child(player)
	return player
