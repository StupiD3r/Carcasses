extends RefCounted
## Writes a Survival run to disk and puts it back. The island itself is rebuilt from its seed, so only
## what changed is stored: what you built, carry and have used up. Dying erases the save.

const VERSION := 2  # 1 had a map of one chunk, and still loads
const Piece = preload("res://scripts/build_piece.gd")
const Item = preload("res://scripts/item.gd")
const Grid = preload("res://scripts/inv_grid.gd")
const Loot = preload("res://scripts/loot_container.gd")

static var path := "user://survival.save"


static var damaged := false  # the save itself can't be read, and a copy of it is standing in


## The save, then the newer one a crash may have left unfinished, then the one before.
static func _copies() -> Array:
	return [path, path + ".tmp", path + ".bak"]


static func exists() -> bool:
	return _copies().any(func(p): return FileAccess.file_exists(p))


static func erase() -> void:
	damaged = false
	for p in _copies():
		if FileAccess.file_exists(p):
			DirAccess.remove_absolute(p)


## The saved run, or {} if there is none that this version can read.
static func read() -> Dictionary:
	for p in _copies():
		var data := _read_file(p)
		if not data.is_empty():
			damaged = p != path and FileAccess.file_exists(path)
			return data
	damaged = false
	return {}


static func _read_file(from: String) -> Dictionary:
	if not FileAccess.file_exists(from):
		return {}
	var f := FileAccess.open(from, FileAccess.READ)
	if f == null or f.get_length() < 8:
		return {}
	if f.get_32() != f.get_length() - 4:  # it starts with its own size, so half a file shows
		return {}
	f.seek(0)
	var data = f.get_var()
	if not data is Dictionary or not data.get("version", 0) in [1, VERSION] or not data.has_all(["seed", "class", "day", "at"]):
		return {}
	if data["version"] == 1:
		data["tiles"] = {Vector2i.ZERO: {"props": data["props"], "infected": [], "alone": true}}
	return data


static func write(main) -> bool:
	# Written beside the old one and then swapped in. The old one is kept as well, so whenever a crash
	# comes there is a whole save somewhere.
	var tmp := path + ".tmp"
	var f := FileAccess.open(tmp, FileAccess.WRITE)
	if f == null:
		return false
	var ok := f.store_var(_collect(main))
	f.close()
	if not ok:
		return false
	if FileAccess.file_exists(path) and not damaged:  # a damaged one mustn't replace the good copy
		DirAccess.rename_absolute(path, path + ".bak")
	damaged = false
	return DirAccess.rename_absolute(tmp, path) == OK


# --- Items -----------------------------------------------------------------

static func _pack_item(it) -> Dictionary:
	return {"id": it.id, "n": it.n, "x": it.x, "y": it.y, "rot": it.rot, "hidden": it.hidden, "rounds": it.rounds, "parts": it.parts,
		"grid": _pack_grid(it.grid) if it.grid else {}}


static func _pack_grid(g) -> Dictionary:
	return {"w": g.w, "h": g.h, "items": g.items.map(_pack_item)}


static func _open_item(d: Dictionary):
	var it = Item.make(d["id"], d["n"])
	for k in ["x", "y", "rot", "hidden", "rounds"]:
		it.set(k, d[k])
	it.parts = d.get("parts", {}).duplicate()
	if not d["grid"].is_empty():
		it.grid = _open_grid(d["grid"])
	return it


static func _open_grid(d: Dictionary):
	var g = Grid.new(d["w"], d["h"])
	for i in d["items"]:
		if Game.ItemData.DEFS.has(i["id"]):
			g.items.append(_open_item(i))
	return g


# --- Saving ----------------------------------------------------------------

static func _collect(main) -> Dictionary:
	var p = main.player
	var equip := {}
	for s in Game.equip:
		equip[s] = _pack_item(Game.equip[s])

	# Every chunk you've been near, whether it's loaded or put away.
	var tiles := {}
	for t in main.island.tiles.values():
		if t.built:
			tiles[t.cell] = {"props": _pack_props(main, t), "infected": _pack_infected(t.stowed)}
		elif main.island.saved.has(t.cell):
			var old: Dictionary = main.island.saved[t.cell].duplicate()
			old["waited"] = old.get("waited", 0.0) + main.island.clock
			tiles[t.cell] = old

	var pieces: Array = main.get_tree().get_nodes_in_group("building").filter(func(b): return not b.gone)
	var built := []
	for b in pieces:
		var links := []
		for o in b.links:
			var i := pieces.find(o)
			if i >= 0:
				links.append(i)
		built.append({"id": b.id, "at": b.global_transform, "hp": b.hp, "grounded": b.grounded, "open": b.is_open,
			"water": b.water, "grid": _pack_grid(b.grid) if b.grid else {}, "links": links})

	var bags := []
	for c in main.get_tree().get_nodes_in_group("loot"):
		if c.is_bag and not c.is_queued_for_deletion() and not c.is_empty():
			bags.append({"title": c.title, "at": c.global_position, "grid": _pack_grid(c.grid)})

	return {
		"version": VERSION, "seed": Game.run_seed, "class": Game.player_class, "day": Game.day, "kills": Game.kills,
		"time": main.time_of_day, "night": main.is_night, "spawn_left": main.spawn_left, "raid_at": main.raid_at, "infected": _pack_infected(main.enemies.get_children()),
		"food": Game.needs.food, "water": Game.needs.water, "rest": Game.needs.rest,
		"equip": equip, "pockets": _pack_grid(Game.pockets), "pouch": _pack_grid(Game.pouch),
		"at": p.global_position, "yaw": p.rotation.y, "pitch": p.cam.rotation.x, "health": p.health, "stamina": p.stamina, "weapon": p.weapon,
		"missions": main.missions.to_save(), "tiles": tiles, "built": built, "bags": bags,
	}


