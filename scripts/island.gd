extends Node3D
## Procedural island: rolling meadow and forest, sea, tall grass, camps and scattered props.

const ResourceNode = preload("res://scripts/resource_node.gd")
const Bush = preload("res://scripts/bush.gd")
const Chest = preload("res://scripts/chest.gd")
const Totem = preload("res://scripts/totem.gd")
const Loot = preload("res://scripts/loot_container.gd")

const SIZE := 220.0
const STEP := 2.0
const RADIUS := 95.0
const MAX_H := 16.0

const DIR := "res://assets/island/"
const SAND := Color("9C9070")
const WET_SAND := Color("6E654E")
const GRASS := Color("5C6B3A")
const GRASS_DARK := Color("485A33")
const GRASS_DRY := Color("737545")
const DIRT := Color("655640")
const ROCK := Color("6F6D66")

const CAMPS := 3
const CAMP_CLEAR := 10.0     # trees and rocks stay this far from a camp
const TUFTS_PER_M2 := 2.4
const GRASS_CHUNK := 16.0

var noise := FastNoiseLite.new()
var coast := FastNoiseLite.new()
var detail := FastNoiseLite.new()
var patches := FastNoiseLite.new()
var rng := RandomNumberGenerator.new()
var heights := PackedFloat32Array()
var grid_n := 0
var camps: Array[Vector3] = []
var camp_turns: Array[float] = []  # which way each one faces
var start := Vector3.ZERO    # where the player appears


func generate(seed_value: int) -> void:
	rng.seed = seed_value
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
	start = spawn_point()
	_build_terrain()
	_build_water()
	_scatter()
	_grow_grass()
	_apply_graphics()
	Settings.graphics_changed.connect(_apply_graphics)
	# Anything solid that comes or goes changes the ways round.
	get_node("Props").child_exiting_tree.connect(_solid_changed)
	get_parent().child_entered_tree.connect(_solid_changed)
	get_parent().child_exiting_tree.connect(_solid_changed)


## Grass and trees, as detailed as the player's settings ask for.
func _apply_graphics() -> void:
	var g: Dictionary = Settings.look()
	var reach: float = g["grass"]
	for mmi in _ground_cover:
		if mmi.position == Vector3.ZERO:
			continue  # ferns and flowers
		mmi.visibility_range_end = reach + GRASS_CHUNK * 0.75
		mmi.multimesh.visible_instance_count = int(mmi.multimesh.instance_count * g["thick"])  # they're in random order
		var mat: ShaderMaterial = mmi.multimesh.mesh.surface_get_material(0)
		mat.set_shader_parameter("fade_start", reach * 0.57)
		mat.set_shader_parameter("fade_end", reach * 0.97)
	for t in get_tree().get_nodes_in_group("tree_near"):
		Models.set_tree_range(t, null)
	for t in get_tree().get_nodes_in_group("tree_far"):
		Models.set_tree_range(null, t)


func height_at(x: float, z: float) -> float:
	var d := Vector2(x, z).length() / RADIUS - coast.get_noise_2d(x, z) * 0.3
	var mask := 1.0 - smoothstep(0.5, 1.0, d)
	var n := noise.get_noise_2d(x, z) * 0.5 + 0.5
	var h := (2.0 + n * n * MAX_H + detail.get_noise_2d(x, z) * 0.8) * mask
	return h - 7.0 * (1.0 - mask) - 0.6


func slope_at(x: float, z: float) -> float:
	var dx := height_at(x + 1.0, z) - height_at(x - 1.0, z)
	var dz := height_at(x, z + 1.0) - height_at(x, z - 1.0)
	return Vector2(dx, dz).length() * 0.5


## Ground colour (sRGB) with how much grass grows there in alpha.
func _ground(x: float, z: float, h: float, slope: float) -> Color:
	var k := patches.get_noise_2d(x * 1.7 + 300.0, z * 1.7)
	var c := GRASS.lerp(GRASS_DRY, clampf(k * 2.2, 0.0, 1.0)).lerp(GRASS_DARK, clampf(-k * 2.2, 0.0, 1.0))
	var grass := 1.0
	var bare := smoothstep(0.24, 0.36, detail.get_noise_2d(x * 0.8 - 90.0, z * 0.8))
	for camp in camps:
		bare = maxf(bare, 1.0 - smoothstep(2.0, 6.0, Vector2(camp.x - x, camp.z - z).length()))
	var rocky := maxf(smoothstep(0.75, 1.05, slope), smoothstep(12.0, 14.0, h))
	var sandy := 1.0 - smoothstep(0.9, 1.9, h + k)
	c = c.lerp(DIRT, bare * 0.85).lerp(ROCK, rocky).lerp(SAND, sandy)
	c = c.lerp(WET_SAND, 1.0 - smoothstep(-0.1, 0.35, h))
	grass *= (1.0 - bare) * (1.0 - rocky) * (1.0 - sandy)
	c.a = grass
	return c


