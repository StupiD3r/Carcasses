extends StaticBody3D
## One thing you built. Pieces hold each other up: anything too far from solid ground falls down.

const G := 2.5          # everything sits on a 2.5 m grid
const H := G * 0.5
const LAYER := 16
const Flame = preload("res://scripts/flame.gd")
const MIN_SUPPORT := 0.18
const DIR := "res://assets/structures/"

const _EDGE := [Vector3(-H, 0, 0), Vector3(H, 0, 0), Vector3(-H, G, 0), Vector3(H, G, 0)]
const _SLOPE := [Vector3(-H, 0, H), Vector3(H, 0, H), Vector3(-H, G, -H), Vector3(H, G, -H)]

## `points` are the corners that snap together and carry load. `slot` pieces of one kind can't share
## a place. `boxes` are [size, centre, tilt] for collision. `turns` is how R changes a snapped piece.
const DEFS := {
	"floor": {"name": "Floor", "cost": {"wood": 2}, "hp": 140.0, "slot": "floor", "mid": Vector3.ZERO,
		"points": [Vector3(-H, 0, -H), Vector3(H, 0, -H), Vector3(-H, 0, H), Vector3(H, 0, H)],
		"boxes": [[Vector3(G, 0.2, G), Vector3(0, -0.1, 0), 0.0]], "desc": "Start here. Walls snap to its edges."},
	"wall": {"name": "Log Wall", "cost": {"wood": 2}, "hp": 160.0, "slot": "wall", "mid": Vector3(0, H, 0), "points": _EDGE,
		"boxes": [[Vector3(G, G, 0.32), Vector3(0, H, 0), 0.0]], "desc": "Stops enemies and bullets."},
	"window": {"name": "Window", "cost": {"wood": 2}, "hp": 130.0, "slot": "wall", "mid": Vector3(0, H, 0), "points": _EDGE,
		"boxes": [[Vector3(G, 0.94, 0.32), Vector3(0, 0.47, 0), 0.0], [Vector3(G, 0.62, 0.32), Vector3(0, G - 0.31, 0), 0.0],
			[Vector3(0.73, 0.95, 0.32), Vector3(-0.885, 1.41, 0), 0.0], [Vector3(0.73, 0.95, 0.32), Vector3(0.885, 1.41, 0), 0.0]],
		"desc": "A wall you can shoot out of."},
	"doorway": {"name": "Door", "cost": {"wood": 3, "scrap": 1}, "hp": 120.0, "slot": "wall", "mid": Vector3(0, H, 0), "points": _EDGE,
		"boxes": [[Vector3(0.6, G, 0.32), Vector3(-0.95, H, 0), 0.0], [Vector3(0.6, G, 0.32), Vector3(0.95, H, 0), 0.0],
			[Vector3(1.4, 0.34, 0.32), Vector3(0, G - 0.17, 0), 0.0]], "desc": "E opens and closes it. Enemies have to break it."},
	"roof": {"name": "Roof", "cost": {"wood": 2}, "hp": 110.0, "slot": "slope", "mid": Vector3(0, H, 0), "points": _SLOPE,
		"boxes": [[Vector3(G, 0.2, 3.54), Vector3(0, H + 0.04, 0.04), PI / 4]], "desc": "Slopes up away from you. R turns it."},
	"gable": {"name": "Gable", "cost": {"wood": 1}, "hp": 110.0, "slot": "wall", "mid": Vector3(0, H, 0),
		"points": [Vector3(-H, 0, 0), Vector3(H, 0, 0), Vector3(H, G, 0)],
		"boxes": [[Vector3(1.9, 0.8, 0.3), Vector3(0.3, 0.4, 0), 0.0], [Vector3(1.1, 0.8, 0.3), Vector3(0.7, 1.2, 0), 0.0],
			[Vector3(0.45, 0.8, 0.3), Vector3(1.02, 2.0, 0), 0.0]], "desc": "Closes the end under a roof. R flips it."},
	"stairs": {"name": "Stairs", "cost": {"wood": 2}, "hp": 120.0, "slot": "slope", "mid": Vector3(0, H, 0), "points": _SLOPE,
		"boxes": [[Vector3(G - 0.1, 0.16, 3.54), Vector3(0, H - 0.06, -0.06), PI / 4]], "desc": "One storey up. R turns them."},
	"pillar": {"name": "Pillar", "cost": {"wood": 1}, "hp": 150.0, "slot": "pillar", "mid": Vector3(0, H, 0),
		"points": [Vector3.ZERO, Vector3(0, G, 0)], "boxes": [[Vector3(0.34, G, 0.34), Vector3(0, H, 0), 0.0]],
		"desc": "Carries weight further than walls do."},
	"palisade": {"name": "Palisade", "cost": {"wood": 2}, "hp": 260.0, "slot": "wall", "mid": Vector3(0, H, 0), "ground": true,
		"points": [Vector3(-H, 0, 0), Vector3(H, 0, 0)], "boxes": [[Vector3(G, 2.9, 0.4), Vector3(0, 1.35, 0), 0.0]],
		"desc": "Tough outer wall. Follows the ground."},
	"spikes": {"name": "Spikes", "cost": {"wood": 3}, "hp": 90.0, "soft": true, "mid": Vector3(0, 0.4, 0), "points": [],
		"boxes": [[Vector3(2.4, 0.9, 1.2), Vector3(0, 0.45, 0), 0.0]], "desc": "Cuts and slows enemies that walk through, and wears out."},
	"campfire": {"name": "Campfire", "cost": {"wood": 2, "stone": 3}, "hp": 60.0, "soft": true, "mid": Vector3(0, 0.2, 0), "points": [],
		"boxes": [[Vector3(1.2, 0.5, 1.2), Vector3(0, 0.25, 0), 0.0]], "desc": "Light, and slowly heals you nearby."},
	"chest": {"name": "Storage Chest", "cost": {"wood": 5, "scrap": 1}, "hp": 120.0, "mid": Vector3(0, 0.4, 0), "points": [],
		"boxes": [[Vector3(1.45, 0.8, 0.95), Vector3(0, 0.4, 0), 0.0]], "desc": "Keeps 48 cells of loot."},
	"bed": {"name": "Bed", "cost": {"wood": 10, "scrap": 2}, "hp": 100.0, "mid": Vector3(0, 0.3, 0), "points": [],
		"boxes": [[Vector3(1.05, 0.5, 2.05), Vector3(0, 0.25, 0), 0.0]], "desc": "Sleep here. Safest behind walls and under a roof."},
	"barrel": {"name": "Rain Barrel", "cost": {"wood": 6, "scrap": 2}, "hp": 90.0, "mid": Vector3(0, 0.45, 0), "points": [],
		"boxes": [[Vector3(0.78, 0.95, 0.78), Vector3(0, 0.475, 0), 0.0]], "desc": "Slowly fills with drinking water. Needs open sky."},
}
const ORDER := ["floor", "wall", "window", "doorway", "gable", "roof", "stairs", "pillar", "palisade", "spikes", "campfire", "chest"]

