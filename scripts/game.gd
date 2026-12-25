extends Node
## Run state, item/recipe/power-up data and input setup. Autoloaded as "Game".

signal inventory_changed
signal powerups_changed
signal message(text: String, color: Color)
signal combo_changed(combo: int)
signal open_loot(container)

const ItemData = preload("res://scripts/item_data.gd")
const Item = preload("res://scripts/item.gd")
const InvGrid = preload("res://scripts/inv_grid.gd")
const LootContainer = preload("res://scripts/loot_container.gd")
const Needs = preload("res://scripts/needs.gd")
const FREE_WEIGHT := 35.0

var run_seed := 0
var skip_menu := false  # "New run" goes straight to picking a survivor
var mode := "arcade"    # arcade | survival
var loading := {}       # a saved Survival run to pick up once the island is built
var needs := Needs.new()
var arcade_pouch = null # Survival has a pouch of its own; Arcade's waits here
var day := 1
var equip := {}      # slot name -> item
var pockets = InvGrid.new(4, 1)
var pouch = InvGrid.new(2, 2)  # kept when you die
var powerups := {}
var chests_opened := 0
var kills := 0
var combo := 0
var best_combo := 0
var combo_timer := 0.0
var fury := 0.0
var player_class := "survivor"
var mods := {}

const CHARS := "res://assets/characters/"

## `gear` is worn from the start, as item ids; `items` go in the bag. `sleeve` colours the
## first-person arms.
const CLASSES := {
	"survivor": {"name": "Survivor", "model": CHARS + "survivor.glb",
		"sleeve": Color("5F5F48"),
		"desc": "Balanced. Pistol, Wood Axe and 2 Lucky Shells.",
		"survival": "Balanced. Pistol and Wood Axe.",
		"gear": ["axe_1", "pistol"], "items": {"ammo_9": 45}, "powerups": {"lucky": 2}, "mods": {}},
	"scavenger": {"name": "Scavenger", "model": CHARS + "scavenger.glb",
		"sleeve": Color("8C7B66"),
		"desc": "Hoarder. Pistol, bigger backpack, vest, Lodestone. -10 health.",
		"survival": "Hoarder. Pistol, Wood Pickaxe, bigger backpack and vest. -10 health.",
		"gear": ["pickaxe_1", "hiker", "rig", "pistol"], "items": {"ammo_9": 30}, "powerups": {"magnet": 1}, "mods": {"hp": -10.0}},
	"pmc": {"name": "PMC", "model": CHARS + "pmc.glb",
		"sleeve": Color("45464B"),
		"desc": "Tank. Carbine, Wood Sword, armor. +30 health, slower.",
		"survival": "Tank. Carbine, Wood Sword, armor. +30 health, slower.",
		"gear": ["carbine", "sword_1", "helmet", "hide"], "items": {"ammo_556": 60}, "powerups": {}, "mods": {"hp": 30.0, "speed": -0.08}},
	"raider": {"name": "Raider", "model": CHARS + "raider.glb",
		"sleeve": Color("C08E6E"),
		"desc": "Brawler. Wood Sword, 3 Grenades, +25% damage, faster dash.",
		"survival": "Brawler. Wood Sword, 3 Grenades, +25% damage.",
		"gear": ["sword_1"], "items": {"grenade": 3}, "powerups": {"frenzy": 2}, "mods": {"damage": 0.25, "dash": 0.3}},
	"explorer": {"name": "Explorer", "model": CHARS + "explorer.glb",
		"sleeve": Color("5A6645"),
		"desc": "Archer. Wood Bow, Narwhal Horn, +10% crit. -10 health.",
		"survival": "Archer. Quiet Wood Bow that never runs out, +10% crit. -10 health.",
		"gear": ["bow_1"], "items": {}, "powerups": {"pierce": 1}, "mods": {"crit": 0.1, "hp": -10.0}},
	"nomad": {"name": "Nomad", "model": CHARS + "nomad.glb",
		"sleeve": Color("4A4644"),
		"desc": "Drifter. AK, Wood Sword, 10% faster, +50% Fury, Blast Urchin.",
		"survival": "Drifter. AK, Wood Sword, 10% faster.",
		"gear": ["ak", "sword_1"], "items": {"ammo_762": 30}, "powerups": {"urchin": 1}, "mods": {"fury": 0.5, "speed": 0.1}},
}

