extends Node
## The island itself: wind, the sea from wherever it's nearest, and crickets after dark.

const QUIET := -60.0
const WIND := -19.0
const SEA := -7.0
const CRICKETS := -15.0
const SEA_HEARD := 70.0       # metres
const SIDES := 12             # directions to look for water in

var main
var wind: AudioStreamPlayer
var night: AudioStreamPlayer
var sea: AudioStreamPlayer3D
var look_cd := 0.0
var ring := 0.0               # how far out it has looked so far, a little each frame
var shore := Vector3.INF      # the nearest water


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	wind = _start(AudioStreamPlayer.new(), "wind")
	night = _start(AudioStreamPlayer.new(), "night")
	sea = _start(AudioStreamPlayer3D.new(), "sea")
	sea.unit_size = 9.0
	sea.max_db = SEA
	sea.max_distance = SEA_HEARD
	sea.panning_strength = 0.6  # it's wide, not a point


func _start(player: Node, id: String) -> Node:
	player.stream = Fx.looped(id)
	player.volume_db = QUIET
	add_child(player)
	player.play(randf() * player.stream.get_length())
	return player


func _process(delta: float) -> void:
	var cam := get_viewport().get_camera_3d()
	if cam == null:
		return
	var ears := cam.global_position
	look_cd -= delta
	if look_cd <= 0.0:
		_look_for_water(ears)
	# Stronger on high ground, and a little at night.
	var blow := WIND + clampf(ears.y * 0.35, 0.0, 5.0) + (1.5 if main.is_night else 0.0)
	wind.volume_db = move_toward(wind.volume_db, blow, 20.0 * delta)
	night.volume_db = move_toward(night.volume_db, CRICKETS if main.is_night else QUIET, 9.0 * delta)
	sea.volume_db = move_toward(sea.volume_db, SEA if shore != Vector3.INF else QUIET, 20.0 * delta)
	if shore != Vector3.INF:
		sea.global_position = shore if sea.volume_db < QUIET + 1.0 else sea.global_position.lerp(shore, minf(delta * 2.0, 1.0))


## One circle further out each frame, until there's water on it.
func _look_for_water(from: Vector3) -> void:
	ring = 4.0 if ring <= 0.0 else ring * 1.35
	var sum := Vector3.ZERO
	var found := 0
	for i in SIDES:
		var a := i * TAU / SIDES
		var x := from.x + cos(a) * ring
		var z := from.z + sin(a) * ring
		if main.island.height_at(x, z) < 0.0:
			sum += Vector3(x, 0.3, z)
			found += 1
	if found > 0:
		shore = sum / found
	elif ring < SEA_HEARD:
		return
	else:
		shore = Vector3.INF
	ring = 0.0
	look_cd = 0.5
