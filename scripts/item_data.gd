extends RefCounted
## Every item that can sit in a grid: footprint, stacking, weight, icon model and what it does.
## `yaw` turns the model to its best side for the icon, then `rot` tilts it.
## `slot` items can be worn; `grid` items carry their own storage; `use` items are consumed.

const ITEMS := "res://assets/items/"  # one model per item, also used for its icon

const C_MAT := Color(0.24, 0.23, 0.2)
const C_FOOD := Color(0.2, 0.28, 0.17)
const C_GEAR := Color(0.18, 0.23, 0.31)
const C_RARE := Color(0.31, 0.22, 0.36)
const C_GOLD := Color(0.35, 0.28, 0.12)
const C_AMMO := Color(0.3, 0.27, 0.17)
const GUNS := "res://assets/guns/"

const TIER_COLORS := [C_MAT, C_MAT, C_GEAR, C_GOLD]

static var DEFS := _build()


static func _build() -> Dictionary:
	var d := {
		"wood": {"name": "Wood", "size": Vector2i(2, 1), "stack": 20, "weight": 0.25, "color": C_MAT,
			"model": ITEMS + "wood.glb", "yaw": -1.0, "rot": Vector3(0.35, 0, 0), "desc": "Crafting material. Chop trees."},
		"stone": {"name": "Stone", "size": Vector2i(1, 1), "stack": 15, "weight": 0.4, "color": C_MAT,
			"model": ITEMS + "stone.glb", "yaw": 0, "rot": Vector3(0.35, 0.2, 0), "desc": "Crafting material. Mine rocks."},
		"gold": {"name": "Gold", "size": Vector2i(1, 1), "stack": 60, "weight": 0.03, "color": C_GOLD,
			"model": ITEMS + "gold.glb", "yaw": 0, "rot": Vector3(0.4, 0, 0),
			"desc": "Opens chests and makes the best gear."},
		"scrap": {"name": "Iron Scrap", "size": Vector2i(1, 1), "stack": 12, "weight": 0.35, "color": C_MAT,
			"model": ITEMS + "scrap.glb", "yaw": 0, "rot": Vector3(0.1, 0.15, 0), "desc": "Looted from crates and enemies. Makes armor and bags."},
		"berry": {"name": "Berries", "size": Vector2i(1, 1), "stack": 10, "weight": 0.05, "color": C_FOOD,
			"model": ITEMS + "berry.glb", "yaw": 0, "rot": Vector3(0, 0, 0), "use": {"heal": 15.0}, "eat": {"food": 12.0, "water": 6.0}, "desc": "Heals 15."},
		"fish": {"name": "Fish", "size": Vector2i(2, 1), "stack": 3, "weight": 0.5, "color": C_FOOD,
			"model": ITEMS + "fish.glb", "yaw": -1.5708, "rot": Vector3(0.05, 0, 0), "use": {"heal": 35.0}, "eat": {"food": 18.0, "health": -5.0}, "desc": "Heals 35."},
		"tonic": {"name": "Tonic", "size": Vector2i(1, 2), "stack": 1, "weight": 0.6, "color": C_FOOD,
			"model": ITEMS + "tonic.glb", "yaw": 0, "rot": Vector3(0.12, 0, 0), "use": {"heal": 80.0}, "desc": "Heals 80."},
		"grog": {"name": "Grog", "size": Vector2i(1, 1), "stack": 1, "weight": 0.5, "color": C_FOOD,
			"model": ITEMS + "grog.glb", "yaw": 0, "rot": Vector3(0.4, -0.25, 0), "use": {"stamina": 999.0, "fury": 35.0},
			"desc": "Refills stamina and gives 35 Fury."},
		# Only found in Survival. `eat` is what food does there.
		"water": {"name": "Clean Water", "size": Vector2i(1, 1), "stack": 4, "weight": 0.5, "color": C_FOOD,
			"model": ITEMS + "water.tscn", "yaw": 0, "rot": Vector3(0.12, 0, 0), "use": {}, "eat": {"water": 35.0}, "desc": "Collect it with a Rain Barrel."},
		"fish_cooked": {"name": "Grilled Fish", "size": Vector2i(2, 1), "stack": 3, "weight": 0.4, "color": C_FOOD,
			"model": ITEMS + "fish_cooked.tscn", "yaw": 0, "rot": Vector3(0.1, 0, 0), "use": {}, "eat": {"food": 45.0}, "desc": "Cooked at a campfire."},
		"stew": {"name": "Fish Stew", "size": Vector2i(1, 1), "stack": 2, "weight": 0.7, "color": C_FOOD,
			"model": ITEMS + "stew.tscn", "yaw": 0, "rot": Vector3(0.6, 0, 0), "use": {}, "eat": {"food": 70.0, "water": 30.0, "health": 10.0}, "desc": "A proper meal, cooked at a campfire."},
		"cap": {"name": "Fur Cap", "size": Vector2i(2, 2), "weight": 1.0, "color": C_MAT, "slot": "head", "armor": 0.05,
			"model": ITEMS + "cap.glb", "yaw": 0, "rot": Vector3(0.12, 0.5, 0), "desc": "5% less damage taken."},
		"helmet": {"name": "Iron Helmet", "size": Vector2i(2, 2), "weight": 2.5, "color": C_GEAR, "slot": "head", "armor": 0.1,
			"model": ITEMS + "helmet.glb", "yaw": 0, "rot": Vector3(0.12, 0.55, 0), "desc": "10% less damage taken."},
		"hide": {"name": "Hide Armor", "size": Vector2i(2, 3), "weight": 3.0, "color": C_MAT, "slot": "body", "armor": 0.1,
			"model": ITEMS + "hide.glb", "yaw": 0, "rot": Vector3(0.1, 0.35, 0), "desc": "10% less damage taken."},
		"plate": {"name": "Iron Armor", "size": Vector2i(3, 3), "weight": 7.0, "color": C_GEAR, "slot": "body", "armor": 0.22, "speed": -0.05,
			"model": ITEMS + "plate.glb", "yaw": 0, "rot": Vector3(0.1, 0.4, 0), "desc": "22% less damage taken, 5% slower."},
		"rig": {"name": "Utility Vest", "size": Vector2i(2, 2), "weight": 1.0, "color": C_MAT, "slot": "rig", "grid": Vector2i(5, 2),
			"model": ITEMS + "rig.glb", "yaw": 0, "rot": Vector3(0.12, 0.35, 0), "desc": "Worn storage, 5x2."},
		"satchel": {"name": "Satchel", "size": Vector2i(2, 2), "weight": 0.8, "color": C_MAT, "slot": "pack", "grid": Vector2i(5, 3),
			"model": ITEMS + "satchel.glb", "yaw": 0, "rot": Vector3(0.2, 0.4, 0), "desc": "Worn storage, 5x3."},
		"hiker": {"name": "Hiker Pack", "size": Vector2i(3, 3), "weight": 1.8, "color": C_GEAR, "slot": "pack", "grid": Vector2i(6, 5),
			"model": ITEMS + "hiker.glb", "yaw": 3.1416, "rot": Vector3(0.12, 0.5, 0), "desc": "Worn storage, 6x5."},
		"expedition": {"name": "Expedition Pack", "size": Vector2i(4, 4), "weight": 3.0, "color": C_RARE, "slot": "pack", "grid": Vector2i(7, 7),
			"model": ITEMS + "expedition.glb", "yaw": 3.1416, "rot": Vector3(0.12, 0.5, 0), "desc": "Worn storage, 7x7."},
	}
	# Guns. `sight` is the height of the sight line and `muzzle` the tip of the barrel, both from the
	# grip; `hip` and `aim_z` place the gun in view; `to_mag` moves the left hand to the magazine
	# and `to_bolt` the right hand to the bolt handle.
	d["ak"] = {"name": "AK", "size": Vector2i(4, 2), "weight": 3.6, "color": C_GEAR, "slot": "gun", "tier": 1,
		"model": GUNS + "ak.glb", "rot": Vector3(0, -PI / 2, 0), "desc": "Automatic rifle. Hits hard, kicks hard. Key 1.",
		"gun": {"damage": 15.0, "rate": 9.0, "mag": 30, "ammo": "ammo_762", "auto": true, "reload": 2.3, "noise": 70.0,
			"spread": 0.032, "aim_spread": 0.0035, "bloom": 0.008, "kick": 0.022, "sound": "shot_ak", "arms": GUNS + "arms_ak.glb",
			"sight": 0.1105, "muzzle": Vector3(0, 0.033, -0.67), "hip": Vector3(0.115, -0.165, -0.30), "aim_z": -0.27,
			"to_mag": Vector3(0, -0.10, 0.16), "to_bolt": Vector3(0.022, 0.065, -0.085), "scope_at": Vector3(0, 0.0765, -0.07)}}
	d["carbine"] = {"name": "Carbine", "size": Vector2i(4, 2), "weight": 3.1, "color": C_RARE, "slot": "gun", "tier": 1,
		"model": GUNS + "carbine.glb", "rot": Vector3(0, -PI / 2, 0), "desc": "Automatic rifle with a red dot. Fast and steady. Key 1.",
		"gun": {"damage": 11.5, "rate": 12.0, "mag": 30, "ammo": "ammo_556", "auto": true, "reload": 2.0, "noise": 60.0,
			"spread": 0.026, "aim_spread": 0.002, "bloom": 0.005, "kick": 0.013, "sound": "shot_carbine", "arms": GUNS + "arms_carbine.glb",
			"sight": 0.1155, "muzzle": Vector3(0, 0.05, -0.58), "hip": Vector3(0.115, -0.17, -0.30), "aim_z": -0.24,
			"to_mag": Vector3(0, -0.10, 0.09), "to_bolt": Vector3(0.022, 0.075, -0.045), "scope_at": Vector3(0, 0.0875, -0.07),
			"scope_clears": AABB(Vector3(-0.03, 0.0875, -0.10), Vector3(0.06, 0.06, 0.07))}}  # the red dot makes way
	d["pistol"] = {"name": "Pistol", "size": Vector2i(2, 1), "weight": 0.9, "color": C_GEAR, "slot": "pistol", "tier": 1,
		"model": GUNS + "pistol.glb", "rot": Vector3(0, -PI / 2, 0), "desc": "Sidearm. One shot per click. Key 2.",
		"gun": {"damage": 14.0, "rate": 7.0, "mag": 15, "ammo": "ammo_9", "auto": false, "reload": 1.4, "noise": 45.0,
			"spread": 0.020, "aim_spread": 0.003, "bloom": 0.010, "kick": 0.020, "sound": "shot_pistol", "arms": GUNS + "arms_pistol.glb",
			"sight": 0.0580, "muzzle": Vector3(0, 0.037, -0.125), "hip": Vector3(0.10, -0.145, -0.42), "aim_z": -0.42,
			"to_mag": Vector3(0, -0.05, 0.02)}}
	# Rifle attachments. `part` says where each goes ("kind") and what it changes.
	d["extmag"] = {"name": "Extended Mag", "size": Vector2i(1, 2), "weight": 0.4, "color": C_AMMO,
		"model": GUNS + "extmag.tscn", "rot": Vector3(0, PI / 2, 0), "part": {"kind": "mag", "rounds": 15},
		"desc": "Rifle attachment. +15 rounds in the magazine."}
	d["suppressor"] = {"name": "Suppressor", "size": Vector2i(2, 1), "weight": 0.5, "color": C_GEAR,
		"model": GUNS + "suppressor.tscn", "rot": Vector3(0, -PI / 2, 0), "part": {"kind": "muzzle", "damage": 1.25, "noise": 0.3},
		"desc": "Rifle attachment. +25% damage, and far quieter."}
	d["scope"] = {"name": "Scope", "size": Vector2i(2, 1), "weight": 0.5, "color": C_RARE,
		"model": GUNS + "scope.tscn", "rot": Vector3(0, -PI / 2, 0), "part": {"kind": "sight", "zoom": 20.0, "aim_spread": 0.3},
		"desc": "Rifle attachment. Aim for a 4x view and steadier shots."}
	for a in [["ammo_9", "Pistol Ammo", 0.012, "PISTOL"], ["ammo_762", "AK Ammo", 0.018, "AK"], ["ammo_556", "Carbine Ammo", 0.012, "CARB"]]:
		d[a[0]] = {"name": a[1], "size": Vector2i(1, 1), "stack": 60, "weight": a[2], "color": C_AMMO, "tag": a[3],
			"model": GUNS + a[0] + ".glb", "rot": Vector3(-0.35, PI - 0.45, 0)}
	d["ammo_9"]["desc"] = "9mm rounds. Only fits the Pistol."
	d["ammo_762"]["desc"] = "7.62 rounds. Only fits the AK."
	d["ammo_556"]["desc"] = "5.56 rounds. Only fits the Carbine."
	d["grenade"] = {"name": "Grenade", "size": Vector2i(1, 1), "stack": 3, "weight": 0.4, "color": C_AMMO,
		"model": GUNS + "grenade.glb", "rot": Vector3(0.15, -PI / 2 + 0.3, 0), "desc": "Throw with G. Hurts you too up close."}

	var tiers := ["", "Wood", "Stone", "Gold"]
	for t in [1, 2, 3]:
		var kinds := {
			"sword": {"size": Vector2i(3, 1), "weight": 1.5, "yaw": -PI / 2, "rot": Vector3(0.1, 0, -PI / 2),
				"desc": "Melee weapon. Key 3."},
			"bow": {"size": Vector2i(3, 2), "weight": 1.2, "yaw": -PI / 2, "rot": Vector3(0, 0, PI / 2 - 0.4),
				"desc": "Hold to draw. Key 1."},
			"axe": {"size": Vector2i(2, 2), "weight": 1.5, "yaw": -PI / 2, "rot": Vector3(0, 0.25, -0.75),
				"desc": "Chops trees. Key 4."},
			"pickaxe": {"size": Vector2i(2, 2), "weight": 1.8, "yaw": -PI / 2, "rot": Vector3(0, 0.25, -0.75),
				"desc": "Mines rock. Gold ore needs a stone one. Key 4."},
		}
		for k in kinds:
			var e: Dictionary = kinds[k]
			e["name"] = "%s %s" % [tiers[t], k.capitalize()]
			e["slot"] = k
			e["tier"] = t
			e["model"] = "%s%s_%d.glb" % [ITEMS, k, t]
			e["color"] = TIER_COLORS[t]
			d["%s_%d" % [k, t]] = e
	for id in d:
		d[id].merge({"stack": 1})
	return d


