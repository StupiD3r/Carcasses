extends Node3D
## One chunk of the map: rolling meadow and forest, shore, tall grass, camps and scattered props.
## Everything in here is measured from the chunk's own middle. The world decides when it's built.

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
const LINK_UID := 10000      # numbers for props on the strips between chunks start here
const RESTOCK := 0.08        # chance each morning that a place you've searched has something new
const FAR_STEP := 5.5        # ground detail when seen from another chunk
# What's outside your view isn't drawn, but only by the batch: these are how big the squares are.
const PATCH := 44.0          # ground, plants and litter
const FAR_PATCH := 110.0     # the trees of other chunks
const LITTER_SEEN := 95.0    # small things aren't drawn from further off than this

var world: Node3D
var cell := Vector2i.ZERO
var rng := RandomNumberGenerator.new()
var heights := PackedFloat32Array()
var grid_n := 0
var camps: Array[Vector3] = []
var camp_turns: Array[float] = []  # which way each one faces
var start := Vector3.INF     # where the player appears, in the middle chunk
var tree_spots := []         # [place, turn]
var planned := false

var content: Node3D          # all there is on it; taken out of the game while you're elsewhere
var props: Node3D
var floor_shape: CollisionShape3D
var far_look: Node3D         # what other chunks see
var built := false
var active := false          # in the game right now
var has_far := false
var stale := false           # graphics settings changed while away
var stowed: Array[Node] = [] # infected put away with it
var left_at := 0.0           # the world's clock then
var loose: Array[Node] = []  # props still waiting to go back in


## Work out where the camps and trees go. Outlying chunks do it early, for their outlines.
func _plan() -> void:
	if planned:
		return
	planned = true
	find_camps()
	if cell != Vector2i.ZERO:
		await _pick_trees()


## Make the real thing, hidden until it's finished.
func build() -> void:
	await _plan()
	content = Node3D.new()
	content.visible = false
	add_child(content)
	await _build_terrain()
	await _scatter()
	await _dress_links()
	await _scatter_litter()
	await _grow_grass()
	apply_graphics()
	props.child_exiting_tree.connect(world._solid_changed)
	built = true


## Bring it into the game, a few things at a time.
func wake() -> void:
	if content.get_parent() == null:
		loose = props.get_children()
		for c in loose:
			props.remove_child(c)
			if c.is_in_group("bush"):
				c.pass_time(world.clock - left_at)
		left_at = world.clock
		content.visible = false
		add_child(content)
		await world.rest()
		world.ground.add_child(floor_shape)
		await world.rest()
		loose.reverse()
		while not loose.is_empty():
			props.add_child(loose.pop_back())
			await world.rest()
	active = true
	if stale:
		stale = false
		apply_graphics()
	content.visible = true
	if far_look:
		far_look.visible = false


func all_props() -> Array[Node]:
	return props.get_children() + loose


## Take it out again. Kept in memory, so coming back is quick and nothing is forgotten.
func sleep() -> void:
	active = false
	left_at = world.clock
	_far_trees()  # some may have been cut down
	far_look.visible = true
	remove_child(content)
	world.ground.remove_child(floor_shape)


func _notification(what: int) -> void:
	if what == NOTIFICATION_PREDELETE:  # what's put away belongs to nobody else
		for e in stowed + loose:
			if is_instance_valid(e):
				e.free()
		if is_instance_valid(content) and content.get_parent() == null:
			content.free()
		if is_instance_valid(floor_shape) and floor_shape.get_parent() == null:
			floor_shape.free()


## Grass and trees, as detailed as the player's settings ask for.
func apply_graphics() -> void:
	var g: Dictionary = Settings.look()
	var reach: float = g["grass"]
	for mmi in _ground_cover:
		if mmi.has_meta("wide"):
			continue  # plants and litter
		mmi.visibility_range_end = reach + GRASS_CHUNK * 0.75
		mmi.multimesh.visible_instance_count = int(mmi.multimesh.instance_count * g["thick"])  # they're in random order
		var mat: ShaderMaterial = mmi.multimesh.mesh.surface_get_material(0)
		mat.set_shader_parameter("fade_start", reach * 0.57)
		mat.set_shader_parameter("fade_end", reach * 0.97)
	for part in get_tree().get_nodes_in_group("tree_part"):
		Models.set_tree_range(part)


