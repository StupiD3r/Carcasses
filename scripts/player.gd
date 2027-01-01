extends CharacterBody3D
## First-person player: movement, dash, stamina, cleaving swings, interacting, eating.

signal died

const WALK_SPEED := 6.5
const SPRINT_MULT := 1.55
const JUMP_VELOCITY := 8.5
const GRAVITY := 22.0
const MOUSE_SENS := 0.0025
const REACH := 3.4
const CLEAVE_RANGE := 3.6
const CLEAVE_ANGLE := 0.55  # cos of half-angle (~57 degrees each side)
const SWING_TIME := 0.32
const WORLD_LIMIT := 324.0  # from the middle of the map to each side
const DASH_SPEED := 24.0
const DASH_TIME := 0.18
const DASH_COOLDOWN := 1.1
const DASH_STAMINA := 20.0
const SWING_STAMINA := 8.0  # Survival: what a blow in a fight takes out of you
const IFRAMES := 0.35
const BASE_FOV := 80.0
const BOW_CHARGE := 0.55
const Arrow = preload("res://scripts/arrow.gd")
const Gun = preload("res://scripts/gun.gd")
const Grenade = preload("res://scripts/grenade.gd")
const Builder = preload("res://scripts/builder.gd")
const Swing = preload("res://scripts/swing.gd")
## Keys 1 to 4: main weapon, secondary, melee, tools. "tool" is whichever of the axe and pickaxe is out.
const SLOTS := [["gun", "bow"], ["pistol"], ["sword"], ["tool"]]
const WEAPONS := ["gun", "bow", "pistol", "sword", "tool"]  # the order the mouse wheel goes through
const TOOLS := ["axe", "pickaxe"]
const NO_WEAPON := ["No rifle or bow. Find or craft one with TAB.", "No pistol. Find or craft one with TAB.", "", "No axe or pickaxe. Craft one with TAB."]

var cam: Camera3D
var ray: RayCast3D
var hand: Swing

var health := 100.0
var stamina := 100.0
var stamina_delay := 0.0
var tread := 0.0            # metres since your last footstep
var spent := false          # too worn out to put any weight behind this swing
var air_jumps_left := 0
var attack_cd := 0.0
var dash_cd := 0.0
var dash_time := 0.0
var dash_dir := Vector3.ZERO
var dash_hit := {}
var bob_time := 0.0
var invuln := 0.0
var knock := Vector3.ZERO
var move_vel := Vector3.ZERO
var shake := 0.0
var sneaking := false    # Survival: hold Ctrl to be harder to see and make no sound
var crouch := 0.0        # 0 standing, 1 down
var step_noise := 0.0
var dead := false
var ui_open := false  # crafting menu / pause: no look, move or attack
var aim_target = null
var weapon := "sword"   # one of WEAPONS
var tool_out := "axe"    # which tool "tool" means just now
var swing_left := 0.0    # until the blow under way lands
var gun: Gun
var builder: Builder
var grenade_cd := 0.0
var charge := 0.0
var charging := false
const STEP_HEIGHT := 0.6
var step_lift := 0.0  # height just stepped up, still being eased into the view
var step_from := Vector3.ZERO  # where the last physics step began


func _ready() -> void:
	add_to_group("player")
	collision_layer = 2
	collision_mask = 1 | 16  # scenery, and what you build
	floor_max_angle = deg_to_rad(50)  # stairs are steep

	var col := CollisionShape3D.new()
	var cap := CapsuleShape3D.new()
	cap.radius = 0.4
	cap.height = 1.8
	col.shape = cap
	col.position.y = 0.9
	add_child(col)

	cam = Camera3D.new()
	cam.position.y = 1.6
	cam.fov = BASE_FOV
	cam.far = 600
	cam.near = 0.03
	add_child(cam)

	ray = RayCast3D.new()
	ray.target_position = Vector3(0, 0, -REACH)
	ray.collision_mask = 1 | 4 | 8 | 16  # world, enemies, dropped bags, buildings
	ray.add_exception(self)
	cam.add_child(ray)

	# Held item, bottom-right of the view.
	hand = Swing.new()
	cam.add_child(hand)
	gun = Gun.new()
	gun.player = self
	cam.add_child(gun)
	builder = Builder.new()
	builder.player = self
	add_child(builder)
	_refresh_hand()
	Game.inventory_changed.connect(_refresh_hand)

	health = Game.max_health()
	stamina = Game.max_stamina()
	ui_open = true  # until a class is picked


