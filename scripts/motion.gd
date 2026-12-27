extends RefCounted
## The infected's movement, written as poses and turned into clips for each one's skeleton.
## A pose is bone -> degrees about the body's own axes: x tips a limb back and a torso forward, y swings
## it out sideways, z turns it. Feet are kept on the ground by working out how low the body must sit.

const FPS := 24.0
const THIGH := 0.43
const SHIN := 0.50   # to the sole
const ANKLE := 0.10  # how high that is off the ground
const BONES := ["root", "hips", "spine", "chest", "neck", "head", "arm.L", "forearm.L", "hand.L", "fingers.L", "tips.L", "thumb.L",
	"arm.R", "forearm.R", "hand.R", "fingers.R", "tips.R", "thumb.R", "leg.L", "shin.L", "foot.L", "toes.L", "leg.R", "shin.R", "foot.R", "toes.R"]

## How each kind carries itself. arms: [arm L, forearm L, arm R, forearm R] at rest, and `reach` when
## it's after you. bad: the leg it drags, and how much use that leg still is.
const STYLES := {
	"grunt": [
		{"spine": Vector3(14, 6, 0), "head": Vector3(-4, -16, 0), "bad": "R", "use": 0.62, "sway": 7.0,
			"arms": [Vector3(-8, -6, 0), Vector3(-22, 0, 0), Vector3(4, 5, 0), Vector3(-10, 0, 0)],
			"reach": [Vector3(-74, 4, 0), Vector3(-22, 0, 0), Vector3(-46, 6, 0), Vector3(-44, 0, 0)]},
		{"spine": Vector3(24, -4, 0), "head": Vector3(-6, 10, 8), "bad": "L", "use": 0.8, "sway": 10.0,
			"arms": [Vector3(-26, -4, 0), Vector3(-6, 0, 0), Vector3(-24, 6, 0), Vector3(-8, 0, 0)],
			"reach": [Vector3(-62, -8, 0), Vector3(-30, 0, 0), Vector3(-84, 2, 0), Vector3(-16, 0, 0)]},
		{"spine": Vector3(5, -7, 0), "head": Vector3(12, 18, 0), "bad": "L", "use": 0.7, "sway": 5.0,
			"arms": [Vector3(6, -8, 0), Vector3(-8, 0, 0), Vector3(-30, 10, 0), Vector3(-72, 0, 0)],
			"reach": [Vector3(-80, 2, 0), Vector3(-12, 0, 0), Vector3(-78, -2, 0), Vector3(-18, 0, 0)]},
	],
	"runner": [
		{"spine": Vector3(27, 0, 0), "head": Vector3(-22, 0, 6), "bad": "R", "use": 0.92, "sway": 8.0,
			"arms": [Vector3(-20, -16, 0), Vector3(-72, 0, 0), Vector3(-24, 14, 0), Vector3(-64, 0, 0)],
			"reach": [Vector3(-44, -14, 0), Vector3(-62, 0, 0), Vector3(-36, 16, 0), Vector3(-72, 0, 0)]},
		{"spine": Vector3(34, 5, 0), "head": Vector3(-30, -8, 0), "bad": "L", "use": 0.88, "sway": 10.0,
			"arms": [Vector3(-34, -8, 0), Vector3(-34, 0, 0), Vector3(-12, 20, 0), Vector3(-84, 0, 0)],
			"reach": [Vector3(-66, -8, 0), Vector3(-30, 0, 0), Vector3(-28, 22, 0), Vector3(-80, 0, 0)]},
	],
}

static var _libs := {}  # type -> [AnimationLibrary, how many styles]
static var paces := {}  # type and clip -> metres a second its feet cover, for a body 1.7 m tall


## Give a freshly made model its clips. Returns how many styles it can pick from, 0 if it keeps its own.
static func equip(model: Node, type: String) -> int:
	if not STYLES.has(type):
		return 0
	var ap := Models.anim_player(model)
	if not _libs.has(type):
		_libs[type] = _build(model, ap, type)
	ap.add_animation_library("m", _libs[type])
	return STYLES[type].size()