# --- Shape -----------------------------------------------------------------

## The island by itself.
func _base(x: float, z: float) -> float:
	var wx := x + position.x
	var wz := z + position.z
	var d: float = Vector2(x, z).length() / RADIUS - world.coast.get_noise_2d(wx, wz) * 0.3
	var mask := 1.0 - smoothstep(0.5, 1.0, d)
	var n: float = world.noise.get_noise_2d(wx, wz) * 0.5 + 0.5
	var h: float = (2.0 + n * n * MAX_H + world.detail.get_noise_2d(wx, wz) * 0.8) * mask
	return h - 7.0 * (1.0 - mask) - 0.6


## With the strips of land that join it to its neighbours. Those only ever fill in water.
func height_at(x: float, z: float) -> float:
	var h := _base(x, z)
	if h >= 0.9:
		return h
	h = lerpf(h, world.SEABED, smoothstep(96.0, SIZE * 0.5, maxf(absf(x), absf(z))))  # so the edges meet
	return lerpf(h, maxf(h, world.neck_at(cell, x, z)), 1.0 - smoothstep(0.3, 0.9, h))


func slope_at(x: float, z: float) -> float:
	var dx := _base(x + 1.0, z) - _base(x - 1.0, z)
	var dz := _base(x, z + 1.0) - _base(x, z - 1.0)
	return Vector2(dx, dz).length() * 0.5


## Ground colour (sRGB) with how much grass grows there in alpha.
func _ground(x: float, z: float, h: float, slope: float) -> Color:
	var wx := x + position.x
	var wz := z + position.z
	var k: float = world.patches.get_noise_2d(wx * 1.7 + 300.0, wz * 1.7)
	var c := GRASS.lerp(GRASS_DRY, clampf(k * 2.2, 0.0, 1.0)).lerp(GRASS_DARK, clampf(-k * 2.2, 0.0, 1.0))
	var grass := 1.0
	var bare := smoothstep(0.24, 0.36, world.detail.get_noise_2d(wx * 0.8 - 90.0, wz * 0.8))
	for camp in camps:
		bare = maxf(bare, 1.0 - smoothstep(2.0, 6.0, Vector2(camp.x - x, camp.z - z).length()))
	if h < 2.2:  # no beach where the land carries on into the next chunk
		h = lerpf(h, 2.2, smoothstep(1.0, 2.0, world.neck_at(cell, x, z)))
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
		await world.rest()

	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	var index := PackedInt32Array()
	verts.resize(n * n)
	normals.resize(n * n)
	var beyond := func(ix: int, iz: int) -> float:  # past the edge, ask the chunk next door
		if ix >= 0 and iz >= 0 and ix < n and iz < n:
			return heights[iz * n + ix]
		return world.height_at(position.x + ix * STEP - half, position.z + iz * STEP - half)
	for iz in n:
		for ix in n:
			var i := iz * n + ix
			var dx: float
			var dz: float
			if ix > 0 and iz > 0 and ix < n - 1 and iz < n - 1:
				dx = heights[i + 1] - heights[i - 1]
				dz = heights[i + n] - heights[i - n]
			else:
				dx = beyond.call(ix + 1, iz) - beyond.call(ix - 1, iz)
				dz = beyond.call(ix, iz + 1) - beyond.call(ix, iz - 1)
			verts[i] = Vector3(ix * STEP - half, heights[i], iz * STEP - half)
			normals[i] = Vector3(-dx, STEP * 2.0, -dz).normalized()
			if ix < n - 1 and iz < n - 1:
				index.append_array([i, i + 1, i + n, i + 1, i + n + 1, i + n])
		await world.rest()
	terrain_arrays.resize(Mesh.ARRAY_MAX)
	terrain_arrays[Mesh.ARRAY_VERTEX] = verts
	terrain_arrays[Mesh.ARRAY_NORMAL] = normals
	terrain_arrays[Mesh.ARRAY_INDEX] = index
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, terrain_arrays)

	floor_shape = CollisionShape3D.new()
	floor_shape.shape = mesh.create_trimesh_shape()
	floor_shape.position = position
	await world.rest()
	world.ground.add_child(floor_shape)
	await world.rest()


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
		if i % 32 == 0:
			await world.rest()
	terrain_arrays[Mesh.ARRAY_COLOR] = colors
	var mat := shader_mat("terrain")
	var wide := roundi(PATCH / STEP)
	for iz in range(0, grid_n - 1, wide):
		for ix in range(0, grid_n - 1, wide):
			var mi := MeshInstance3D.new()
			mi.mesh = _ground_patch(ix, iz, wide)
			mi.material_override = mat
			content.add_child(mi)
			await world.rest()