const ITEMS := "res://assets/items/"
var bow_rig := {}  # moving parts of the bow in hand
var hand_key := ""


func _hand_key() -> String:
	if builder.active:
		return "mallet1"
	if weapon == "bow":
		return "bow%d" % Game.tool_tier("bow")
	if weapon == "tool":
		# The right one for what you're looking at, if you have it.
		var wanted := _tool_for(aim_target)
		if wanted != "" and Game.equip.has(wanted):
			tool_out = wanted
		elif not Game.equip.has(tool_out):
			tool_out = _other_tool()
		return "%s%d" % [tool_out, Game.tool_tier(tool_out)]
	return "sword%d" % Game.tool_tier("sword")


## The tool that works on something: "axe", "pickaxe", or "" if it isn't a tree or rock.
func _tool_for(target) -> String:
	if target == null or not is_instance_valid(target) or not target.is_in_group("resource"):
		return ""
	return target.DATA[target.kind]["tool"]


func _other_tool() -> String:
	return "pickaxe" if tool_out == "axe" else "axe"


## Fists count as a melee weapon, so there is always one.
func _has_weapon(w: String) -> bool:
	if w == "tool":
		return TOOLS.any(func(t): return Game.equip.has(t))
	return w == "sword" or Game.equip.has(w)


## Guns only show while they are the chosen weapon and still worn.
func _refresh_gun() -> void:
	if not _has_weapon(weapon):
		weapon = "sword"
	gun.hold(Game.equip.get(weapon) if weapon in ["gun", "pistol"] and not builder.active else null)
	hand.visible = gun.item == null


## Pick up the best weapon you have (when a run starts).
func ready_weapon() -> void:
	for w in ["gun", "pistol", "sword", "bow"]:
		if Game.equip.has(w):
			_set_weapon(w)
			return


## Show whatever `weapon` was set to by a loaded save.
func refresh_weapon() -> void:
	_refresh_hand()


func _refresh_hand(force := true) -> void:
	_refresh_gun()
	var key := _hand_key()
	if key == hand_key and not force:
		return
	if key != hand_key:
		hand.draw()
	hand_key = key
	hand.let_go()
	for c in hand.get_children():
		c.queue_free()
	var tool := key.left(key.length() - 1)
	var tier := int(key.right(1))
	var holder := Node3D.new()
	hand.add_child(holder)
	bow_rig = {}
	if tool == "bow":
		if tier > 0:
			_string_bow(holder, tier)
		return
	var arm := _add_arms(holder, "arm_tool" if tier > 0 else "arm_fist")
	var m: Node3D = null
	if tier > 0:
		m = Models.spawn(ITEMS + "mallet.glb" if tool == "mallet" else "%s%s_%d.glb" % [ITEMS, tool, tier])
		m.rotation.y = 0.45 if tool == "sword" else 0.8  # turned in the fist, so you see its side
		holder.add_child(m)
	hand.grip(holder, arm, m)


func _add_arms(holder: Node3D, file: String) -> Node3D:
	var arms := Models.spawn(ITEMS + file + ".glb")
	holder.add_child(arms)
	gun.tint_sleeves(arms)
	return arms


## Bow in the left hand; the right hand, arrow and string all move with the draw.
func _string_bow(holder: Node3D, tier: int) -> void:
	holder.position = Vector3(-0.36, 0.24, -0.06)
	holder.rotation = Vector3(0, 0, -0.38)
	var bow := Models.spawn("%sbow_%d.glb" % [ITEMS, tier])
	bow.find_child("string", true, false).visible = false  # the straight one is for the icon
	holder.add_child(bow)
	bow_rig = {"hand": hand.Arm.new(_add_arms(holder, "arms_bow").find_child("arm_r", true, false)), "arrow": Models.spawn(ITEMS + "arrow.glb"), "strings": []}
	holder.add_child(bow_rig["arrow"])
	for i in 2:
		var s := MeshInstance3D.new()
		var box := BoxMesh.new()
		box.size = Vector3(0.003, 0.003, 1.0)
		s.mesh = box
		s.material_override = Game.mat(Color(0.62, 0.58, 0.47))
		holder.add_child(s)
		bow_rig["strings"].append(s)
	_pose_bow()


