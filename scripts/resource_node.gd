extends StaticBody3D
## Harvestable tree / rock / gold ore. Drops its resource when destroyed.

const DATA := {
	"tree": {"name": "Tree", "tool": "axe", "needs": 0, "hp": 10.0, "drop": "wood", "min": 4, "max": 6},
	"rock": {"name": "Rock", "tool": "pickaxe", "needs": 1, "hp": 14.0, "drop": "stone", "min": 3, "max": 5},
	"gold": {"name": "Gold Ore", "tool": "pickaxe", "needs": 2, "hp": 24.0, "drop": "gold", "min": 3, "max": 6},
}

var kind := "tree"
var hp := 10.0
var visual: Node3D
var look := RandomNumberGenerator.new()  # by place, so a saved island looks the same again


func _ready() -> void:
	add_to_group("resource")
	hp = DATA[kind]["hp"]
	look.seed = hash(position)
	visual = Node3D.new()
	add_child(visual)
	match kind:
		"tree": _build_tree()
		"rock": _build_rock(false)
		"gold": _build_rock(true)


const DIR := "res://assets/island/"


## [model, shortest, tallest] of each sort of tree.
const OAKS := [[DIR + "oak_a.glb", 6.5, 9.5], [DIR + "oak_b.glb", 7.0, 9.5], [DIR + "oak_c.glb", 6.0, 8.5]]
const PINES := [[DIR + "pine_a.glb", 9.0, 13.0], [DIR + "pine_b.glb", 7.5, 10.5], [DIR + "scots.glb", 10.0, 13.5]]
const SHORE := [[DIR + "windswept.glb", 5.5, 8.0]]
const DEAD := [[DIR + "dead.glb", 4.5, 6.8], [DIR + "dead_b.glb", 3.8, 6.0], [DIR + "dead_c.glb", 7.0, 10.0]]
const TREES := OAKS + PINES + SHORE + DEAD


## Which model stands at a place, and how tall. Oaks on the low ground, pines taking over uphill,
## windblown ones by the sea, and the odd dead tree.
static func tree_look(at: Vector3) -> Array:
	var dice := RandomNumberGenerator.new()
	dice.seed = hash(at)
	var sort := OAKS
	if dice.randf() < 0.08:
		sort = DEAD
	elif dice.randf() < smoothstep(3.0, 8.5, at.y):
		sort = PINES
	elif at.y < 3.0 and dice.randf() < 0.35:
		sort = SHORE
	var it: Array = sort[dice.randi() % sort.size()]
	return [it[0], dice.randf_range(it[1], it[2])]


func _build_tree() -> void:
	var it := tree_look(position)
	var m := Models.spawn_sized(it[0], it[1])
	visual.add_child(m)
	Models.lighten_tree(m)
	var col := CollisionShape3D.new()
	var shape := CylinderShape3D.new()
	shape.radius = 0.42
	shape.height = 4.0
	col.shape = shape
	col.position.y = 2.0
	add_child(col)


func _build_rock(with_gold: bool) -> void:
	var list: Array = ["ore_a", "ore_b"] if with_gold else ["rock_a", "rock_b", "rock_c", "rock_d", "rock_e", "rock_f"]
	var m := Models.spawn(DIR + list[look.randi() % list.size()] + ".glb")
	var raw := Models.aabb(m)
	var target_w := look.randf_range(1.8, 2.8)
	m.scale = Vector3.ONE * (target_w / maxf(raw.size.x, raw.size.z))
	visual.add_child(m)
	var box := Models.aabb(m)
	var col := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = box.size * Vector3(0.8, 0.95, 0.8)
	col.shape = shape
	col.position = box.get_center()
	add_child(col)


func get_prompt() -> String:
	var d: Dictionary = DATA[kind]
	var needs: int = d["needs"]
	if Game.tool_tier(d["tool"]) < needs:
		return "%s  (needs %s %s)" % [d["name"], Game.TIER_NAMES[needs], Game.TOOL_NAMES[d["tool"]]]
	return "%s  %d HP" % [d["name"], ceili(hp)]


func harvest() -> void:
	if hp <= 0.0:
		return
	var d: Dictionary = DATA[kind]
	var tier := Game.tool_tier(d["tool"])
	if tier < int(d["needs"]):
		Game.say("You need a %s %s" % [Game.TIER_NAMES[d["needs"]], Game.TOOL_NAMES[d["tool"]]], Color(1, 0.6, 0.5))
		_shake(0.3)
		return
	Game.noise(global_position, 22.0)
	hp -= Game.HARVEST_DAMAGE[tier] * Game.harvest_mult()
	_shake(1.0)
	var wood: bool = d["tool"] == "axe"
	Fx.at("chop" if wood else "mine", global_position + Vector3(0, 1.0, 0), -3.0, randf_range(0.94, 1.06), 60.0)
	if hp <= 0.0:
		if wood:
			Fx.at("timber", global_position + Vector3(0, 1.0, 0), -2.0, randf_range(0.94, 1.06), 80.0)
		var amount := randi_range(d["min"], d["max"])
		if d["drop"] == "gold":
			amount = roundi(amount * Game.gold_mult())
		Game.add_item(d["drop"], amount)
		queue_free()


func _shake(strength: float) -> void:
	var t := create_tween()
	t.tween_property(visual, "scale", Vector3(1.0 + 0.08 * strength, 1.0 - 0.06 * strength, 1.0 + 0.08 * strength), 0.05)
	t.tween_property(visual, "scale", Vector3.ONE, 0.12)