func _build_terrain() -> void:
	grid_n = int(SIZE / STEP) + 1
	var n := grid_n
	var half := SIZE * 0.5
	heights.resize(n * n)
	for iz in n:
		for ix in n:
			heights[iz * n + ix] = height_at(ix * STEP - half, iz * STEP - half)

	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	var index := PackedInt32Array()
	verts.resize(n * n)
	normals.resize(n * n)
	for iz in n:
		for ix in n:
			var i := iz * n + ix
			var dx := heights[iz * n + mini(ix + 1, n - 1)] - heights[iz * n + maxi(ix - 1, 0)]
			var dz := heights[mini(iz + 1, n - 1) * n + ix] - heights[maxi(iz - 1, 0) * n + ix]
			verts[i] = Vector3(ix * STEP - half, heights[i], iz * STEP - half)
			normals[i] = Vector3(-dx, STEP * 2.0, -dz).normalized()
			if ix < n - 1 and iz < n - 1:
				index.append_array([i, i + 1, i + n, i + 1, i + n + 1, i + n])
	terrain_arrays.resize(Mesh.ARRAY_MAX)
	terrain_arrays[Mesh.ARRAY_VERTEX] = verts
	terrain_arrays[Mesh.ARRAY_NORMAL] = normals
	terrain_arrays[Mesh.ARRAY_INDEX] = index
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, terrain_arrays)

	var body := StaticBody3D.new()
	body.name = "Terrain"
	body.add_to_group("terrain")
	var shape := CollisionShape3D.new()
	shape.shape = mesh.create_trimesh_shape()
	body.add_child(shape)
	add_child(body)


var terrain_arrays := []

## Colour the ground. Runs after the camps are placed, so they get worn earth.
func _paint_terrain() -> void:
	var verts: PackedVector3Array = terrain_arrays[Mesh.ARRAY_VERTEX]
	var normals: PackedVector3Array = terrain_arrays[Mesh.ARRAY_NORMAL]
	var colors := PackedColorArray()
	colors.resize(verts.size())
	for i in verts.size():
		var v := verts[i]
		var up := normals[i].y
		colors[i] = _ground(v.x, v.z, v.y, sqrt(1.0 - up * up) / up)
	terrain_arrays[Mesh.ARRAY_COLOR] = colors
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, terrain_arrays)
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = _shader_mat("terrain")
	add_child(mi)


func _shader_mat(shader: String) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/%s.gdshader" % shader)
	return m


## Exact height of the terrain mesh (height_at is the smooth surface it approximates).
func ground_at(x: float, z: float) -> float:
	var fx := clampf((x + SIZE * 0.5) / STEP, 0.0, grid_n - 1.001)
	var fz := clampf((z + SIZE * 0.5) / STEP, 0.0, grid_n - 1.001)
	var ix := int(fx)
	var iz := int(fz)
	fx -= ix
	fz -= iz
	var i := iz * grid_n + ix
	var b := heights[i + 1]
	var c := heights[i + grid_n]
	if fx + fz < 1.0:
		return heights[i] + (b - heights[i]) * fx + (c - heights[i]) * fz
	var d := heights[i + grid_n + 1]
	return d + (c - d) * (1.0 - fx) + (b - d) * (1.0 - fz)


# --- Grass -----------------------------------------------------------------