func _pose_bow() -> void:
	if bow_rig.is_empty():
		return
	var nock := Vector3(0, 0, 0.15 + 0.25 * charge)
	var arm: RefCounted = bow_rig["hand"]
	arm.reach(Transform3D(Basis.IDENTITY, nock), arm.shoulder + Vector3(0, 0, 0.25))
	arm.open_hand(clampf(attack_cd * 3.0, 0.0, 0.9), 0.5)  # let go, then hook the string again
	bow_rig["arrow"].position = nock + Vector3(0, 0, -0.35)
	bow_rig["arrow"].visible = attack_cd <= 0.0
	for i in 2:
		var tip := Vector3(0, 0.48 if i == 0 else -0.48, 0.15)
		var along := nock - tip
		bow_rig["strings"][i].transform = Transform3D(Basis.looking_at(along, Vector3.RIGHT).scaled_local(Vector3(1, 1, along.length())), (tip + nock) * 0.5)


func _unhandled_input(event: InputEvent) -> void:
	if dead or ui_open:
		return
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		var sens := MOUSE_SENS * Settings.mouse * cam.fov / BASE_FOV  # slower when zoomed in
		rotation.y -= event.relative.x * sens
		cam.rotation.x = clampf(cam.rotation.x - event.relative.y * sens, -1.5, 1.5)
	elif event is InputEventMouseButton and event.pressed and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED \
			and event.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
		var step := 1 if event.button_index == MOUSE_BUTTON_WHEEL_DOWN else -1
		if builder.active:
			builder.cycle(step)
		else:
			_cycle_weapon(step)
	elif event is InputEventMouseButton and event.pressed and Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		get_viewport().set_input_as_handled()


func _process(delta: float) -> void:
	_smooth_view(delta)
	# Screen shake (unaffected by hitstop so it still reads during the freeze).
	var real_delta := delta / maxf(Engine.time_scale, 0.01)
	shake = move_toward(shake, 0.0, real_delta * 2.5)
	var s := shake * shake
	cam.h_offset = randf_range(-1, 1) * s * 0.35
	cam.v_offset = randf_range(-1, 1) * s * 0.35
	# FOV kick when sprinting or dashing.
	var target_fov := BASE_FOV
	if dash_time > 0.0:
		target_fov = BASE_FOV + 22.0
	elif gun.aiming:
		target_fov = gun.aim_fov()
	elif Input.is_action_pressed("sprint") and Vector2(velocity.x, velocity.z).length() > WALK_SPEED * 1.1:
		target_fov = BASE_FOV + 8.0
	cam.fov = lerpf(cam.fov, target_fov, minf(real_delta * 10.0, 1.0))
	var flat_speed := Vector2(velocity.x, velocity.z).length()
	if is_on_floor() and flat_speed > 1.0:
		bob_time += delta * flat_speed * 1.6
	var bob := Vector3(cos(bob_time) * 0.02, absf(sin(bob_time)) * 0.03, 0) * minf(flat_speed / WALK_SPEED, 1.5)
	hand.pose(delta, bob)
	cam.rotation.z = hand.tilt + gun.tilt
	_pose_bow()


## Physics runs 60 times a second; screens are often faster. Glide the view between the steps.
func _smooth_view(delta: float) -> void:
	step_lift = lerpf(step_lift, 0.0, minf(delta * 14.0, 1.0))
	var gap := step_from - global_position
	if gap.length() > 2.0:
		gap = Vector3.ZERO  # moved somewhere else entirely
	var k := 1.0 - Engine.get_physics_interpolation_fraction()
	crouch = move_toward(crouch, 1.0 if sneaking else 0.0, delta * 5.0)
	cam.position = Vector3(0, 1.6 - 0.6 * smoothstep(0.0, 1.0, crouch) - step_lift, 0) + global_transform.basis.inverse() * gap * k


