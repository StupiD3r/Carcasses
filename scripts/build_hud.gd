extends Control
## The build bar: every piece, what the chosen one costs, and whether it will hold.

const Piece = preload("res://scripts/build_piece.gd")
const CELL := 74.0

var player
var font: Font
var plain: Font = ThemeDB.fallback_font


func _ready() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func _process(_delta: float) -> void:
	queue_redraw()


func _write(p: Vector2, s: String, px: int, color: Color, width := -1.0, align := HORIZONTAL_ALIGNMENT_LEFT, f: Font = null) -> void:
	f = f if f else plain
	draw_string_outline(f, p, s, align, width, px, 5, Color(0, 0, 0, 0.8))
	draw_string(f, p, s, align, width, px, color)


func _draw() -> void:
	if player == null or player.dead or player.ui_open or not player.builder.active:
		return
	var b = player.builder
	var n: int = Piece.order().size()
	var x0 := size.x * 0.5 - n * CELL * 0.5
	var y0 := size.y - 200.0
	for i in n:
		var id: String = Piece.order()[i]
		var r := Rect2(x0 + i * CELL + 2, y0, CELL - 4, CELL - 4)
		var chosen: bool = i == b.index
		draw_rect(r, Color(0.20, 0.21, 0.18, 0.92) if chosen else Color(0.06, 0.065, 0.065, 0.8))
		var ok := Game.can_afford(Piece.DEFS[id]["cost"])
		draw_texture_rect(Icons.get_model_icon(Piece.model_path(id)), r.grow(-6), false, Color(1, 1, 1, 1.0 if ok else 0.35))
		draw_rect(r, Color(0.85, 0.78, 0.55) if chosen else Color(0.3, 0.32, 0.31), false, 2.0 if chosen else 1.0)

	var id: String = b.kind()
	var d: Dictionary = Piece.DEFS[id]
	_write(Vector2(0, y0 - 42), d["name"], 22, Color(0.95, 0.92, 0.8), size.x, HORIZONTAL_ALIGNMENT_CENTER, font)
	# Costs, centred under the name.
	var parts := []
	var total := 0.0
	for c in d["cost"]:
		var s := "%s %d/%d" % [Game.item_name(c), Game.count(c), d["cost"][c]]
		var w := plain.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, 16).x + 22.0
		parts.append([s, w, Game.count(c) >= d["cost"][c]])
		total += w
	var desc: String = d["desc"]
	var dw := plain.get_string_size(desc, HORIZONTAL_ALIGNMENT_LEFT, -1, 16).x
	var x := size.x * 0.5 - (total + dw) * 0.5
	for p in parts:
		_write(Vector2(x, y0 - 16), p[0], 16, Color(0.65, 0.9, 0.62) if p[2] else Color(1, 0.55, 0.45))
		x += p[1]
	_write(Vector2(x, y0 - 16), desc, 16, Color(0.8, 0.8, 0.76))

	_write(Vector2(0, y0 + CELL + 14), "Wheel: choose     LMB: build     R: turn     RMB: take down     E: repair / use     B: done", 15, Color(0.75, 0.77, 0.73), size.x, HORIZONTAL_ALIGNMENT_CENTER)

	# By the crosshair: the reason it can't go here, or how well it will be held.
	var c := size * 0.5
	if b.problem != "":
		_write(Vector2(0, c.y + 62), b.problem, 17, Color(1, 0.6, 0.5), size.x, HORIZONTAL_ALIGNMENT_CENTER)
	else:
		var k: float = b.support
		var r := Rect2(c.x - 60, c.y + 50, 120, 7)
		draw_rect(r.grow(2), Color(0, 0, 0, 0.6))
		draw_rect(Rect2(r.position, Vector2(r.size.x * k, r.size.y)), Color(0.8, 0.25, 0.15).lerp(Color(0.45, 0.75, 0.4), clampf((k - 0.15) / 0.5, 0, 1)))
		_write(Vector2(0, c.y + 78), "Support %d%%" % roundi(k * 100), 14, Color(0.85, 0.87, 0.82), size.x, HORIZONTAL_ALIGNMENT_CENTER)
	if b.aimed:
		var p = b.aimed
		var hint := "%s   %d / %d" % [Piece.DEFS[p.id]["name"], ceili(p.hp), p.max_hp]
		_write(Vector2(0, c.y - 40), hint + _mending(p), 15, Color(0.9, 0.9, 0.85), size.x, HORIZONTAL_ALIGNMENT_CENTER)


func _mending(p) -> String:
	if p.hp >= p.max_hp:
		return ""
	var cost: Dictionary = p.repair_cost()
	return "   [E] repair" + ("" if cost.is_empty() else "  (%s)" % Game.cost_text(cost))
