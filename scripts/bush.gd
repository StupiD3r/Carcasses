extends StaticBody3D
## Berry bush: press E to pick berries; regrows after a while.

const REGROW_TIME := 90.0
const REGROW_SURVIVAL := 2400.0  # four days
const BEARING := 4              # in Survival only one bush in this many has berries

var barren := false
var ripe := true
var regrow := 0.0  # seconds until there are berries again
var berries: Node3D


func _ready() -> void:
	add_to_group("bush")
	set_process(false)
	var leaves := Models.spawn_sized("res://assets/island/bush.glb", 1.15)
	add_child(leaves)
	berries = leaves.find_child("berries", true, false)

	var col := CollisionShape3D.new()
	var shape := SphereShape3D.new()
	shape.radius = 0.7
	col.shape = shape
	col.position.y = 0.45
	add_child(col)


func get_prompt() -> String:
	if barren:
		return "Bush (no berries)"
	return "[E] Pick berries" if ripe else "Berry bush (regrowing)"


func interact(_player: Node) -> void:
	if not ripe:
		return
	pick(REGROW_SURVIVAL if Game.survival() else REGROW_TIME)
	Game.add_item("berry", randi_range(2, 3))


## It never bears fruit.
func make_barren() -> void:
	barren = true
	ripe = false
	berries.visible = false
	set_process(false)


## Bare, for this many seconds.
func pick(seconds: float) -> void:
	if barren:
		return
	ripe = false
	berries.visible = false
	regrow = seconds
	set_process(true)


func pass_time(seconds: float) -> void:
	if ripe or barren:
		return
	regrow -= seconds
	if regrow <= 0.0:
		regrow = 0.0
		ripe = true
		berries.visible = true
		set_process(false)


func _process(delta: float) -> void:
	pass_time(delta)
