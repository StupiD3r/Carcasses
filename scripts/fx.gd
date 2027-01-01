extends Node
## Game-feel helpers, autoloaded as "Fx": hitstop, screen shake, damage numbers,
## particle bursts and lightning lines.

var _hitstop_until := 0
var _font: Font = load("res://assets/kenney/ui/Kenney Future.ttf")


## Freeze time briefly so hits feel heavy.
func hitstop(duration: float) -> void:
	var until := Time.get_ticks_msec() + int(duration * 1000.0)
	if until <= _hitstop_until:
		return
	_hitstop_until = until
	Engine.time_scale = 0.05


## Sounds with several takes, and how many: name_1.wav, name_2.wav...
const TAKES := {
	"groan": 5, "alert": 3, "snarl": 3, "pain": 2, "death": 2, "hurt": 3, "step_grass": 4, "step_sand": 3, "step_wood": 3,
	"step_water": 3, "swing": 3, "flesh": 3, "chop": 3, "mine": 3, "bash": 3,
}
const LOOPS := ["wind", "sea", "night", "fire"]

const VOICES := 14
var _voices: Array[AudioStreamPlayer] = []
var _next_voice := 0
const PLACES := 20            # sounds heard from somewhere in the world at the same time
var _places: Array[AudioStreamPlayer3D] = []
var _next_place := 0
var _sounds := {}
var _last_take := {}


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	for i in VOICES:
		var v := AudioStreamPlayer.new()
		add_child(v)
		_voices.append(v)
	# A mob, gunfire and a grenade at once would otherwise crackle.
	var limiter := AudioEffectHardLimiter.new()
	limiter.ceiling_db = -0.5
	AudioServer.add_bus_effect(0, limiter)
	for i in PLACES:
		var v := AudioStreamPlayer3D.new()
		v.max_db = 0.0
		add_child(v)
		_places.append(v)


## Every sound file there is.
func all_sounds() -> Array:
	var out := ["dry", "hit", "headshot", "explosion", "mag_in", "mag_out", "bolt", "pin", "shot_ak", "shot_carbine", "shot_pistol", "timber", "bow"]
	for id in TAKES:
		for i in TAKES[id]:
			out.append("%s_%d" % [id, i + 1])
	return out + LOOPS


## Choose between the takes of a sound, never the same one twice running.
func _take(id: String) -> String:
	if not TAKES.has(id):
		return id
	var n: int = (_last_take.get(id, 0) + randi_range(1, TAKES[id] - 1)) % TAKES[id]
	_last_take[id] = n
	return "%s_%d" % [id, n + 1]


func ready_sound(id: String) -> void:
	if not _sounds.has(id):
		_sounds[id] = load("res://assets/sounds/%s.wav" % id)


## Play a sound from assets/sounds. The oldest one is cut off when all voices are busy.
func sound(id: String, volume_db := 0.0, pitch := 1.0) -> void:
	id = _take(id)
	ready_sound(id)
	var v := _voices[_next_voice]
	_next_voice = (_next_voice + 1) % VOICES
	v.stream = _sounds[id]
	v.volume_db = volume_db
	v.pitch_scale = pitch
	v.play()


## Play a sound somewhere in the world, so you can tell where it came from. Can't be heard beyond
## `reach`. If `must` is false it is left out when a lot is going on already. True if it was played.
func at(id: String, pos: Vector3, volume_db := 0.0, pitch := 1.0, reach := 40.0, must := true) -> bool:
	var cam := get_viewport().get_camera_3d()
	if cam == null or cam.global_position.distance_to(pos) > reach:
		return false
	var v: AudioStreamPlayer3D = null
	for p in _places:
		if not p.playing:
			v = p
			break
	if v == null:
		if not must:
			return false
		v = _places[_next_place]
		_next_place = (_next_place + 1) % PLACES
	id = _take(id)
	ready_sound(id)
	v.stream = _sounds[id]
	v.volume_db = volume_db
	v.pitch_scale = pitch
	v.unit_size = reach * 0.12
	v.max_distance = reach
	v.global_position = pos
	v.play()
	return true