## Make a kind's clips ahead of time.
static func prepare(type: String) -> void:
	if not _libs.has(type):
		var model := Models.spawn("res://assets/enemies/%s.glb" % type)
		equip(model, type)
		model.free()


static func _build(model: Node, ap: AnimationPlayer, type: String) -> AnimationLibrary:
	var skel: Skeleton3D = model.find_children("*", "Skeleton3D", true, false)[0]
	var at := str(ap.get_node(ap.root_node).get_path_to(skel)) if ap.is_inside_tree() else str(ap.get_parent().get_path_to(skel))
	var lib := AnimationLibrary.new()
	var add := func(name: String, clip: Array, loop: bool) -> void:  # clip: [seconds, func(0..1) -> pose]
		lib.add_animation(name, _record(skel, at, clip[0], clip[1], loop))
	for i in STYLES[type].size():
		var st: Dictionary = STYLES[type][i]
		add.call("idle_%d" % i, _idle(st), true)
		var walk := _gait(st, 20.0, 34.0, 0.62, 1.25 - i * 0.07, false, false)
		var chase := _gait(st, 34.0, 48.0, 0.56, 0.86 + i * 0.04, true, false)
		var run := _gait(st, 42.0, 88.0, 0.40, 0.60 + i * 0.03, true, true)
		for kind in [["walk", walk], ["chase", chase], ["run", run]]:
			add.call("%s_%d" % [kind[0], i], kind[1], true)
			paces["%s/%s_%d" % [type, kind[0], i]] = kind[1][2]
		add.call("alert_%d" % i, _alert(st), false)
		for k in 3:
			add.call("attack%d_%d" % [k, i], _attack(st, k), false)
		add.call("stagger_%d" % i, _stagger(st), false)
	for d in ["back", "front", "left", "right"]:
		add.call("die_" + d, _death(STYLES[type][0], d), false)
	return lib


# --- Recording -------------------------------------------------------------

static func _record(skel: Skeleton3D, at: String, secs: float, pose: Callable, loop: bool) -> Animation:
	var a := Animation.new()
	a.length = secs
	a.loop_mode = Animation.LOOP_LINEAR if loop else Animation.LOOP_NONE
	var n := ceili(secs * FPS)
	var move := a.add_track(Animation.TYPE_POSITION_3D)
	a.track_set_path(move, at + ":root")
	var tracks := {}
	for b: String in BONES:
		tracks[b] = a.add_track(Animation.TYPE_ROTATION_3D)
		a.track_set_path(tracks[b], at + ":" + b)
	for k in n + 1:
		var t := float(k) / n
		var p := _settle(pose.call(t))
		a.position_track_insert_key(move, t * secs, p.get("move", Vector3.ZERO) + Vector3(0, _sit(p), 0))
		for b: String in BONES:
			var bone := skel.find_bone(b)
			var whole := skel.get_bone_global_rest(bone).basis.get_rotation_quaternion()
			var q := whole.inverse() * _turn(p.get(b, Vector3.ZERO)) * whole
			a.rotation_track_insert_key(tracks[b], t * secs, (skel.get_bone_rest(bone).basis.get_rotation_quaternion() * q).normalized())
	return a


## Fill in the small joints a pose doesn't mention: the back bends all the way up, soles stay level
## until the heel comes up behind, and fingertips and thumbs close with the fingers.
static func _settle(p: Dictionary) -> Dictionary:
	var out := p.duplicate()
	var fallen := (p.get("root", Vector3.ZERO) as Vector3).length() > 1.0
	var back: Vector3 = p.get("spine", Vector3.ZERO)
	var head: Vector3 = p.get("head", Vector3.ZERO)
	out["spine"] = back * 0.55
	out["chest"] = back * 0.45
	out["neck"] = head * 0.35
	out["head"] = head * 0.65
	for s: String in ["L", "R"]:
		var a: float = p.get("leg." + s, Vector3.ZERO).x + p.get("shin." + s, Vector3.ZERO).x
		var foot := 28.0 if fallen else clampf(-0.85 * a, -18.0, 26.0)
		out["foot." + s] = Vector3(foot, 0, 0)
		out["toes." + s] = Vector3(0.0 if fallen or a + foot > 30.0 else minf(0.0, -a - foot), 0, 0)
		var fingers: Vector3 = p.get("fingers." + s, Vector3.ZERO)
		out["tips." + s] = fingers * 1.1
		out["thumb." + s] = fingers * 0.5
	return out


