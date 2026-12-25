extends Control
## Crosshair, hit marker, reload ring, and the ammo and grenade counts.

var player
var font: Font


func _ready() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func _process(_delta: float) -> void:
	queue_redraw()


## The view through a scope: a round window with a fine cross. On a layer under the rest of the HUD.
class Lens extends Control:
	var player

	func _ready() -> void:
		set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
		mouse_filter = Control.MOUSE_FILTER_IGNORE

	func _process(_delta: float) -> void:
		var on: bool = player.gun.scoped() and not player.dead and not player.ui_open
		if on or visible:
			visible = on
			queue_redraw()

	func _draw() -> void:
		var c := size * 0.5
		var r := size.y * 0.44
		var ink := Color(0.012, 0.014, 0.014)
		var edge := size.length()
		draw_arc(c, r + edge * 0.5, 0, TAU, 96, ink, edge)
		draw_arc(c, r, 0, TAU, 96, Color(0.012, 0.014, 0.014, 0.5), 14.0, true)
		var line := Color(0.02, 0.02, 0.02, 0.9)
		for d in [Vector2.RIGHT, Vector2.LEFT, Vector2.UP, Vector2.DOWN]:
			draw_line(c + d * 5.0, c + d * r, line, 1.5)
			draw_line(c + d * r * 0.45, c + d * r, line, 5.0)
			for i in range(1, 5):
				var at: Vector2 = c + d * r * 0.09 * i
				draw_line(at - d.orthogonal() * 4.0, at + d.orthogonal() * 4.0, line, 1.5)
		draw_circle(c, 2.0, Color(1.0, 0.16, 0.1))


func _write(p: Vector2, s: String, px: int, color: Color, width := -1.0, align := HORIZONTAL_ALIGNMENT_LEFT) -> void:
	draw_string_outline(font, p, s, align, width, px, 6, Color(0, 0, 0, 0.8 * color.a))
	draw_string(font, p, s, align, width, px, color)


func _draw() -> void:
	if player == null or player.dead or player.ui_open:
		return
	var c := size * 0.5
	var gun = player.gun
	if gun.item == null:
		_cross(c, 0.0, 7.0, 0.9)
	else:
		_draw_gun(c, gun)
	var nades := Game.count("grenade")
	if nades > 0:
		_write(Vector2(size.x - 330, size.y - 56), "[G]  Grenades  %d" % nades, 16, Color(0.85, 0.9, 0.7), 300, HORIZONTAL_ALIGNMENT_RIGHT)


func _cross(c: Vector2, gap: float, length: float, alpha: float) -> void:
	for d in [Vector2.RIGHT, Vector2.LEFT, Vector2.UP, Vector2.DOWN]:
		draw_line(c + d * (gap - 1), c + d * (gap + length + 1), Color(0, 0, 0, alpha * 0.6), 4.0)
	for d in [Vector2.RIGHT, Vector2.LEFT, Vector2.UP, Vector2.DOWN]:
		draw_line(c + d * gap, c + d * (gap + length), Color(1, 1, 1, alpha), 2.0)


func _draw_gun(c: Vector2, gun) -> void:
	var alpha: float = (1.0 - gun.aim * 1.6) * (0.35 if gun.reload_t >= 0.0 else 0.9)
	if alpha > 0.01:
		# The gap shows the real spread at the current field of view.
		var px_per_unit := size.y * 0.5 / tan(deg_to_rad(player.cam.fov) * 0.5)
		_cross(c, 3.0 + gun.spread() * px_per_unit, 8.0, alpha)
	if gun.hit_t > 0.0:
		var col := Color(1, 0.3, 0.2) if gun.hit_head else Color.WHITE
		col.a = clampf(gun.hit_t / 0.1, 0.0, 1.0)
		for d in [Vector2(1, 1), Vector2(-1, 1), Vector2(1, -1), Vector2(-1, -1)]:
			draw_line(c + d * 7, c + d * 15, col, 3.0 if gun.hit_head else 2.0)
	if gun.reload_t >= 0.0:
		var p: float = gun.reload_t / gun.reload_time()
		draw_arc(c, 24, 0, TAU, 40, Color(0, 0, 0, 0.45), 5.0, true)
		draw_arc(c, 24, -PI / 2, -PI / 2 + TAU * p, 40, Color(1, 0.95, 0.8), 3.0, true)

	var mag: int = gun.stats["mag"]
	var left: int = gun.item.rounds
	var low := left <= mag * 0.25
	var spare := Game.count(gun.stats["ammo"])
	var x := size.x - 330.0
	var y := size.y - 94.0
	_write(Vector2(x, y), str(left), 46, Color(1, 0.4, 0.3) if low else Color.WHITE, 210, HORIZONTAL_ALIGNMENT_RIGHT)
	_write(Vector2(x + 218, y), "/ %d" % spare, 24, Color(1, 0.5, 0.4) if spare == 0 else Color(0.8, 0.82, 0.8))
	_write(Vector2(x - 150, y - 48), "%s  ·  uses %s" % [Game.item_name(gun.item.id), Game.item_name(gun.stats["ammo"])], 16, Color(0.8, 0.82, 0.8), 450, HORIZONTAL_ALIGNMENT_RIGHT)
	if gun.reload_t < 0.0 and low:
		var hint := "[R] Reload" if spare > 0 else ("Low ammo" if left > 0 else "Out of ammo")
		_write(Vector2(c.x - 150, c.y + 90), hint, 18, Color(1, 0.75, 0.5), 300, HORIZONTAL_ALIGNMENT_CENTER)
