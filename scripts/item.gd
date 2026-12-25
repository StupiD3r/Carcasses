extends RefCounted
## One item instance: a stack, or a piece of gear (bags hold their own grid).

const Data = preload("res://scripts/item_data.gd")

var id := ""
var n := 1
var x := 0
var y := 0
var rot := false
var hidden := false  # not searched yet
var grid = null      # inv_grid.gd, for bags and vests
var rounds := 0      # loaded in the magazine, for guns
var parts := {}      # fitted to a rifle: "mag", "muzzle" or "sight" -> item id
var _gun := {}       # its numbers with those counted in, worked out when first needed


static func make(item_id: String, amount := 1):
	var it = load("res://scripts/item.gd").new()
	it.id = item_id
	it.n = amount
	var d: Dictionary = Data.DEFS[item_id]
	if d.has("grid"):
		it.grid = load("res://scripts/inv_grid.gd").new(d["grid"].x, d["grid"].y)
	if d.has("gun"):
		it.rounds = d["gun"]["mag"]
	return it


func def() -> Dictionary:
	return Data.DEFS[id]


## A gun's numbers, with whatever is fitted to it.
func gun() -> Dictionary:
	if not def().has("gun"):
		return {}
	if _gun.is_empty() or _gun["parts"] != parts:
		_gun = (def()["gun"] as Dictionary).duplicate()
		_gun["parts"] = parts.duplicate()
		for kind in parts:
			var p: Dictionary = Data.DEFS[parts[kind]]["part"]
			_gun["mag"] += p.get("rounds", 0)
			_gun["damage"] *= p.get("damage", 1.0)
			_gun["noise"] *= p.get("noise", 1.0)
			_gun["aim_spread"] *= p.get("aim_spread", 1.0)
			if p.has("zoom"):
				_gun["zoom"] = p["zoom"]
	return _gun


func takes_parts() -> bool:
	return def().get("slot", "") == "gun"


func size() -> Vector2i:
	var s: Vector2i = def()["size"]
	return Vector2i(s.y, s.x) if rot else s


func weight() -> float:
	var total: float = float(def()["weight"]) * n + (grid.weight() if grid else 0.0)
	for kind in parts:
		total += float(Data.DEFS[parts[kind]]["weight"])
	return total


## True if grid `g` is this item's own storage, at any depth.
func holds(g) -> bool:
	if grid == null:
		return false
	if grid == g:
		return true
	for it in grid.items:
		if it.holds(g):
			return true
	return false
