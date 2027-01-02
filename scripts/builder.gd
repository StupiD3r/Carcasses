extends Node3D
## Build mode: a ghost of the chosen piece that snaps to what's there, and the rules for placing it.

const Piece = preload("res://scripts/build_piece.gd")
const G := Piece.G
const H := Piece.H
const REACH := 7.0

var player
var active := false
var index := 0
var turn := 0
var ghost: Node3D
var ghost_id := ""
var at := Transform3D.IDENTITY
var problem := ""          # why it can't go here, or "" if it can
var support := 1.0
var grounded := false
var rest_on = null         # the piece a loose item stands on
var aimed = null           # the piece you're looking at
var place_cd := 0.0
var eye := Vector3.ZERO      # the line of sight, for snapping to things in mid-air
var look := Vector3.FORWARD
var open_air := false       # not looking straight at a piece
var sight := REACH
var mats: Array[StandardMaterial3D] = []


func _ready() -> void:
	top_level = true
	for c in [Color(0.55, 0.85, 0.6, 0.5), Color(0.9, 0.75, 0.3, 0.5), Color(0.9, 0.2, 0.15, 0.45)]:
		var m := StandardMaterial3D.new()
		m.albedo_color = c
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		m.grow = true  # a hair bigger, so it doesn't flicker against what's already there
		m.grow_amount = 0.006
		m.emission_enabled = true
		m.emission = Color(c.r, c.g, c.b) * 0.35
		mats.append(m)


func kind() -> String:
	return Piece.order()[index]


func toggle() -> void:
	active = not active
	turn = 0
	if not active:
		_drop_ghost()
	player._refresh_hand()


func stop() -> void:
	if active:
		toggle()


func cycle(step: int) -> void:
	index = wrapi(index + step, 0, Piece.order().size())
	turn = 0


func _drop_ghost() -> void:
	if ghost:
		ghost.queue_free()
	ghost = null
	ghost_id = ""


## Called by the player each physics step while building.
func tick(delta: float, controls: bool) -> void:
	place_cd -= delta
	_find_spot()
	_show_ghost()
	if not controls:
		return
	if Input.is_action_just_pressed("reload"):
		turn += 1
	# Every click counts; holding the button keeps placing as you look along.
	if Input.is_action_just_pressed("attack") or (Input.is_action_pressed("attack") and place_cd <= 0.0 and problem == ""):
		place_cd = 0.3
		place()
	if Input.is_action_just_pressed("aim") and aimed:
		dismantle(aimed)
	if Input.is_action_just_pressed("interact") and aimed:
		if aimed.hp < aimed.max_hp:
			mend(aimed)
		else:
			aimed.interact(player)


# --- Where it would go -----------------------------------------------------

func _find_spot() -> void:
	var cam: Camera3D = player.cam
	var from := cam.global_position
	var fwd := -cam.global_transform.basis.z
	var q := PhysicsRayQueryParameters3D.create(from, from + fwd * REACH, 1 | 8 | Piece.LAYER, [player.get_rid()])
	var r := get_world_3d().direct_space_state.intersect_ray(q)
	aimed = null
	var on_ground := false
	eye = from
	look = fwd
	open_air = r.is_empty() or r["collider"].is_in_group("terrain")
	sight = REACH if r.is_empty() else from.distance_to(r["position"])
	var aim := from + fwd * 4.5
	if not r.is_empty():
		aim = r["position"]
		var c = r["collider"]
		if c is Piece.Leaf:
			c = c.piece
		if c.is_in_group("building"):
			aimed = c
		on_ground = c.is_in_group("terrain")

	var d: Dictionary = Piece.DEFS[kind()]
	problem = ""
	rest_on = null
	var snapped := false
	if not d["points"].is_empty():
		snapped = _snap(d, aim)
	if not snapped:
		var yaw: float = player.rotation.y + turn * PI / 4.0
		at = Transform3D(Basis(Vector3.UP, yaw), aim)
		if d["points"].is_empty():
			if aimed:  # indoors, line up with the room
				var square: float = aimed.rotation.y + roundf((player.rotation.y - aimed.rotation.y) / (PI / 2)) * PI / 2
				at.basis = Basis(Vector3.UP, square + turn * PI / 4.0)
			var flat: bool = not r.is_empty() and r["normal"].y > 0.6
			rest_on = aimed if flat and aimed and not aimed.id in ["roof", "stairs"] else null
			if not on_ground and rest_on == null:
				problem = "Needs the ground or a floor"
		elif not on_ground:
			problem = "Look at the ground, or at something you built"
	if not snapped or d.get("ground", false):
		_fit_ground(d)
	_check(d)