const PART_NAMES := {"mag": "Magazine", "muzzle": "Muzzle", "sight": "Sight"}

## Loot tables: [id, weight, min, max]. Gear entries are more likely in rich containers.
const LOOT := [
	["wood", 9, 4, 10], ["stone", 9, 3, 8], ["gold", 13, 4, 12], ["scrap", 24, 1, 4],
	["berry", 8, 2, 5], ["fish", 8, 1, 2], ["tonic", 5, 1, 1], ["grog", 4, 1, 1],
	["ammo_9", 10, 10, 24], ["ammo_762", 8, 8, 22], ["ammo_556", 8, 10, 24], ["grenade", 4, 1, 2],
]
const LOOT_SURVIVAL := [["water", 18, 1, 3], ["fish", 12, 1, 3], ["berry", 6, 3, 6]]  # on top of LOOT, in Survival
const LOOT_GEAR := [
	["cap", 5], ["hide", 5], ["rig", 5], ["hiker", 3], ["helmet", 2], ["plate", 1], ["expedition", 1],
	["sword_1", 3], ["bow_1", 3], ["pickaxe_1", 3], ["sword_2", 2], ["bow_2", 2], ["pickaxe_2", 2],
	["pistol", 5], ["ak", 3], ["carbine", 2],
	["extmag", 3], ["suppressor", 2], ["scope", 2],
]
# kind: [min items, max items, chance each item is gear]
const LOOT_KINDS := {
	"bag": [1, 3, 0.06], "crate": [2, 4, 0.1], "elite": [3, 5, 0.25], "chest": [4, 6, 0.3], "boss": [6, 9, 0.5],
}
