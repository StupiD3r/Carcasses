extends CanvasLayer
## On-screen UI built in code: bars, clock, inventory, power-ups, prompts, messages,
## crafting menu, pause menu and death screen.

const InventoryUI = preload("res://scripts/inventory_ui.gd")
const GunHud = preload("res://scripts/gun_hud.gd")
const BuildHud = preload("res://scripts/build_hud.gd")

var player  # player.gd
var main    # main.gd

var health_bar: ProgressBar
var health_label: Label
var stamina_bar: ProgressBar
var clock_label: Label
var inventory_label: Label
var tools_label: Label
var powerup_box: VBoxContainer
var prompt_label: Label
var messages: VBoxContainer
var damage_flash: ColorRect
var inventory: InventoryUI
var pause_panel: PanelContainer
var death_panel: PanelContainer
var death_label: Label
var last_health := -1.0
var dash_bar: ProgressBar
var fury_bar: ProgressBar
var fury_label: Label
var combo_label: Label
var boss_box: VBoxContainer
var boss_bar: ProgressBar
var boss_name: Label
var select_panel: Control
var ui_theme: Theme
var previews: Array[Node3D] = []
var class_plays := {}  # each survivor's PLAY button
var marker_root: Control
var markers: Array[Label] = []
const MARKER_RANGE := 75.0
const MAX_MARKERS := 8
const HELP := {
	"arcade": "WASD move   Shift sprint   Ctrl dash   Space jump   1 main   2 sidearm   3 melee   4 tools\nLMB attack   RMB aim   R reload   G grenade   X shockwave   E interact   Q eat   B build   TAB inventory",
	"survival": "WASD move   Shift sprint   Ctrl sneak   Space jump   1 main   2 sidearm   3 melee   4 tools\nLMB attack   RMB aim   R reload   G grenade   E interact   Q eat / drink   B build   TAB inventory",
}
const HINTS := {
	"arcade": "Finish four missions to be rescued. A boss rises every 3rd night. Chests and totems give stacking power-ups.",
	"survival": "Stay fed, watered and rested, build a camp, and finish four missions to be rescued. You have one life.",
}
var needs_box: VBoxContainer
var seen_label: Label         # do the infected know you're here?
var need_bars := {}           # need -> [bar, label]
var arcade_only: Array[Control] = []
var help_label: Label
var hint_label: Label
var class_descs := {}         # class -> Label
var new_run_button: Button
var mission_label: Label
var goal_marker: Label        # floats over the next mission, or sits at the edge of the screen towards it
var victory_panel: PanelContainer
var victory_label: Label
var fade: ColorRect
var fading := false


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui_theme = _make_theme()
	root.theme = ui_theme
	add_child(root)

	var lens := GunHud.Lens.new()
	lens.player = player
	root.add_child(lens)

	damage_flash = ColorRect.new()
	damage_flash.color = Color(0.8, 0, 0, 0)
	damage_flash.set_anchors_preset(Control.PRESET_FULL_RECT)
	damage_flash.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(damage_flash)

	# Top-left: bars.
	var bars := VBoxContainer.new()
	bars.position = Vector2(20, 20)
	root.add_child(bars)
	health_bar = _bar(Color(0.85, 0.2, 0.2), Vector2(320, 26))
	bars.add_child(health_bar)
	health_label = Label.new()
	health_label.add_theme_font_size_override("font_size", 14)
	health_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	health_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	health_label.position = Vector2.ZERO
	health_label.size = health_bar.custom_minimum_size
	health_bar.add_child(health_label)
	stamina_bar = _bar(Color(0.95, 0.8, 0.25), Vector2(320, 12))
	bars.add_child(stamina_bar)
	dash_bar = _bar(Color(0.55, 0.85, 1.0), Vector2(120, 6))
	bars.add_child(dash_bar)
	needs_box = VBoxContainer.new()
	bars.add_child(needs_box)
	for n in [["food", "Food", Color(0.78, 0.55, 0.28)], ["water", "Water", Color(0.35, 0.62, 0.85)], ["rest", "Rest", Color(0.62, 0.58, 0.78)]]:
		var row := HBoxContainer.new()
		needs_box.add_child(row)
		var name_l := _label(14)
		name_l.text = n[1]
		name_l.custom_minimum_size.x = 64
		row.add_child(name_l)
		var b := _bar(n[2], Vector2(160, 10))
		b.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		row.add_child(b)
		need_bars[n[0]] = [b, name_l]
	seen_label = _label(16)
	needs_box.add_child(seen_label)

	# Fury meter, bottom centre.
	fury_bar = _bar(Color(0.7, 0.4, 1.0), Vector2(360, 14))
	fury_bar.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	fury_bar.position = Vector2(-180, -70)
	fury_bar.max_value = Game.FURY_MAX
	root.add_child(fury_bar)
	fury_label = _label(16)
	fury_label.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	fury_label.position = Vector2(-180, -96)
	fury_label.size = Vector2(360, 24)
	fury_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	root.add_child(fury_label)

	inventory_label = _label(20)
	bars.add_child(inventory_label)
	tools_label = _label(16)
	tools_label.modulate = Color(0.85, 0.85, 0.85)
	bars.add_child(tools_label)

	var pu_title := _label(16)
	pu_title.text = "\nPower-ups"
	bars.add_child(pu_title)
	powerup_box = VBoxContainer.new()
	bars.add_child(powerup_box)
	arcade_only.assign([dash_bar, fury_bar, fury_label, pu_title, powerup_box])

	# Top-right: clock.
	clock_label = _label(22)
	clock_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	clock_label.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	clock_label.position = Vector2(-420, 20)
	clock_label.size = Vector2(400, 60)
	root.add_child(clock_label)

	mission_label = _label(16)
	mission_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	mission_label.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	mission_label.position = Vector2(-420, 120)
	mission_label.size = Vector2(400, 60)
	mission_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	mission_label.modulate = GOAL
	root.add_child(mission_label)

	# World markers for chests and totems.
	marker_root = Control.new()
	marker_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	marker_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(marker_root)
	for i in MAX_MARKERS:
		var m := _label(15)
		m.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		m.size = Vector2(120, 40)
		m.visible = false
		marker_root.add_child(m)
		markers.append(m)

	goal_marker = _label(15)
	goal_marker.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	goal_marker.size = Vector2(160, 40)
	goal_marker.modulate = GOAL
	marker_root.add_child(goal_marker)

	# Boss health, top centre.
	boss_box = VBoxContainer.new()
	boss_box.set_anchors_preset(Control.PRESET_CENTER_TOP)
	boss_box.position = Vector2(-300, 20)
	boss_box.size = Vector2(600, 50)
	boss_box.visible = false
	root.add_child(boss_box)
	boss_name = _label(22)
	boss_name.text = "TITAN"
	boss_name.modulate = Color(1, 0.4, 0.3)
	boss_name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	boss_box.add_child(boss_name)
	boss_bar = _bar(Color(0.8, 0.15, 0.15), Vector2(600, 18))
	boss_box.add_child(boss_bar)

	# Combo counter, right of centre.
	combo_label = _label(44)
	combo_label.set_anchors_preset(Control.PRESET_CENTER_RIGHT)
	combo_label.position = Vector2(-300, -60)
	combo_label.size = Vector2(260, 120)
	combo_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	combo_label.pivot_offset = Vector2(200, 30)
	root.add_child(combo_label)

	# Centre: crosshair and prompt.
	var gun_hud := GunHud.new()
	gun_hud.player = player
	gun_hud.font = root.theme.default_font
	root.add_child(gun_hud)
	var build_hud := BuildHud.new()
	build_hud.player = player
	build_hud.font = root.theme.default_font
	root.add_child(build_hud)

	prompt_label = _label(20)
	prompt_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	prompt_label.set_anchors_preset(Control.PRESET_CENTER)
	prompt_label.size = Vector2(800, 30)
	prompt_label.position = Vector2(-400, 40)
	root.add_child(prompt_label)

	# Messages, upper middle.
	messages = VBoxContainer.new()
	messages.set_anchors_preset(Control.PRESET_CENTER_TOP)
	messages.position = Vector2(-400, 240)
	messages.size = Vector2(800, 300)
	messages.alignment = BoxContainer.ALIGNMENT_BEGIN
	messages.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(messages)

	# Bottom: controls help.
	var help := _label(14)
	help_label = help
	help.modulate = Color(1, 1, 1, 0.7)
	help.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	help.position = Vector2(20, -56)
	root.add_child(help)

	fade = ColorRect.new()  # falling asleep
	fade.color = Color(0, 0, 0, 0)
	fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(fade)

	inventory = InventoryUI.new()
	inventory.player = player
	root.add_child(inventory)
	Game.open_loot.connect(open_inventory)
	pause_panel = _panel(root, "Paused")
	_button(pause_panel.get_child(0), "Resume", _toggle_pause)
	new_run_button = _button(pause_panel.get_child(0), "New run", func(): main.restart())
	_button(pause_panel.get_child(0), "Settings", func(): main.menu.open_from_pause())
	_button(pause_panel.get_child(0), "Main menu", func(): main.to_menu())
	_button(pause_panel.get_child(0), "Quit", func(): main.quit_game())
	death_panel = _panel(root, "You died")
	death_label = _label(20)
	death_panel.get_child(0).add_child(death_label)
	_button(death_panel.get_child(0), "New run", func(): main.restart())
	_button(death_panel.get_child(0), "Main menu", func(): main.to_menu())

	victory_panel = _panel(root, "You made it out")
	victory_label = _label(20)
	victory_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	victory_panel.get_child(0).add_child(victory_label)
	_button(victory_panel.get_child(0), "Leave the island", func(): main.leave_island())
	_button(victory_panel.get_child(0), "Stay and keep playing", _stay)

	# On a layer of its own, so the rest of the HUD can stay hidden until the run starts.
	var picker := CanvasLayer.new()
	picker.layer = 4
	add_child(picker)
	var picker_root := Control.new()
	picker_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	picker_root.theme = ui_theme
	picker_root.mouse_filter = Control.MOUSE_FILTER_IGNORE  # or it eats clicks meant for the pause menu
	picker.add_child(picker_root)
	_build_class_select(picker_root)

	Game.message.connect(_on_message)
	Game.inventory_changed.connect(_refresh_inventory)
	Game.powerups_changed.connect(_refresh_powerups)
	Game.combo_changed.connect(_on_combo)
	_on_combo(0)
	_refresh_inventory()
	_refresh_powerups()
	_show_mode()