## One square of the ground, cut out of the whole.
func _ground_patch(from_x: int, from_z: int, wide: int) -> ArrayMesh:
	var n := wide + 1
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	for kind in [Mesh.ARRAY_VERTEX, Mesh.ARRAY_NORMAL, Mesh.ARRAY_COLOR]:
		var part = terrain_arrays[kind].slice(0, 0)
		for iz in n:
			var row := (from_z + iz) * grid_n + from_x
			part.append_array(terrain_arrays[kind].slice(row, row + n))
		arrays[kind] = part
	var index := PackedInt32Array()
	for iz in wide:
		for ix in wide:
			var i := iz * n + ix
			index.append_array([i, i + 1, i + n, i + 1, i + n + 1, i + n])
	arrays[Mesh.ARRAY_INDEX] = index
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh


## Many copies of one mesh, batched by square so the squares behind you can be left out.
func _batch(mesh: Mesh, xforms: Array, patch: float) -> Array[MultiMeshInstance3D]:
	var squares := {}
	for xf: Transform3D in xforms:
		squares.get_or_add(Vector2i(floori((xf.origin.x + SIZE * 0.5) / patch), floori((xf.origin.z + SIZE * 0.5) / patch)), []).append(xf)
	var out: Array[MultiMeshInstance3D] = []
	for sq: Vector2i in squares:
		var mid := Vector3((sq.x + 0.5) * patch - SIZE * 0.5, 0, (sq.y + 0.5) * patch - SIZE * 0.5)
		mid.y = squares[sq][0].origin.y
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = mesh
		mm.instance_count = squares[sq].size()
		for i in mm.instance_count:
			mm.set_instance_transform(i, squares[sq][i].translated(-mid))
		var mmi := MultiMeshInstance3D.new()
		mmi.multimesh = mm
		mmi.position = mid
		mmi.set_meta("wide", patch)
		out.append(mmi)
	return out


## Plants and litter on the ground: gone from far off, and cleared along with the grass.
func _cover(mesh: Mesh, xforms: Array, shadows: bool) -> void:
	for mmi in _batch(mesh, xforms, PATCH):
		mmi.visibility_range_end = LITTER_SEEN
		if not shadows:
			mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_ground_cover.append(mmi)
		content.add_child(mmi)


static func shader_mat(shader: String) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/%s.gdshader" % shader)
	if shader == "terrain":
		m.set_shader_parameter("surfaces", Models.surfaces())
	return m


## Exact height of the terrain mesh (height_at is the smooth surface it approximates).
func ground_at(x: float, z: float) -> float:
	if heights.is_empty():
		return height_at(x, z)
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
	mesh.surface_set_material(0, shader_mat("grass"))
	return mesh


## Tall grass in square patches, so far-off ones are skipped whole.
func _grow_grass() -> void:
	var mesh := _tuft_mesh()
	var per_chunk := int(GRASS_CHUNK * GRASS_CHUNK * TUFTS_PER_M2)
	var cells := ceili(SIZE / GRASS_CHUNK)
	for cz in cells:
		for cx in cells:
			var ox := -SIZE * 0.5 + cx * GRASS_CHUNK
			var oz := -SIZE * 0.5 + cz * GRASS_CHUNK
			var mid := Vector3(ox + GRASS_CHUNK * 0.5, 0, oz + GRASS_CHUNK * 0.5)
			mid.y = ground_at(mid.x, mid.z)
			var xforms: Array[Transform3D] = []
			var tints: Array[Color] = []
			for i in per_chunk:
				if i % 16 == 0:
					await world.rest()
				var x := ox + rng.randf() * GRASS_CHUNK
				var z := oz + rng.randf() * GRASS_CHUNK
				if x > SIZE * 0.5 or z > SIZE * 0.5:
					continue  # the next chunk's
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
			content.add_child(mmi)