func _tuft_mesh() -> ArrayMesh:
	var v := PackedVector3Array()
	var uv := PackedVector2Array()
	for i in 9:
		var a := i * 2.4
		var root := Vector3(cos(a), 0, sin(a)) * 0.33 * sqrt((i + 0.5) / 9.0)
		var lean := Vector3(cos(a * 1.7), 0, sin(a * 1.7)) * 0.13
		var side := Vector3(-sin(a * 1.3), 0, cos(a * 1.3)) * 0.026
		var h := 0.27 + 0.22 * fposmod(i * 0.618, 1.0)
		var mid := root + lean * 0.35 + Vector3(0, h * 0.55, 0)
		var tip := root + lean + Vector3(0, h, 0)
		v.append_array([root - side, root + side, mid + side * 0.8, root - side, mid + side * 0.8, mid - side * 0.8, mid - side * 0.8, mid + side * 0.8, tip])
		uv.append_array([Vector2(0, 0), Vector2(1, 0), Vector2(1, 0.55), Vector2(0, 0), Vector2(1, 0.55), Vector2(0, 0.55), Vector2(0, 0.55), Vector2(1, 0.55), Vector2(0.5, 1)])
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = v
	arrays[Mesh.ARRAY_TEX_UV] = uv
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	mesh.surface_set_material(0, _shader_mat("grass"))
	return mesh


## Tall grass in square chunks, so far-off ones are skipped whole.
func _grow_grass() -> void:
	var mesh := _tuft_mesh()
	var per_chunk := int(GRASS_CHUNK * GRASS_CHUNK * TUFTS_PER_M2)
	var cells := int(RADIUS * 2.0 / GRASS_CHUNK) + 1
	for cz in cells:
		for cx in cells:
			var ox := -RADIUS + cx * GRASS_CHUNK
			var oz := -RADIUS + cz * GRASS_CHUNK
			var mid := Vector3(ox + GRASS_CHUNK * 0.5, 0, oz + GRASS_CHUNK * 0.5)
			mid.y = ground_at(mid.x, mid.z)
			var xforms: Array[Transform3D] = []
			var tints: Array[Color] = []
			for i in per_chunk:
				var x := ox + rng.randf() * GRASS_CHUNK
				var z := oz + rng.randf() * GRASS_CHUNK
				var h := ground_at(x, z)
				if h < 1.0:
					continue
				var c := _ground(x, z, h, absf(ground_at(x + 1.0, z) - h) + absf(ground_at(x, z + 1.0) - h))
				if rng.randf() > c.a:
					continue
				var s := rng.randf_range(0.7, 1.25) * lerpf(0.6, 1.0, c.a)
				xforms.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(1.0, s, 1.0)), Vector3(x, h - 0.02, z) - mid))
				var k := rng.randf_range(0.88, 1.14)
				tints.append(Color(c.r * k, c.g * k, c.b * k).srgb_to_linear())
			if xforms.is_empty():
				continue
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.use_colors = true
			mm.mesh = mesh
			mm.instance_count = xforms.size()
			for i in xforms.size():
				mm.set_instance_transform(i, xforms[i])
				mm.set_instance_color(i, tints[i])
			var mmi := MultiMeshInstance3D.new()
			mmi.multimesh = mm
			mmi.position = mid
			_ground_cover.append(mmi)
			mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(mmi)


var _ground_cover: Array[MultiMeshInstance3D] = []

## Flatten grass and flowers inside a square, so they don't grow up through a floor.
func clear_grass(place: Transform3D, half: float) -> void:
	var inv := place.affine_inverse()
	for mmi in _ground_cover:
		var gap := Vector2(mmi.position.x - place.origin.x, mmi.position.z - place.origin.z)
		if mmi.position != Vector3.ZERO and maxf(absf(gap.x), absf(gap.y)) > GRASS_CHUNK * 0.5 + half * 1.5:
			continue
		for k in mmi.multimesh.instance_count:
			var xf := mmi.multimesh.get_instance_transform(k)
			var p := inv * (mmi.position + xf.origin)
			if absf(p.x) < half + 0.1 and absf(p.z) < half + 0.1:
				mmi.multimesh.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ONE * 0.001), xf.origin - Vector3(0, 3, 0)))


func _build_water() -> void:
	var water := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(1200, 1200)
	water.mesh = plane
	water.material_override = _shader_mat("water")
	water.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	water.position.y = 0.0
	add_child(water)


## Random point on dry land between min_h and max_h, or Vector3.INF if none found.
func random_land_point(min_h: float = 1.0, max_h: float = 99.0, max_slope: float = 0.6) -> Vector3:
	for i in 60:
		var p := Vector2(rng.randf_range(-RADIUS, RADIUS), rng.randf_range(-RADIUS, RADIUS))
		var h := height_at(p.x, p.y)
		if h >= min_h and h <= max_h and slope_at(p.x, p.y) <= max_slope and not _keep_clear(p.x, p.y):
			return Vector3(p.x, h, p.y)
	return Vector3.INF