const FURY_MAX := 100.0

const COMBO_WINDOW := 3.5
const COMBO_MILESTONES := {10: "KILLING SPREE", 25: "RAMPAGE", 50: "UNSTOPPABLE", 100: "GODLIKE"}

const TIER_NAMES := ["Hands", "Wood", "Stone", "Gold"]
const TOOL_NAMES := {"axe": "Axe", "pickaxe": "Pickaxe", "sword": "Sword", "bow": "Bow"}

const RECIPES := [
	{"item": "sword_1", "cost": {"wood": 10}},
	{"item": "bow_1", "cost": {"wood": 16}},
	{"item": "axe_1", "cost": {"wood": 6}},
	{"item": "pickaxe_1", "cost": {"wood": 8}},
	{"item": "sword_2", "cost": {"wood": 8, "stone": 14}},
	{"item": "bow_2", "cost": {"wood": 16, "stone": 10}},
	{"item": "axe_2", "cost": {"wood": 10, "stone": 8}},
	{"item": "pickaxe_2", "cost": {"wood": 10, "stone": 10}},
	{"item": "sword_3", "cost": {"stone": 20, "gold": 25}},
	{"item": "bow_3", "cost": {"wood": 20, "gold": 25}},
	{"item": "axe_3", "cost": {"wood": 15, "gold": 15}},
	{"item": "pickaxe_3", "cost": {"wood": 15, "gold": 18}},
	{"item": "cap", "cost": {"wood": 6, "scrap": 2}},
	{"item": "hide", "cost": {"wood": 12, "scrap": 5}},
	{"item": "helmet", "cost": {"scrap": 10, "gold": 10}},
	{"item": "plate", "cost": {"scrap": 18, "gold": 25}},
	{"item": "rig", "cost": {"wood": 10, "scrap": 4}},
	{"item": "hiker", "cost": {"wood": 14, "scrap": 8}},
	{"item": "expedition", "cost": {"scrap": 16, "gold": 30}},
	{"item": "pistol", "cost": {"wood": 6, "scrap": 10}},
	{"item": "ak", "cost": {"wood": 20, "scrap": 26}},
	{"item": "carbine", "cost": {"scrap": 28, "gold": 35}},
	{"item": "extmag", "cost": {"scrap": 14, "stone": 4}},
	{"item": "suppressor", "cost": {"scrap": 18, "gold": 15}},
	{"item": "scope", "cost": {"scrap": 14, "gold": 25}},
	{"item": "ammo_9", "n": 30, "cost": {"stone": 3, "scrap": 2}},
	{"item": "ammo_762", "n": 30, "cost": {"stone": 4, "scrap": 3}},
	{"item": "ammo_556", "n": 30, "cost": {"stone": 4, "scrap": 3}},
	{"item": "grenade", "cost": {"stone": 5, "scrap": 4}},
]

const HEADSHOT := 4.0  # times the damage, for bullets and arrows

# Damage per tool tier (index = tier).
const HARVEST_DAMAGE := [1.0, 3.0, 5.0, 8.0]
const SWORD_DAMAGE := [6.0, 11.0, 18.0, 28.0]
const BOW_DAMAGE := [0.0, 10.0, 16.0, 25.0]  # at full charge

const RARITY_NAMES := ["Common", "Rare", "Legendary"]
const RARITY_COLORS := [Color(0.95, 0.95, 0.95), Color(0.4, 0.7, 1.0), Color(1.0, 0.62, 0.15)]

## Made at a campfire, in Survival.
const COOKING := [
	{"item": "fish_cooked", "verb": "Cooked", "cost": {"fish": 1}},
	{"item": "stew", "verb": "Cooked", "cost": {"fish": 1, "berry": 4, "water": 1}},
]