var _ground_cover: Array[MultiMeshInstance3D] = []

## Flatten grass and flowers inside a square, so they don't grow up through a floor.
func clear_grass(place: Transform3D, half: float) -> void:
	var inv := place.affine_inverse()
	for mmi in _ground_cover:
		var gap := Vector2(mmi.position.x - place.origin.x, mmi.position.z - place.origin.z)
		if maxf(absf(gap.x), absf(gap.y)) > mmi.get_meta("wide", GRASS_CHUNK) * 0.5 + half * 1.5:
			continue
		for k in mmi.multimesh.instance_count:
			var xf := mmi.multimesh.get_instance_transform(k)
			var p := inv * (mmi.position + xf.origin)
			if absf(p.x) < half + 0.1 and absf(p.z) < half + 0.1:
				mmi.multimesh.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ONE * 0.001), xf.origin - Vector3(0, 3, 0)))


## Random point on dry land between min_h and max_h, or Vector3.INF if none found.
func random_land_point(min_h: float = 1.0, max_h: float = 99.0, max_slope: float = 0.6) -> Vector3:
	for i in 60:
		var p := Vector2(rng.randf_range(-RADIUS, RADIUS), rng.randf_range(-RADIUS, RADIUS))
		var h := _base(p.x, p.y)
		if h >= min_h and h <= max_h and slope_at(p.x, p.y) <= max_slope and not _keep_clear(p.x, p.y):
			return Vector3(p.x, h, p.y)
	return Vector3.INF


func spawn_point() -> Vector3:
	# Search outward from the centre for flat, dry ground.
	for r in range(0, 80, 4):
		for k in 12:
			var ang := k * TAU / 12.0
			var x := cos(ang) * r
			var z := sin(ang) * r
			var h := _base(x, z)
			if h > 1.5 and h < 10.0 and slope_at(x, z) < 0.4:
				return Vector3(x, h + 0.5, z)
	return Vector3(0, _base(0, 0) + 2.0, 0)


func _scatter() -> void:
	props = Node3D.new()
	props.name = "Props"
	content.add_child(props)
	await _build_camps()
	await _paint_terrain()
	if tree_spots.is_empty():
		await _pick_trees()
	for spot in tree_spots:
		_put("tree", spot[0], spot[1])
		await world.rest()
	await _place(110, 1.0, 99.0, 1.2, "rock")
	await _place(30, 5.0, 99.0, 1.2, "gold")
	await _place(55, 1.5, 10.0, 0.6, "bush")
	await _scatter_decor()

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
		await world.rest()
	_scatter_crates()


## The run begins, or began before this was built.
func begin(survival: bool) -> void:
	if survival:
		_to_survival()


## Survival has no chests or totems: more crates stand in their place, stocked for it. Also numbers
## every prop, so a save can tell which are gone.
func _to_survival() -> void:
	var n := 0
	for c in props.get_children():
		if c.is_in_group("chest") or c.is_in_group("totem"):
			var p: Vector3 = c.position
			props.remove_child(c)
			c.queue_free()
			_add_crate(p, n % 3 == 0)
			n += 1
	var home := 0
	var between := 0
	for c in props.get_children():
		if c.has_meta("link"):
			c.set_meta("uid", LINK_UID + between)
			between += 1
		else:
			c.set_meta("uid", home)
			home += 1
		if c.is_in_group("bush") and c.get_meta("uid") % Bush.BEARING != 0:
			c.make_barren()
		if c.is_in_group("loot"):
			c.grid.items.clear()
			Loot.fill(c.grid, "crate")


## Each morning, a few of the places you've searched turn up something new, whatever you left there.
func restock() -> void:
	for c in all_props():
		if c.is_in_group("loot") and not c.grid.items.any(func(it): return it.hidden) and randf() < RESTOCK:
			Loot.fill(c.grid, "crate")
			c.settle_lid()


## Free crates and barrels to search.
func _scatter_crates() -> void:
	for i in 24 - CAMPS * 4:
		var p := random_land_point(1.0, 11.0, 0.4)
		if p == Vector3.INF:
			continue
		_add_crate(p, i % 3 == 0)