## Only what this mode uses.
func _show_mode() -> void:
	var s := Game.survival()
	for c in arcade_only:
		c.visible = not s
	needs_box.visible = s
	new_run_button.visible = not s  # one saved camp: leave it by the menu, or by dying
	help_label.text = HELP[Game.mode]


const UI := "res://assets/kenney/ui/"


## Flat, dark buttons with an amber edge when picked. Shared with the main menu.
func _make_theme() -> Theme:
	var t := Theme.new()
	t.default_font = load(UI + "Kenney Future.ttf")
	t.default_font_size = 18
	var amber := Color(0.90, 0.68, 0.34)
	var picked := flat_box(Color(0.30, 0.25, 0.15, 0.85), amber)
	for kind in ["Button", "CheckButton"]:
		t.set_stylebox("normal", kind, flat_box(Color(0.13, 0.14, 0.13, 0.9), Color(0.36, 0.36, 0.32)))
		t.set_stylebox("hover", kind, picked)
		t.set_stylebox("hover_pressed", kind, picked)
		t.set_stylebox("pressed", kind, flat_box(Color(0.42, 0.33, 0.17, 0.95), amber) if kind == "Button" else flat_box(Color(0.13, 0.14, 0.13, 0.9), amber))
		t.set_stylebox("disabled", kind, flat_box(Color(0.1, 0.1, 0.1, 0.5), Color(0.2, 0.2, 0.2)))
		t.set_stylebox("focus", kind, picked)
		t.set_color("font_color", kind, Color(0.88, 0.87, 0.80))
		for state in ["font_hover_color", "font_focus_color", "font_pressed_color", "font_hover_pressed_color"]:
			t.set_color(state, kind, Color(1, 0.95, 0.82))
		t.set_color("font_disabled_color", kind, Color(0.5, 0.5, 0.48, 0.7))
		t.set_font_size("font_size", kind, 16)
	return t


