extends Node3D
## The whole map: nine chunks, three by three, joined by strips of land. Only the chunk you're in is
## really there, plus a neighbour once you come near its edge. The rest are put away, and all you see
## of them is a light outline of hills and trees.

const Island = preload("res://scripts/island.gd")
const Loot = preload("res://scripts/loot_container.gd")

const SIZE := Island.SIZE
const REACH := SIZE * 1.5    # from the middle to the outer edge
const NEAR := 55.0           # a chunk is loaded when you're this close to it
const FAR := 75.0            # and put away again past this
const BUDGET := 3500         # microseconds a frame to spend on building chunks
const SEABED := -7.6
const SIDES: Array[Vector2i] = [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]
const NAMES := [["North-west", "North", "North-east"], ["West", "Heartland", "East"], ["South-west", "South", "South-east"]]

signal go                            # one more slice of building work
signal opened(tile: Island, fresh: bool)  # a chunk is ready to walk on; fresh the first time ever

var noise := FastNoiseLite.new()
var coast := FastNoiseLite.new()
var detail := FastNoiseLite.new()
var patches := FastNoiseLite.new()
var link := FastNoiseLite.new()      # shapes the land between chunks
var rng := RandomNumberGenerator.new()
var tiles := {}                      # cell -> chunk
var ground: StaticBody3D             # one body for all the terrain that's loaded
var saved := {}                      # cell -> what a save remembers of a chunk not built yet
var live := false                    # a run is on, so follow the player
var clock := 0.0                     # seconds of play, to catch up bushes in chunks put away
var rush := false                    # build without pausing
var slice_start := 0
var urgent: Island
var tend := 0.0

var start: Vector3:
	get: return tiles[Vector2i.ZERO].start
var camps: Array[Vector3]:
	get: return tiles[Vector2i.ZERO].camps
var camp_turns: Array[float]:
	get: return tiles[Vector2i.ZERO].camp_turns


## Lays out all nine and builds the one at `at`. The others follow as they're needed.
func generate(seed_value: int, at := Vector3.ZERO) -> void:
	noise.seed = seed_value
	noise.frequency = 0.011
	noise.fractal_octaves = 4
	coast.seed = seed_value + 1
	coast.frequency = 0.006
	detail.seed = seed_value + 2
	detail.frequency = 0.06
	patches.seed = seed_value + 3
	patches.frequency = 0.022
	patches.fractal_octaves = 3
	link.seed = seed_value + 4
	link.frequency = 0.012
	rng.seed = seed_value + 5

	ground = StaticBody3D.new()
	ground.name = "Terrain"
	ground.add_to_group("terrain")
	add_child(ground)
	_build_water()
	for z in range(-1, 2):
		for x in range(-1, 2):
			var t := Island.new()
			t.cell = Vector2i(x, z)
			t.world = self
			t.position = Vector3(x, 0, z) * SIZE
			tiles[t.cell] = t
			add_child(t)
			# The middle one keeps the run's own seed, so camps from before the map grew still fit.
			t.rng.seed = seed_value if t.cell == Vector2i.ZERO else hash([seed_value, x, z])
	tiles[Vector2i.ZERO].start = spawn_point()

	rush = true
	_build(tile_at(at.x, at.z))
	rush = false
	get_parent().child_entered_tree.connect(_solid_changed)
	get_parent().child_exiting_tree.connect(_solid_changed)
	Settings.graphics_changed.connect(_apply_graphics)
	get_tree().process_frame.connect(_slice)
	_work()


func _apply_graphics() -> void:
	for t: Island in tiles.values():
		if t.active:
			t.apply_graphics()
		else:
			t.stale = true


# --- Which chunk is where --------------------------------------------------

func cell_at(x: float, z: float) -> Vector2i:
	return Vector2i(clampi(floori(x / SIZE + 0.5), -1, 1), clampi(floori(z / SIZE + 0.5), -1, 1))


func tile_at(x: float, z: float) -> Island:
	return tiles[cell_at(x, z)]


## Metres from a point to the nearest edge of a chunk, 0 inside it.
func gap_to(t: Island, at: Vector3) -> float:
	var d := Vector2(absf(at.x - t.position.x), absf(at.z - t.position.z)) - Vector2.ONE * SIZE * 0.5
	return Vector2(maxf(d.x, 0.0), maxf(d.y, 0.0)).length()


func area_name(at: Vector3) -> String:
	var c := cell_at(at.x, at.z)
	return NAMES[c.y + 1][c.x + 1]


## Is the ground here loaded?
func loaded(x: float, z: float) -> bool:
	return tile_at(x, z).active


# --- Loading and putting away ----------------------------------------------

func _slice() -> void:
	if not is_inside_tree():
		return  # the scene is being replaced
	slice_start = Time.get_ticks_usec()
	go.emit()


## Building work waits here whenever it has had its share of the frame.
func rest() -> void:
	if not rush and Time.get_ticks_usec() - slice_start > BUDGET:
		await go


