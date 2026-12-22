extends StaticBody3D
## Berry bush: press E to pick berries; regrows after a while.

const REGROW_TIME := 90.0

var ripe := true
var berries: Node3D


func _ready() -> void:
	add_to_group("bush")
	var leaves := Models.spawn_sized("res://assets/island/bush.glb", 1.15)
	add_child(leaves)

	berries = Node3D.new()
	add_child(berries)
	for i in 16:
		var b := MeshInstance3D.new()
		var bm := SphereMesh.new()
		bm.radius = 0.055
		bm.height = 0.11
		bm.radial_segments = 6
		bm.rings = 3
		b.mesh = bm
		b.material_override = Game.mat(Color(0.62, 0.1, 0.12))
		var dir := Vector3(randf_range(-1, 1), randf_range(0.0, 1), randf_range(-1, 1)).normalized()
		b.position = Vector3(dir.x * 0.74, 0.35 + dir.y * 0.66, dir.z * 0.74)
		berries.add_child(b)

	var col := CollisionShape3D.new()
	var shape := SphereShape3D.new()
	shape.radius = 0.7
	col.shape = shape
	col.position.y = 0.45
	add_child(col)


func get_prompt() -> String:
	return "[E] Pick berries" if ripe else "Berry bush (regrowing)"


func interact(_player: Node) -> void:
	if not ripe:
		return
	ripe = false
	berries.visible = false
	Game.add_item("berry", randi_range(2, 3))
	get_tree().create_timer(REGROW_TIME).timeout.connect(_regrow)


func _regrow() -> void:
	ripe = true
	berries.visible = true
