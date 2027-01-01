extends CanvasLayer
## Main menu. Behind it, survivors wait by a campfire on the real island while infected pass by.

const Flame = preload("res://scripts/flame.gd")
const Save = preload("res://scripts/save_game.gd")
const DUSK := 0.522
const AMBER := Color(0.90, 0.68, 0.34)
const PALE := Color(0.88, 0.87, 0.80)

const KEYS := [
	["WASD", "Move"], ["Shift", "Sprint"], ["Ctrl", "Sneak (Arcade: dash)"], ["Space", "Jump"],
	["1", "Main weapon (again: rifle or bow)"], ["2", "Sidearm"], ["3", "Melee"], ["4", "Tools (again: axe or pickaxe)"], ["Wheel", "Next weapon"], ["Left mouse", "Attack / shoot"], ["Right mouse", "Aim (Arcade: dash without a gun)"], ["R", "Reload"],
	["G", "Grenade"], ["X", "Shockwave (Arcade, full Fury)"], ["E", "Interact / loot"], ["Q", "Eat / drink"],
	["B", "Build mode"], ["Tab", "Inventory and crafting"], ["Esc", "Pause"],
]

var main
var root: Control
var shade: TextureRect
var dim: ColorRect
var pages := {}            # name -> Control
var page := ""
var survival_button: Button
var sure := false          # asked once about replacing the saved camp
var from_pause := false    # settings opened from the pause panel
var stage: Node3D          # the scene behind the menu
var cam: Camera3D
var cam_home := Transform3D.IDENTITY
var walkers: Array = []    # [model, angle around the camp, radius]
var clock := 0.0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	layer = 5
	root = Control.new()
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.theme = main.hud.ui_theme
	add_child(root)

	dim = ColorRect.new()
	dim.color = Color(0.02, 0.025, 0.025, 0.72)
	dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.add_child(dim)
	# Darker towards the left, so the text reads over any scenery.
	var ramp := Gradient.new()
	ramp.set_color(0, Color(0.015, 0.02, 0.02, 0.88))
	ramp.set_color(1, Color(0.015, 0.02, 0.02, 0.0))
	var tex := GradientTexture2D.new()
	tex.gradient = ramp
	shade = TextureRect.new()
	shade.texture = tex
	shade.stretch_mode = TextureRect.STRETCH_SCALE
	shade.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	shade.anchor_right = 0.62
	shade.anchor_bottom = 1.0
	shade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(shade)

	_build_main()
	_build_settings()
	_build_controls()
	_build_stage()


# --- Pages -----------------------------------------------------------------

func _page(id: String, title: String, title_size: int) -> VBoxContainer:
	var v := VBoxContainer.new()
	v.anchor_bottom = 1.0
	v.offset_left = 90
	v.offset_right = 90 + 620
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.add_theme_constant_override("separation", 6)
	v.visible = false
	root.add_child(v)
	pages[id] = v
	_text(v, title, title_size, PALE)
	return v


func _text(parent: Node, s: String, px: int, color: Color) -> Label:
	var l := Label.new()
	l.text = s
	l.add_theme_font_size_override("font_size", px)
	l.add_theme_color_override("font_color", color)
	l.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.7))
	l.add_theme_constant_override("shadow_offset_y", 2)
	parent.add_child(l)
	return l


func _gap(parent: Node, h: float) -> void:
	var c := Control.new()
	c.custom_minimum_size.y = h
	parent.add_child(c)


