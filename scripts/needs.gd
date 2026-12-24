extends RefCounted
## Food, water and rest in Survival mode: 100 is fine, 0 is desperate.

const DAYS := {"food": 1.6, "water": 1.0, "rest": 1.4}  # days for each to run out
const NAMES := {"food": "hungry", "water": "thirsty", "rest": "tired"}
const LOW := 25.0

var food := 80.0
var water := 75.0
var rest := 100.0
var warned := {}


## `days` is how much of a day has gone by. Running makes you thirsty faster.
func tick(days: float, running := false) -> void:
	food = maxf(food - 100.0 / DAYS["food"] * days, 0.0)
	water = maxf(water - 100.0 / DAYS["water"] * days * (1.5 if running else 1.0), 0.0)
	rest = maxf(rest - 100.0 / DAYS["rest"] * days, 0.0)
	for k in DAYS:
		var low: bool = get(k) < LOW
		if low and not warned.get(k, false):
			Game.say("You're getting %s." % NAMES[k], Color(1, 0.75, 0.45))
		warned[k] = low


## Asleep you burn food and water at half the rate.
func sleep(days: float) -> void:
	food = maxf(food - 50.0 / DAYS["food"] * days, 0.0)
	water = maxf(water - 50.0 / DAYS["water"] * days, 0.0)
	rest = minf(rest + 220.0 * days, 100.0)


func eat(what: Dictionary) -> void:
	food = minf(food + what.get("food", 0.0), 100.0)
	water = minf(water + what.get("water", 0.0), 100.0)


## How much good this would do right now; 0 or less means save it for later.
func worth(what: Dictionary) -> float:
	var total: float = minf(what.get("health", 0.0), 0.0)
	for k in ["food", "water"]:
		var gives: float = what.get(k, 0.0)
		var missing: float = 100.0 - get(k)
		total += minf(gives, missing) * missing / 100.0 - maxf(gives - missing, 0.0) * 0.3
	return total


## Health gained or lost each second.
func health_rate() -> float:
	if food <= 0.0 or water <= 0.0:
		return (-0.3 if food <= 0.0 else 0.0) - (0.5 if water <= 0.0 else 0.0)
	return 0.25 if food > 50.0 and water > 50.0 else 0.0


func speed_mult() -> float:
	return 0.85 if minf(food, minf(water, rest)) < 10.0 else 1.0


func stamina_mult() -> float:
	return lerpf(0.4, 1.0, clampf(rest / 50.0, 0.0, 1.0))