## A sound that goes round and round, for a player of its own.
func looped(id: String) -> AudioStreamWAV:
	ready_sound(id)
	var s: AudioStreamWAV = _sounds[id]
	s.loop_mode = AudioStreamWAV.LOOP_FORWARD
	s.loop_begin = 0
	s.loop_end = int(s.get_length() * s.mix_rate)
	return s


var _shown_early := false

## The graphics driver prepares each new kind of effect the first time it is drawn, which can hold up
## the game for a good part of a second. Draw one of each, too small to see, while the menu is up.
func show_early(cam: Camera3D, ghosts: Array) -> void:
	if _shown_early or DisplayServer.get_name() == "headless":
		return
	_shown_early = true
	var set_piece := Node3D.new()
	cam.add_child(set_piece)
	set_piece.position = Vector3(0, 0, -2)
	var add := func(node: Node3D):
		set_piece.add_child(node)
		node.scale = Vector3.ONE * 0.0005
	for path in ["res://assets/structures/wall.glb", "res://assets/structures/barrel.glb"]:
		for m: Material in ghosts:
			var piece := Models.spawn(path)
			for mi in piece.find_children("*", "MeshInstance3D", true, false):
				mi.material_override = m
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add.call(piece)
	for m: Material in load("res://scripts/enemy.gd").overlays():
		var body := Models.spawn("res://assets/enemies/grunt.glb")
		Models.set_overlay(body, m)
		add.call(body)
	var streak := MeshInstance3D.new()
	streak.mesh = BoxMesh.new()
	streak.material_override = _streak_mat()
	add.call(streak)
	var flash := MeshInstance3D.new()
	flash.mesh = PrismMesh.new()
	flash.material_override = Models.overlay_mat(Color(1, 0.8, 0.4))
	add.call(flash)
	var light := OmniLight3D.new()
	light.light_energy = 0.001
	set_piece.add_child(light)
	var bits := _burst_node(Color(0.7, 0.62, 0.5), 4, 0.1, 0.0005)
	set_piece.add_child(bits)
	bits.emitting = true
	for i in 20:
		await get_tree().process_frame
	if is_instance_valid(set_piece):
		set_piece.queue_free()


var _tracer_mat: StandardMaterial3D

func _streak_mat() -> StandardMaterial3D:
	if _tracer_mat == null:
		_tracer_mat = StandardMaterial3D.new()
		_tracer_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_tracer_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_tracer_mat.albedo_color = Color(1.0, 0.85, 0.5, 0.75)
	return _tracer_mat


## A short streak along a bullet's path.
func tracer(a: Vector3, b: Vector3) -> void:
	var length := a.distance_to(b)
	if length < 1.5:
		return
	var dir := (b - a) / length
	var streak := minf(length * 0.6, 9.0)
	var mi := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3(0.018, 0.018, streak)
	mi.mesh = box
	mi.material_override = _streak_mat()
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_world().add_child(mi)
	mi.global_position = a + dir * streak * 0.5
	mi.look_at(b, Vector3.UP if absf(dir.y) < 0.99 else Vector3.RIGHT)
	var t := mi.create_tween()
	t.tween_property(mi, "global_position", b - dir * streak * 0.5, clampf(length / 400.0, 0.02, 0.12))
	t.tween_callback(mi.queue_free)


func flash_light(pos: Vector3, color: Color, reach: float) -> void:
	var l := OmniLight3D.new()
	l.light_color = color
	l.light_energy = 6.0
	l.omni_range = reach
	_world().add_child(l)
	l.global_position = pos + Vector3(0, 0.5, 0)
	var t := l.create_tween()
	t.tween_property(l, "light_energy", 0.0, 0.3)
	t.tween_callback(l.queue_free)