func _button(parent: Node, text: String, action: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.alignment = HORIZONTAL_ALIGNMENT_LEFT
	b.custom_minimum_size = Vector2(340, 50)
	b.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	b.add_theme_font_size_override("font_size", 24)
	b.add_theme_stylebox_override("normal", main.hud.flat_box(Color(0, 0, 0, 0), Color(0, 0, 0, 0)))
	b.pressed.connect(func():
		Fx.sound("mag_in", -12.0, 1.1)
		action.call())
	b.mouse_entered.connect(b.grab_focus)  # one highlight, for mouse and keys alike
	b.focus_entered.connect(func(): Fx.sound("dry", -20.0, 1.3))
	parent.add_child(b)
	return b


func _build_main() -> void:
	var v := _page("main", "CARCASSES", 84)
	_text(v, "Survive the nights" + ("" if Settings.best_day <= 0 else "      Best: day %d" % Settings.best_day), 20, AMBER)
	_gap(v, 34)
	if not Save.read().is_empty():
		_button(v, "Continue", _on_continue)
	survival_button = _button(v, "Survival", _on_survival)
	_button(v, "Arcade", choose.bind("arcade"))
	_button(v, "Settings", show_page.bind("settings"))
	_button(v, "Controls", show_page.bind("controls"))
	_button(v, "Quit", func(): main.quit_game())


func _build_settings() -> void:
	var v := _page("settings", "Settings", 44)
	_gap(v, 20)
	_slider(v, "Volume", 0.0, 1.0, Settings.volume, func(x): Settings.volume = x)
	_slider(v, "Mouse speed", 0.2, 3.0, Settings.mouse, func(x): Settings.mouse = x)
	var full := _button(v, "", func(): pass)
	var label := func(): full.text = "Fullscreen: " + ("On" if Settings.fullscreen else "Off")
	label.call()
	full.add_theme_font_size_override("font_size", 18)
	full.pressed.connect(func():
		Settings.fullscreen = not Settings.fullscreen
		Settings.apply()
		label.call())
	var gfx := _button(v, "", func(): pass)
	var gfx_label := func(): gfx.text = "Graphics: " + Settings.graphics.capitalize()
	gfx_label.call()
	gfx.add_theme_font_size_override("font_size", 18)
	gfx.pressed.connect(func():
		Settings.next_graphics()
		gfx_label.call())
	_gap(v, 20)
	_button(v, "Back", back)


func _slider(parent: Node, title: String, lo: float, hi: float, value: float, change: Callable) -> void:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 18)
	row.custom_minimum_size.y = 46
	parent.add_child(row)
	var name_l := _text(row, title, 18, PALE)
	name_l.custom_minimum_size.x = 190
	var s := HSlider.new()
	s.name = title.replace(" ", "")
	s.min_value = lo
	s.max_value = hi
	s.step = 0.05
	s.value = value
	s.custom_minimum_size = Vector2(220, 30)
	s.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	var groove: StyleBoxFlat = main.hud.flat_box(Color(0, 0, 0, 0.6), Color(0.4, 0.4, 0.36))
	groove.set_border_width_all(1)
	groove.set_content_margin_all(4)
	var filled: StyleBoxFlat = main.hud.flat_box(AMBER, AMBER)
	filled.set_content_margin_all(4)
	s.add_theme_stylebox_override("slider", groove)
	s.add_theme_stylebox_override("grabber_area", filled)
	s.add_theme_stylebox_override("grabber_area_highlight", filled)
	row.add_child(s)
	var shown := _text(row, "%d%%" % roundi(value * 100), 18, AMBER)
	s.value_changed.connect(func(x):
		shown.text = "%d%%" % roundi(x * 100)
		change.call(x)
		Settings.apply())
	s.drag_ended.connect(func(_c): Fx.sound("dry", -10.0))


func _build_controls() -> void:
	var v := _page("controls", "Controls", 44)
	_gap(v, 14)
	var grid := GridContainer.new()
	grid.columns = 2
	grid.add_theme_constant_override("h_separation", 34)
	grid.add_theme_constant_override("v_separation", 7)
	v.add_child(grid)
	for k in KEYS:
		_text(grid, k[0], 17, AMBER)
		_text(grid, k[1], 17, PALE)
	_gap(v, 16)
	_button(v, "Back", back)


func show_page(id: String) -> void:
	page = id
	visible = true
	for k in pages:
		pages[k].visible = k == id
	dim.visible = from_pause
	shade.visible = not from_pause
	if id == "":
		return
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	var buttons: Array = pages[id].find_children("*", "Button", true, false)
	(buttons[0] if id == "main" else buttons[-1]).grab_focus()


func show_main() -> void:
	from_pause = false
	sure = false
	survival_button.text = "Survival"
	main.hud.visible = false
	main.hud.select_panel.visible = false
	show_page("main")


func open_from_pause() -> void:
	from_pause = true
	main.hud.visible = false
	show_page("settings")


func back() -> void:
	Settings.save_file()
	if from_pause:
		from_pause = false
		visible = false
		page = ""
		main.hud.visible = true
	else:
		show_main()


## One camp is kept at a time, so ask before starting over.
func _on_survival() -> void:
	if not sure and Save.exists():
		sure = true
		survival_button.text = "Can't read your saved camp. Replace it?" if Save.read().is_empty() else "Replace your saved camp?"
		return
	choose("survival")


## The island has to be rebuilt from the saved seed, so load the scene again.
func _on_continue() -> void:
	var data := Save.read()
	if data.is_empty():
		return
	Game.mode = "survival"
	Game.run_seed = data["seed"]
	Game.loading = data
	get_tree().paused = false
	get_tree().reload_current_scene()


func choose(mode: String) -> void:
	Game.mode = mode
	show_page("")
	visible = false
	main.hud.show_class_select()


## The run is starting: strike the set and hand over to the player.
func leave() -> void:
	visible = false
	page = ""
	main.hud.visible = true
	walkers.clear()
	if stage:
		stage.queue_free()
		stage = null
	cam = null
	main.player.cam.current = true
	main.time_of_day = main.DAWN
	main._update_lighting()