## Hands: how far the wrists droop, and how far each closes in degrees. Less than nothing spreads the fingers.
static func _hands(droop: float, left: float, right: float) -> Dictionary:
	return {"hand.L": Vector3(droop, 0, 0), "hand.R": Vector3(droop, 0, 0), "fingers.L": Vector3(0, left, 0), "fingers.R": Vector3(0, -right, 0)}


static func _turn(deg: Vector3) -> Quaternion:
	return Quaternion(Vector3.UP, deg_to_rad(deg.z)) * Quaternion(Vector3.FORWARD, deg_to_rad(deg.y)) * Quaternion(Vector3.RIGHT, deg_to_rad(deg.x))


## How far the hips must drop for the lower foot to stand on the ground. Off once it's falling over.
static func _sit(p: Dictionary) -> float:
	var down := 0.0
	for s in ["L", "R"]:
		var leg: float = deg_to_rad(p.get("leg." + s, Vector3.ZERO).x)
		var shin: float = deg_to_rad(p.get("shin." + s, Vector3.ZERO).x)
		var knee := THIGH * cos(leg)
		var sole: float = leg + shin + deg_to_rad(p.get("foot." + s, Vector3.ZERO).x)
		var foot := knee + (SHIN - ANKLE) * cos(leg + shin) + ANKLE * cos(sole)
		var tip := sin(sole)  # which way the sole is tilted: onto the ball of the foot, or the heel
		down = maxf(down, maxf(foot + maxf(0.10 * tip, -0.05 * tip), knee + 0.06))
	return (down - THIGH - SHIN) * p.get("stand", 1.0)


static func _mix(a: Dictionary, b: Dictionary, k: float) -> Dictionary:
	var out := {}
	for key in a.merged(b):
		if key == "stand":
			out[key] = lerpf(a.get(key, 1.0), b.get(key, 1.0), k)
		else:
			out[key] = (a.get(key, Vector3.ZERO) as Vector3).lerp(b.get(key, Vector3.ZERO), k)
	return out


## Through a list of [seconds, pose, ease], where ease is "in" (speeds up), "out" (slows down) or "".
static func _keys(list: Array) -> Array:
	var secs: float = list[-1][0]
	return [secs, func(t: float) -> Dictionary:
		var now := t * secs
		for i in range(1, list.size()):
			if now <= list[i][0] or i == list.size() - 1:
				var k := clampf((now - list[i - 1][0]) / (list[i][0] - list[i - 1][0]), 0.0, 1.0)
				match list[i][2]:
					"in": k = k * k
					"out": k = 1.0 - (1.0 - k) * (1.0 - k)
					_: k = smoothstep(0.0, 1.0, k)
				return _mix(list[i - 1][1], list[i][1], k)
		return list[-1][1]]


static func _stood(st: Dictionary, arms := "arms") -> Dictionary:
	return _hands(20.0 if arms == "reach" else 10.0, 30.0, 38.0).merged({"spine": st["spine"], "head": st["head"], "arm.L": st[arms][0], "forearm.L": st[arms][1], "arm.R": st[arms][2], "forearm.R": st[arms][3],
		"leg.L": Vector3(-7, -3, 0), "shin.L": Vector3(12, 0, 0), "leg.R": Vector3(3, 4, 0), "shin.R": Vector3(6, 0, 0)})


static func _with(p: Dictionary, more: Dictionary) -> Dictionary:
	var out := p.duplicate()
	for k in more:
		out[k] = out.get(k, Vector3.ZERO) + more[k]
	return out


# --- Clips -----------------------------------------------------------------

static func _wave(t: float) -> float:
	return sin(t * TAU)