const POWERUPS := {
	"vitality": {"name": "Heart Fruit", "desc": "+20 max health", "rarity": 0},
	"boots": {"name": "Sea Boots", "desc": "+8% move speed", "rarity": 0},
	"strength": {"name": "Shark Tooth", "desc": "+15% damage", "rarity": 0},
	"hands": {"name": "Callused Hands", "desc": "+30% harvest damage", "rarity": 0},
	"stamina": {"name": "Coconut Water", "desc": "+25 max stamina", "rarity": 0},
	"lucky": {"name": "Lucky Shell", "desc": "+25% gold", "rarity": 1},
	"regen": {"name": "Healing Moss", "desc": "+0.6 health per second", "rarity": 1},
	"crit": {"name": "Hawk Eye", "desc": "+10% crit chance", "rarity": 1},
	"feather": {"name": "Gull Feather", "desc": "+1 air jump", "rarity": 2},
	"vampire": {"name": "Leech Charm", "desc": "Heal 2 per enemy hit", "rarity": 2},
	"fin": {"name": "Wind Fin", "desc": "-20% dash cooldown", "rarity": 0},
	"frenzy": {"name": "Hot Pepper", "desc": "+12% attack speed", "rarity": 0},
	"thunder": {"name": "Thunder Shell", "desc": "20% chance hits zap nearby enemies", "rarity": 1},
	"urchin": {"name": "Blast Urchin", "desc": "Enemies explode on death", "rarity": 1},
	"rage": {"name": "Kraken Ink", "desc": "Combo gives double bonus damage", "rarity": 2},
	"swordfish": {"name": "Swordfish Bill", "desc": "Dashing through enemies hurts them", "rarity": 1},
	"ember": {"name": "Ember Coral", "desc": "Hits set enemies on fire", "rarity": 1},
	"multishot": {"name": "Triple Barb", "desc": "Bow fires +2 arrows", "rarity": 2},
	"pierce": {"name": "Narwhal Horn", "desc": "Arrows and bullets pierce +1 enemy", "rarity": 0},
	"magnet": {"name": "Lodestone", "desc": "+50% loot pickup range", "rarity": 0},
	"storm": {"name": "Storm Pearl", "desc": "+30% Fury gain, bigger shockwave", "rarity": 1},
}


func _ready() -> void:
	_setup_input()
	reset_run()


func reset_run() -> void:
	randomize()
	run_seed = randi()
	day = 1
	equip = {"pack": Item.make("satchel")}
	pockets = InvGrid.new(4, 1)
	powerups = {}
	chests_opened = 0
	kills = 0
	combo = 0
	best_combo = 0
	combo_timer = 0.0
	fury = 0.0
	mods = {}
	needs = Needs.new()
	if arcade_pouch != null:
		pouch = arcade_pouch
		arcade_pouch = null


func survival() -> bool:
	return mode == "survival"


# --- Inventory -------------------------------------------------------------
# Worn gear lives in `equip`; loose items live in the grids of whatever you wear,
# plus the pockets and the secure pouch. The pouch survives death.

func item_name(id: String) -> String:
	return ItemData.DEFS[id]["name"]


## Every grid you carry, in the order loot should fill them. The pouch is last and
## only used by hand.
func grids(with_pouch := true) -> Array:
	var out: Array = []
	for s in ["pack", "rig"]:
		if equip.has(s):
			out.append(equip[s].grid)
	out.append(pockets)
	if with_pouch:
		out.append(pouch)
	return out


## Put an item object into the carried grids. False if some of it is left over.
func stow(item) -> bool:
	if item.def()["stack"] > 1:
		for g in grids():
			if g.merge(item) <= 0:
				inventory_changed.emit()
				return true
	for g in grids(false):
		if g.insert(item):
			inventory_changed.emit()
			return true
	inventory_changed.emit()
	return false


## Give the player items. Whatever doesn't fit lands in a bag at their feet.
func add_item(id: String, amount: int, quiet: bool = false) -> void:
	if amount <= 0:
		return
	var left := amount
	var spilled := false
	while left > 0:
		var n := mini(left, ItemData.DEFS[id]["stack"])
		left -= n
		var it = Item.make(id, n)
		if not stow(it):
			drop_item(it)
			spilled = true
	if spilled:
		say("No space! Dropped on the ground.", Color(1, 0.6, 0.5))
	elif not quiet:
		say("+%d %s" % [amount, item_name(id)], Color(0.85, 1.0, 0.85))


