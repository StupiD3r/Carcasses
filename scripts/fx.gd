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


const VOICES := 14
var _voices: Array[AudioStreamPlayer] = []
var _next_voice := 0
var _sounds := {}


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	for i in VOICES:
		var v := AudioStreamPlayer.new()
		add_child(v)
		_voices.append(v)


## Play a sound from assets/sounds. The oldest one is cut off when all voices are busy.
func sound(id: String, volume_db := 0.0, pitch := 1.0) -> void:
	if not _sounds.has(id):
		_sounds[id] = load("res://assets/sounds/%s.wav" % id)
	var v := _voices[_next_voice]
	_next_voice = (_next_voice + 1) % VOICES
	v.stream = _sounds[id]
	v.volume_db = volume_db
	v.pitch_scale = pitch
	v.play()


var _tracer_mat: StandardMaterial3D

## A short streak along a bullet's path.
func tracer(a: Vector3, b: Vector3) -> void:
	var length := a.distance_to(b)
	if length < 1.5:
		return
	if _tracer_mat == null:
		_tracer_mat = StandardMaterial3D.new()
		_tracer_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_tracer_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_tracer_mat.albedo_color = Color(1.0, 0.85, 0.5, 0.75)
	var dir := (b - a) / length
	var streak := minf(length * 0.6, 9.0)
	var mi := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3(0.018, 0.018, streak)
	mi.mesh = box
	mi.material_override = _tracer_mat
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


func burst(pos: Vector3, color: Color, amount: int = 14, speed: float = 6.0, size: float = 0.12) -> void:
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
