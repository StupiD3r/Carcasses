extends Control
## Tarkov-style inventory screen: worn gear on the left, your grids in the middle, and the
## container you're searching (or crafting) on the right. Drawn and hit-tested by hand.
##
## Drag to move, R to rotate, Ctrl+click to quick-move, Alt+click to equip,
## right-click for a menu, Del or drag off the panels to drop.

const Item = preload("res://scripts/item.gd")

const CELL := 46.0
const DESIGN := Vector2(1560, 800)
const SEARCH_TIME := 0.35
const LOOT_RANGE := 6.0

const COL_GEAR := Rect2(0, 40, 470, 700)
const COL_CARRY := Rect2(490, 40, 400, 700)
const COL_RIGHT := Rect2(910, 40, 650, 700)

# Gear slot boxes, relative to the design area.
const SLOTS := {
	"head": Rect2(20, 80, 110, 110),
	"body": Rect2(20, 220, 110, 150),
	"rig": Rect2(340, 80, 110, 110),
	"pack": Rect2(340, 220, 110, 150),
	"gun": Rect2(20, 398, 280, 74),
	"pistol": Rect2(310, 398, 140, 74),
	"sword": Rect2(20, 496, 210, 56),
	"bow": Rect2(240, 496, 210, 56),
	"axe": Rect2(20, 576, 210, 56),
	"pickaxe": Rect2(240, 576, 210, 56),
}
const SLOT_NAMES := {"head": "HEAD", "body": "BODY", "rig": "VEST", "pack": "BACKPACK",
	"gun": "RIFLE  1", "pistol": "SIDEARM  2", "sword": "MELEE  3", "bow": "BOW  1", "axe": "AXE  4", "pickaxe": "PICKAXE  4"}

const PART_KINDS := ["mag", "muzzle", "sight"]

var player
var container = null
var station = null            # the campfire you're cooking at, if any
var font: Font = ThemeDB.fallback_font  # plain and readable at small sizes

var mouse := Vector2.ZERO
var drag = null               # item being dragged
var drag_from := {}           # {"grid": g} or {"slot": name}
var drag_rot := false
var grab := Vector2.ZERO      # mouse offset inside the dragged item
var pressed = null            # item under the button before the drag starts
var pressed_from := {}
var press_pos := Vector2.ZERO
var search_t := 0.0
var status := ""
var status_color := Color.WHITE
var status_t := 0.0
var menu: PopupMenu
var menu_item = null
var menu_from := {}
var doll_view: SubViewport


func _ready() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	visible = false
	menu = PopupMenu.new()
	menu.id_pressed.connect(_on_menu)
	add_child(menu)
	Game.message.connect(_on_status)


func open(target = null) -> void:
	if visible:
		close()
	if target and "id" in target and target.id == "campfire":
		station = target
	else:
		container = target
	search_t = 0.0
	status_t = 0.0
	visible = true
	_build_doll()


func close() -> void:
	_cancel_drag()
	menu.hide()
	visible = false
	if doll_view:
		doll_view.queue_free()
		doll_view = null
	if is_instance_valid(container):
		container.on_closed()
	container = null
	station = null


## What can be made here: by hand, or at a fire.
func _recipes() -> Array:
	return Game.COOKING if is_instance_valid(station) else Game.RECIPES


func _on_status(text: String, color: Color) -> void:
	status = text
	status_color = color
	status_t = 3.0


## The chosen character, shown between the gear slots.
func _build_doll() -> void:
	doll_view = SubViewport.new()
	doll_view.size = Vector2i(200, 290)
	doll_view.own_world_3d = true
	doll_view.transparent_bg = true
	doll_view.msaa_3d = Viewport.MSAA_4X
	doll_view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(doll_view)
	var m := Models.spawn_sized(Game.CLASSES[Game.player_class]["model"], 1.7)
	m.rotation.y = 0.35
	doll_view.add_child(m)
	Models.play(m, "idle")
	var cam := Camera3D.new()
	cam.position = Vector3(0, 0.87, 3.3)
	cam.fov = 34
	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.8, 0.85, 1.0)
	env.ambient_light_energy = 0.6
	cam.environment = env
	doll_view.add_child(cam)
	var sun := DirectionalLight3D.new()
	sun.rotation = Vector3(-0.7, 0.5, 0)
	sun.light_energy = 1.7
	doll_view.add_child(sun)