const SURVIVAL_ORDER := ["bed", "barrel"]
const WATER_MAX := 6.0
const WATER_TIME := 240.0  # seconds to collect one drink: one barrel isn't quite enough to live on

var id := "wall"
var hp := 100.0
var max_hp := 100.0
var grounded := false
var support := 1.0
var links: Array = []       # pieces that share a corner with this one
var visual: Node3D
var gone := false
# Door
var door: Node3D
var is_open := false
# Storage: the same fields the inventory screen expects of a crate
var title := "Storage Chest"
var grid = null
var is_bag := false
var water := 1.0            # drinks in a rain barrel
# Fire and spikes
var flame: Node3D
var tick := 0.0

var posts: Array[Node3D] = [] # the uprights at its ends, which it may share with its neighbours

static var HURT: Array[StandardMaterial3D] = []


## The door leaf is its own body so it can swing; everything else about it is the doorway's.
class Leaf extends StaticBody3D:
	var piece
	func get_prompt() -> String: return piece.get_prompt()
	func interact(p) -> void: piece.interact(p)
	func take_damage(a: float) -> void: piece.take_damage(a)


## What can be built in this mode.
static func order() -> Array:
	return ORDER + SURVIVAL_ORDER if Game.survival() else ORDER


static func all_models() -> Array:
	return (ORDER + SURVIVAL_ORDER).map(model_path)


