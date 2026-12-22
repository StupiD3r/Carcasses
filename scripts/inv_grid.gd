extends RefCounted
## Tarkov-style storage: items take up a rectangle of cells and can be turned.

const Item = preload("res://scripts/item.gd")

var w := 1
var h := 1
var items: Array = []


func _init(width := 1, height := 1) -> void:
	w = width
	h = height


func at(cx: int, cy: int):
	for it in items:
		if Rect2i(Vector2i(it.x, it.y), it.size()).has_point(Vector2i(cx, cy)):
			return it
	return null


func can_place(item, cx: int, cy: int, rot: bool) -> bool:
	if item.holds(self):
		return false
	var s: Vector2i = item.def()["size"]
	if rot:
		s = Vector2i(s.y, s.x)
	if cx < 0 or cy < 0 or cx + s.x > w or cy + s.y > h:
		return false
	var r := Rect2i(cx, cy, s.x, s.y)
	for it in items:
		if it != item and r.intersects(Rect2i(Vector2i(it.x, it.y), it.size())):
			return false
	return true


## Put an item (not currently in any grid) at a cell. Caller checks can_place first.
func put(item, cx: int, cy: int, rot: bool) -> void:
	item.x = cx
	item.y = cy
	item.rot = rot
	items.append(item)


func remove(item) -> void:
	items.erase(item)


## First free spot as [x, y, rot], or [] if it doesn't fit.
func find_spot(item) -> Array:
	var s: Vector2i = item.def()["size"]
	var turns := [item.rot, not item.rot] if s.x != s.y else [false]
	for r in turns:
		for cy in h:
			for cx in w:
				if can_place(item, cx, cy, r):
					return [cx, cy, r]
	return []


## Top up existing stacks from `item`; returns how many are left in it.
func merge(item) -> int:
	var cap: int = item.def()["stack"]
	for it in items:
		if item.n <= 0:
			break
		if it != item and it.id == item.id and not it.hidden and it.n < cap:
			var m := mini(cap - it.n, item.n)
			it.n += m
			item.n -= m
	return item.n


## Merge then place. True if nothing is left over.
func insert(item) -> bool:
	if item.holds(self):
		return false
	if item.def()["stack"] > 1 and merge(item) <= 0:
		return true
	var spot := find_spot(item)
	if spot.is_empty():
		return false
	put(item, spot[0], spot[1], spot[2])
	return true


func count(id: String) -> int:
	var total := 0
	for it in items:
		if it.id == id:
			total += it.n
		if it.grid:
			total += it.grid.count(id)
	return total


## Remove up to `amount`, smallest stacks first. Returns how many were taken.
func take(id: String, amount: int) -> int:
	var left := amount
	var stacks := items.filter(func(i): return i.id == id)
	stacks.sort_custom(func(a, b): return a.n < b.n)
	for it in stacks:
		var m := mini(it.n, left)
		it.n -= m
		left -= m
		if it.n <= 0:
			items.erase(it)
		if left <= 0:
			return amount
	for it in items:
		if it.grid and left > 0:
			left -= it.grid.take(id, left)
	return amount - left


func weight() -> float:
	var total := 0.0
	for it in items:
		total += it.weight()
	return total