# --- Layout ----------------------------------------------------------------

func _scale() -> float:
	return minf(minf(size.x / (DESIGN.x + 40.0), size.y / (DESIGN.y + 40.0)), 1.4)


func _offset() -> Vector2:
	return (size - DESIGN * _scale()) * 0.5


## Grids on screen: [{grid, pos, title}].
func panels() -> Array:
	var out: Array = []
	var x := COL_CARRY.position.x + 20.0
	var y := COL_CARRY.position.y + 34.0
	out.append({"grid": Game.pockets, "pos": Vector2(x, y), "title": "POCKETS"})
	out.append({"grid": Game.pouch, "pos": Vector2(x + 5.5 * CELL, y), "title": "POUCH" if Game.survival() else "SECURE POUCH"})
	y += 2 * CELL + 30.0
	if Game.equip.has("rig"):
		var rig = Game.equip["rig"]
		out.append({"grid": rig.grid, "pos": Vector2(x, y), "title": Game.item_name(rig.id).to_upper()})
		y += rig.grid.h * CELL + 30.0
	if Game.equip.has("pack"):
		var pack = Game.equip["pack"]
		out.append({"grid": pack.grid, "pos": Vector2(x, y), "title": Game.item_name(pack.id).to_upper()})
	if is_instance_valid(container):
		out.append({"grid": container.grid, "pos": COL_RIGHT.position + Vector2(20, 60), "title": ""})
	return out


func _panel_at(p: Vector2) -> Dictionary:
	for pan in panels():
		if Rect2(pan["pos"], Vector2(pan["grid"].w, pan["grid"].h) * CELL).has_point(p):
			return pan
	return {}


func _slot_at(p: Vector2) -> String:
	for s in SLOTS:
		if SLOTS[s].has_point(p):
			return s
	return ""


## What's under a point: {"item", "from"} or {}.
func _hit(p: Vector2) -> Dictionary:
	var s := _slot_at(p)
	if s != "" and Game.equip.has(s):
		return {"item": Game.equip[s], "from": {"slot": s}}
	var pan := _panel_at(p)
	if not pan.is_empty():
		var c: Vector2 = (p - pan["pos"]) / CELL
		var it = pan["grid"].at(int(c.x), int(c.y))
		if it and not it.hidden:
			return {"item": it, "from": {"grid": pan["grid"]}}
	return {}


func _recipe_rect(i: int) -> Rect2:
	var step := minf(25.0, (COL_RIGHT.size.y - 50.0) / _recipes().size())
	return Rect2(COL_RIGHT.position + Vector2(16, 44 + i * step), Vector2(COL_RIGHT.size.x - 32, step - 2.0))


func _take_all_rect() -> Rect2:
	return Rect2(COL_RIGHT.position + Vector2(COL_RIGHT.size.x - 150, 10), Vector2(134, 34))


# --- Moving things ---------------------------------------------------------

func _detach(item, from: Dictionary) -> void:
	if from.has("slot"):
		Game.equip.erase(from["slot"])
	else:
		from["grid"].remove(item)


func _changed() -> void:
	Game.inventory_changed.emit()


## Cell the dragged item's top-left corner would land on.
func _drop_cell(pan: Dictionary) -> Vector2i:
	return Vector2i(((mouse - grab - pan["pos"]) / CELL).round())


## The rifle at a point, if any, for an attachment to go on.
func _rifle_at(p: Vector2):
	var hit := _hit(p)
	return hit["item"] if not hit.is_empty() and hit["item"].takes_parts() else null