static func model_path(kind: String) -> String:
	return DIR + kind + ".glb"


func _ready() -> void:
	add_to_group("building")
	var d: Dictionary = DEFS[id]
	max_hp = d["hp"]
	hp = max_hp
	collision_layer = 8 if d.get("soft", false) else LAYER  # soft things don't block the way
	collision_mask = 0
	visual = Models.spawn(model_path(id))
	add_child(visual)
	_find_posts()
	Models.light_shadow(visual, model_path(id))
	for s in shapes(id):
		add_child(s)
	match id:
		"floor":
			if grounded:
				var legs := Models.spawn(DIR + "legs.glb")
				Models.light_shadow(legs, DIR + "legs.glb")
				visual.add_child(legs)
		"doorway": _hang_door()
		"campfire": _light_fire()
		"chest": grid = Game.InvGrid.new(8, 6)


static func shapes(kind: String) -> Array:
	var out := []
	for b in DEFS[kind]["boxes"]:
		var col := CollisionShape3D.new()
		var shape := BoxShape3D.new()
		shape.size = b[0]
		col.shape = shape
		col.position = b[1]
		col.rotation.x = b[2]
		out.append(col)
	return out


func world_points() -> Array:
	return DEFS[id]["points"].map(func(p): return global_transform * p)


func middle() -> Vector3:
	return global_transform * (DEFS[id]["mid"] as Vector3)


# --- Posts -----------------------------------------------------------------

const POSTS_FIRST := ["pillar", "wall", "window", "doorway", "gable"]  # whose post is kept where several meet

## Walls that meet each bring a post for the same corner. Two in one place flicker as they fight to be
## seen, so they are parts of their own, to be shown one at a time.
func _find_posts() -> void:
	if not id in POSTS_FIRST:
		return
	if id == "pillar":
		visual.position.y = -0.02
		posts.append(visual)
		return
	for post: MeshInstance3D in visual.find_children("post_*", "MeshInstance3D", true, false):
		post.position.y = -0.02  # so its top isn't level with a floor above
		post.set_meta("x", -H if post.name == "post_l" else H)
		posts.append(post)


func _post_at(post: Node3D) -> Vector3:
	return global_transform * Vector3(post.get_meta("x", 0.0), 0, 0)


func shows_post(at: Vector3) -> bool:
	return not gone and posts.any(func(p): return p.visible and _post_at(p).distance_to(at) < 0.25)


## Show one post wherever several stand in the same place.
static func share_posts(all: Array) -> void:
	for kind in POSTS_FIRST:
		for p in all:
			if p.id == kind and kind != "pillar":
				for post in p.posts:
					post.visible = false
	for kind in POSTS_FIRST:
		for p in all:
			if p.id != kind or kind == "pillar":
				continue
			for post in p.posts:
				post.visible = not p.links.any(func(o): return is_instance_valid(o) and o.shows_post(p._post_at(post)))


# --- Damage ----------------------------------------------------------------

func take_damage(amount: float) -> void:
	if gone:
		return
	hp -= amount
	Game.noise(global_position, 14.0, false)
	Fx.burst(middle(), Color(0.45, 0.35, 0.24), 7, 3.5, 0.09)
	Fx.at("bash", middle(), -2.0, randf_range(0.92, 1.1), 60.0)
	var t := create_tween()
	t.tween_property(visual, "scale", Vector3(1.02, 0.975, 1.02), 0.04)
	t.tween_property(visual, "scale", Vector3.ONE, 0.12)
	_show_wear()
	if hp <= 0.0:
		collapse()


## What mending it takes: wood for the share of it that's broken. Arcade asks for nothing.
func repair_cost() -> Dictionary:
	if not Game.survival() or hp >= max_hp:
		return {}
	return {"wood": maxi(ceili(DEFS[id]["cost"]["wood"] * (1.0 - hp / max_hp)), 1)}