func flat_box(fill: Color, edge: Color) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = fill
	sb.border_color = edge
	sb.border_width_left = 4
	sb.set_content_margin_all(8)
	sb.content_margin_left = 16
	return sb


func _bar(color: Color, size: Vector2) -> ProgressBar:
	var b := ProgressBar.new()
	b.custom_minimum_size = size
	b.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	b.show_percentage = false
	var fill := StyleBoxFlat.new()
	fill.bg_color = color
	fill.set_corner_radius_all(4)
	var bg := StyleBoxFlat.new()
	bg.bg_color = Color(0, 0, 0, 0.55)
	bg.set_corner_radius_all(4)
	bg.set_border_width_all(2)
	bg.border_color = Color(0, 0, 0, 0.8)
	b.add_theme_stylebox_override("fill", fill)
	b.add_theme_stylebox_override("background", bg)
	return b


func _label(font_size: int) -> Label:
	var l := Label.new()
	l.add_theme_font_size_override("font_size", font_size)
	l.add_theme_color_override("font_outline_color", Color.BLACK)
	l.add_theme_constant_override("outline_size", 5)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return l


func _panel(root: Control, title: String) -> PanelContainer:
	var p := PanelContainer.new()
	p.set_anchors_preset(Control.PRESET_CENTER)
	p.custom_minimum_size = Vector2(420, 0)
	p.position = Vector2(-210, -220)
	p.visible = false
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.05, 0.058, 0.055, 0.94)
	style.set_corner_radius_all(8)
	style.set_content_margin_all(18)
	p.add_theme_stylebox_override("panel", style)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 8)
	p.add_child(box)
	var t := _label(26)
	t.text = title
	t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(t)
	root.add_child(p)
	return p