## What dropping at the mouse would do: "move", "merge", "into", "fit", "equip", "drop" or "" (blocked).
func _drop_action() -> String:
	if drag.def().has("part") and _rifle_at(mouse):
		return "fit"
	var s := _slot_at(mouse)
	if s != "":
		return "equip" if drag.def().get("slot", "") == s else ""
	var pan := _panel_at(mouse)
	if pan.is_empty():
		for col in [COL_GEAR, COL_CARRY, COL_RIGHT]:
			if col.has_point(mouse):
				return ""
		return "drop"
	var g = pan["grid"]
	var c: Vector2 = (mouse - pan["pos"]) / CELL
	var under = g.at(int(c.x), int(c.y))
	if under and under != drag and not under.hidden:
		if under.id == drag.id and under.n < under.def()["stack"]:
			return "merge"
		if under.grid and not drag.holds(under.grid) and not under.grid.find_spot(drag).is_empty():
			return "into"
	var cell := _drop_cell(pan)
	return "move" if g.can_place(drag, cell.x, cell.y, drag_rot) else ""


func _finish_drag() -> void:
	var item = drag
	var action := _drop_action()
	var pan := _panel_at(mouse)
	match action:
		"fit":
			_fit(item, drag_from, _rifle_at(mouse))
		"equip":
			if drag_from.get("slot", "") != item.def()["slot"]:
				_equip(item, drag_from)
		"merge", "into":
			var c: Vector2 = (mouse - pan["pos"]) / CELL
			var under = pan["grid"].at(int(c.x), int(c.y))
			if action == "into":
				_detach(item, drag_from)
				under.grid.insert(item)
			else:
				var m := mini(under.def()["stack"] - under.n, item.n)
				under.n += m
				item.n -= m
				if item.n <= 0:
					_detach(item, drag_from)
		"move":
			var cell := _drop_cell(pan)
			_detach(item, drag_from)
			pan["grid"].put(item, cell.x, cell.y, drag_rot)
		"drop":
			_drop(item, drag_from)
	drag = null
	_changed()


func _cancel_drag() -> void:
	drag = null
	pressed = null


func _drop(item, from: Dictionary) -> void:
	_detach(item, from)
	Game.drop_item(item)
	_changed()


func _fit(item, from: Dictionary, rifle) -> void:
	if rifle == null:
		_on_status("Wear a rifle first, then fit this to it", Color(1, 0.6, 0.5))
		return
	_detach(item, from)
	Game.fit_part(rifle, item)


func _equip(item, from: Dictionary) -> void:
	_detach(item, from)
	Game.swap_in(item)
	_changed()


## Ctrl+click: between you and the open container.
func _quick_move(item, from: Dictionary) -> void:
	if not is_instance_valid(container):
		if from.has("slot"):
			_take(item, from)
		return
	if from.get("grid") == container.grid:
		_take(item, from)
		return
	_detach(item, from)
	if not container.grid.insert(item):
		_put_back(item, from)
	_changed()


func _put_back(item, from: Dictionary) -> void:
	if from.has("slot"):
		Game.equip[from["slot"]] = item
	else:
		from["grid"].put(item, item.x, item.y, item.rot)
	_on_status("No space", Color(1, 0.6, 0.5))


## Pull an item into the player's own space. Empty gear slots are filled first.
func _take(item, from: Dictionary) -> void:
	if from.has("grid") and item.def().has("slot") and not Game.equip.has(item.def()["slot"]):
		_equip(item, from)
		return
	_detach(item, from)
	if not Game.stow(item):
		_put_back(item, from)
	_changed()


func _take_all() -> void:
	for it in container.grid.items.duplicate():
		if not it.hidden:
			_take(it, {"grid": container.grid})


func _use(item, from: Dictionary) -> void:
	if Game.use_item(item) and item.n <= 0:
		_detach(item, from)
		_changed()


func _split(item, from: Dictionary) -> void:
	var g = from["grid"]
	var half := int(item.n / 2.0)
	var part = Item.make(item.id, half)
	var spot: Array = g.find_spot(part)
	if spot.is_empty():
		_on_status("No space to split", Color(1, 0.6, 0.5))
		return
	item.n -= half
	g.put(part, spot[0], spot[1], spot[2])
	_changed()


# --- Input -----------------------------------------------------------------