## How far a spot is from where you're looking. Past the edge of a building the ground you see may
## be well below or behind it, so then go by how close the spot is to the line of sight.
func _off_aim(p: Vector3, aim: Vector3) -> float:
	if not open_air:
		return p.distance_to(aim)
	var along := clampf((p - eye).dot(look), 1.0, sight)
	return p.distance_to(eye + look * along) + along * 0.08


## Try every way of matching a corner of this piece to a corner already there; keep the one
## whose middle is nearest to where you're looking.
func _snap(d: Dictionary, aim: Vector3) -> bool:
	var best := 2.6
	var found := false
	var near := get_tree().get_nodes_in_group("building").filter(
		func(p): return not p.gone and _off_aim(p.middle(), aim) < 6.0)
	# Pieces share corners, so gather each one once, with the directions its pieces face.
	var corners := {}
	for p in near:
		for wp: Vector3 in p.world_points():
			var key := Vector3i((wp * 5.0).round())
			if not corners.has(key):
				corners[key] = [wp, {}]
			for y: float in _yaws(d, p.rotation.y):
				corners[key][1][snappedf(y, 0.01)] = y
	var spots: Array = corners.values()
	for c in spots:
		var wp: Vector3 = c[0]
		if _off_aim(wp, aim) > 4.2:
			continue
		for y: float in c[1].values():
			var b := Basis(Vector3.UP, y)
			var mid: Vector3 = b * (d["mid"] as Vector3)
			for lp: Vector3 in d["points"]:
				var pos := wp - b * lp
				var dist := _off_aim(pos + mid, aim)
				if pos.y < wp.y - 1.0:
					dist += 0.7  # hanging below is rarely what you want
				if dist > best + 0.4:
					continue
				# Of two that are about as close, the one that joins on in more places.
				for o: Vector3 in d["points"]:
					var q := pos + b * o
					for s in spots:
						if q.distance_squared_to(s[0]) < 0.01:
							dist -= 0.1
							break
				if dist < best - 0.01 and not _taken(d, pos + mid, near):
					best = dist
					at = Transform3D(b, pos)
					found = true
	if found and d["slot"] == "wall" and turn % 2:
		at.basis = at.basis.rotated(Vector3.UP, PI)  # same place, other way round
	return found


func _yaws(d: Dictionary, base: float) -> Array:
	match d["slot"]:
		"wall":
			base = fposmod(base + 0.01, PI / 2) - 0.01  # the same whichever neighbour it came from
			return [base, base + PI / 2, base + PI, base - PI / 2] if kind() == "gable" else [base, base + PI / 2]
		"slope":
			# Rises away from you, in line with the rest of the building.
			return [base + roundf((player.rotation.y - base) / (PI / 2)) * PI / 2 + turn * PI / 2]
	return [base]


func _taken(d: Dictionary, mid: Vector3, near: Array) -> bool:
	for p in near:
		if Piece.DEFS[p.id].get("slot", "") == d["slot"] and p.middle().distance_to(mid) < 0.3:
			return true
	return false


func _ground(p: Vector3) -> float:
	return get_tree().current_scene.island.ground_at(p.x, p.z)


## Set a loose or first piece down properly on uneven ground.
func _fit_ground(d: Dictionary) -> void:
	if d["points"].is_empty():
		return
	var low := INF
	var high := -INF
	for p: Vector3 in d["points"]:
		if p.y > 0.1:
			continue
		var h := _ground(at * p)
		low = minf(low, h)
		high = maxf(high, h)
	if kind() == "floor":
		at.origin.y = high + 0.12
		if high - low > 1.8:
			problem = "Too steep here"
	else:
		at.origin.y = low + 0.02


func _check(d: Dictionary) -> void:
	# What holds it up?
	grounded = false
	var pts: Array = d["points"] if not d["points"].is_empty() else [Vector3.ZERO]
	var reach := 2.0 if kind() == "floor" else 0.4
	for p: Vector3 in pts:
		if p.y < 0.1 and rest_on == null and _ground(at * p) > (at * p).y - reach:
			grounded = true
	support = 1.0 if grounded else 0.0
	for o in neighbours():
		support = maxf(support, o.support - Piece.strain(o.middle(), at * (d["mid"] as Vector3), kind()))
	if problem != "":
		return
	if at.origin.distance_to(player.global_position) > REACH + 2.5:
		problem = "Too far away"
	elif support < Piece.MIN_SUPPORT:
		problem = "Too far from anything holding it up"
	elif kind() == "floor" and _ground(at.origin) > at.origin.y + 0.1:
		problem = "The ground is in the way"
	elif _blocked(d):
		problem = "Something is in the way"
	elif _on_landing(at.origin):
		problem = "Keep the landing zone clear"
	elif not Game.can_afford(d["cost"]):
		problem = "Not enough materials"