## Runs for as long as the map does, a slice at a time.
func _work() -> void:
	while true:
		if urgent and urgent.active:
			urgent = null
			rush = false
		var t := _next()
		if t == null:
			await go
		elif t == urgent or _wanted(t):
			if t.built:
				await _open(t, false)
			else:
				await _build(t)
		else:
			await t.build_far()
		await rest()


func _wanted(t: Island) -> bool:
	return live and not t.active and gap_to(t, _player_at()) < NEAR


## What to build next: where you are, then where you're heading, then the outlines of the rest.
func _next() -> Island:
	if urgent:
		return urgent
	var at := _player_at()
	var best: Island = null
	var least := INF
	for t: Island in tiles.values():
		var d := gap_to(t, at)
		if not _wanted(t):
			if t.has_far:
				continue
			d += 1000.0
		if d < least:
			least = d
			best = t
	return best


func _player_at() -> Vector3:
	var p = get_parent().player
	return p.global_position if p else Vector3.ZERO


func _build(t: Island) -> void:
	await t.build()
	var fresh := not saved.has(t.cell)
	if live:
		t.begin(Game.survival())
		if not fresh:
			restore(t)
		for b in get_tree().get_nodes_in_group("building"):
			if gap_to(t, b.global_position) < 3.0:
				_clear_under(t, b.id, b.global_transform)
	await _open(t, fresh)


func _open(t: Island, fresh: bool) -> void:
	await t.wake()
	forget_solid()
	opened.emit(t, fresh and live)
	while not t.stowed.is_empty() and t.active:
		var e = t.stowed.pop_back()
		get_parent().enemies.add_child(e)
		e.position.y = maxf(e.position.y, ground_at(e.position.x, e.position.z) + 0.1)
		e.reset_physics_interpolation()
		await rest()


func _process(delta: float) -> void:
	if not live:
		return
	clock += delta
	tend -= delta
	if tend > 0.0:
		return
	tend = 0.2
	follow(_player_at())


## Load what's near and put away what isn't.
func follow(at: Vector3) -> void:
	for t: Island in tiles.values():
		var d := gap_to(t, at)
		if t.active:
			if d > FAR and t.has_far:
				t.sleep()
				forget_solid()
		elif d < 8.0:
			_hurry(t)
	_tend_infected(at)


## You're about to step onto it, so finish it now.
func _hurry(t: Island) -> void:
	urgent = t
	rush = true
	go.emit()


## Infected on ground that's been put away go with it. In Arcade they catch you up instead.
func _tend_infected(at: Vector3) -> void:
	for e in get_parent().enemies.get_children():
		var t := tile_at(e.position.x, e.position.z)
		if t.active or e.is_queued_for_deletion():
			continue
		if not Game.survival():
			var p := land_point_near(at, 30.0, 45.0)
			if p != Vector3.INF:
				e.global_position = p + Vector3(0, 0.5, 0)
				e.velocity = Vector3.ZERO
				e.reset_physics_interpolation()
		elif e.hp <= 0.0:
			e.queue_free()
		else:
			if e.state != "wander":
				e._wander_on()
			e.velocity = Vector3.ZERO
			e.get_parent().remove_child(e)
			t.stowed.append(e)


# --- Survival --------------------------------------------------------------

## The run begins: from here on chunks load around the player.
func begin(survival: bool) -> void:
	live = true
	for t: Island in tiles.values():
		if t.built:
			t.begin(survival)


## Put a built chunk back the way a save left it.
func restore(t: Island) -> void:
	if saved.has(t.cell):
		var data: Dictionary = saved[t.cell]
		saved.erase(t.cell)
		get_parent().Save.apply_tile(get_parent(), t, data, clock + data.get("waited", 0.0))
		for i in data.get("mornings", 0):
			t.restock()


## Each morning, a few of the places you've emptied turn up something new.
func restock() -> void:
	for t: Island in tiles.values():
		if t.built:
			t.restock()
	for cell in saved:  # these catch up when they're next built
		saved[cell]["mornings"] = saved[cell].get("mornings", 0) + 1


## Time went by at once, as when you sleep.
func skip_time(seconds: float) -> void:
	clock += seconds


## Flatten the grass under something you built.
func clear_for(id: String, place: Transform3D) -> void:
	for t: Island in tiles.values():
		if t.built and gap_to(t, place.origin) < 3.0:
			_clear_under(t, id, place)


func _clear_under(t: Island, id: String, place: Transform3D) -> void:
	if id in ["floor", "campfire", "chest", "bed", "barrel"]:
		var local := Transform3D(place.basis, place.origin - t.position)
		t.clear_grass(local, 1.25 if id == "floor" else (1.0 if id == "bed" else 0.75))


# --- The lie of the land ---------------------------------------------------

func height_at(x: float, z: float) -> float:
	var t := tile_at(x, z)
	return t.height_at(x - t.position.x, z - t.position.z)