func _to_design(p: Vector2) -> Vector2:
	return (p - _offset()) / _scale()


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouse:
		mouse = _to_design(event.position)
	if event is InputEventMouseMotion:
		if pressed and drag == null and mouse.distance_to(press_pos) > 5.0:
			_begin_drag()
	elif event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_LEFT:
			if event.pressed:
				_press(event)
			else:
				if drag:
					_finish_drag()
				pressed = null
		elif event.button_index == MOUSE_BUTTON_RIGHT and event.pressed and drag == null:
			_open_menu()
	accept_event()


func _press(event: InputEventMouseButton) -> void:
	var hit := _hit(mouse)
	if not hit.is_empty():
		if event.ctrl_pressed:
			_quick_move(hit["item"], hit["from"])
		elif event.alt_pressed or event.double_click:
			_activate(hit["item"], hit["from"])
		else:
			pressed = hit["item"]
			pressed_from = hit["from"]
			press_pos = mouse
		return
	if is_instance_valid(container):
		if _take_all_rect().has_point(mouse):
			_take_all()
		return
	for i in _recipes().size():
		if _recipe_rect(i).has_point(mouse):
			var r: Dictionary = _recipes()[i]
			if Game.can_afford(r["cost"]):
				Game.craft(r)
			else:
				_on_status("Not enough materials", Color(1, 0.6, 0.5))


## Double-click / Alt+click. Looting: take it. Your own things: wear, eat, or stash in the open chest.
func _activate(item, from: Dictionary) -> void:
	if is_instance_valid(container) and from.get("grid") == container.grid:
		_take(item, from)
	elif item.def().has("part"):
		_fit(item, from, Game.equip.get("gun"))
	elif is_instance_valid(container) and not item.def().has("slot") and not item.def().has("use"):
		_quick_move(item, from)
	elif from.has("grid") and item.def().has("slot"):
		_equip(item, from)
	elif item.def().has("use"):
		_use(item, from)


func _begin_drag() -> void:
	drag = pressed
	drag_from = pressed_from
	drag_rot = drag.rot
	pressed = null
	grab = Vector2(drag.size()) * CELL * 0.5
	if drag_from.has("grid"):
		for pan in panels():
			if pan["grid"] == drag_from["grid"]:
				grab = press_pos - pan["pos"] - Vector2(drag.x, drag.y) * CELL


func _rotate_drag() -> void:
	drag_rot = not drag_rot
	grab = Vector2(grab.y, grab.x)


func _input(event: InputEvent) -> void:
	if not visible or not (event is InputEventKey) or not event.pressed or event.echo:
		return
	if event.physical_keycode == KEY_R and drag:
		_rotate_drag()
		get_viewport().set_input_as_handled()
	elif event.physical_keycode == KEY_DELETE and drag == null:
		var hit := _hit(mouse)
		if not hit.is_empty():
			_drop(hit["item"], hit["from"])
		get_viewport().set_input_as_handled()


func _open_menu() -> void:
	var hit := _hit(mouse)
	if hit.is_empty():
		return
	menu_item = hit["item"]
	menu_from = hit["from"]
	var d: Dictionary = menu_item.def()
	menu.clear()
	if d.has("use"):
		menu.add_item("Use", 0)
	if d.has("slot"):
		menu.add_item("Equip" if menu_from.has("grid") else "Take off", 1)
	if menu_item.n > 1 and menu_from.has("grid"):
		menu.add_item("Split", 2)
	if d.has("part"):
		menu.add_item("Fit to rifle", 4)
	for kind in menu_item.parts:
		menu.add_item("Remove %s" % Game.item_name(menu_item.parts[kind]), 10 + PART_KINDS.find(kind))
	menu.add_item("Drop", 3)
	menu.reset_size()
	menu.position = DisplayServer.mouse_get_position()
	menu.popup()