## Land point in a ring around a centre (used for enemy spawns).
func land_point_near(center: Vector3, min_r: float, max_r: float) -> Vector3:
	for i in 40:
		var ang := rng.randf() * TAU
		var r := rng.randf_range(min_r, max_r)
		var x := center.x + cos(ang) * r
		var z := center.z + sin(ang) * r
		var h := height_at(x, z)
		if h > 0.8:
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
	q.exclude = [get_tree().get_first_node_in_group("terrain").get_rid()]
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


func spawn_point() -> Vector3:
	# Search outward from the centre for flat, dry ground.
	for r in range(0, 80, 4):
		for k in 12:
			var ang := k * TAU / 12.0
			var x := cos(ang) * r
			var z := sin(ang) * r
			var h := height_at(x, z)
			if h > 1.5 and h < 10.0 and slope_at(x, z) < 0.4:
				return Vector3(x, h + 0.5, z)
	return Vector3(0, height_at(0, 0) + 2.0, 0)


func _scatter() -> void:
	var props := Node3D.new()
	props.name = "Props"
	add_child(props)
	_build_camps(props)
	_paint_terrain()
	_place(props, 270, 1.8, 13.0, 0.7, "tree")
	_place(props, 110, 1.0, 99.0, 1.2, "rock")
	_place(props, 30, 5.0, 99.0, 1.2, "gold")
	_place(props, 55, 1.5, 10.0, 0.6, "bush")
	_scatter_decor()

	var chests: Array[Vector3] = []
	var tries := 0
	while chests.size() < 20 and tries < 400:
		tries += 1
		var p := random_land_point(1.2, 11.0, 0.4)
		if p == Vector3.INF:
			continue
		var ok := true
		for c in chests:
			if c.distance_to(p) < 18.0:
				ok = false
				break
		if not ok:
			continue
		chests.append(p)
		var obj: Node3D = Totem.new() if chests.size() % 4 == 0 else Chest.new()
		props.add_child(obj)
		obj.position = p
		obj.rotation.y = rng.randf() * TAU
	_scatter_crates(props)


## Survival has no chests or totems: more crates stand in their place, stocked for it. Also numbers
## every prop, so a save can tell which are gone.
func to_survival() -> void:
	var props := get_node("Props")
	var n := 0
	for c in props.get_children():
		if c.is_in_group("chest") or c.is_in_group("totem"):
			var p: Vector3 = c.position
			props.remove_child(c)
			c.queue_free()
			_add_crate(props, p, n % 3 == 0)
			n += 1
	for i in props.get_child_count():
		var c := props.get_child(i)
		c.set_meta("uid", i)
		if c.is_in_group("loot"):
			c.grid.items.clear()
			Loot.fill(c.grid, "crate")


## Each morning, a few of the places you've emptied turn up something new.
func restock() -> void:
	for c in get_node("Props").get_children():
		if c.is_in_group("loot") and c.is_empty() and randf() < 0.25:
			Loot.fill(c.grid, "crate")


## Flatten the grass under something you built.
func clear_for(id: String, place: Transform3D) -> void:
	if id in ["floor", "campfire", "chest", "bed", "barrel"]:
		clear_grass(place, 1.25 if id == "floor" else (1.0 if id == "bed" else 0.75))


## Free crates and barrels to search.
func _scatter_crates(props: Node3D) -> void:
	for i in 24 - CAMPS * 4:
		var p := random_land_point(1.0, 11.0, 0.4)
		if p == Vector3.INF:
			continue
		_add_crate(props, p, i % 3 == 0)


func _add_crate(props: Node3D, p: Vector3, barrel: bool) -> void:
	var c := Loot.new()
	if barrel:
		c.title = "Barrel"
		c.model_path = DIR + "barrel.glb"
		c.model_height = 0.92
		c.grid = Game.InvGrid.new(4, 4)
	Loot.fill(c.grid, "crate")
	props.add_child(c)
	c.position = p
	c.rotation.y = rng.randf() * TAU


# --- Camps -----------------------------------------------------------------

func _keep_clear(x: float, z: float) -> bool:
	for c in camps:
		if Vector2(c.x - x, c.z - z).length() < CAMP_CLEAR:
			return true
	return Vector2(start.x - x, start.z - z).length() < 5.0  # nor on top of the player