## Walk up onto a doorstep or any low edge instead of stopping dead against it.
func _step_up(delta: float) -> void:
	var ahead := Vector3(velocity.x, 0, velocity.z)
	if not is_on_floor() or velocity.y > 0.1 or ahead.length() < 0.5:
		return
	var move := ahead * delta + ahead.normalized() * 0.12
	var hit := KinematicCollision3D.new()
	if not test_move(global_transform, move, hit) or hit.get_normal().angle_to(Vector3.UP) <= floor_max_angle:
		return
	# Lowest lift that clears it, so you don't bang your head on a door frame.
	for h: float in [0.15, 0.3, 0.45, STEP_HEIGHT]:
		var up := Vector3(0, h, 0)
		var raised := global_transform.translated(up)
		if test_move(global_transform, up):
			return
		if test_move(raised, move):
			continue
		if test_move(raised.translated(move), -up, hit) and hit.get_normal().angle_to(Vector3.UP) <= floor_max_angle:
			var rise := h + hit.get_travel().y
			if rise > 0.02:
				global_position.y += rise + 0.01
				step_from.y += rise + 0.01
				step_lift += rise
		return


func _physics_process(delta: float) -> void:
	step_from = global_position
	if dead:
		return
	var controls := not ui_open and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
	var in_water := global_position.y < -0.9
	invuln -= delta
	dash_cd -= delta

	# Gravity / swimming.
	if in_water:
		velocity.y = move_toward(velocity.y, -1.0, GRAVITY * 0.3 * delta)
		if controls and Input.is_action_pressed("jump"):
			velocity.y = 3.5
	elif dash_time > 0.0:
		velocity.y = maxf(velocity.y, 0.0)
	elif not is_on_floor():
		velocity.y -= GRAVITY * delta
	else:
		air_jumps_left = Game.air_jumps()

	# Movement.
	var input := Vector2.ZERO
	if controls:
		input = Input.get_vector("move_left", "move_right", "move_forward", "move_back")
	var dir := (transform.basis * Vector3(input.x, 0, input.y)).normalized()
	var speed := WALK_SPEED * Game.speed_mult() * Game.weight_mult()
	if gun.aiming:
		speed *= 0.6
	sneaking = Game.survival() and controls and Input.is_action_pressed("dash")
	if sneaking:
		speed *= 0.45
	var sprinting: bool = controls and not gun.aiming and not sneaking and Input.is_action_pressed("sprint") and input != Vector2.ZERO and stamina > 0.0
	if sprinting:
		speed *= SPRINT_MULT
		stamina = maxf(stamina - 18.0 * delta, 0.0)
		stamina_delay = 0.8
	else:
		stamina_delay -= delta
		if stamina_delay <= 0.0:
			stamina = minf(stamina + 35.0 * delta, Game.max_stamina())
	if in_water:
		speed *= 0.55

	# Dash.
	var dash_key := Input.is_action_just_pressed("dash") or (gun.item == null and not builder.active and Input.is_action_just_pressed("aim"))
	if controls and dash_key and dash_cd <= 0.0 and stamina >= DASH_STAMINA and not Game.survival():
		dash_dir = dir if dir != Vector3.ZERO else -transform.basis.z
		dash_time = DASH_TIME
		dash_cd = dash_cooldown()
		stamina -= DASH_STAMINA
		stamina_delay = 0.8
		invuln = maxf(invuln, DASH_TIME + 0.1)
		dash_hit.clear()
		Fx.burst(global_position + Vector3(0, 0.3, 0), Color(0.9, 0.95, 1.0), 10, 4.0, 0.1)

	knock = knock.move_toward(Vector3.ZERO, 40.0 * delta)
	if dash_time > 0.0:
		dash_time -= delta
		move_vel = dash_dir * DASH_SPEED
		if Game.stacks("swordfish") > 0:
			_dash_strike()
	else:
		var accel := 70.0 if is_on_floor() else 22.0
		if move_vel.length() > speed:  # bleed off dash speed quickly
			accel = 120.0
		move_vel.x = move_toward(move_vel.x, dir.x * speed, accel * delta)
		move_vel.z = move_toward(move_vel.z, dir.z * speed, accel * delta)
	velocity.x = move_vel.x + knock.x
	velocity.z = move_vel.z + knock.z

	if controls and Input.is_action_just_pressed("jump") and not in_water:
		if is_on_floor():
			velocity.y = JUMP_VELOCITY
		elif air_jumps_left > 0:
			air_jumps_left -= 1
			velocity.y = JUMP_VELOCITY * 0.9
			Fx.burst(global_position, Color(1, 1, 1), 8, 3.0, 0.08)

	_step_up(delta)
	var falling := velocity.y if not is_on_floor() else 0.0
	move_and_slide()
	_footsteps(delta, falling, sprinting, in_water)
	step_noise -= delta
	if step_noise <= 0.0 and input != Vector2.ZERO and not sneaking and is_on_floor():
		step_noise = 0.4
		Game.noise(global_position, 14.0 if sprinting else 5.0)

	# Keep the player on the map.
	global_position.x = clampf(global_position.x, -WORLD_LIMIT, WORLD_LIMIT)
	global_position.z = clampf(global_position.z, -WORLD_LIMIT, WORLD_LIMIT)
	if global_position.y < -30.0:
		invuln = 0.0
		take_damage(9999.0)

	# Regen.
	health = minf(health + Game.regen() * delta, Game.max_health())

	# Aim / actions.
	ray.force_raycast_update()
	aim_target = ray.get_collider() if ray.is_colliding() else null
	_refresh_hand(false)
	attack_cd -= delta
	grenade_cd -= delta
	gun.tick(delta, controls)
	if swing_left > 0.0:
		swing_left -= delta
		if swing_left <= 0.0:
			_land_swing()
	if builder.active:
		builder.tick(delta, controls)
	if controls:
		for i in SLOTS.size():
			if Input.is_action_just_pressed("slot_%d" % (i + 1)):
				_pick_slot(i)
		if Input.is_action_just_pressed("build"):
			builder.toggle()
		if Input.is_action_just_pressed("grenade"):
			_throw_grenade()
		if gun.item or builder.active:
			pass  # handled by gun.tick and builder.tick
		elif weapon == "bow":
			_bow_input(delta)
		elif Input.is_action_pressed("attack") and attack_cd <= 0.0:
			_swing()
		if Input.is_action_just_pressed("interact") and not builder.active and aim_target and aim_target.has_method("interact"):
			aim_target.interact(self)
		if Input.is_action_just_pressed("eat"):
			_eat()
		if Input.is_action_just_pressed("ultimate") and not Game.survival():
			_shockwave()