func _on_menu(id: int) -> void:
	if menu_item == null:
		return
	# It may have moved or been used up while the menu was open.
	var there: bool
	if menu_from.has("slot"):
		there = Game.equip.get(menu_from["slot"]) == menu_item
	else:
		there = menu_item in menu_from["grid"].items
	if not there:
		return
	match id:
		0: _use(menu_item, menu_from)
		1:
			if menu_from.has("grid"):
				_equip(menu_item, menu_from)
			else:
				_take(menu_item, menu_from)
		2: _split(menu_item, menu_from)
		3: _drop(menu_item, menu_from)
		4: _fit(menu_item, menu_from, Game.equip.get("gun"))
		_: Game.take_part(menu_item, PART_KINDS[id - 10])
	menu_item = null


func _process(delta: float) -> void:
	if not visible:
		return
	status_t -= delta
	if station != null and (not is_instance_valid(station) or station.global_position.distance_to(player.global_position) > LOOT_RANGE):
		station = null
	if container != null:
		if not is_instance_valid(container) or container.global_position.distance_to(player.global_position) > LOOT_RANGE:
			_cancel_drag()
			menu.hide()
			container = null
		else:
			for it in container.grid.items:
				if it.hidden:
					search_t += delta
					if search_t >= SEARCH_TIME:
						search_t = 0.0
						it.hidden = false
					break
	queue_redraw()


# --- Drawing ---------------------------------------------------------------

func _text(p: Vector2, s: String, px := 15, color := Color(0.8, 0.82, 0.8), width := -1.0, align := HORIZONTAL_ALIGNMENT_LEFT) -> void:
	draw_string(font, p, s, align, width, px, color)


func _panel(r: Rect2, title: String) -> void:
	draw_rect(r, Color(0.07, 0.075, 0.075, 0.96))
	draw_rect(r, Color(0.3, 0.32, 0.31), false, 1.0)
	_text(r.position + Vector2(2, -8), title, 20, Color(0.92, 0.9, 0.8))


func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, size), Color(0.01, 0.015, 0.02, 0.94))
	draw_set_transform(_offset(), 0.0, Vector2.ONE * _scale())
	_draw_gear()
	_panel(COL_CARRY, "CARRIED")
	if is_instance_valid(container):
		_panel(COL_RIGHT, str(container.title).to_upper())
		_draw_container_header()
	else:
		_panel(COL_RIGHT, "COOKING" if is_instance_valid(station) else "CRAFTING")
		_draw_crafting()
	for pan in panels():
		_draw_grid(pan)
	_text(Vector2(0, DESIGN.y - 32), ("Double-click: take    " if is_instance_valid(container) else "Double-click: equip / use    ") + "Drag: move    R: rotate    Ctrl+click: quick move    Right-click: menu    Del: drop    TAB: close", 15, Color(0.6, 0.62, 0.6))
	if status_t > 0.0:
		_text(Vector2(0, DESIGN.y - 4), status, 20, Color(status_color, minf(status_t, 1.0)), DESIGN.x, HORIZONTAL_ALIGNMENT_CENTER)
	if drag:
		_draw_drag()
	elif not menu.visible:
		_draw_tooltip()