func _process(_delta: float) -> void:
	# Checked every frame against the real clock so a freeze can never get stuck.
	if Engine.time_scale < 1.0 and Time.get_ticks_msec() >= _hitstop_until:
		Engine.time_scale = 1.0


func shake(amount: float) -> void:
	var p := get_tree().get_first_node_in_group("player")
	if p:
		p.shake = maxf(p.shake, amount)


func _world() -> Node:
	var scene := get_tree().current_scene
	return scene if scene else get_tree().root


func damage_number(pos: Vector3, amount: float, color: Color = Color.WHITE, big: bool = false) -> void:
	if Game.survival():
		return
	var l := Label3D.new()
	l.text = str(roundi(amount))
	l.font = _font
	l.modulate = color
	l.outline_modulate = Color.BLACK
	l.outline_size = 10
	l.font_size = 72 if big else 48
	l.pixel_size = 0.006
	l.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	l.no_depth_test = true
	_world().add_child(l)
	l.global_position = pos + Vector3(randf_range(-0.3, 0.3), 0, randf_range(-0.3, 0.3))
	var t := l.create_tween().set_parallel()
	t.tween_property(l, "global_position:y", pos.y + 1.2, 0.6).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_CUBIC)
	t.tween_property(l, "modulate:a", 0.0, 0.6).set_delay(0.25)
	t.chain().tween_callback(l.queue_free)


func _burst_node(color: Color, amount: int, speed: float, size: float) -> CPUParticles3D:
	var p := CPUParticles3D.new()
	var m := BoxMesh.new()
	m.size = Vector3.ONE * size
	p.mesh = m
	p.material_override = Game.mat(color)
	p.amount = amount
	p.one_shot = true
	p.explosiveness = 1.0
	p.lifetime = 0.6
	p.direction = Vector3.UP
	p.spread = 180.0
	p.initial_velocity_min = speed * 0.5
	p.initial_velocity_max = speed
	p.gravity = Vector3(0, -18, 0)
	p.scale_amount_min = 0.6
	p.scale_amount_max = 1.2
	return p


func burst(pos: Vector3, color: Color, amount: int = 14, speed: float = 6.0, size: float = 0.12) -> void:
	var p := _burst_node(color, amount, speed, size)
	_world().add_child(p)
	p.global_position = pos
	p.emitting = true
	get_tree().create_timer(1.0).timeout.connect(p.queue_free)


## Flat ring that expands and fades (slams, explosions).
func ring(pos: Vector3, radius: float, color: Color) -> void:
	var mi := MeshInstance3D.new()
	var torus := TorusMesh.new()
	torus.inner_radius = 0.85
	torus.outer_radius = 1.0
	mi.mesh = torus
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mi.material_override = m
	_world().add_child(mi)
	mi.global_position = pos + Vector3(0, 0.2, 0)
	mi.scale = Vector3(0.3, 0.3, 0.3)
	var t := mi.create_tween().set_parallel()
	t.tween_property(mi, "scale", Vector3(radius, 1.0, radius), 0.3).set_ease(Tween.EASE_OUT)
	t.tween_property(m, "albedo_color:a", 0.0, 0.35)
	t.chain().tween_callback(mi.queue_free)


## Glowing zap between two points.
func zap(a: Vector3, b: Vector3, color: Color = Color(0.6, 0.85, 1.0)) -> void:
	var mi := MeshInstance3D.new()
	var box := BoxMesh.new()
	var length := a.distance_to(b)
	box.size = Vector3(0.08, 0.08, length)
	mi.mesh = box
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	m.emission_enabled = true
	m.emission = color
	m.emission_energy_multiplier = 4.0
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mi.material_override = m
	_world().add_child(mi)
	mi.global_position = (a + b) * 0.5
	if length > 0.01:
		mi.look_at(b, Vector3.UP if absf((b - a).normalized().y) < 0.99 else Vector3.RIGHT)
	get_tree().create_timer(0.12).timeout.connect(mi.queue_free)