## What is still standing on a chunk, by number.
static func _pack_props(main, tile) -> Dictionary:
	var away: float = 0.0 if tile.active else main.island.clock - tile.left_at
	var props := {}
	for c in tile.all_props():
		if c.is_queued_for_deletion():
			continue
		var state := {}
		if c.is_in_group("loot"):
			state["grid"] = _pack_grid(c.grid)
		elif c.is_in_group("bush"):
			state["regrow"] = maxf(c.regrow - away, 0.0)
		props[c.get_meta("uid")] = state
	return props


static func _pack_infected(list: Array) -> Array:
	var out := []
	for e in list:
		if e.hp > 0.0 and not e.is_queued_for_deletion():
			out.append({"type": e.type, "at": e.position, "yaw": e.rotation.y, "hp": e.hp, "after": e.state != "wander", "goal": e._goal(),
				"siege": e.lost if e.state == "chase" and e.lost < 0.0 else 0.0})
	return out


# --- Loading ---------------------------------------------------------------

## Items, class and needs. Done before the run starts.
static func apply_game(d: Dictionary) -> void:
	Game.apply_class(d["class"], false)
	Game.day = d["day"]
	Game.kills = d["kills"]
	Game.equip = {}
	for s in d["equip"]:
		Game.equip[s] = _open_item(d["equip"][s])
	Game.pockets = _open_grid(d["pockets"])
	Game.pouch = _open_grid(d["pouch"])
	Game.needs.food = d["food"]
	Game.needs.water = d["water"]
	Game.needs.rest = d["rest"]


## One chunk, just built from the saved seed: take away what's gone and refill what's been searched.
## `since` is how many seconds ago it was saved.
static func apply_tile(main, tile, d: Dictionary, since := 0.0) -> void:
	for c in tile.all_props():
		var uid: int = c.get_meta("uid")
		if not d["props"].has(uid):
			if not (d.get("alone", false) and c.has_meta("link")):  # the save is older than those
				c.queue_free()
			continue
		var state: Dictionary = d["props"][uid]
		if state.has("grid") and "grid" in c:
			c.grid = _open_grid(state["grid"])
			c.settle_lid()
		if state.has("regrow") and state["regrow"] > 0.0:
			c.pick(state["regrow"])
			c.pass_time(since)
	_place_infected(main, d["infected"])


static func _place_infected(main, list: Array) -> void:
	for i in list:
		var e = main._spawn_at(i["type"], i["at"])
		if e:
			e.global_position = i["at"] + Vector3(0, 0.05, 0)
			e.rotation.y = i["yaw"]
			e.hp = minf(i["hp"], e.max_hp)
			if i.get("siege", 0.0) < 0.0:  # part of a raid, which goes on
				e.besiege()
				e.lost = i["siege"]
			elif i["after"]:
				e._look_into(i["goal"])


## Everything in the world. The chunk you were on has already been built from the saved seed.
static func apply_world(main, d: Dictionary) -> void:
	main.time_of_day = d["time"]
	main.is_night = d["night"]
	main.spawn_left = d["spawn_left"]
	main.raid_at = d.get("raid_at", -1.0)
	main.island.saved = d["tiles"].duplicate()
	for t in main.island.tiles.values():
		if t.built:
			main.island.restore(t)

	var pieces := []
	for b in d["built"]:
		var p := Piece.new()
		p.id = b["id"]
		p.grounded = b["grounded"]
		p.transform = b["at"]
		main.add_child(p)
		p.hp = b["hp"]
		p.water = b["water"]
		p._show_wear()
		if not b["grid"].is_empty():
			p.grid = _open_grid(b["grid"])
		if b["open"]:
			p.set_door(true)
		main.island.clear_for(p.id, p.transform)
		pieces.append(p)
	for i in pieces.size():
		for k in d["built"][i]["links"]:
			pieces[i].link_to(pieces[k])
	Piece.settle(main.get_tree())

	for b in d["bags"]:
		var bag = Loot.spawn_bag(main, b["at"], b["title"])
		bag.grid = _open_grid(b["grid"])
		bag.global_position = b["at"]

	var pl = main.player
	pl.global_position = d["at"]
	pl.rotation.y = d["yaw"]
	pl.cam.rotation.x = d["pitch"]
	pl.health = d["health"]
	pl.stamina = d["stamina"]
	pl.weapon = d["weapon"]
	_place_infected(main, d.get("infected", []))
	Game.inventory_changed.emit()
