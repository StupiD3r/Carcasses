extends StaticBody3D
## Chest: costs gold, gives a random stacking power-up and a grid of loot to search.
## Price rises with each chest opened.

const LootContainer = preload("res://scripts/loot_container.gd")

var title := "Chest"
var grid = Game.InvGrid.new(6, 5)

var opened := false
var model: Node3D
var glow: OmniLight3D


func _ready() -> void:
	add_to_group("chest")
	model = Models.spawn_sized("res://assets/island/case.glb", 0.72)
	add_child(model)
	glow = OmniLight3D.new()
	glow.light_color = Color(1.0, 0.8, 0.35)
	glow.light_energy = 0.4
	glow.omni_range = 3.5
	glow.position.y = 1.0
	add_child(glow)

	var col := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = Vector3(1.1, 0.75, 0.75)
	col.shape = shape
	col.position.y = 0.37
	add_child(col)


func get_prompt() -> String:
	if opened:
		return "Chest  (empty)" if grid.items.is_empty() else "[E] Search chest"
	return "[E] Open chest  (%d gold)" % Game.chest_cost()


func interact(_player: Node) -> void:
	if opened:
		Game.open_loot.emit(self)
		return
	var cost := Game.chest_cost()
	if not Game.spend({"gold": cost}):
		Game.say("Need %d gold (you have %d)" % [cost, Game.count("gold")], Color(1, 0.6, 0.5))
		return
	opened = true
	Game.chests_opened += 1
	Game.add_powerup(Game.roll_powerup())
	var lid: Node3D = model.find_child("lid", true, false)
	if lid:
		create_tween().tween_property(lid, "rotation:x", -1.85, 0.45).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_BACK)
	glow.light_energy = 3.0
	Fx.burst(global_position + Vector3(0, 1.0, 0), Game.RARITY_COLORS[Game.POWERUPS[Game.last_powerup]["rarity"]], 30, 7.0, 0.12)
	var t := create_tween()
	t.tween_property(glow, "light_energy", 0.0, 1.5)
	LootContainer.fill(grid, "chest")
	Game.open_loot.emit(self)


func on_closed() -> void:
	pass