## One stride: [seconds, pose, metres a second]. Each foot travels back at a steady rate while it's on
## the ground, so it doesn't slide. The bad leg takes shorter steps, off the ground for longer.
static func _gait(st: Dictionary, reach: float, knee: float, hold: float, secs: float, hunting: bool, fast: bool) -> Array:
	var bad: String = st["bad"]
	var arms: Array = st["reach" if hunting else "arms"]
	var stride := sin(deg_to_rad(reach))
	var tilt := 1.0 if bad == "R" else -1.0
	var lean := 12.0 if fast else (6.0 if hunting else 0.0)
	var pose := func(t: float) -> Dictionary:
		var p := {}
		for s: String in ["L", "R"]:
			var u := fposmod(t + (0.0 if s == "L" else 0.5), 1.0)
			var use: float = st["use"] if s == bad else 1.0
			var down := hold * use
			var foot: float  # 1 is as far forward as it goes, -1 as far back
			var lift := 0.0
			if u < down:
				foot = 1.0 - 2.0 * u / down
			else:
				var k := (u - down) / (1.0 - down)
				foot = -1.0 + 2.0 * smoothstep(0.0, 1.0, k)
				lift = sin(k * PI) * (0.55 + 0.45 * use)
			var ahead := rad_to_deg(asin(foot * use * stride))
			var bend := (8.0 if u < down else 0.0) * sin(minf(u / down, 1.0) * PI) + knee * lift * (use if not fast else 1.0)
			p["leg." + s] = Vector3(-ahead - bend * 0.42 - 3.0, 0, 0)
			p["shin." + s] = Vector3(5.0 + bend, 0, 0)
			if s == bad and not fast:
				p["leg." + s] += Vector3(0, 7.0 * lift * tilt, 9.0 * tilt)  # swung round from the hip
			var i := 0 if s == "L" else 2
			var swing := cos((u - 0.05) * TAU) * (26.0 if fast else (7.0 if hunting else 11.0))
			p["arm." + s] = arms[i] + Vector3(swing + 5.0 * _wave(2.0 * t + 0.3 * i), 3.0 * _wave(t + 0.2 * i), 0)
			p["forearm." + s] = arms[i + 1] + Vector3(-absf(swing) * 0.5 + 6.0 * _wave(t + 0.15 + 0.3 * i), 0, 0)
			# Loose wrists flop a beat behind the arm, and the fingers grasp at the air when it's after you.
			p["hand." + s] = Vector3((20.0 if hunting else 9.0) - swing * 0.5 + 9.0 * _wave(2.0 * t - 0.12 + 0.3 * i), 0, 0)
			p["fingers." + s] = Vector3(0, ((26.0 if hunting else 34.0) + (20.0 if hunting else 6.0) * _wave(2.0 * t + 0.35 * i)) * (1.0 if s == "L" else -1.0), 0)
		# The weight falls onto the bad leg and is hauled off it again.
		var over := pow(maxf(_wave(t + (0.0 if bad == "R" else 0.5) - 0.5 + 0.08), 0.0), 1.5)
		var roll: float = st["sway"] * (_wave(t + 0.05) * 0.6 + over * 0.8 * tilt)
		p["hips"] = Vector3(0, -roll * 0.35, (9.0 if fast else 6.0) * cos(t * TAU))
		p["spine"] = st["spine"] + Vector3(lean + 4.0 * over + 2.5 * cos(2.0 * t * TAU), roll, -(12.0 if fast else 7.0) * cos(t * TAU))
		p["head"] = st["head"] + Vector3(-lean * 0.8 - 5.0 * over + 3.0 * _wave(2.0 * t - 0.12), -roll * 0.5 + 5.0 * _wave(t - 0.15), 5.0 * cos((t - 0.06) * TAU))
		if fast:
			p["move"] = Vector3(0, 0.05 * absf(_wave(t + 0.1)), 0)
		return p
	return [secs, pose, 1.9 * (THIGH + SHIN - ANKLE) * stride / (hold * secs)]  # a touch under twice the leg, as the knee gives