## What you get back for taking it down. In Survival what's broken is lost.
func refund() -> Dictionary:
	var out := {}
	for k in DEFS[id]["cost"]:
		var n: int = DEFS[id]["cost"][k]
		if Game.survival():
			n = floori(n * clampf(hp / max_hp, 0.0, 1.0))
		if n > 0:
			out[k] = n
	return out


func repair() -> void:
	hp = max_hp
	_show_wear()


## Darker the closer it is to breaking.
func _show_wear() -> void:
	if HURT.is_empty():
		for a in [0.28, 0.5]:
			var m := StandardMaterial3D.new()
			m.albedo_color = Color(0.05, 0.035, 0.02, a)
			m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			HURT.append(m)
	var k := hp / max_hp
	Models.set_overlay(visual, null if k > 0.66 else HURT[0 if k > 0.33 else 1])


func collapse() -> void:
	if gone:
		return
	Fx.burst(middle(), Color(0.45, 0.35, 0.24), 26, 6.0, 0.16)
	Fx.burst(middle(), Color(0.5, 0.46, 0.4), 12, 3.0, 0.3)
	Fx.at("bash", middle(), 0.0, 0.66, 80.0)
	remove()


## Take it out of the world, spill what it held and let go of its neighbours.
func remove() -> void:
	if gone:
		return
	gone = true
	remove_from_group("building")
	if grid and not grid.items.is_empty():
		var bag = Game.LootContainer.spawn_bag(get_tree().current_scene, global_position, "Spilled chest")
		for it in grid.items.duplicate():
			grid.remove(it)
			bag.force_insert(it)
		bag.global_position.y = maxf(bag.global_position.y, global_position.y - 0.05)
	for o in links:
		if is_instance_valid(o):
			o.links.erase(self)
	links.clear()
	settle(get_tree())
	queue_free()


# --- Holding each other up -------------------------------------------------

## Support lost going from one piece to the next: little when stacked, more when sticking out.
static func strain(from_mid: Vector3, to_mid: Vector3, kind: String) -> float:
	if kind == "pillar":
		return 0.05
	return 0.09 if to_mid.y - from_mid.y > 0.6 else 0.2


static func settle(tree: SceneTree) -> void:
	var all := tree.get_nodes_in_group("building").filter(func(p): return not p.gone)
	var edge: Array = []
	for p in all:
		p.support = 1.0 if p.grounded else 0.0
		if p.grounded:
			edge.append(p)
	while not edge.is_empty():
		var next: Array = []
		for p in edge:
			for o in p.links:
				if not is_instance_valid(o) or o.gone:
					continue
				var s: float = p.support - strain(p.middle(), o.middle(), o.id)
				if s > o.support + 0.001:
					o.support = s
					if not o in next:
						next.append(o)
		edge = next
	share_posts(all)
	for p in all:
		if p.support < MIN_SUPPORT:
			tree.create_timer(randf_range(0.15, 0.5), false).timeout.connect(p._give_way)


func _give_way() -> void:
	if not gone and support < MIN_SUPPORT:
		collapse()


func link_to(o) -> void:
	if o != self and not o in links:
		links.append(o)
		o.links.append(self)


# --- Using it --------------------------------------------------------------

func get_prompt() -> String:
	var worn := "   %d%%" % ceili(hp / max_hp * 100.0) if hp < max_hp else ""
	match id:
		"doorway": return ("[E] Close door" if is_open else "[E] Open door") + worn
		"chest": return "[E] Open Storage Chest" + worn
		"bed": return "[E] Sleep" + worn
		"barrel":
			var sky := "" if _open_sky() else "   covered, not filling"
			if water < 1.0:
				return "Rain Barrel   empty" + sky + worn
			return "[E] %s   %d / %d%s%s" % ["Drink" if Game.needs.water < 75.0 else "Fill a bottle", water, WATER_MAX, sky, worn]
		"campfire":
			if Game.survival():
				return "[E] Cook" + worn
	return "%s%s   (B to repair)" % [DEFS[id]["name"], worn] if worn != "" else ""


func interact(_player: Node) -> void:
	if id == "doorway":
		_swing_door()
	elif id == "chest" or (id == "campfire" and Game.survival()):
		Game.open_loot.emit(self)
	elif id == "bed":
		get_tree().current_scene.sleep(self)
	elif id == "barrel":
		_take_water()