func _input(event: InputEvent) -> void:
	if not event.is_action_pressed("pause"):
		return
	if page in ["settings", "controls"]:
		back()
	elif stage and page == "" and main.hud.select_panel.visible:
		show_main()
	else:
		return
	get_viewport().set_input_as_handled()


# --- The scene behind it ---------------------------------------------------

func _build_stage() -> void:
	main.time_of_day = DUSK
	main._update_lighting()
	var isl = main.island
	var c: Vector3 = isl.camps[0] if not isl.camp_turns.is_empty() else isl.start
	var turn: float = isl.camp_turns[0] if not isl.camp_turns.is_empty() else 0.0
	var at := func(angle: float, r: float) -> Vector3:
		var x := c.x + sin(turn + angle) * r
		var z := c.z + cos(turn + angle) * r
		return Vector3(x, isl.height_at(x, z), z)

	stage = Node3D.new()
	stage.process_mode = Node.PROCESS_MODE_ALWAYS
	main.add_child(stage)
	var fire := Flame.new()
	stage.add_child(fire)
	fire.global_position = c + Vector3(0, 0.16, 0)
	fire.light.omni_range = 13.0
	fire.light.shadow_enabled = true
	_add_embers(fire)

	# Your last pick stands nearest the camera, with two others across the fire.
	var crew: Array = Game.CLASSES.keys()
	crew.erase(Game.player_class)
	crew.shuffle()
	var spots := [[Game.player_class, 3.0, 1.75], [crew[0], 0.95, 1.9], [crew[1], -0.75, 1.7]]
	for i in spots.size():
		var m := Models.spawn_sized(Game.CLASSES[spots[i][0]]["model"], 1.8)
		stage.add_child(m)
		m.global_position = at.call(spots[i][1], spots[i][2])
		var to := c - m.global_position
		m.rotation.y = atan2(to.x, to.z) + [0.5, 0.0, -0.3][i]
		Models.play(m, "idle", 0.85 + i * 0.1)
		Models.anim_player(m).seek(i * 0.7)

	for i in 4:
		var kind: String = ["grunt", "runner", "grunt", "brute"][i]
		var w := Models.spawn_sized("res://assets/enemies/%s.glb" % kind, 2.2 if kind == "brute" else 1.75)
		stage.add_child(w)
		Models.play(w, "walk", 0.8)
		Models.anim_player(w).seek(i * 0.4)
		walkers.append([w, turn - 1.1 + i * 0.13, 14.0 + (i % 2) * 1.6, c])

	cam = Camera3D.new()
	cam.fov = 48
	stage.add_child(cam)
	var eye: Vector3 = at.call(2.45, 6.6) + Vector3(0, 1.55, 0)
	eye.y = maxf(eye.y, c.y + 1.2)
	cam.global_position = eye
	cam.look_at(c + Vector3(0, 1.15, 0))
	cam.rotate_object_local(Vector3.UP, 0.24)  # keep the fire right of the text
	cam_home = cam.global_transform
	cam.current = true
	Fx.show_early(cam, main.player.builder.mats)
	_move_walkers(0.0)


func _add_embers(parent: Node3D) -> void:
	var p := CPUParticles3D.new()
	p.amount = 16
	p.lifetime = 2.6
	p.preprocess = 2.0
	p.position.y = 0.4
	p.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	p.emission_sphere_radius = 0.18
	p.direction = Vector3.UP
	p.spread = 22.0
	p.gravity = Vector3(0.15, 0.35, 0)
	p.initial_velocity_min = 0.4
	p.initial_velocity_max = 1.1
	p.scale_amount_min = 0.4
	var fade := Curve.new()
	fade.add_point(Vector2(0, 1))
	fade.add_point(Vector2(1, 0))
	p.scale_amount_curve = fade
	var dot := BoxMesh.new()
	dot.size = Vector3.ONE * 0.022
	dot.material = Flame.MAT
	p.mesh = dot
	parent.add_child(p)


func _move_walkers(delta: float) -> void:
	for w in walkers:
		w[1] -= delta * 0.75 / w[2]
		var c: Vector3 = w[3]
		var x: float = c.x + sin(w[1]) * w[2]
		var z: float = c.z + cos(w[1]) * w[2]
		var h: float = main.island.height_at(x, z)
		w[0].visible = h > 0.4  # not out on the water
		w[0].global_position = Vector3(x, h, z)
		w[0].rotation.y = w[1] - PI / 2


func _process(delta: float) -> void:
	if stage == null:
		return
	clock += delta
	_move_walkers(delta)
	# A slow drift, like someone watching from the dark.
	cam.global_transform = cam_home
	cam.translate_object_local(Vector3(sin(clock * 0.17) * 0.35, sin(clock * 0.23) * 0.08, 0))
	cam.rotate_object_local(Vector3.UP, sin(clock * 0.17) * 0.035)