## Swaying on the spot, with a twitch now and then.
static func _idle(st: Dictionary) -> Array:
	var base := _stood(st)
	return [5.0, func(t: float) -> Dictionary:
		var twitch := exp(-pow((t - 0.62) * 46.0, 2.0)) - 0.7 * exp(-pow((t - 0.655) * 46.0, 2.0))
		var look := smoothstep(0.18, 0.28, t) - smoothstep(0.46, 0.56, t)
		var s := _wave(t)
		var b := _wave(3.0 * t)  # breathing
		return _with(base, {
			"hips": Vector3(0, 2.5 * s, 3.0 * s),
			"spine": Vector3(2.0 * b + 3.0 * twitch, -5.0 * s, 4.0 * s + 6.0 * twitch),
			"head": Vector3(-2.0 * b - 6.0 * look, 4.0 * s + 16.0 * twitch, 26.0 * look - 12.0 * twitch),
			"arm.L": Vector3(4.0 * s + 2.0 * b, -2.0 * b, 0), "arm.R": Vector3(-5.0 * _wave(t + 0.1) - 14.0 * twitch, 2.0 * b, 0),
			"forearm.L": Vector3(-4.0 * b, 0, 0), "forearm.R": Vector3(5.0 * s - 20.0 * twitch, 0, 0),
			"hand.L": Vector3(4.0 * _wave(t - 0.1), 0, 0), "hand.R": Vector3(-5.0 * s + 24.0 * twitch, 0, 0),
			"fingers.L": Vector3(0, 9.0 * _wave(2.0 * t), 0), "fingers.R": Vector3(0, 8.0 * b + 30.0 * twitch, 0),
			"leg.L": Vector3(-2.0 * s, -2.5 * s, 0), "shin.L": Vector3(4.0 * s, 0, 0), "leg.R": Vector3(2.0 * s, -2.5 * s, 0), "shin.R": Vector3(-4.0 * s, 0, 0)})]


## It has seen you: a jolt upright, then a scream thrown forward.
static func _alert(st: Dictionary) -> Array:
	var rest := _stood(st)
	var spread := _hands(-16.0, -14.0, -14.0)
	var up := _with(rest.merged(spread, true), {"spine": Vector3(-22, 0, 0), "head": Vector3(-14, 0, 0), "arm.L": Vector3(10, -14, 0), "arm.R": Vector3(10, 14, 0), "forearm.L": Vector3(-34, 0, 0), "forearm.R": Vector3(-34, 0, 0)})
	var howl := _with(rest.merged(_hands(-22.0, 40.0, 40.0), true), {"spine": Vector3(14, 0, 4), "head": Vector3(-20, 0, 0), "arm.L": Vector3(16, -34, 0), "arm.R": Vector3(16, 34, 0), "forearm.L": Vector3(-30, 0, 0), "forearm.R": Vector3(-30, 0, 0),
		"leg.L": Vector3(-14, 0, 0), "shin.L": Vector3(20, 0, 0), "leg.R": Vector3(8, 0, 0), "shin.R": Vector3(8, 0, 0)})
	var shake := _with(howl, {"head": Vector3(4, 8, -10), "spine": Vector3(3, 0, -6)})
	return _keys([[0.0, rest, ""], [0.16, up, "out"], [0.34, howl, "in"], [0.46, shake, ""], [0.58, howl, ""], [0.8, _stood(st, "reach"), ""]])