func _draw_gear() -> void:
	_panel(COL_GEAR, str(Game.CLASSES[Game.player_class]["name"]).to_upper())
	if doll_view:
		draw_texture_rect(doll_view.get_texture(), Rect2(135, 80, 200, 290), false)
	for s in SLOTS:
		var r: Rect2 = SLOTS[s]
		var it = Game.equip.get(s)
		var bg := Color(0.13, 0.14, 0.14)
		if it:
			bg = it.def()["color"]
		if drag and (drag.def().get("slot", "") == s or (s == "gun" and it and drag.def().has("part"))):
			bg = bg.lerp(Color(0.3, 0.8, 0.4), 0.4)
		draw_rect(r, bg)
		draw_rect(r, Color(0.36, 0.38, 0.37), false, 1.0)
		_text(r.position + Vector2(0, -5), SLOT_NAMES[s], 13, Color(0.6, 0.62, 0.6))
		if it:
			var cells := Vector2(it.def()["size"])
			var k := minf((r.size.x - 12) / cells.x, (r.size.y - 12) / cells.y)
			var sz := cells * k
			draw_texture_rect(Icons.get_icon(it.id), Rect2(r.get_center() - sz * 0.5, sz), false, Color(1, 1, 1, 0.35 if it == drag else 1.0))
			_draw_rounds(it, r, 1.0)
			_draw_parts(it, r)
	var w := Game.weight()
	var over := w > Game.FREE_WEIGHT
	var y := 664.0
	_text(Vector2(20, y), "Health  %d / %d" % [ceili(player.health), Game.max_health()], 17)
	_text(Vector2(240, y), "Damage taken  %d%%" % roundi(Game.damage_taken_mult() * 100.0), 17)
	_text(Vector2(20, y + 28), "Weight  %.1f / %d kg" % [w, Game.FREE_WEIGHT], 17, Color(1, 0.55, 0.35) if over else Color(0.8, 0.82, 0.8))
	_text(Vector2(240, y + 28), "Speed  %d%%" % roundi(Game.speed_mult() * Game.weight_mult() * 100.0), 17)
	_text(Vector2(20, y + 56), "Melee  %d" % roundi(Game.SWORD_DAMAGE[Game.tool_tier("sword")] * Game.damage_mult()), 17)
	_text(Vector2(240, y + 56), "Bow  %d" % roundi(Game.BOW_DAMAGE[Game.tool_tier("bow")] * Game.damage_mult()), 17)


func _draw_container_header() -> void:
	var searching := false
	for it in container.grid.items:
		if it.hidden:
			searching = true
	var msg := "Searching..." if searching else ("Empty" if container.grid.items.is_empty() else "")
	_text(COL_RIGHT.position + Vector2(20, 34), msg, 17, Color(0.95, 0.8, 0.4))
	var r := _take_all_rect()
	draw_rect(r, Color(0.3, 0.36, 0.3) if r.has_point(mouse) else Color(0.18, 0.22, 0.19))
	draw_rect(r, Color(0.45, 0.5, 0.45), false, 1.0)
	_text(r.position + Vector2(0, 23), "TAKE ALL", 16, Color(0.9, 0.92, 0.88), r.size.x, HORIZONTAL_ALIGNMENT_CENTER)


func _draw_crafting() -> void:
	_text(COL_RIGHT.position + Vector2(20, 30), "Click to cook." if is_instance_valid(station) else "Click to craft. Better gear is put on straight away.", 15, Color(0.6, 0.62, 0.6))
	for i in _recipes().size():
		var rec: Dictionary = _recipes()[i]
		var r := _recipe_rect(i)
		var ok := Game.can_afford(rec["cost"])
		var bg := Color(0.15, 0.22, 0.16) if ok else Color(0.12, 0.13, 0.13)
		if r.has_point(mouse) and drag == null:
			bg = bg.lightened(0.1)
		draw_rect(r, bg)
		var id: String = rec["item"]
		var icon_size := Vector2(Icons.LIST_SIZE)
		draw_texture_rect(Icons.get_list_icon(id), Rect2(r.position + Vector2(42, 11.5) - icon_size * 0.5, icon_size), false, Color(1, 1, 1, 1.0 if ok else 0.75))
		_text(r.position + Vector2(86, 17), Game.recipe_name(rec), 15, Color(0.95, 0.95, 0.88) if ok else Color(0.55, 0.57, 0.55))
		var x := 280.0
		for c in rec["cost"]:
			var need: int = rec["cost"][c]
			var have := Game.count(c)
			_text(r.position + Vector2(x, 17), "%s %d/%d" % [Game.item_name(c), have, need], 14, Color(0.6, 0.85, 0.6) if have >= need else Color(0.9, 0.5, 0.42))
			x += 165.0 if rec["cost"].size() < 3 else 112.0