func has_room(id: String, amount: int) -> bool:
	var cap: int = ItemData.DEFS[id]["stack"]
	var room := 0
	for g in grids():
		for it in g.items:
			if it.id == id:
				room += cap - it.n
	if room >= amount:
		return true
	var probe = Item.make(id)
	for g in grids(false):
		if not g.find_spot(probe).is_empty():
			return true
	return false


## Leave an item in a bag on the ground by the player.
func drop_item(item) -> void:
	var world := get_tree().current_scene
	var p = get_tree().get_first_node_in_group("player")
	if world == null or p == null:
		return
	for c in get_tree().get_nodes_in_group("loot"):
		if c.is_bag and not c.is_queued_for_deletion() and c.global_position.distance_to(p.global_position) < 3.0:
			c.force_insert(item)
			return
	var fwd: Vector3 = -p.global_transform.basis.z * 1.6
	LootContainer.spawn_bag(world, p.global_position + fwd, "Dropped items").force_insert(item)


func count(id: String) -> int:
	var total := 0
	for g in grids():
		total += g.count(id)
	return total


func can_afford(cost: Dictionary) -> bool:
	for id in cost:
		if count(id) < int(cost[id]):
			return false
	return true


func spend(cost: Dictionary) -> bool:
	if not can_afford(cost):
		return false
	for id in cost:
		var left := int(cost[id])
		for g in grids():
			if left > 0:
				left -= g.take(id, left)
	inventory_changed.emit()
	return true


func cost_text(cost: Dictionary) -> String:
	var parts: PackedStringArray = []
	for id in cost:
		parts.append("%d %s" % [int(cost[id]), item_name(id)])
	return ", ".join(parts)


## Wear an item that is not in any grid. Returns whatever was in that slot, or null.
func equip_item(item):
	var slot: String = item.def()["slot"]
	var old = equip.get(slot)
	item.rot = false
	equip[slot] = item
	inventory_changed.emit()
	return old


## How good a piece of gear is, to decide if it should replace what's worn.
static func gear_rank(item) -> float:
	var d: Dictionary = item.def()
	if d.has("grid"):
		return d["grid"].x * d["grid"].y
	return float(d.get("tier", 0)) + float(d.get("armor", 0.0))


func is_upgrade(item) -> bool:
	var slot: String = item.def().get("slot", "")
	return slot != "" and (not equip.has(slot) or gear_rank(item) > gear_rank(equip[slot]))


# --- Rifle attachments -----------------------------------------------------

## Fit a loose attachment to a rifle. Whatever was in its place goes back in the bag.
func fit_part(rifle, item) -> void:
	var kind: String = item.def()["part"]["kind"]
	if rifle.parts.has(kind):
		take_part(rifle, kind)
	rifle.parts[kind] = item.id
	say("%s fitted to the %s" % [item_name(item.id), item_name(rifle.id)], Color(1.0, 0.95, 0.6))
	inventory_changed.emit()


func take_part(rifle, kind: String) -> void:
	var it = Item.make(rifle.parts[kind])
	rifle.parts.erase(kind)
	var extra: int = rifle.rounds - rifle.gun()["mag"]
	if extra > 0:  # what no longer fits in the magazine
		rifle.rounds -= extra
		add_item(rifle.gun()["ammo"], extra, true)
	if not stow(it):
		drop_item(it)
	inventory_changed.emit()


func recipe_name(recipe: Dictionary) -> String:
	var n: int = recipe.get("n", 1)
	return item_name(recipe["item"]) + (" x%d" % n if n > 1 else "")


func craft(recipe: Dictionary) -> void:
	if not spend(recipe["cost"]):
		return
	var it = Item.make(recipe["item"], recipe.get("n", 1))
	say("%s %s" % [recipe.get("verb", "Crafted"), recipe_name(recipe)], Color(1.0, 0.95, 0.6))
	if is_upgrade(it):
		swap_in(it)
	elif not stow(it):
		drop_item(it)


