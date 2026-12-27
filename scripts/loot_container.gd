extends StaticBody3D
## Something you can search: a crate or barrel, or a bag dropped by you or an enemy.

const Grid = preload("res://scripts/inv_grid.gd")
const Data = preload("res://scripts/item_data.gd")

var title := "Crate"
var grid := Grid.new(6, 5)
var is_bag := false
var model_path := "res://assets/island/crate.glb"
var model_height := 0.72
var lid: Node3D              # crates have one; drums and bags don't


func _ready() -> void:
	add_to_group("loot")
	collision_layer = 8 if is_bag else 1  # bags don't block movement
	collision_mask = 0
	var model := Models.spawn_sized(model_path, model_height)
	add_child(model)
	lid = model.find_child("lid", true, false)
	var box := Models.aabb(model)
	var col := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = box.size + (Vector3.ONE * 0.4 if is_bag else Vector3.ZERO)
	col.shape = shape
	col.position = box.get_center()
	add_child(col)
	if is_bag:
		var glow := OmniLight3D.new()
		glow.light_color = Color(0.5, 0.9, 1.0)
		glow.light_energy = 0.7
		glow.omni_range = 2.5
		glow.position.y = 0.9
		add_child(glow)


func is_empty() -> bool:
	return grid.items.is_empty()


func get_prompt() -> String:
	return "%s  (empty)" % title if is_empty() else "[E] Search %s" % title


func interact(_player: Node) -> void:
	_swing_lid(true)
	Game.open_loot.emit(self)


## An emptied crate is left open, so you can tell from afar.
func settle_lid() -> void:
	if lid:
		lid.rotation.x = LID_OPEN if is_empty() else 0.0


const LID_OPEN := -1.85

func _swing_lid(open: bool) -> void:
	if lid:
		create_tween().tween_property(lid, "rotation:x", LID_OPEN if open else 0.0, 0.35).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_BACK if open else Tween.TRANS_BOUNCE)


## Called when the inventory screen closes.
func on_closed() -> void:
	_swing_lid(is_empty())
	if is_bag and is_empty():
		queue_free()


## Add an item, making the container taller if it must.
func force_insert(item) -> void:
	while not grid.insert(item):
		grid.h += 1


static func fill(g, kind: String) -> void:
	var k: Array = Data.LOOT_KINDS[kind]
	for i in randi_range(k[0], k[1]):
		var gear: bool = randf() < k[2]
		var table: Array = Data.LOOT_GEAR if gear else (Data.LOOT + Data.LOOT_SURVIVAL if Game.survival() else Data.LOOT)
		var total := 0
		for e in table:
			total += e[1]
		var r := randi() % total
		for e in table:
			r -= e[1]
			if r < 0:
				var amount: int = 1 if gear else randi_range(e[2], e[3])
				if e[0] == "gold":
					amount = roundi(amount * (1.0 + Game.day * 0.3) * Game.gold_mult())
				amount = mini(amount, Data.DEFS[e[0]]["stack"])
				var it = Game.Item.make(e[0], amount)
				if it.rounds > 0:
					it.rounds = randi_range(0, it.rounds)
				g.insert(it)
				break
	for it in g.items:
		it.hidden = true


## Drop a bag of random loot in the world.
static func spawn_bag(parent: Node, pos: Vector3, bag_title: String, kind := "") -> Node3D:
	var c = load("res://scripts/loot_container.gd").new()
	c.is_bag = true
	c.title = bag_title
	c.model_path = "res://assets/island/sack.glb"
	c.model_height = 0.42
	if kind != "":
		fill(c.grid, kind)
	var p := pos
	if "island" in parent and parent.island:
		p.y = maxf(parent.island.height_at(pos.x, pos.z), 0.0)
	parent.add_child(c)
	c.global_position = p
	return c