## Your own feet, by what's under them. Sneaking is all but silent.
func _footsteps(delta: float, falling: float, sprinting: bool, in_water: bool) -> void:
	if not is_on_floor():
		return
	if falling < -5.0:
		tread = 0.0
		Fx.sound(_underfoot(in_water), -6.0, 0.8)
		return
	tread += Vector2(velocity.x, velocity.z).length() * delta
	if tread > (2.9 if sprinting else (1.5 if sneaking else 2.3)):
		tread = 0.0
		Fx.sound(_underfoot(in_water), -8.0 if sprinting else (-24.0 if sneaking else -12.0), randf_range(0.92, 1.08))


func _underfoot(in_water: bool) -> String:
	if in_water:
		return "step_water"
	for i in get_slide_collision_count():
		var hit := get_slide_collision(i)
		var under := hit.get_collider() as CollisionObject3D
		if under and hit.get_normal().y > 0.6 and under.collision_layer & 16:
			return "step_wood"
	return "step_sand" if global_position.y < 1.4 else "step_grass"


func _dash_strike() -> void:
	var dmg: float = Game.SWORD_DAMAGE[Game.tool_tier("sword")] * 1.5 * Game.stacks("swordfish") * Game.damage_mult()
	for e in get_tree().get_nodes_in_group("enemy"):
		if not is_instance_valid(e) or e.hp <= 0.0 or dash_hit.has(e.get_instance_id()):
			continue
		if e.global_position.distance_to(global_position) < e.radius + 1.6:
			dash_hit[e.get_instance_id()] = true
			e.take_damage(dmg, dash_dir, false)
			Game.on_enemy_hit(e, dmg)
			Fx.hitstop(0.03)