## Equip and put the old piece away. A replaced bag's contents move to the new one.
func swap_in(item) -> void:
	var old = equip_item(item)
	if old == null:
		return
	if old.grid and item.grid:
		for it in old.grid.items.duplicate():
			old.grid.remove(it)
			if not item.grid.insert(it):
				old.grid.insert(it)
	if not stow(old):
		drop_item(old)
		say("%s dropped: no space" % item_name(old.id), Color(1, 0.6, 0.5))


## Eat, drink. Returns true if one was consumed.
func use_item(item) -> bool:
	var u: Dictionary = item.def().get("use", {})
	var p = get_tree().get_first_node_in_group("player")
	if p == null or p.dead:
		return false
	if survival() and item.def().has("eat"):
		var what: Dictionary = item.def()["eat"]
		if (needs.food > 99.0 or not what.has("food")) and (needs.water > 99.0 or not what.has("water")):
			say("You don't need that yet")
			return false
		needs.eat(what)
		p.wear(what.get("health", 0.0))
		item.n -= 1
		inventory_changed.emit()
		return true
	if u.is_empty():
		return false
	if u.has("heal"):
		if p.health >= max_health():
			say("Already at full health")
			return false
		p.heal(u["heal"])
	if u.has("stamina"):
		p.stamina = minf(p.stamina + u["stamina"], max_stamina())
	if u.has("fury"):
		add_fury(u["fury"])
	item.n -= 1
	inventory_changed.emit()
	return true


## A sound the infected can hear from `reach` metres away. `yours` gives you away to those already after you.
func noise(at: Vector3, reach: float, yours := true) -> void:
	if not survival():
		return
	for e in get_tree().get_nodes_in_group("enemy"):
		if e.hp > 0.0 and e.global_position.distance_to(at) < reach:
			e.hear(at, yours)


func item_desc(id: String) -> String:
	var d: Dictionary = ItemData.DEFS[id]
	if not survival() or not d.has("eat"):
		return d["desc"]
	var parts: PackedStringArray = []
	for k in d["eat"]:
		parts.append("%s %+d" % [k.capitalize(), d["eat"][k]])
	return ", ".join(parts) + "." + (" Better cooked." if id == "fish" else "")


func weight() -> float:
	var total: float = pockets.weight() + pouch.weight()
	for s in equip:
		total += equip[s].weight()
	return total


## 1.0 up to the free limit, then slower the more you haul.
func weight_mult() -> float:
	return clampf(1.0 - (weight() - FREE_WEIGHT) / 60.0, 0.5, 1.0)


func gear_sum(key: String) -> float:
	var total := 0.0
	for s in equip:
		total += float(equip[s].def().get(key, 0.0))
	return total


func damage_taken_mult() -> float:
	return maxf(1.0 - mod("armor") - gear_sum("armor"), 0.3)


func tool_tier(tool: String) -> int:
	return int(equip[tool].def()["tier"]) if equip.has(tool) else 0


func tool_label(tool: String) -> String:
	return item_name(equip[tool].id) if equip.has(tool) else "no " + TOOL_NAMES[tool]


# --- Power-ups -------------------------------------------------------------

func stacks(id: String) -> int:
	return int(powerups.get(id, 0))


func roll_powerup(min_rarity: int = 0) -> String:
	var r := randf()
	var rarity := 0
	if r < 0.08:
		rarity = 2
	elif r < 0.33:
		rarity = 1
	rarity = maxi(rarity, min_rarity)
	var pool: Array = []
	for id in POWERUPS:
		if int(POWERUPS[id]["rarity"]) == rarity:
			pool.append(id)
	return pool.pick_random()


var last_powerup := "vitality"

func add_powerup(id: String) -> void:
	last_powerup = id
	powerups[id] = stacks(id) + 1
	powerups_changed.emit()
	var info: Dictionary = POWERUPS[id]
	say("%s: %s  (%s)" % [info["name"], info["desc"], RARITY_NAMES[info["rarity"]]], RARITY_COLORS[info["rarity"]])