func _button(parent: Node, text: String, action: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(0, 38)
	b.pressed.connect(action)
	parent.add_child(b)
	return b


func _process(_delta: float) -> void:
	for p in previews:
		p.rotation.y += _delta * 0.8
	if player == null:
		return
	var max_hp: float = Game.max_health()
	health_bar.max_value = max_hp
	health_bar.value = player.health
	health_label.text = "%d / %d" % [ceili(player.health), max_hp]
	stamina_bar.max_value = Game.max_stamina()
	stamina_bar.value = player.stamina
	dash_bar.max_value = 1.0
	dash_bar.value = player.dash_ready()
	dash_bar.modulate.a = 1.0 if dash_bar.value >= 1.0 else 0.5

	if Game.survival():
		_show_seen()
		for k in need_bars:
			var v: float = Game.needs.get(k)
			var low: bool = v < Game.Needs.LOW
			need_bars[k][0].value = v
			need_bars[k][1].modulate = Color(1, 0.5, 0.35, 0.7 + 0.3 * sin(Time.get_ticks_msec() * 0.006)) if low else Color(0.85, 0.85, 0.82)

	fury_bar.value = Game.fury
	if Game.fury >= Game.FURY_MAX:
		fury_label.text = "FURY READY  [X]"
		fury_label.modulate = Color(0.9, 0.6, 1.0, 0.6 + 0.4 * sin(Time.get_ticks_msec() * 0.01))
	else:
		fury_label.text = "Fury"
		fury_label.modulate = Color(0.8, 0.7, 1.0, 0.7)

	var boss = main.boss()
	boss_box.visible = boss != null
	if boss:
		boss_name.text = boss.display_name() + ("  —  STUNNED" if boss.stun > 0.0 else "")
		boss_bar.max_value = boss.max_hp
		boss_bar.value = boss.hp
	if Game.combo > 0:
		combo_label.modulate.a = clampf(Game.combo_timer / 1.0, 0.25, 1.0)

	if last_health >= 0.0 and player.health < last_health - 0.5:
		damage_flash.color.a = 0.35
	last_health = player.health
	damage_flash.color.a = move_toward(damage_flash.color.a, 0.0, _delta * 1.2)

	var secs := int(main.time_to_next_phase())
	if main.is_night:
		clock_label.text = "Night %d\nDawn in %d:%02d" % [Game.day, secs / 60, secs % 60]
		clock_label.text += "\n%s" % main.island.area_name(player.global_position)
		if not Game.survival():
			clock_label.text += "   Enemies: %d" % main.enemies.get_child_count()
		clock_label.modulate = Color(0.75, 0.8, 1.0)
	else:
		clock_label.text = "Day %d\nNightfall in %d:%02d" % [Game.day, secs / 60, secs % 60]
		clock_label.text += "\n%s" % main.island.area_name(player.global_position)
		clock_label.modulate = Color(1, 0.97, 0.85)

	prompt_label.text = player.get_aim_prompt() if not inventory.visible and player.gun.aim < 0.5 else ""
	_update_markers()
	_show_mission()


const GOAL := Color(0.62, 1.0, 0.68)

func _show_mission() -> void:
	var m = main.missions
	var going: bool = m.on and not m.finished()
	mission_label.visible = going
	goal_marker.visible = going
	if not going:
		return
	var at: Vector3 = m.target()
	var d: float = player.global_position.distance_to(at)
	mission_label.text = "%s\n%s  ·  %d m\n%s" % [m.title(), main.island.area_name(at), d, m.detail()]
	goal_marker.text = "▼\n%d m" % d
	goal_marker.visible = d > 5.0 and player.gun.aim < 0.5
	# On screen it hangs over the place; otherwise it waits at the edge, on the side to turn to.
	var screen := marker_root.size
	var there: Vector3 = player.cam.global_transform.affine_inverse() * at
	var p: Vector2
	if there.z < -0.1:
		p = player.cam.unproject_position(at)
	else:
		p = Vector2(-1e5 if there.x < 0.0 else 1e5, screen.y * 0.45)
	var edge := Rect2(Vector2(60, 230), screen - Vector2(120, 400))
	goal_marker.position = p.clamp(edge.position, edge.end) - Vector2(80, 30)


func _show_seen() -> void:
	var worst := 0
	for e in main.enemies.get_children():
		if e.hp <= 0.0:
			continue
		if e.state == "chase":
			worst = 2
			break
		if e.notice > 0.1 or (e.state == "search" and e.global_position.distance_to(player.global_position) < 30.0):
			worst = 1
	seen_label.text = ("Sneaking  ·  " if player.sneaking else "") + ["Unseen", "Something stirs", "Hunted"][worst]
	seen_label.modulate = [Color(0.6, 0.72, 0.6), Color(1, 0.82, 0.45), Color(1, 0.4, 0.3)][worst]


func _update_markers() -> void:
	var cam: Camera3D = player.cam
	var from: Vector3 = player.global_position
	var targets: Array = []
	for c in get_tree().get_nodes_in_group("chest"):
		if not c.opened:
			targets.append([c, "Chest", Color(1, 0.85, 0.35)])
	for t in get_tree().get_nodes_in_group("totem"):
		if t.state != "done":
			targets.append([t, "Totem" if t.state == "idle" else "CHALLENGE", Color(0.85, 0.55, 1.0)])
	targets = targets.filter(func(x): return x[0].global_position.distance_to(from) < MARKER_RANGE)
	targets.sort_custom(func(a, b): return a[0].global_position.distance_to(from) < b[0].global_position.distance_to(from))
	for i in MAX_MARKERS:
		var m := markers[i]
		if i >= targets.size():
			m.visible = false
			continue
		var node: Node3D = targets[i][0]
		var pos := node.global_position + Vector3(0, 2.2, 0)
		if cam.is_position_behind(pos):
			m.visible = false
			continue
		var d := pos.distance_to(from)
		if d < 4.0:
			m.visible = false
			continue
		m.visible = true
		m.text = "◆\n%s %dm" % [targets[i][1], d]
		m.modulate = targets[i][2]
		m.modulate.a = clampf(1.2 - d / MARKER_RANGE, 0.35, 1.0)
		m.position = cam.unproject_position(pos) - Vector2(60, 20)


func _unhandled_input(event: InputEvent) -> void:
	if player == null or player.dead or choosing() or fading or victory_panel.visible:
		return
	if event.is_action_pressed("craft") and not pause_panel.visible:
		if inventory.visible:
			close_inventory()
		else:
			open_inventory()
		get_viewport().set_input_as_handled()
	elif event.is_action_pressed("pause"):
		if inventory.visible:
			close_inventory()
		else:
			_toggle_pause()
		get_viewport().set_input_as_handled()


## Open the inventory, optionally with something to loot beside it.
func open_inventory(container = null) -> void:
	if player == null or player.dead or choosing() or fading or pause_panel.visible:
		return
	inventory.open(container)
	player.ui_open = true
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func close_inventory() -> void:
	inventory.close()
	player.ui_open = false
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


## Close your eyes, do something unseen, and open them again.
func fade_out(during: Callable) -> void:
	if fading:
		return
	fading = true
	player.ui_open = true
	var t := create_tween()
	t.tween_property(fade, "color:a", 1.0, 0.7)
	t.tween_callback(during)
	t.tween_interval(0.8)
	t.tween_callback(func():
		fading = false
		player.ui_open = false)
	t.tween_property(fade, "color:a", 0.0, 1.0)


func _toggle_pause() -> void:
	var paused := not get_tree().paused
	get_tree().paused = paused
	pause_panel.visible = paused
	player.ui_open = paused
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if paused else Input.MOUSE_MODE_CAPTURED


func _refresh_inventory() -> void:
	inventory_label.text = "Wood %d   Stone %d   Scrap %d   Gold %d" % [
		Game.count("wood"), Game.count("stone"), Game.count("scrap"), Game.count("gold")]
	inventory_label.modulate = Color(1, 0.65, 0.5) if Game.weight() > Game.FREE_WEIGHT else Color.WHITE
	tools_label.text = "%s  ·  %s  ·  %s  ·  %s" % [Game.tool_label("axe"), Game.tool_label("pickaxe"), Game.tool_label("sword"), Game.tool_label("bow")]


func _refresh_powerups() -> void:
	for c in powerup_box.get_children():
		c.queue_free()
	for id in Game.powerups:
		var info: Dictionary = Game.POWERUPS[id]
		var l := _label(16)
		l.text = "%s  x%d" % [info["name"], Game.stacks(id)]
		l.tooltip_text = info["desc"]
		l.modulate = Game.RARITY_COLORS[info["rarity"]]
		powerup_box.add_child(l)


func _on_message(text: String, color: Color) -> void:
	var l := _label(17)
	l.text = text
	l.modulate = color
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	messages.add_child(l)
	while messages.get_child_count() > 6:
		messages.get_child(0).free()
	var t := l.create_tween()
	t.tween_interval(3.0)
	t.tween_property(l, "modulate:a", 0.0, 1.0)
	t.tween_callback(l.queue_free)


func _on_combo(combo: int) -> void:
	if combo < 2:
		combo_label.text = ""
		return
	combo_label.text = "x%d\nCOMBO" % combo
	var heat := clampf(combo / 50.0, 0.0, 1.0)
	combo_label.add_theme_color_override("font_color", Color(1, 1, 0.6).lerp(Color(1, 0.2, 0.5), heat))
	combo_label.scale = Vector2.ONE * 1.35
	create_tween().tween_property(combo_label, "scale", Vector2.ONE, 0.15)


# --- Character select ------------------------------------------------------

func _build_class_select(root: Control) -> void:
	select_panel = ColorRect.new()
	(select_panel as ColorRect).color = Color(0.02, 0.025, 0.025, 0.78)
	select_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_child(select_panel)

	var v := VBoxContainer.new()
	v.set_anchors_preset(Control.PRESET_FULL_RECT)
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.add_theme_constant_override("separation", 18)
	select_panel.add_child(v)
	var title := _label(36)
	title.text = "Choose your survivor"
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title.add_theme_color_override("font_color", Color(0.88, 0.87, 0.80))
	v.add_child(title)

	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 16)
	v.add_child(row)
	for id in Game.CLASSES:
		row.add_child(_class_card(id))

	var hint := _label(14)
	hint_label = hint
	hint.modulate = Color(1, 1, 1, 0.7)
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(hint)

	var back := _button(v, "Back", func(): main.menu.show_main())
	back.custom_minimum_size.x = 200
	back.size_flags_horizontal = Control.SIZE_SHRINK_CENTER

	select_panel.visible = false
	get_tree().paused = true
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