func _add_crate(p: Vector3, barrel: bool) -> Node3D:
	var c := Loot.new()
	var look := absi(hash(p))  # by place, so a saved island looks the same again
	c.model_path = DIR + ["crate.glb", "crate_b.glb", "ammo_box.glb"][look % 3]
	if barrel:
		c.title = "Barrel"
		c.model_path = DIR + ["barrel.glb", "barrel_b.glb"][look % 2]
		c.model_height = 0.92
		c.grid = Game.InvGrid.new(4, 4)
	Loot.fill(c.grid, "crate")
	props.add_child(c)
	c.position = p
	c.rotation.y = rng.randf() * TAU
	return c


# --- Camps -----------------------------------------------------------------

func _keep_clear(x: float, z: float) -> bool:
	for c in camps:
		if Vector2(c.x - x, c.z - z).length() < CAMP_CLEAR:
			return true
	return Vector2(start.x - x, start.z - z).length() < 5.0  # nor on top of the player


var _camps_found := false

## Abandoned camps on flat ground, well apart. Each holds four things to search. Always the first thing
## a chunk settles, so it can be asked for early.
func find_camps() -> void:
	if _camps_found:
		return
	_camps_found = true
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


func _build_camps() -> void:
	for i in camps.size():
		_build_camp(camps[i], i)
		await world.rest()


func _build_camp(c: Vector3, index: int) -> void:
	var turn := rng.randf() * TAU
	camp_turns.append(turn)
	var at := func(angle: float, r: float) -> Vector3:
		var x := c.x + sin(turn + angle) * r
		var z := c.z + cos(turn + angle) * r
		return Vector3(x, ground_at(x, z), z)
	_solid("campfire", c, 0.0)
	_solid(["tent", "tent_b"][absi(hash(c)) % 2], at.call(0.0, 4.6), turn + PI)
	_solid("log", at.call(1.9, 2.3), turn + 1.9)
	_solid("sandbags", at.call(PI, 6.2), turn + PI)
	if index < 2:
		_solid("watchtower", at.call(-1.75, 6.4), turn)
	# Odds and ends, which are only there to look at: [model, angle, how far out, which way it faces].
	for it in [["lantern", 0.55, 2.9, 2.2], ["camp_gear", -1.05, 2.7, 1.2], [["sign_a", "sign_b"][index % 2], PI + 0.62, 8.4, PI + 0.62]]:
		var p: Vector3 = at.call(it[1], it[2])
		_dressing.get_or_add(it[0], []).append(Transform3D(Basis(Vector3.UP, turn + it[3]), p))
	for k in 4:
		_add_crate(at.call([0.75, 1.0, 2.6, -0.65][k], [4.4, 5.3, 5.0, 4.6][k]), k == 1 or k == 2)


var _dressing := {}  # model -> where it stands

## Scenery you can't walk through.
func _solid(model: String, p: Vector3, turn: float) -> void:
	var m := Models.spawn(DIR + model + ".glb")
	props.add_child(m)
	m.position = p
	m.rotation.y = turn
	for part in _shapes_of(model):
		var body := StaticBody3D.new()
		var col := CollisionShape3D.new()
		col.shape = part[0]
		body.add_child(col)
		body.transform = part[1]
		m.add_child(body)


static var _shapes := {}  # model -> [[shape, where it sits], ...]

## What you bump into. Finely detailed models have a light stand-in under shapes/ for this.
func _shapes_of(model: String) -> Array:
	if not _shapes.has(model):
		var light := DIR + "shapes/" + model + ".glb"
		var src: Node3D = load(light if ResourceLoader.exists(light) else DIR + model + ".glb").instantiate()
		var parts := []
		for mi: MeshInstance3D in src.find_children("*", "MeshInstance3D", true, false):
			if mi.name == "soft":  # ropes and pegs
				continue
			var shape: ConcavePolygonShape3D = mi.mesh.create_trimesh_shape()
			shape.backface_collision = true
			var at := mi.transform
			var up := mi.get_parent()
			while up != src and up is Node3D:
				at = up.transform * at
				up = up.get_parent()
			parts.append([shape, at])
		src.free()
		_shapes[model] = parts
	return _shapes[model]