## A number key. Pressing it again swaps between the two things on it, if you have both.
func _pick_slot(slot: int) -> void:
	var was_building := builder.active
	builder.stop()
	var have: Array = SLOTS[slot].filter(_has_weapon)
	if have.is_empty():
		Game.say(NO_WEAPON[slot], Color(1, 0.6, 0.5))
	elif weapon == "tool" and have[0] == "tool" and not was_building:
		if Game.equip.has(_other_tool()):
			tool_out = _other_tool()
			swing_left = 0.0
			_refresh_hand()
	else:
		var next := 0 if was_building and weapon in have else have.find(weapon) + 1
		_set_weapon(weapon if was_building and weapon in have else have[next % have.size()])


## Mouse wheel: next weapon you actually have. Melee is always there.
func _cycle_weapon(step: int) -> void:
	var i := WEAPONS.find(weapon)
	for n in WEAPONS.size():
		i = wrapi(i + step, 0, WEAPONS.size())
		if _has_weapon(WEAPONS[i]):
			_set_weapon(WEAPONS[i])
			return


func _throw_grenade() -> void:
	if grenade_cd > 0.0:
		return
	if not Game.spend({"grenade": 1}):
		Game.say("No grenades", Color(1, 0.6, 0.5))
		return
	grenade_cd = 0.7
	Fx.sound("pin", -6.0)
	var fwd := -cam.global_transform.basis.z
	var g := Grenade.new()
	g.velocity = fwd * 17.0 + Vector3(0, 3.5, 0) + Vector3(velocity.x, 0, velocity.z) * 0.5
	get_tree().current_scene.add_child(g)
	g.global_position = cam.global_position + fwd * 0.5


func _set_weapon(w: String) -> void:
	if w == weapon:
		return
	weapon = w
	swing_left = 0.0
	charge = 0.0
	charging = false
	_refresh_hand()


func _bow_input(delta: float) -> void:
	var tier := Game.tool_tier("bow")
	if tier == 0:
		if Input.is_action_just_pressed("attack"):
			Game.say("You need a bow. Craft one with TAB.", Color(1, 0.6, 0.5))
		return
	if Input.is_action_pressed("attack") and attack_cd <= 0.0:
		charging = true
		charge = minf(charge + delta * Game.attack_speed_mult() / BOW_CHARGE, 1.0)
	elif charging:
		_fire_arrows(tier)
		charging = false
		charge = 0.0
		attack_cd = 0.12


func _fire_arrows(tier: int) -> void:
	var dmg: float = Game.BOW_DAMAGE[tier] * (0.3 + 0.7 * charge) * Game.damage_mult() * Game.combo_damage_mult()
	Game.noise(global_position, 6.0)
	var spd := 22.0 + 38.0 * charge
	var count := 1 + 2 * Game.stacks("multishot")
	var fwd := -cam.global_transform.basis.z
	var from := cam.global_position + fwd * 0.6 + cam.global_transform.basis.x * 0.15 - cam.global_transform.basis.y * 0.1
	for i in count:
		var spread := (i - (count - 1) * 0.5) * 0.09
		var dir := fwd.rotated(Vector3.UP, spread)
		var a := Arrow.new()
		a.velocity = dir * spd
		a.crit = randf() < Game.crit_chance() + (0.15 if charge >= 1.0 else 0.0)
		a.damage = dmg * (2.0 if a.crit else 1.0)
		a.pierce = Game.stacks("pierce")
		get_tree().current_scene.add_child(a)
		a.global_position = from
		a.look_at(from + dir, Vector3.UP)
	Fx.sound("bow", -6.0, 0.9 + 0.2 * charge)
	if charge >= 1.0:
		Fx.shake(0.15)