## Abandoned camps on flat ground, well apart. Each holds four things to search.
func _build_camps(props: Node3D) -> void:
	var spots: Array[Vector3] = []
	for gap in [50.0, 35.0, 22.0]:
		for i in 60:
			if spots.size() >= CAMPS:
				break
			var p := random_land_point(2.0, 9.0, 0.22)
			if p == Vector3.INF or p.distance_to(start) < 22.0 or spots.any(func(o): return o.distance_to(p) < gap):
				continue
			spots.append(p)
	camps = spots
	for i in camps.size():
		_build_camp(props, camps[i], i)


func _build_camp(props: Node3D, c: Vector3, index: int) -> void:
	var turn := rng.randf() * TAU
	camp_turns.append(turn)
	var at := func(angle: float, r: float) -> Vector3:
		var x := c.x + sin(turn + angle) * r
		var z := c.z + cos(turn + angle) * r
		return Vector3(x, ground_at(x, z), z)
	_solid(props, "campfire", c, 0.0)
	_solid(props, "tent", at.call(0.0, 4.6), turn + PI)
	_solid(props, "log", at.call(1.9, 2.3), turn + 1.9)
	_solid(props, "sandbags", at.call(PI, 6.2), turn + PI)
	if index < 2:
		_solid(props, "watchtower", at.call(-1.75, 6.4), turn)
	for k in 4:
		_add_crate(props, at.call([0.75, 1.0, 2.6, -0.65][k], [4.4, 5.3, 5.0, 4.6][k]), k == 1 or k == 2)


## Scenery you can't walk through.
func _solid(props: Node3D, model: String, p: Vector3, turn: float) -> void:
	var m := Models.spawn(DIR + model + ".glb")
	props.add_child(m)
	m.position = p
	m.rotation.y = turn
	for mi in m.find_children("*", "MeshInstance3D", true, false):
		var body := StaticBody3D.new()
		var col := CollisionShape3D.new()
		var shape: ConcavePolygonShape3D = mi.mesh.create_trimesh_shape()
		shape.backface_collision = true
		col.shape = shape
		body.add_child(col)
		mi.add_child(body)


func _make(kind: String) -> Node3D:
	if kind == "bush":
		return Bush.new()
	var r := ResourceNode.new()
	r.kind = kind
	return r


func _place(parent: Node3D, amount: int, min_h: float, max_h: float, max_slope: float, kind: String) -> void:
	for i in amount:
		var p := random_land_point(min_h, max_h, max_slope)
		if kind == "tree":  # gather into groves, leaving open meadow between
			for k in 6:
				if p == Vector3.INF or patches.get_noise_2d(p.x, p.z) < -0.04 or rng.randf() < 0.12:
					break
				p = random_land_point(min_h, max_h, max_slope)
		if p == Vector3.INF:
			continue
		var node := _make(kind)
		node.position = p - Vector3(0, 0.15, 0)  # set before _ready so props can pick a biome look
		node.rotation.y = rng.randf() * TAU
		parent.add_child(node)


const DECOR := {
	"fern": [420, 2.0, 13.0, 1.0],
	"flowers_white": [160, 1.8, 11.0, 1.0],
	"flowers_yellow": [160, 1.8, 11.0, 1.0],
	"mushrooms": [70, 2.0, 13.0, 1.2],
}


## Non-colliding ground clutter, drawn with one MultiMesh per model so it stays cheap.
func _scatter_decor() -> void:
	for path in DECOR:
		var cfg: Array = DECOR[path]
		var src := Models.spawn(DIR + path + ".glb")
		var mi := src.find_children("*", "MeshInstance3D", true, false)
		if mi.is_empty():
			src.free()
			continue
		var mesh: Mesh = (mi[0] as MeshInstance3D).mesh
		src.free()
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = mesh
		var xforms: Array[Transform3D] = []
		for i in int(cfg[0]):
			var p := random_land_point(cfg[1], cfg[2], 0.8)
			if p == Vector3.INF:
				continue
			var s: float = cfg[3] * rng.randf_range(0.7, 1.4)
			var basis := Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3.ONE * s)
			xforms.append(Transform3D(basis, p - Vector3(0, 0.05, 0)))
		mm.instance_count = xforms.size()
		for i in xforms.size():
			mm.set_instance_transform(i, xforms[i])
		var mmi := MultiMeshInstance3D.new()
		mmi.multimesh = mm
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_ground_cover.append(mmi)
		add_child(mmi)