## Still in the menus, before a run has started.
func choosing() -> bool:
	return main.menu.stage != null


func show_class_select() -> void:
	visible = false
	hint_label.text = HINTS[Game.mode]
	for id in class_descs:
		class_descs[id].text = Game.CLASSES[id]["survival" if Game.survival() else "desc"]
	select_panel.visible = true
	class_plays[Game.player_class].grab_focus()  # start on your last pick


const CARD_EDGE := Color(0.28, 0.29, 0.26)
const CARD_PICKED := Color(0.90, 0.68, 0.34)

func _class_card(id: String) -> Control:
	var info: Dictionary = Game.CLASSES[id]
	var card := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.07, 0.078, 0.072, 0.92)
	style.set_corner_radius_all(3)
	style.set_content_margin_all(12)
	style.set_border_width_all(2)
	style.border_color = CARD_EDGE
	card.add_theme_stylebox_override("panel", style)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 8)
	card.add_child(box)

	# Live 3D preview in its own little world.
	var svc := SubViewportContainer.new()
	svc.custom_minimum_size = Vector2(210, 300)
	svc.stretch = true
	svc.mouse_filter = Control.MOUSE_FILTER_PASS  # so the card knows the mouse is over it
	box.add_child(svc)
	var sv := SubViewport.new()
	sv.own_world_3d = true
	sv.transparent_bg = true
	sv.msaa_3d = Viewport.MSAA_4X
	svc.add_child(sv)
	var cam := Camera3D.new()
	cam.position = Vector3(0, 1.25, 2.75)
	cam.rotation.x = -0.12
	cam.fov = 40
	sv.add_child(cam)
	var light := DirectionalLight3D.new()
	light.rotation = Vector3(-0.7, 0.5, 0)
	light.light_energy = 1.9
	sv.add_child(light)
	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.8, 0.8, 0.9)
	env.ambient_light_energy = 0.6
	cam.environment = env
	var pivot := Node3D.new()
	sv.add_child(pivot)
	var model := Models.spawn_sized(info["model"], 1.8)
	pivot.add_child(model)
	Models.play(model, "idle")
	previews.append(pivot)

	var name_l := _label(24)
	name_l.text = info["name"]
	name_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(name_l)
	var desc := _label(15)
	desc.add_theme_font_override("font", ThemeDB.fallback_font)
	desc.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	desc.text = info["desc"]
	class_descs[id] = desc
	desc.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	desc.custom_minimum_size = Vector2(210, 70)
	desc.modulate = Color(0.85, 0.88, 0.95)
	box.add_child(desc)
	var b := _button(box, "PLAY", _pick_class.bind(id))
	class_plays[id] = b
	b.mouse_filter = Control.MOUSE_FILTER_PASS
	# One highlight, for mouse and keys alike: the card whose button has the focus.
	card.mouse_entered.connect(b.grab_focus)
	b.focus_entered.connect(func(): style.border_color = CARD_PICKED)
	b.focus_exited.connect(func(): style.border_color = CARD_EDGE)
	b.mouse_entered.connect(func(): Models.play(model, "emote-yes"))
	b.mouse_exited.connect(func(): Models.play(model, "idle"))
	return card