func _make(kind: String) -> Node3D:
	if kind == "bush":
		return Bush.new()
	var r := ResourceNode.new()
	r.kind = kind
	return r


func _place(amount: int, min_h: float, max_h: float, max_slope: float, kind: String) -> void:
	for i in amount:
		var p := random_land_point(min_h, max_h, max_slope)
		if p == Vector3.INF:
			continue
		_put(kind, p, rng.randf() * TAU)
		await world.rest()


func _put(kind: String, p: Vector3, turn: float) -> Node3D:
	var node := _make(kind)
	node.position = p - Vector3(0, 0.15, 0)  # set before _ready so props can pick a biome look
	node.rotation.y = turn
	props.add_child(node)
	return node


## Trees gather into groves, leaving open meadow between.
func _pick_trees() -> void:
	var spots := []
	for i in 270:
		var p := random_land_point(1.8, 13.0, 0.7)
		for k in 6:
			if p == Vector3.INF or world.patches.get_noise_2d(p.x + position.x, p.z + position.z) < -0.04 or rng.randf() < 0.12:
				break
			p = random_land_point(1.8, 13.0, 0.7)
		if p != Vector3.INF:
			spots.append([p, rng.randf() * TAU])
		await world.rest()
	tree_spots = spots


## Trees, rocks and the odd crate along the strips of land between chunks.
func _dress_links() -> void:
	var dice := RandomNumberGenerator.new()  # its own, so the rest falls just as it did without them
	dice.seed = hash([rng.seed, "links"])
	var taken: Array[Vector2] = []
	for side: Vector2i in world.SIDES:
		if not world.tiles.has(cell + side):
			continue
		for kind in ["tree", "tree", "rock", "tree", "bush", "tree", "crate", "tree", "rock", "tree", "tree", "bush", "tree", "gold", "tree", "tree"]:
			for attempt in 12:
				var along := dice.randf_range(58.0, SIZE * 0.5 - 1.0)
				var across := dice.randf_range(-42.0, 42.0)
				var at := Vector2(along * side.x, across) if side.x != 0 else Vector2(across, along * side.y)
				var h := height_at(at.x, at.y)
				if h < 1.4 or _base(at.x, at.y) > 0.9 or taken.any(func(o): return o.distance_to(at) < 4.0):
					continue
				taken.append(at)
				var p := Vector3(at.x, h, at.y)
				var node := _add_crate(p, false) if kind == "crate" else _put(kind, p, dice.randf() * TAU)
				node.set_meta("link", true)
				break
			await world.rest()


# --- From afar -------------------------------------------------------------

## The outline other chunks see: coarse ground and simple trees, with nothing to bump into.
func build_far() -> void:
	await _plan()
	var n := roundi(SIZE / FAR_STEP) + 1
	var half := SIZE * 0.5
	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	var colors := PackedColorArray()
	var index := PackedInt32Array()
	for iz in n:
		for ix in n:
			var x := ix * FAR_STEP - half
			var z := iz * FAR_STEP - half
			var h := height_at(x, z)
			var up := Vector3(h - height_at(x + 2.0, z), 2.0, h - height_at(x, z + 2.0)).normalized()
			verts.append(Vector3(x, h, z))
			normals.append(up)
			colors.append(_ground(x, z, h, sqrt(1.0 - up.y * up.y) / up.y))
			if ix < n - 1 and iz < n - 1:
				var i := iz * n + ix
				index.append_array([i, i + 1, i + n, i + 1, i + n + 1, i + n])
			if ix % 8 == 0:
				await world.rest()
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_INDEX] = index
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	for it in ResourceNode.TREES:  # one a slice: loading them takes a moment the first time
		Models.outline(it[0])
		await world.rest()
	far_look = Node3D.new()
	far_look.visible = not active
	var land := MeshInstance3D.new()
	land.mesh = mesh
	land.material_override = shader_mat("terrain")
	land.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	far_look.add_child(land)
	add_child(far_look)
	_far_trees()
	has_far = true