func _draw_grid(pan: Dictionary) -> void:
	var g = pan["grid"]
	var pos: Vector2 = pan["pos"]
	var full := Rect2(pos, Vector2(g.w, g.h) * CELL)
	if pan["title"] != "":
		_text(pos + Vector2(0, -6), pan["title"], 13, Color(0.6, 0.62, 0.6))
	draw_rect(full, Color(0.12, 0.125, 0.125))
	for i in g.w + 1:
		draw_line(pos + Vector2(i * CELL, 0), pos + Vector2(i * CELL, full.size.y), Color(0.23, 0.24, 0.24))
	for i in g.h + 1:
		draw_line(pos + Vector2(0, i * CELL), pos + Vector2(full.size.x, i * CELL), Color(0.23, 0.24, 0.24))
	for it in g.items:
		var r := Rect2(pos + Vector2(it.x, it.y) * CELL, Vector2(it.size()) * CELL)
		if it.hidden:
			draw_rect(r.grow(-1), Color(0.19, 0.2, 0.2))
			_text(r.position + Vector2(0, r.size.y * 0.5 + 8), "?", 24, Color(0.45, 0.47, 0.46), r.size.x, HORIZONTAL_ALIGNMENT_CENTER)
		else:
			_draw_item(it, r, it.rot, 0.3 if it == drag else 1.0)
	draw_rect(full, Color(0.36, 0.38, 0.37), false, 1.0)

	# Where the dragged item would land.
	if drag and full.has_point(mouse):
		var action := _drop_action()
		var s: Vector2i = drag.def()["size"]
		if drag_rot:
			s = Vector2i(s.y, s.x)
		var c := Color(0.3, 0.9, 0.4, 0.3) if action == "move" else Color(0.95, 0.25, 0.2, 0.3)
		var hr := Rect2(pos + Vector2(_drop_cell(pan)) * CELL, Vector2(s) * CELL)
		if action in ["merge", "into", "fit"]:
			c = Color(0.35, 0.65, 1.0, 0.4)
			var mc: Vector2 = (mouse - pos) / CELL
			var under = g.at(int(mc.x), int(mc.y))
			hr = Rect2(pos + Vector2(under.x, under.y) * CELL, Vector2(under.size()) * CELL)
		draw_rect(hr.intersection(full), c)


func _draw_item(it, r: Rect2, rot: bool, alpha: float) -> void:
	var d: Dictionary = it.def()
	var hover: bool = drag == null and r.has_point(mouse)
	draw_rect(r.grow(-1), Color((d["color"] as Color).lightened(0.12 if hover else 0.0), alpha))
	draw_rect(r.grow(-1), Color(0.45, 0.47, 0.45, alpha), false, 1.0)
	var tex := Icons.get_icon(it.id)
	if rot:
		# Turn the icon a quarter with the item.
		var sz := Vector2(r.size.y, r.size.x)
		draw_set_transform(_offset() + r.get_center() * _scale(), PI / 2, Vector2.ONE * _scale())
		draw_texture_rect(tex, Rect2(-sz * 0.5, sz).grow(-3), false, Color(1, 1, 1, alpha))
		draw_set_transform(_offset(), 0.0, Vector2.ONE * _scale())
	else:
		draw_texture_rect(tex, r.grow(-3), false, Color(1, 1, 1, alpha))
	if r.size.x > CELL * 1.5:
		_text(r.position + Vector2(4, 13), d["name"], 11, Color(0.85, 0.87, 0.84, alpha), r.size.x - 6)
	elif d.has("tag"):  # which gun this ammo fits
		draw_string_outline(font, r.position + Vector2(4, 13), d["tag"], HORIZONTAL_ALIGNMENT_LEFT, -1, 11, 4, Color(0, 0, 0, alpha))
		_text(r.position + Vector2(4, 13), d["tag"], 11, Color(1, 0.92, 0.7, alpha))
	_draw_rounds(it, r, alpha)
	if d["stack"] > 1:
		var at := Vector2(r.position.x, r.end.y - 5)
		draw_string_outline(font, at, str(it.n), HORIZONTAL_ALIGNMENT_RIGHT, r.size.x - 4, 15, 4, Color(0, 0, 0, alpha))
		_text(at, str(it.n), 15, Color(1, 0.95, 0.75, alpha), r.size.x - 4, HORIZONTAL_ALIGNMENT_RIGHT)


