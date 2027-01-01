extends Node
## Player options, kept between sessions.

var path := "user://settings.cfg"
var volume := 0.8        # 0..1
var mouse := 1.0         # look speed multiplier
var fullscreen := false
var graphics := "medium" # one of GRAPHICS
var best_day := 0        # the longest you've lasted in Survival

signal graphics_changed

## `shadows` is how far the sun's shadows reach, `leaves` how far trees keep all their leaves, `grass`
## how far it grows and how much of it, `scale` the share of the window's resolution the world is drawn at.
const GRAPHICS := {
	"low": {"msaa": Viewport.MSAA_DISABLED, "fxaa": true, "scale": 0.8, "shadows": 40.0, "atlas": 2048, "splits": 2,
		"leaves": 14.0, "grass": 36.0, "thick": 0.5, "glow": false},
	"medium": {"msaa": Viewport.MSAA_2X, "fxaa": false, "scale": 1.0, "shadows": 65.0, "atlas": 4096, "splits": 2,
		"leaves": 24.0, "grass": 50.0, "thick": 0.8, "glow": true},
	"high": {"msaa": Viewport.MSAA_4X, "fxaa": false, "scale": 1.0, "shadows": 90.0, "atlas": 4096, "splits": 4,
		"leaves": 42.0, "grass": 60.0, "thick": 1.0, "glow": true},
}


func _ready() -> void:
	load_file()


func load_file() -> void:
	var f := ConfigFile.new()
	if f.load(path) == OK:
		volume = clampf(f.get_value("options", "volume", volume), 0.0, 1.0)
		mouse = clampf(f.get_value("options", "mouse", mouse), 0.2, 3.0)
		fullscreen = f.get_value("options", "fullscreen", fullscreen)
		best_day = f.get_value("records", "best_day", best_day)
		var g = f.get_value("options", "graphics", graphics)
		if GRAPHICS.has(g):
			graphics = g
	apply()
	apply_graphics()


func save_file() -> void:
	var f := ConfigFile.new()
	f.set_value("options", "volume", volume)
	f.set_value("options", "mouse", mouse)
	f.set_value("options", "fullscreen", fullscreen)
	f.set_value("options", "graphics", graphics)
	f.set_value("records", "best_day", best_day)
	f.save(path)


## A Survival run ended, or reached its rescue, on this day. Returns what to say about it.
func record(day: int) -> String:
	var old := best_day
	if day > old:
		best_day = day
		save_file()
		return "A new best!" if old > 0 else ""
	return "Your best: day %d" % old


func look() -> Dictionary:
	return GRAPHICS[graphics]


func next_graphics() -> void:
	var names := GRAPHICS.keys()
	graphics = names[(names.find(graphics) + 1) % names.size()]
	apply_graphics()


## The parts that belong to the window. The island and the sun follow `graphics_changed`.
func apply_graphics() -> void:
	var g := look()
	var view := get_viewport()
	view.msaa_3d = g["msaa"]
	view.screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA if g["fxaa"] else Viewport.SCREEN_SPACE_AA_DISABLED
	view.scaling_3d_scale = g["scale"]
	RenderingServer.directional_shadow_atlas_set_size(g["atlas"], true)
	graphics_changed.emit()


func apply() -> void:
	AudioServer.set_bus_volume_db(0, linear_to_db(maxf(volume, 0.0001)))
	AudioServer.set_bus_mute(0, volume <= 0.0)
	if DisplayServer.get_name() == "headless":
		return
	var is_full := DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN
	if fullscreen != is_full:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN if fullscreen else DisplayServer.WINDOW_MODE_WINDOWED)