func _far_trees() -> void:
	var spots := []
	if built:
		for c in props.get_children():
			if c is ResourceNode and c.kind == "tree" and not c.is_queued_for_deletion():
				spots.append([c.position, c.rotation.y])
	else:
		for s in tree_spots:
			spots.append([s[0] - Vector3(0, 0.15, 0), s[1]])
	var by_model := {}
	for s in spots:
		var look := ResourceNode.tree_look(s[0])
		by_model.get_or_add(look[0], []).append(Transform3D(Basis(Vector3.UP, s[1]).scaled(Vector3.ONE * look[1]), s[0]))
	for c in far_look.get_children().slice(1):
		far_look.remove_child(c)
		c.free()
	for path in by_model:
		var simple: Array = Models.outline(path)  # [mesh, where it sits on a tree 1 m tall]
		for mmi in _batch(simple[0], by_model[path].map(func(xf: Transform3D) -> Transform3D: return xf * simple[1]), FAR_PATCH):
			mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			far_look.add_child(mmi)


## Stumps, fallen branches, dry shrubs and loose stones, and driftwood along the shore: how many of
## each, and between which heights.
const LITTER := {
	"stump_a": [14, 1.9, 12.0],
	"stump_b": [16, 1.9, 12.0],
	"branch": [45, 1.9, 13.0],
	"driftwood_a": [14, 0.15, 1.1],
	"driftwood_b": [26, 0.1, 1.2],
	"pebbles": [45, 0.3, 14.0],
	"shrub": [70, 1.6, 13.0],
}


## You can step over these and build on top of them, so they're scenery and nothing more.
func _scatter_litter() -> void:
	var dice := RandomNumberGenerator.new()  # its own, so everything else falls where it always did
	dice.seed = hash([rng.seed, "wood"])
	var taken: Array[Vector2] = []
	for c in props.get_children():
		taken.append(Vector2(c.position.x, c.position.z))
	for model in LITTER:
		var cfg: Array = LITTER[model]
		var xforms: Array[Transform3D] = []
		for i in int(cfg[0]) * 40:
			if xforms.size() >= int(cfg[0]):
				break
			await world.rest()
			var at := Vector2(dice.randf_range(-RADIUS, RADIUS), dice.randf_range(-RADIUS, RADIUS))
			var turn := dice.randf() * TAU
			var h := ground_at(at.x, at.y)
			if h < cfg[1] or h > cfg[2] or _keep_clear(at.x, at.y) or taken.any(func(o): return o.distance_to(at) < 1.8):
				continue
			taken.append(at)
			# Lying along the slope.
			var up := Vector3(ground_at(at.x - 0.7, at.y) - ground_at(at.x + 0.7, at.y), 1.4, ground_at(at.x, at.y - 0.7) - ground_at(at.x, at.y + 0.7)).normalized()
			var lie := Basis(Quaternion(Vector3.UP, up)) * Basis(Vector3.UP, turn)
			xforms.append(Transform3D(lie.scaled(Vector3.ONE * dice.randf_range(0.8, 1.25)), Vector3(at.x, h - 0.03, at.y)))
		_strew(model, xforms)
	for model in _dressing:
		_strew(model, _dressing[model])


## Many of one model, drawn together. Clearing the grass clears these too.
func _strew(model: String, xforms: Array) -> void:
	if xforms.is_empty():
		return
	var src := Models.spawn(DIR + model + ".glb")
	var mi: MeshInstance3D = src.find_children("*", "MeshInstance3D", true, false)[0]
	var mesh := mi.mesh
	src.free()
	_cover(mesh, xforms, true)


const DECOR := {
	"fern": [420, 2.0, 13.0, 1.0],
	"flowers_white": [160, 1.8, 11.0, 1.0],
	"flowers_yellow": [160, 1.8, 11.0, 1.0],
	"mushrooms": [70, 2.0, 13.0, 1.2],
}


## Non-colliding ground clutter, drawn in batches so it stays cheap.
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
		var xforms: Array[Transform3D] = []
		for i in int(cfg[0]):
			var p := random_land_point(cfg[1], cfg[2], 0.8)
			if p == Vector3.INF:
				continue
			await world.rest()
			var s: float = cfg[3] * rng.randf_range(0.7, 1.4)
			var basis := Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3.ONE * s)
			xforms.append(Transform3D(basis, p - Vector3(0, 0.05, 0)))
		_cover(mesh, xforms, false)