## Exact height of the terrain mesh (height_at is the smooth surface it approximates).
func ground_at(x: float, z: float) -> float:
	var t := tile_at(x, z)
	return t.ground_at(x - t.position.x, z - t.position.z)


## Height of the land joining a chunk to its neighbours, by chunk and place in it. Both sides of an
## edge work out the same strip, so they meet.
func neck_at(cell: Vector2i, x: float, z: float) -> float:
	var top := SEABED
	for side in SIDES:
		var along := x * side.x + z * side.y
		if along < 15.0 or not tiles.has(cell + side):
			continue
		var wx := x + cell.x * SIZE
		var wz := z + cell.y * SIZE
		var across := z if side.x != 0 else x
		across -= 36.0 * (link.get_noise_2d(wx, cell.y * 1000.0 + 77.0) if side.x != 0 else link.get_noise_2d(cell.x * 1000.0 + 777.0, wz))
		if absf(across) > 40.0:
			continue
		var firm := (1.0 - smoothstep(18.0, 40.0, absf(across))) * smoothstep(15.0, 30.0, along)
		top = maxf(top, lerpf(SEABED, 2.6 + link.get_noise_2d(wx * 2.0, wz * 2.0) * 2.2, firm))
	return top


func _build_water() -> void:
	var water := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2.ONE * (REACH * 2.0 + 1000.0)
	water.mesh = plane
	water.material_override = Island.shader_mat("water")
	water.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(water)


func spawn_point() -> Vector3:
	return tiles[Vector2i.ZERO].spawn_point()


## Land point in a ring around a centre (used for enemy spawns). Only ground that's loaded.
func land_point_near(center: Vector3, min_r: float, max_r: float) -> Vector3:
	for i in 40:
		var ang := rng.randf() * TAU
		var r := rng.randf_range(min_r, max_r)
		var x := center.x + cos(ang) * r
		var z := center.z + sin(ang) * r
		var h := height_at(x, z)
		if h > 0.8 and loaded(x, z):
			return Vector3(x, h, z)
	return Vector3.INF


# --- Finding a way ---------------------------------------------------------

const ROUTE_MARGIN := 9.0
const ROUTE_REACH := 22.0
var route_frame := -1
var solid := {}  # width -> which squares are blocked, as far as anyone has had to find out

func _solid_changed(node: Node) -> void:
	if node is StaticBody3D:
		forget_solid()


func forget_solid() -> void:
	solid = {}
	set_deferred("solid", {})  # and once it has really gone


## Is there room here for a body this wide? The ground itself doesn't count.
func has_room(x: float, z: float, radius: float) -> bool:
	var ball := SphereShape3D.new()
	ball.radius = radius
	return _room(_room_query(ball), x, z)


func _room_query(ball: SphereShape3D) -> PhysicsShapeQueryParameters3D:
	var q := PhysicsShapeQueryParameters3D.new()
	q.shape = ball
	q.collision_mask = 1 | 16  # scenery and buildings
	q.exclude = [ground.get_rid()]
	return q


func _room(q: PhysicsShapeQueryParameters3D, x: float, z: float) -> bool:
	q.transform.origin = Vector3(x, ground_at(x, z) + q.shape.radius + 0.3, z)
	return get_world_3d().direct_space_state.intersect_shape(q, 1).is_empty()


## Walkable points from one place towards another, or null if a route was already planned this frame.
func find_route(from: Vector3, to: Vector3, radius: float) -> Variant:
	if route_frame == Engine.get_physics_frames():
		return null
	route_frame = Engine.get_physics_frames()
	var a := Vector2(from.x, from.z)
	var b := a + (Vector2(to.x, to.z) - a).limit_length(ROUTE_REACH)
	var area := Rect2(a, Vector2.ZERO).expand(b).grow(ROUTE_MARGIN)
	var astar := AStarGrid2D.new()
	astar.region = Rect2i(Vector2i(area.position.floor()), Vector2i(area.size.ceil()))
	astar.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES
	astar.update()
	var ball := SphereShape3D.new()
	ball.radius = radius * 0.95
	var q := _room_query(ball)
	var known: Dictionary = solid.get_or_add(snappedf(radius, 0.01), {})
	for x in range(astar.region.position.x, astar.region.end.x):
		for z in range(astar.region.position.y, astar.region.end.y):
			var cell := Vector2i(x, z)
			var blocked = known.get(cell)
			if blocked == null:
				blocked = not _room(q, x, z)
				known[cell] = blocked
			if blocked:
				astar.set_point_solid(cell)
	var start_cell := Vector2i(a.round())
	if astar.is_point_solid(start_cell):  # hard against something: begin from the nearest open spot
		var best := INF
		for dx in range(-3, 4):
			for dz in range(-3, 4):
				var c := Vector2i(a.round()) + Vector2i(dx, dz)
				if not astar.is_point_solid(c) and a.distance_to(c) < best:
					best = a.distance_to(c)
					start_cell = c
	return astar.get_point_path(start_cell, Vector2i(b.round()), true)