## Rounds loaded, in the corner of a gun.
func _draw_rounds(it, r: Rect2, alpha: float) -> void:
	if it.def().has("gun"):
		var s := "%d/%d" % [it.rounds, it.gun()["mag"]]
		var at := Vector2(r.position.x, r.end.y - 6)
		draw_string_outline(font, at, s, HORIZONTAL_ALIGNMENT_RIGHT, r.size.x - 5, 14, 4, Color(0, 0, 0, alpha))
		_text(at, s, 14, Color(1, 0.95, 0.75, alpha), r.size.x - 5, HORIZONTAL_ALIGNMENT_RIGHT)


## What's fitted to the rifle you're wearing, as little pictures along the bottom of its slot.
func _draw_parts(it, r: Rect2) -> void:
	var x := r.position.x + 5.0
	for kind in it.parts:
		var icon := Vector2(Icons.LIST_SIZE) * 0.8
		draw_texture_rect(Icons.get_list_icon(it.parts[kind]), Rect2(Vector2(x, r.end.y - icon.y - 3.0), icon), false)
		x += icon.x - 10.0


func _gun_lines(id: String, it = null) -> PackedStringArray:
	var out: PackedStringArray = []
	if Game.ItemData.DEFS[id].has("gun"):
		var g: Dictionary = it.gun() if it else Game.ItemData.DEFS[id]["gun"]
		out.append("Damage %d, %d rounds a minute" % [roundi(g["damage"] * Game.damage_mult()), roundi(g["rate"] * 60.0)])
		out.append("%d-round magazine, %s" % [g["mag"], Game.item_name(g["ammo"])])
	return out


func _draw_drag() -> void:
	var s := Vector2(drag.def()["size"])
	if drag_rot:
		s = Vector2(s.y, s.x)
	_draw_item(drag, Rect2(mouse - grab, s * CELL), drag_rot, 0.85)
	if _drop_action() == "drop":
		_text(mouse + Vector2(18, -12), "Drop on ground", 16, Color(1, 0.75, 0.5))


func _draw_tooltip() -> void:
	var hit := _hit(mouse)
	var id := ""
	var lines: PackedStringArray = []
	if not hit.is_empty():
		var it = hit["item"]
		id = it.id
		lines.append(Game.item_desc(id))
		lines.append_array(_gun_lines(id, it))
		for kind in it.parts:
			lines.append("%s: %s" % [Game.ItemData.PART_NAMES[kind], Game.item_name(it.parts[kind])])
		if it.takes_parts() and it.parts.is_empty():
			lines.append("No attachments fitted")
		if it.def().has("part"):
			lines.append("Drag onto a rifle, or double-click, to fit it")
		lines.append("%.1f kg" % it.weight())
		if it.grid:
			lines.append("Holds %d items" % it.grid.items.size())
	elif not is_instance_valid(container):
		for i in _recipes().size():
			if _recipe_rect(i).has_point(mouse):
				id = _recipes()[i]["item"]
				lines.append(Game.item_desc(id))
				lines.append_array(_gun_lines(id))
				var s: Vector2i = Game.ItemData.DEFS[id]["size"]
				lines.append("%dx%d cells" % [s.x, s.y])
	if id == "":
		return
	var w := font.get_string_size(Game.item_name(id), HORIZONTAL_ALIGNMENT_LEFT, -1, 18).x
	for l in lines:
		w = maxf(w, font.get_string_size(l, HORIZONTAL_ALIGNMENT_LEFT, -1, 15).x)
	var r := Rect2(mouse + Vector2(18, 14), Vector2(w + 24, 38 + lines.size() * 20))
	r.position.x = minf(r.position.x, DESIGN.x - r.size.x)
	r.position.y = minf(r.position.y, DESIGN.y - r.size.y)
	draw_rect(r, Color(0.03, 0.035, 0.035, 0.97))
	draw_rect(r, Color(0.5, 0.52, 0.48), false, 1.0)
	_text(r.position + Vector2(12, 25), Game.item_name(id), 18, Color(1, 0.95, 0.8))
	for i in lines.size():
		_text(r.position + Vector2(12, 47 + i * 20), lines[i], 15)
