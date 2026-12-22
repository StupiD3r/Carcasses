extends Node
## Player options, kept between sessions.

var path := "user://settings.cfg"
var volume := 0.8        # 0..1
var mouse := 1.0         # look speed multiplier
var fullscreen := false


func _ready() -> void:
	load_file()


func load_file() -> void:
	var f := ConfigFile.new()
	if f.load(path) == OK:
		volume = clampf(f.get_value("options", "volume", volume), 0.0, 1.0)
		mouse = clampf(f.get_value("options", "mouse", mouse), 0.2, 3.0)
		fullscreen = f.get_value("options", "fullscreen", fullscreen)
	apply()


func save_file() -> void:
	var f := ConfigFile.new()
	f.set_value("options", "volume", volume)
	f.set_value("options", "mouse", mouse)
	f.set_value("options", "fullscreen", fullscreen)
	f.save(path)


func apply() -> void:
	AudioServer.set_bus_volume_db(0, linear_to_db(maxf(volume, 0.0001)))
	AudioServer.set_bus_mute(0, volume <= 0.0)
	if DisplayServer.get_name() == "headless":
		return
	var is_full := DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN
	if fullscreen != is_full:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN if fullscreen else DisplayServer.WINDOW_MODE_WINDOWED)