## Where the helicopter is to come down, once you know of it.
func _on_landing(p: Vector3) -> bool:
	var jobs = get_tree().current_scene.missions
	if not jobs.on or jobs.step != 3:
		return false
	return Vector2(p.x - jobs.sites[3].x, p.z - jobs.sites[3].z).length() < jobs.STEPS[3]["clear"]


## Pieces that would share a corner with the ghost (or that it would stand on).
func neighbours() -> Array:
	if rest_on:
		return [rest_on]
	var out := []
	var mine: Array = Piece.DEFS[kind()]["points"].map(func(p): return at * p)
	for o in get_tree().get_nodes_in_group("building"):
		if o.gone or o.global_position.distance_to(at.origin) > 6.0:
			continue
		if o.world_points().any(func(w): return mine.any(func(m): return m.distance_to(w) < 0.3)):
			out.append(o)
	return out


func _blocked(d: Dictionary) -> bool:
	var skip: Array[RID] = [get_tree().get_first_node_in_group("terrain").get_rid()]
	if kind() == "floor":
		skip.append(player.get_rid())  # you get lifted onto it
	for b in d["boxes"]:
		var box := BoxShape3D.new()
		box.size = (b[0] as Vector3) * 0.9
		var q := PhysicsShapeQueryParameters3D.new()
		q.shape = box
		q.collision_mask = 1 | 2 | 4 | (Piece.LAYER if d["points"].is_empty() else 0)
		q.exclude = skip
		q.transform = at * Transform3D(Basis(Vector3.RIGHT, b[2]), (b[1] as Vector3) + Vector3(0, 0.06, 0))
		if not get_world_3d().direct_space_state.intersect_shape(q, 1).is_empty():
			return true
	return false


func _show_ghost() -> void:
	if ghost_id != kind():
		_drop_ghost()
		ghost_id = kind()
		ghost = Models.spawn(Piece.model_path(ghost_id))
		if ghost_id == "doorway":
			var leaf := Models.spawn(Piece.DIR + "door.glb")
			leaf.position.x = -0.62
			ghost.add_child(leaf)
		add_child(ghost)
	ghost.global_transform = at
	var m := mats[2] if problem != "" else (mats[0] if support > 0.45 else mats[1])
	for mi in ghost.find_children("*", "MeshInstance3D", true, false):
		mi.material_override = m
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF


# --- Doing it --------------------------------------------------------------

func place() -> bool:
	if problem != "":
		Game.say(problem, Color(1, 0.6, 0.5))
		return false
	var d: Dictionary = Piece.DEFS[kind()]
	var near := neighbours()
	if not Game.spend(d["cost"]):
		return false
	var p := Piece.new()
	p.id = kind()
	p.grounded = grounded
	p.transform = at
	var world := get_tree().current_scene
	world.add_child(p)
	for o in near:
		p.link_to(o)
	Piece.settle(get_tree())
	world.island.clear_for(kind(), at)
	Game.noise(at.origin, 16.0)
	if kind() == "floor":
		var local: Vector3 = at.affine_inverse() * player.global_position
		if absf(local.x) < H + 0.4 and absf(local.z) < H + 0.4 and local.y < 0.05 and local.y > -1.6:
			player.global_position.y = at.origin.y + 0.05
	player.wave_tool()
	Fx.burst(at * (d["mid"] as Vector3), Color(0.6, 0.48, 0.32), 10, 3.0, 0.07)
	Fx.sound("hit", -4.0, randf_range(0.62, 0.72))
	return true


func mend(p) -> void:
	var cost: Dictionary = p.repair_cost()
	if not Game.spend(cost):
		Game.say("Need %s to repair it" % Game.cost_text(cost), Color(1, 0.6, 0.5))
		return
	p.repair()
	player.wave_tool()
	Fx.sound("hit", -6.0, 0.8)
	Game.say("%s repaired" % Piece.DEFS[p.id]["name"], Color(0.8, 1.0, 0.8))


## Take it down and get back what's still good.
func dismantle(p) -> void:
	var back: Dictionary = p.refund()
	for id in back:
		Game.add_item(id, back[id], true)
	var got := "materials returned" if back == Piece.DEFS[p.id]["cost"] else ("only %s was still good" % Game.cost_text(back) if not back.is_empty() else "nothing was worth keeping")
	Game.say("%s taken down, %s" % [Piece.DEFS[p.id]["name"], got], Color(0.85, 1.0, 0.85))
	player.wave_tool()
	Fx.burst(p.middle(), Color(0.6, 0.48, 0.32), 14, 4.0, 0.1)
	Fx.sound("hit", -4.0, 0.5)
	p.remove()