func chest_cost() -> int:
	return int(round(8.0 * pow(1.15, chests_opened) + (day - 1) * 4))


# Derived stats.
## Apply the chosen class: starting gear, power-ups and stat changes.
## `fresh` is false when picking up a saved run, which brings its own gear.
func apply_class(id: String, fresh := true) -> void:
	player_class = id
	var c: Dictionary = CLASSES[id]
	mods = c["mods"].duplicate()
	if survival():
		arcade_pouch = pouch
		pouch = InvGrid.new(2, 2)
	if not fresh:
		return
	for gear_id in c["gear"]:
		var it = Item.make(gear_id)
		equip[it.def()["slot"]] = it
	for item_id in c["items"]:
		add_item(item_id, c["items"][item_id], true)
	if survival():
		add_item("water", 2, true)
		add_item("berry", 5, true)
	else:
		for p in c["powerups"]:
			powerups[p] = stacks(p) + int(c["powerups"][p])
	inventory_changed.emit()
	powerups_changed.emit()
	var pl = get_tree().get_first_node_in_group("player")
	if pl:
		pl.ready_weapon()


func mod(key: String) -> float:
	return float(mods.get(key, 0.0))


func max_health() -> float: return 100.0 + 20.0 * stacks("vitality") + mod("hp")
func max_stamina() -> float: return (100.0 + 25.0 * stacks("stamina")) * (needs.stamina_mult() if survival() else 1.0)
func speed_mult() -> float: return (1.0 + 0.08 * stacks("boots") + mod("speed") + gear_sum("speed")) * (needs.speed_mult() if survival() else 1.0)
func damage_mult() -> float: return 1.0 + 0.15 * stacks("strength") + mod("damage")
func harvest_mult() -> float: return 1.0 + 0.3 * stacks("hands")
func gold_mult() -> float: return 1.0 + 0.25 * stacks("lucky")
func regen() -> float: return 0.6 * stacks("regen")
func crit_chance() -> float: return 0.1 * stacks("crit") + mod("crit")
func air_jumps() -> int: return stacks("feather")
func lifesteal() -> float: return 2.0 * stacks("vampire")
func magnet_mult() -> float: return 1.0 + 0.5 * stacks("magnet")
func attack_speed_mult() -> float: return 1.0 + 0.12 * stacks("frenzy")
func combo_damage_mult() -> float: return 1.0 + minf(combo, 50) * 0.01 * (1 + stacks("rage"))
func combo_gold_mult() -> float: return 1.0 + minf(combo, 40) * 0.025


# --- Combat hooks ----------------------------------------------------------

func _process(delta: float) -> void:
	if combo > 0:
		combo_timer -= delta
		if combo_timer <= 0.0:
			combo = 0
			combo_changed.emit(combo)


## Called by the player for each enemy a swing connects with.
func add_fury(amount: float) -> void:
	if survival():
		return
	var was_full := fury >= FURY_MAX
	fury = minf(fury + amount * (1.0 + 0.3 * stacks("storm") + mod("fury")), FURY_MAX)
	if fury >= FURY_MAX and not was_full:
		say("FURY READY  —  press X", Color(0.85, 0.5, 1.0))


func on_enemy_hit(enemy, dmg: float, fury_gain := 1.0) -> void:
	add_fury(fury_gain)
	if stacks("ember") > 0 and is_instance_valid(enemy) and enemy.hp > 0.0:
		enemy.ignite(dmg * 0.3 * stacks("ember"), 3.0)
	if stacks("thunder") > 0 and randf() < minf(0.2 * stacks("thunder"), 0.8):
		var from: Vector3 = enemy.global_position + Vector3(0, enemy.height * 0.5, 0)
		var others: Array = get_tree().get_nodes_in_group("enemy").filter(
			func(e): return e != enemy and is_instance_valid(e) and e.hp > 0.0 and e.global_position.distance_to(from) < 9.0)
		others.sort_custom(func(a, b): return a.global_position.distance_to(from) < b.global_position.distance_to(from))
		for e in others.slice(0, 2 + stacks("thunder")):
			var to: Vector3 = e.global_position + Vector3(0, e.height * 0.5, 0)
			Fx.zap(from, to)
			e.take_damage(dmg * 0.5, to - from, false)