func _take_water() -> void:
	if water < 1.0:
		Game.say("It's empty. Wait for it to fill.", Color(1, 0.6, 0.5))
		return
	if Game.needs.water < 75.0:
		Game.needs.eat({"water": 35.0})
		Game.say("You drink from the barrel", Color(0.7, 0.88, 1.0))
	elif Game.has_room("water", 1):
		Game.add_item("water", 1)
	else:
		Game.say("No room for a bottle", Color(1, 0.6, 0.5))
		return
	water -= 1.0


func _open_sky() -> bool:
	var from := global_position + Vector3(0, 1.1, 0)
	return get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(from, from + Vector3(0, 12, 0), LAYER)).is_empty()


## Catch up on time you slept through.
func pass_time(seconds: float) -> void:
	if id == "barrel" and _open_sky():
		water = minf(water + seconds / WATER_TIME, WATER_MAX)


func is_empty() -> bool:
	return grid == null or grid.items.is_empty()


func on_closed() -> void:
	pass


func _hang_door() -> void:
	var leaf := Leaf.new()
	leaf.piece = self
	leaf.collision_layer = LAYER
	leaf.collision_mask = 0
	leaf.position = Vector3(-0.62, 0, 0)
	var planks := Models.spawn(DIR + "door.glb")
	Models.light_shadow(planks, DIR + "door.glb")
	leaf.add_child(planks)
	var col := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = Vector3(1.24, 2.12, 0.12)
	col.shape = shape
	col.position = Vector3(0.62, 1.08, 0)
	leaf.add_child(col)
	add_child(leaf)
	door = leaf


## Straight to open or closed, for a loaded save.
func set_door(open: bool) -> void:
	is_open = open
	door.rotation.y = 1.75 if open else 0.0


func _swing_door() -> void:
	is_open = not is_open
	Game.noise(global_position, 6.0)
	Fx.sound("mag_out", -4.0, 0.5)
	var body := door as StaticBody3D
	var island = get_tree().current_scene.island
	body.collision_layer = 0  # don't shove anyone while it moves
	island.forget_solid()
	var t := create_tween()
	t.tween_property(door, "rotation:y", 1.75 if is_open else 0.0, 0.3).set_trans(Tween.TRANS_SINE)
	t.tween_callback(func():
		body.collision_layer = LAYER
		island.forget_solid())


func _light_fire() -> void:
	flame = Flame.new()
	flame.position.y = 0.16
	add_child(flame)


func _physics_process(delta: float) -> void:
	if flame:
		var p = get_tree().get_first_node_in_group("player")
		if p and not p.dead and p.global_position.distance_to(global_position) < 4.5:
			p.heal((0.4 if Game.survival() else 2.0) * delta)
	elif id == "barrel":
		tick -= delta
		if tick <= 0.0:
			tick = 1.0
			pass_time(1.0)
			var pool: Node3D = visual.find_child("water", true, false)
			pool.visible = water >= 1.0
			pool.position.y = lerpf(0.62, 0.9, water / WATER_MAX)
	elif id == "spikes":
		tick -= delta
		if tick <= 0.0:
			tick = 0.4
			_cut()


func _cut() -> void:
	# In Survival they stay as sharp as they were, while the infected get tougher, and blunt sooner.
	var hurt := 10.0 if Game.survival() else 7.0 + Game.day * 3.0
	var wear := 5.0 if Game.survival() else 3.0
	for e in get_tree().get_nodes_in_group("enemy"):
		if not is_instance_valid(e) or e.hp <= 0.0 or e.flying():
			continue
		var at: Vector3 = global_transform.affine_inverse() * e.global_position
		if absf(at.x) < H + e.radius * 0.6 and absf(at.z) < 0.6 + e.radius * 0.6 and absf(at.y) < 1.5:
			e.take_damage(hurt, Vector3.ZERO)
			if is_instance_valid(e):
				e.drive *= 0.35
			hp -= wear
			_show_wear()
			if hp <= 0.0:
				collapse()
				return
