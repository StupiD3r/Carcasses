extends Node3D
## A flickering campfire flame and its light.

static var MAT: StandardMaterial3D
var light: OmniLight3D
var tongues: Array[MeshInstance3D] = []


func _ready() -> void:
	if MAT == null:
		MAT = StandardMaterial3D.new()
		MAT.albedo_color = Color(1.0, 0.45, 0.12)
		MAT.emission_enabled = true
		MAT.emission = Color(1.0, 0.42, 0.1)
		MAT.emission_energy_multiplier = 2.6
	for i in 4:
		var mi := MeshInstance3D.new()
		var cone := CylinderMesh.new()
		cone.top_radius = 0.0
		cone.bottom_radius = 0.13 if i else 0.17
		cone.height = 0.42 if i else 0.72
		cone.radial_segments = 5
		mi.mesh = cone
		mi.material_override = MAT
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var a := i * TAU / 3.0
		mi.position = Vector3(cos(a) * 0.15, cone.height * 0.5, sin(a) * 0.15) if i else Vector3(0, 0.36, 0)
		add_child(mi)
		tongues.append(mi)
	light = OmniLight3D.new()
	light.light_color = Color(1.0, 0.58, 0.28)
	light.omni_range = 10.0
	light.light_energy = 2.0
	light.position.y = 0.84
	add_child(light)
	var crackle := AudioStreamPlayer3D.new()
	crackle.stream = Fx.looped("fire")
	crackle.volume_db = -4.0
	crackle.max_db = -2.0
	crackle.unit_size = 3.0
	crackle.max_distance = 26.0
	add_child(crackle)
	crackle.play(randf() * crackle.stream.get_length())


func _process(_delta: float) -> void:
	var t := Time.get_ticks_msec() * 0.001
	light.light_energy = 2.0 + 0.35 * sin(t * 11.0) + 0.25 * sin(t * 17.3)
	for i in tongues.size():
		var k := 1.0 + 0.22 * sin(t * (9.0 + i * 2.3) + i * 2.0)
		tongues[i].scale = Vector3(1.1 - k * 0.1, k, 1.1 - k * 0.1)