## Out of the menus and into the world.
func start_run() -> void:
	main.menu.leave()
	main.island.begin(Game.survival())
	_show_mode()
	select_panel.visible = false
	for p in previews:
		p.get_parent().get_parent().queue_free()
	previews.clear()
	get_tree().paused = false
	player.ui_open = false
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _pick_class(id: String) -> void:
	Game.apply_class(id)
	start_run()
	player.health = Game.max_health()
	player._refresh_hand(true)
	main.missions.begin()
	Game.say("You are the %s. Day 1 begins!" % Game.CLASSES[id]["name"], Color(1, 0.9, 0.5))
	if Game.survival():
		main.begin_survival()
		Game.say("Four missions to get rescued: follow the green marker.", GOAL)
		Game.say("Search crates and barrels for food, water and scrap.", Color(1, 0.95, 0.7))
		Game.say("Press B to build. A Rain Barrel gives water, a Campfire cooks fish.", Color(1, 0.95, 0.7))
		Game.say("Make a Bed behind walls and under a roof before nightfall.", Color(1, 0.95, 0.7))
		Game.say("The infected hunt by sight and sound. Hold Ctrl to sneak.", Color(1, 0.95, 0.7))
		return
	Game.say("Four missions to get rescued: follow the green marker.", GOAL)
	Game.say("Chop trees for wood, then press TAB for inventory and crafting.", Color(1, 0.95, 0.7))
	Game.say("Press B to build walls and shelter before nightfall.", Color(1, 0.95, 0.7))
	Game.say("Search crates and barrels for gear.", Color(1, 0.95, 0.7))
	Game.say("Gold opens chests. Purple totems start challenges.", Color(1, 0.95, 0.7))


func show_victory() -> void:
	inventory.close()
	victory_label.text = "Rescued on day %d.\nInfected killed: %d" % [Game.day, Game.kills]
	if Game.survival():
		victory_label.text += "\n" + Settings.record(Game.day)
	victory_panel.visible = true
	get_tree().paused = true
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _stay() -> void:
	victory_panel.visible = false
	get_tree().paused = false
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	main.stay()


func show_death(days: int) -> void:
	inventory.close()
	if Game.survival():
		death_label.text = "You survived until day %d.\nInfected killed: %d\nYour camp is lost.\n%s" % [days, Game.kills, Settings.record(days)]
	else:
		death_label.text = "You lasted until day %d.\nKills: %d   Best combo: x%d\nChests opened: %d" % [days, Game.kills, Game.best_combo, Game.chests_opened]
	death_panel.visible = true