func dash_cooldown() -> float:
	return DASH_COOLDOWN * pow(0.8, Game.stacks("fin")) * (1.0 - Game.mod("dash"))


func dash_ready() -> float:
	return clampf(1.0 - dash_cd / dash_cooldown(), 0.0, 1.0)


func get_aim_prompt() -> String:
	if not builder.active and aim_target and is_instance_valid(aim_target) and aim_target.has_method("get_prompt"):
		return aim_target.get_prompt() + ("   [4] %s" % Game.TOOL_NAMES[_tool_for(aim_target)] if _needs_tool_out() else "")
	return ""


## Looking at a tree or rock with the right tool put away.
func _needs_tool_out() -> bool:
	return weapon != "tool" and Game.equip.has(_tool_for(aim_target))


## The mallet's tap while building.
func wave_tool() -> void:
	hand.start("mallet", 0.3)


## Damage of what's in your hands. Tools do for a fight, but not as well as a proper weapon.
func _melee_damage() -> float:
	if weapon == "tool":
		return maxf(Game.SWORD_DAMAGE[Game.tool_tier(tool_out)] * 0.7, Game.SWORD_DAMAGE[0])
	return Game.SWORD_DAMAGE[Game.tool_tier("sword")]


## Chopping and mining, which don't tire you.
func _at_work() -> bool:
	return aim_target and is_instance_valid(aim_target) and aim_target.has_method("harvest")


func _swing() -> void:
	attack_cd = SWING_TIME / Game.attack_speed_mult()
	var was := spent
	spent = Game.survival() and stamina < SWING_STAMINA and not _at_work()
	if spent:
		attack_cd *= 1.7
		if not was:
			Game.say("You're worn out. Back off and catch your breath.", Color(1, 0.75, 0.45))
	swing_left = attack_cd * Swing.LANDS
	Fx.sound("swing", -13.0, randf_range(0.92, 1.08) * (0.8 if spent else 1.0))
	if weapon == "tool":
		hand.start(tool_out, attack_cd)
	else:
		hand.start("sword" if Game.tool_tier("sword") > 0 else "fist", attack_cd)


## The moment the blow reaches what's in front of you.
func _land_swing() -> void:
	# Cleave: hit every enemy in a cone in front of the camera.
	var origin := cam.global_position
	var fwd := -cam.global_transform.basis.z
	var flat_fwd := Vector3(fwd.x, 0, fwd.z).normalized()
	var hit_any := false
	var any_crit := false
	for e in get_tree().get_nodes_in_group("enemy"):
		if not is_instance_valid(e) or e.hp <= 0.0:
			continue
		var center: Vector3 = e.global_position + Vector3(0, e.height * 0.5, 0)
		var to: Vector3 = center - origin
		var reach: float = CLEAVE_RANGE + e.radius
		if to.length() > reach:
			continue
		var flat_to := Vector3(to.x, 0, to.z)
		if flat_to.length() > 0.6 and flat_to.normalized().dot(flat_fwd) < CLEAVE_ANGLE:
			continue
		var dmg: float = _melee_damage() * Game.damage_mult() * Game.combo_damage_mult() * (0.5 if spent else 1.0)
		var crit := randf() < Game.crit_chance()
		if crit:
			dmg *= 2.0
			any_crit = true
		if Game.survival() and e.state != "chase":  # it never saw you coming
			dmg *= 3.0
			any_crit = true
		e.take_damage(dmg, flat_fwd, crit)
		Game.on_enemy_hit(e, dmg)
		heal(Game.lifesteal())
		hit_any = true
	if Game.survival() and (hit_any or not _at_work()):
		stamina = maxf(stamina - SWING_STAMINA, 0.0)
		stamina_delay = 0.8
	if hit_any:
		Game.noise(origin, 8.0)
		Fx.sound("flesh", -6.0, randf_range(0.92, 1.08))
		Fx.hitstop(0.07 if any_crit else 0.04)
		Fx.shake(0.45 if any_crit else 0.25)
		return

	if _at_work():
		hand.bite()
		if _needs_tool_out():
			Game.say("Press 4 for your %s" % Game.TOOL_NAMES[_tool_for(aim_target)].to_lower(), Color(1, 0.85, 0.6))
			return
		aim_target.harvest()
		Fx.burst(ray.get_collision_point(), Color(0.8, 0.7, 0.5), 6, 3.0, 0.08)