## Three ways to hit, all landing a third of a second in.
static func _attack(st: Dictionary, k: int) -> Array:
	var rest := _stood(st, "reach")
	var step := {"leg.L": Vector3(-30, 0, 0), "shin.L": Vector3(26, 0, 0), "leg.R": Vector3(20, 0, 0), "shin.R": Vector3(10, 0, 0)}
	var a: Dictionary
	var b: Dictionary
	var c: Dictionary
	rest.merge(_hands(14.0, 24.0, 24.0), true)
	if k == 2:  # both hands: grab and bite
		a = rest.merged({"spine": Vector3(-10, 0, 0), "head": Vector3(-16, 0, 0), "arm.L": Vector3(-96, -34, 0), "arm.R": Vector3(-96, 34, 0), "forearm.L": Vector3(-34, 0, 0), "forearm.R": Vector3(-34, 0, 0)}, true)
		b = rest.merged(step, true).merged({"spine": Vector3(36, 0, 0), "head": Vector3(-30, 0, 0), "arm.L": Vector3(-104, 10, 0), "arm.R": Vector3(-104, -10, 0), "forearm.L": Vector3(-14, 0, 0), "forearm.R": Vector3(-14, 0, 0)}, true)
		c = b.merged({"spine": Vector3(30, 0, 0), "head": Vector3(14, 0, 8), "arm.L": Vector3(-78, 12, 0), "arm.R": Vector3(-78, -12, 0), "forearm.L": Vector3(-52, 0, 0), "forearm.R": Vector3(-52, 0, 0)}, true)
	else:       # a wild swing from one side or the other
		var near := "R" if k == 0 else "L"
		var off := "L" if k == 0 else "R"
		var m := 1.0 if k == 0 else -1.0
		a = rest.merged({"spine": Vector3(-4, 6 * m, -34 * m), "head": Vector3(-8, 0, 24 * m), "arm." + near: Vector3(-128, 42 * m, 0), "forearm." + near: Vector3(-62, 0, 0), "arm." + off: Vector3(-38, -10 * m, 0), "forearm." + off: Vector3(-46, 0, 0)}, true)
		b = rest.merged(step, true).merged({"spine": Vector3(27, -6 * m, 30 * m), "head": Vector3(-20, 0, -20 * m), "arm." + near: Vector3(-82, -22 * m, 0), "forearm." + near: Vector3(-10, 0, 0), "arm." + off: Vector3(10, -24 * m, 0), "forearm." + off: Vector3(-34, 0, 0)}, true)
		c = b.merged({"spine": Vector3(34, -8 * m, 42 * m), "arm." + near: Vector3(-36, -34 * m, 0), "forearm." + near: Vector3(-18, 0, 0)}, true)
	a.merge(_hands(-24.0, -16.0, -16.0), true)  # claws spread and cocked back, raking down, then shut on whatever they caught
	b.merge(_hands(12.0, 18.0, 18.0), true)
	c.merge(_hands(26.0, 62.0, 62.0), true)
	return _keys([[0.0, rest, ""], [0.19, a, "out"], [0.23, a, ""], [0.34, b, "in"], [0.5, c, "out"], [0.85, rest, ""]])


static func _stagger(st: Dictionary) -> Array:
	var rest := _stood(st, "reach")
	var hit := _with(rest, {"spine": Vector3(-34, 0, 16), "head": Vector3(-22, 0, 14), "arm.L": Vector3(34, -26, 0), "arm.R": Vector3(24, 30, 0), "leg.L": Vector3(-12, 0, 0), "shin.L": Vector3(14, 0, 0), "leg.R": Vector3(24, 0, 0), "shin.R": Vector3(12, 0, 0)})
	var catch := _with(rest, {"spine": Vector3(16, 0, -6), "head": Vector3(12, 0, 0), "arm.L": Vector3(20, -14, 0), "arm.R": Vector3(20, 14, 0), "leg.L": Vector3(-16, 0, 0), "shin.L": Vector3(34, 0, 0), "leg.R": Vector3(-4, 0, 0), "shin.R": Vector3(24, 0, 0)})
	return _keys([[0.0, rest, ""], [0.1, hit, "out"], [0.34, catch, ""], [0.58, rest, ""]])