## Called by an enemy as it dies.
func on_enemy_killed(enemy, center: Vector3) -> void:
	kills += 1
	if survival():
		return
	add_fury(5.0 if not enemy.is_boss() else 50.0)
	combo += 1
	combo_timer = COMBO_WINDOW
	best_combo = maxi(best_combo, combo)
	combo_changed.emit(combo)
	if COMBO_MILESTONES.has(combo):
		say("%s!  x%d" % [COMBO_MILESTONES[combo], combo], Color(1, 0.35, 0.9))
		var p := get_tree().get_first_node_in_group("player")
		if p:
			p.heal(15.0)
	if stacks("urchin") > 0:
		_urchin_blast.call_deferred(center)
	if enemy.is_boss():
		say("%s SLAIN!" % enemy.display_name(), Color(1, 0.8, 0.2))
		Fx.hitstop(0.25)
		Fx.shake(1.0)
		add_powerup(roll_powerup(1))


func _urchin_blast(center: Vector3) -> void:
	var radius := 4.5
	var dmg := 15.0 * stacks("urchin") * (1.0 + day * 0.3)
	Fx.ring(center, radius, Color(1.0, 0.5, 0.15, 0.8))
	Fx.burst(center, Color(1.0, 0.55, 0.1), 16, 8.0, 0.14)
	for e in get_tree().get_nodes_in_group("enemy"):
		if is_instance_valid(e) and e.hp > 0.0 and e.global_position.distance_to(center) < radius:
			e.take_damage(dmg, e.global_position - center, false)


var _mats := {}

## Shared flat-coloured material for grey-box meshes.
func mat(color: Color) -> StandardMaterial3D:
	if not _mats.has(color):
		var m := StandardMaterial3D.new()
		m.albedo_color = color
		m.roughness = 0.9
		_mats[color] = m
	return _mats[color]


func say(text: String, color: Color = Color.WHITE) -> void:
	message.emit(text, color)


# --- Input -----------------------------------------------------------------

func _setup_input() -> void:
	_bind_keys("move_forward", [KEY_W, KEY_UP])
	_bind_keys("move_back", [KEY_S, KEY_DOWN])
	_bind_keys("move_left", [KEY_A, KEY_LEFT])
	_bind_keys("move_right", [KEY_D, KEY_RIGHT])
	_bind_keys("jump", [KEY_SPACE])
	_bind_keys("sprint", [KEY_SHIFT])
	_bind_keys("interact", [KEY_E])
	_bind_keys("eat", [KEY_Q])
	_bind_keys("craft", [KEY_TAB, KEY_C])
	_bind_keys("pause", [KEY_ESCAPE])
	_bind_keys("dash", [KEY_CTRL, KEY_F])
	_bind_keys("ultimate", [KEY_X])
	_bind_keys("reload", [KEY_R])
	_bind_keys("grenade", [KEY_G])
	_bind_keys("build", [KEY_B])
	_bind_keys("slot_1", [KEY_1])
	_bind_keys("slot_2", [KEY_2])
	_bind_keys("slot_3", [KEY_3])
	_bind_keys("slot_4", [KEY_4])
	if not InputMap.has_action("attack"):
		InputMap.add_action("attack")
		var mb := InputEventMouseButton.new()
		mb.button_index = MOUSE_BUTTON_LEFT
		InputMap.action_add_event("attack", mb)
		var rmb := InputEventMouseButton.new()
		rmb.button_index = MOUSE_BUTTON_RIGHT
		InputMap.add_action("aim")  # aims a gun, dashes with anything else
		InputMap.action_add_event("aim", rmb)


func _bind_keys(action: String, keys: Array) -> void:
	if InputMap.has_action(action):
		return
	InputMap.add_action(action)
	for k in keys:
		var ev := InputEventKey.new()
		ev.physical_keycode = k
		InputMap.action_add_event(action, ev)