func _shockwave() -> void:
	if Game.fury < Game.FURY_MAX:
		Game.say("Fury not ready (%d%%)" % roundi(Game.fury), Color(0.8, 0.7, 1.0))
		return
	Game.fury = 0.0
	var radius := 12.0 + 3.0 * Game.stacks("storm")
	var dmg: float = Game.SWORD_DAMAGE[Game.tool_tier("sword")] * 4.0 * Game.damage_mult() * Game.combo_damage_mult()
	Fx.ring(global_position, radius, Color(0.75, 0.45, 1.0, 0.9))
	Fx.ring(global_position, radius * 0.6, Color(1, 1, 1, 0.8))
	Fx.burst(global_position + Vector3(0, 1, 0), Color(0.8, 0.5, 1.0), 50, 14.0, 0.18)
	Fx.hitstop(0.12)
	Fx.shake(1.0)
	invuln = maxf(invuln, 0.6)
	velocity.y = maxf(velocity.y, 6.0)
	for e in get_tree().get_nodes_in_group("enemy"):
		if not is_instance_valid(e) or e.hp <= 0.0:
			continue
		var away: Vector3 = e.global_position - global_position
		var d := away.length()
		if d > radius:
			continue
		away.y = 0
		var falloff := 1.0 - d / radius * 0.5
		e.take_damage(dmg * falloff, away, false)
		if is_instance_valid(e) and e.hp > 0.0 and not e.is_boss():
			e.launch(away.normalized() * 16.0 + Vector3(0, 9.0, 0))
	Game.say("SHOCKWAVE!", Color(0.85, 0.5, 1.0))


func _eat() -> void:
	# Use the food that best matches the health you're missing.
	var missing: float = Game.max_health() - health
	var best = null
	var best_grid = null
	var best_gap := INF
	for g in Game.grids():
		for it in g.items:
			if Game.survival():  # whatever helps most with hunger and thirst
				var worth: float = Game.needs.worth(it.def().get("eat", {}))
				if worth > 0.0 and -worth < best_gap:
					best = it
					best_grid = g
					best_gap = -worth
				continue
			var amount: float = it.def().get("use", {}).get("heal", 0.0)
			if amount > 0.0 and absf(amount - missing) < best_gap:
				best = it
				best_grid = g
				best_gap = absf(amount - missing)
	if best == null:
		Game.say("Nothing worth eating or drinking now" if Game.survival() else "No food", Color(1, 0.6, 0.5))
	elif Game.use_item(best) and best.n <= 0:
		best_grid.remove(best)
		Game.inventory_changed.emit()


func heal(amount: float) -> void:
	health = minf(health + amount, Game.max_health())


## Health that slowly comes or goes (hunger, rest, bad food), with no flinch.
func wear(amount: float) -> void:
	if dead:
		return
	health = minf(health + amount, Game.max_health())
	if health <= 0.0:
		_die()


func _die() -> void:
	health = 0.0
	dead = true
	Engine.time_scale = 1.0
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	died.emit()


func take_damage(amount: float, from: Vector3 = Vector3.INF) -> void:
	if dead or invuln > 0.0:
		return
	amount *= Game.damage_taken_mult()
	health -= amount
	invuln = IFRAMES
	Fx.sound("flesh", -8.0, 0.85)
	Fx.sound("hurt", -7.0, randf_range(0.95, 1.06))
	Fx.shake(clampf(amount / 25.0, 0.3, 1.0))
	if from != Vector3.INF:
		var away := global_position - from
		away.y = 0
		knock = away.normalized() * clampf(amount * 0.8, 6.0, 25.0)
	if health <= 0.0:
		_die()