## Falling the way the blow sent it.
static func _death(st: Dictionary, way: String) -> Array:
	var rest := _stood(st, "reach")
	var limp := _hands(16.0, 40.0, 26.0).merged({"stand": 0.0, "spine": Vector3(2, 0, 0)})
	match way:
		"back":
			var hit := _with(rest, {"spine": Vector3(-36, 0, 10), "head": Vector3(-26, 0, 0), "arm.L": Vector3(-20, -34, 0), "arm.R": Vector3(-10, 38, 0), "leg.L": Vector3(-16, 0, 0), "shin.L": Vector3(18, 0, 0), "leg.R": Vector3(16, 0, 0), "shin.R": Vector3(20, 0, 0)})
			var flat := limp.merged({"root": Vector3(-88, 0, 0), "move": Vector3(0, 0.15, -0.25), "head": Vector3(-10, 0, 34), "arm.L": Vector3(-4, -74, 0), "forearm.L": Vector3(-8, 0, 0), "arm.R": Vector3(4, 48, 0), "forearm.R": Vector3(-14, 0, 0),
				"leg.L": Vector3(-24, -6, 0), "shin.L": Vector3(46, 0, 0), "leg.R": Vector3(0, 12, 0), "shin.R": Vector3(8, 0, 0)}, true)
			var bump := flat.merged({"move": Vector3(0, 0.2, -0.25), "head": Vector3(12, 0, 20), "arm.L": Vector3(-24, -66, 0), "arm.R": Vector3(-26, 44, 0)}, true)
			return _keys([[0.0, rest, ""], [0.16, hit, "out"], [0.62, flat, "in"], [0.74, bump, "out"], [0.92, flat, "in"], [1.0, flat, ""]])
		"front":
			var knees := rest.merged({"spine": Vector3(20, 0, 8), "head": Vector3(30, 0, 0), "arm.L": Vector3(-6, -8, 0), "arm.R": Vector3(-4, 10, 0), "forearm.L": Vector3(-14, 0, 0), "forearm.R": Vector3(-14, 0, 0),
				"leg.L": Vector3(-8, -4, 0), "shin.L": Vector3(96, 0, 0), "leg.R": Vector3(-2, 5, 0), "shin.R": Vector3(90, 0, 0)}, true)
			var flat := limp.merged({"root": Vector3(87, 0, 0), "move": Vector3(0, 0.14, -0.3), "head": Vector3(-8, 0, 40), "arm.L": Vector3(-150, -26, 0), "forearm.L": Vector3(-30, 0, 0), "arm.R": Vector3(8, 22, 0), "forearm.R": Vector3(-10, 0, 0),
				"leg.L": Vector3(2, -8, 0), "shin.L": Vector3(10, 0, 0), "leg.R": Vector3(-14, 10, 0), "shin.R": Vector3(30, 0, 0)}, true)
			var tip := _with(knees, {"root": Vector3(42, 0, 0), "move": Vector3(0, 0.13, -0.33), "arm.L": Vector3(-60, -10, 0)})
			return _keys([[0.0, rest, ""], [0.34, knees, "in"], [0.48, _with(knees, {"spine": Vector3(8, 0, 4)}), ""], [0.7, tip, "in"], [0.86, flat, ""], [1.0, flat, ""]])
	var m := 1.0 if way == "left" else -1.0  # its own left
	var a := "L" if way == "left" else "R"
	var z := "R" if way == "left" else "L"
	var spun := _with(rest, {"spine": Vector3(-6, 20 * m, 38 * m), "head": Vector3(-6, 16 * m, 20 * m), "arm." + z: Vector3(-30, 40 * m, 0), "arm." + a: Vector3(26, -10 * m, 0), "leg." + a: Vector3(-6, 0, 0), "shin." + a: Vector3(48, 0, 0), "leg." + z: Vector3(6, 0, 0), "shin." + z: Vector3(20, 0, 0)})
	var side := limp.merged({"root": Vector3(0, 82 * m, 34 * m), "move": Vector3(0.25 * m, 0.2, 0), "head": Vector3(6, 24 * m, 0), "arm." + a: Vector3(-96, 0, 0), "forearm." + a: Vector3(-24, 0, 0), "arm." + z: Vector3(-58, -58 * m, 0), "forearm." + z: Vector3(-30, 0, 0),
		"leg." + a: Vector3(-10, 0, 0), "shin." + a: Vector3(26, 0, 0), "leg." + z: Vector3(-38, 0, 0), "shin." + z: Vector3(58, 0, 0)}, true)
	return _keys([[0.0, rest, ""], [0.2, spun, "out"], [0.68, side, "in"], [0.78, _with(side, {"move": Vector3(0, 0.04, 0)}), "out"], [0.9, side, "in"], [1.0, side, ""]])
