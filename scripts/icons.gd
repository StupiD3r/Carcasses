extends Node
## Item icons, rendered once from each item's 3D model. Autoloaded as "Icons".

const Data = preload("res://scripts/item_data.gd")
const PX := 72
const Motion = preload("res://scripts/motion.gd")
const LIST_SIZE := Vector2i(70, 22)

var _views := {}
var _warmed := false


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS


## Get every picture and the things you meet first ready, a little each frame while the menu is up.
## Otherwise the first look in the bag or the build menu freezes the game while they are all made.
func warm(pieces: Array) -> void:
	if _warmed or DisplayServer.get_name() == "headless":
		return
	_warmed = true
	var jobs: Array[Callable] = []
	for path in pieces:
		jobs.append(get_model_icon.bind(path))
	for r in Game.RECIPES + Game.COOKING:
		jobs.append(get_list_icon.bind(r["item"]))
	for id in Data.DEFS:
		jobs.append(get_icon.bind(id))
	for s in ["dry", "hit", "headshot", "explosion", "mag_in", "mag_out", "bolt", "pin", "shot_ak", "shot_carbine", "shot_pistol"]:
		jobs.append(Fx.ready_sound.bind(s))
	for type in ["grunt", "runner", "brute", "bomber", "spitter", "knight", "vampire", "wraith", "lich", "boss", "colossus"]:
		jobs.append(Models.ready_model.bind("res://assets/enemies/%s.glb" % type))
	for path in ["res://assets/island/sack.glb", "res://assets/structures/legs.glb", "res://assets/structures/door.glb"]:
		jobs.append(Models.ready_model.bind(path))
	for type in Motion.STYLES:  # working out their movements takes a moment
		jobs.append(Motion.prepare.bind(type))
	for job in jobs:
		await get_tree().process_frame
		job.call()


func get_icon(id: String) -> Texture2D:
	if not _views.has(id):
		_views[id] = _render(id, Data.DEFS[id]["size"] * PX, Data.DEFS[id]["rot"])
	return _views[id].get_texture()


## Small wide icon for the crafting list. Long tools lie flat so they stay readable.
func get_list_icon(id: String) -> Texture2D:
	var key := id + "/list"
	if not _views.has(key):
		var rot: Vector3 = Data.DEFS[id]["rot"]
		if Data.DEFS[id].get("slot", "") in ["axe", "pickaxe", "bow"]:
			rot = Vector3(0, 0, PI / 2 if Data.DEFS[id]["slot"] == "bow" else -PI / 2)
		_views[key] = _render(id, LIST_SIZE * 2, rot)
	return _views[key].get_texture()


## Icon for something that isn't an item, such as a building piece.
func get_model_icon(path: String) -> Texture2D:
	if not _views.has(path):
		_views[path] = _render_model(path, 0.5, Vector2i(128, 128), Vector3(0.42, 0, 0))
	return _views[path].get_texture()


func _render(id: String, px: Vector2i, rot: Vector3) -> SubViewport:
	return _render_model(Data.DEFS[id]["model"], Data.DEFS[id].get("yaw", 0.0), px, rot)


func _render_model(path: String, yaw: float, px: Vector2i, rot: Vector3) -> SubViewport:
	var sv := SubViewport.new()
	sv.size = px
	sv.own_world_3d = true
	sv.transparent_bg = true
	sv.msaa_3d = Viewport.MSAA_4X
	sv.render_target_update_mode = SubViewport.UPDATE_ONCE
	add_child(sv)

	var pivot := Node3D.new()
	var model: Node3D = Models.spawn(path)
	model.rotation.y = yaw
	pivot.add_child(model)
	pivot.rotation = rot
	sv.add_child(pivot)
	var box := Models.aabb(pivot)
	var cam := Camera3D.new()
	cam.projection = Camera3D.PROJECTION_ORTHOGONAL
	var aspect := float(px.x) / px.y
	cam.size = maxf(box.size.y, box.size.x / aspect) * 1.14
	cam.near = 0.01
	cam.far = box.size.z + 20.0
	cam.position = box.get_center() + Vector3(0, 0, box.size.z * 0.5 + 5.0)
	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.80, 0.86, 1.0)
	env.ambient_light_energy = 0.75
	env.adjustment_enabled = true  # muted, like the world
	env.adjustment_saturation = 0.76
	cam.environment = env
	sv.add_child(cam)
	var sun := DirectionalLight3D.new()
	sun.rotation = Vector3(-0.8, 0.6, 0)
	sun.light_energy = 1.6
	sun.light_color = Color(1, 0.94, 0.84)
	sv.add_child(sun)
	var rim := DirectionalLight3D.new()  # from behind, to lift dark edges off the slot
	rim.rotation = Vector3(-0.5, 2.6, 0)
	rim.light_energy = 1.6
	sv.add_child(rim)
	return sv
