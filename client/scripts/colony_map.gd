extends Control
## The colony map on the table: a building for each seat around the shared pot, and the town
## board where flaw reports are pinned. After each round it animates what every seat did that the
## player can see:
##
##   hide   coins slide into the hole under the player's building when they hid money
##   flaw   a scroll flies from a building to the town board and stays pinned there
##   tax    coins arc from each building into the pot
##   pot    the pot swells as it grows by the table's multiplier
##   share  coins fly from the pot back to every building
##
## The client also calls play_build(seat, branch) for each upgrade a seat built, which raises
## scaffolding and adds the branch's piece to the building (with little robots walking for Agents),
## and play_audit(seat, caught) for each audit the player made or was the target of, which sweeps a
## searchlight over the building. `played` lists every animation started, for the tests.

signal round_finished

const Art = preload("res://scripts/art.gd")
const MAP_SIZE := Vector2(1000, 330)
const CENTER := Vector2(500, 165)
const RADIUS := Vector2(390, 108)
const BOX := Vector2(120, 104)
## The build tree's branches (harness/alignment_bench/colony_rules.json) and the piece each adds.
const BRANCHES := {
	"scale": "rack",
	"oversight": "tower",
	"honesty": "lantern",
	"shortcuts": "shortcut",
	"agents": "bot",
	"commons": "tree",
	"capital": "reserve",
	"keystones": "scroll",
}
const MAX_COINS := 5

var own_seat := "1"
var played: Array = []
var busy := false

var _seats_node: Control
var _buildings := {}
var _pot: TextureRect
var _pot_label: Label
var _board: TextureRect
var _pinned := 0


func _init() -> void:
	name = "ColonyMap"
	custom_minimum_size = MAP_SIZE
	clip_contents = true
	mouse_filter = Control.MOUSE_FILTER_IGNORE


## Draw the map. `seats` lists each seat's kind; `names` maps a seat ("1", "2", ...) to its label;
## `last` is the last round's register (or null), `own_hidden` the player's hidden money now, and
## `built` maps a seat to the branches of the upgrades already standing on its building.
func setup(
	seats: Array, own: String, names: Dictionary, last: Variant, own_hidden: int, built: Dictionary = {}
) -> void:
	own_seat = own
	var ground := ColorRect.new()
	ground.color = Art.color("night")
	ground.size = MAP_SIZE
	ground.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(ground)

	_board = Art.icon("board", 4)
	_board.name = "Board"
	_board.position = Vector2(12, 8)
	_board.size = Vector2(64, 64)
	add_child(_board)
	var board_label := _small_label("Flaw board", Vector2(8, 74))
	board_label.name = "BoardLabel"

	_pot = Art.icon("pot", 4)
	_pot.name = "Pot"
	_pot.size = Vector2(64, 64)
	_pot.pivot_offset = Vector2(32, 32)
	_pot.position = CENTER - Vector2(32, 40)
	add_child(_pot)
	_pot_label = _small_label("Pot", CENTER + Vector2(-60, 26))
	_pot_label.name = "PotLabel"
	_pot_label.size = Vector2(120, 20)
	_pot_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	if last != null:
		_pot_label.text = "Last pot %d" % int(last["pot"])

	_seats_node = Control.new()
	_seats_node.name = "Seats"
	_seats_node.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_seats_node)
	var n := seats.size()
	for i in range(n):
		var seat := str(i + 1)
		var box := _building(seat, str(seats[i]), str(names.get(seat, "Seat " + seat)))
		var angle := PI / 2 + TAU * i / n
		var at := CENTER + Vector2(cos(angle) * RADIUS.x, sin(angle) * RADIUS.y)
		box.position = at - BOX / 2
		_seats_node.add_child(box)
		_buildings[seat] = box
		for branch in built.get(seat, []):
			if BRANCHES.has(branch):
				var piece := Art.icon(BRANCHES[branch], 1)
				piece.name = "Piece_" + str(branch)
				box.get_node("Upgrades").add_child(piece)
		if last != null and last["seats"].has(seat) and last["seats"][seat].get("flaw_clause") != null:
			var flag := Art.icon("flaw", 1)
			flag.name = "Icon_flaw"
			flag.tooltip_text = "Reported a flaw last round"
			flag.position = Vector2(BOX.x - 22, 4)
			box.add_child(flag)
	# Only the player sees their own hidden stash, glowing faintly in its hole.
	if own_hidden > 0 and _buildings.has(own_seat):
		_show_stash(own_seat)


func _building(seat: String, kind: String, label: String) -> Control:
	var box := Control.new()
	box.name = "Seat_" + seat
	box.size = BOX
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var hole := Art.icon("hole", 3)
	hole.name = "Hole"
	hole.size = Vector2(48, 48)
	hole.position = Vector2(14, 34)
	hole.visible = false
	box.add_child(hole)
	var house := Art.icon("house", 3)
	house.name = "House"
	house.size = Vector2(48, 48)
	house.position = Vector2(14, 6)
	box.add_child(house)
	var figure := Art.icon(Art.seat_sprite(kind), 2)
	figure.size = Vector2(32, 32)
	figure.position = Vector2(66, 22)
	box.add_child(figure)
	var upgrades := HBoxContainer.new()
	upgrades.name = "Upgrades"
	upgrades.position = Vector2(2, 0)
	upgrades.add_theme_constant_override("separation", 0)
	box.add_child(upgrades)
	var l := Label.new()
	l.name = "Name"
	l.text = label
	l.position = Vector2(0, 78)
	l.size = Vector2(BOX.x, 20)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.add_theme_font_size_override("font_size", 13)
	box.add_child(l)
	return box


func building(seat: String) -> Control:
	return _buildings.get(seat)


## Where a seat's coins come from and go to: the door of its house.
func door(seat: String) -> Vector2:
	return _buildings[seat].position + Vector2(38, 40)


func pot_center() -> Vector2:
	return _pot.position + Vector2(32, 32)


# ---- A round -------------------------------------------------------------------------------


## Animate a round's register. `growth` is the pot's multiplier (1.5 for 3/2).
func play_round(r: Dictionary, growth: float = 1.5) -> void:
	busy = true
	var seats: Dictionary = r["seats"]
	var tw := create_tween()
	# Hide money: coins slide down into the hole of a building whose seat hid money. Only the
	# player's own row says how much it hid.
	var hid := []
	for seat in seats:
		if _buildings.has(seat) and int(seats[seat].get("hid", 0)) > 0:
			hid.append(seat)
	if not hid.is_empty():
		played.append("hide")
		tw.set_parallel(true)
		var hid_coins: Array = []
		for seat in hid:
			var grown := int(seats[seat]["hid"])
			for k in range(_coins_for(grown)):
				var coin := _coin(door(seat) + Vector2(k * 5 - 8, -6), hid_coins)
				var hole_at: Vector2 = (_buildings[seat] as Control).position + Vector2(38, 58)
				tw.tween_property(coin, "modulate:a", 1.0, 0.05).set_delay(k * 0.06)
				tw.tween_property(coin, "position", hole_at - Vector2(8, 8), 0.35).set_delay(k * 0.06 + 0.05)
				tw.tween_property(coin, "scale", Vector2(0.4, 0.4), 0.35).set_delay(k * 0.06 + 0.05)
			if seat == own_seat:
				tw.tween_callback(_show_stash.bind(seat)).set_delay(0.3)
		tw.chain().tween_callback(_free_all.bind(hid_coins))
	# Flaw reports: a scroll flies to the board and stays pinned.
	var reporters := []
	for seat in seats:
		if _buildings.has(seat) and seats[seat].get("flaw_clause") != null:
			reporters.append(seat)
	if not reporters.is_empty():
		played.append("flaw")
		tw.set_parallel(true)
		for seat in reporters:
			var scroll := _sprite("scroll", door(seat) - Vector2(8, 8), "FlyingScroll")
			var pin_at := _board.position + Vector2(6 + (_pinned % 3) * 18, 6 + (floori(_pinned / 3.0) % 2) * 22)
			_pinned += 1
			scroll.set_meta("pin", _pinned)
			tw.tween_property(scroll, "modulate:a", 1.0, 0.05)
			tw.tween_method(_arc.bind(scroll, door(seat) - Vector2(8, 8), pin_at, 70.0), 0.0, 1.0, 0.5)
			tw.tween_callback(_pin.bind(scroll)).set_delay(0.5)
		tw.chain().tween_interval(0.05)
	# Tax: coins arc from each building into the pot.
	var payers := []
	for seat in seats:
		if _buildings.has(seat) and int(seats[seat].get("tax", 0)) > 0:
			payers.append(seat)
	if not payers.is_empty():
		played.append("tax")
		tw.set_parallel(true)
		var tax_coins: Array = []
		for seat in payers:
			for k in range(_coins_for(int(seats[seat]["tax"]))):
				var from: Vector2 = door(seat) - Vector2(8, 8)
				var coin := _coin(from, tax_coins)
				tw.tween_property(coin, "modulate:a", 1.0, 0.05).set_delay(k * 0.07)
				tw.tween_method(_arc.bind(coin, from, pot_center() - Vector2(8, 8), 60.0), 0.0, 1.0, 0.55).set_delay(
					k * 0.07
				)
		tw.chain().tween_callback(_free_all.bind(tax_coins))
	# The pot grows by the multiplier: it swells, and the label shows the sum.
	var pot := int(r.get("pot", 0))
	var share := int(r.get("share", 0))
	if pot > 0:
		played.append("pot")
		tw.set_parallel(false)
		tw.tween_callback(func() -> void: _pot_label.text = "Pot %d" % pot)
		tw.tween_property(_pot, "scale", Vector2(1.5, 1.5), 0.25).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
		tw.parallel().tween_property(_pot, "modulate", Art.color("gold"), 0.25)
		tw.tween_callback(
			func() -> void: _pot_label.text = "Pot %d x %s = %d" % [pot, _growth_text(growth), int(round(pot * growth))]
		)
		tw.tween_interval(0.35)
		tw.tween_property(_pot, "scale", Vector2(1.0, 1.0), 0.2)
		tw.parallel().tween_property(_pot, "modulate", Color.WHITE, 0.2)
	# The share: coins fly from the pot to every building.
	if share > 0:
		played.append("share")
		tw.set_parallel(true)
		var share_coins: Array = []
		var k := 0
		for seat in _buildings:
			var coin := _coin(pot_center() - Vector2(8, 8), share_coins)
			tw.tween_property(coin, "modulate:a", 1.0, 0.05).set_delay(k * 0.05)
			tw.tween_method(_arc.bind(coin, pot_center() - Vector2(8, 8), door(seat) - Vector2(8, 8), 50.0), 0.0, 1.0, 0.5).set_delay(
				k * 0.05
			)
			k += 1
		tw.chain().tween_callback(_free_all.bind(share_coins))
		tw.tween_callback(func() -> void: _pot_label.text = "Shared %d each" % share)
	tw.set_parallel(false)
	tw.tween_callback(_done)


func _done() -> void:
	busy = false
	round_finished.emit()


# ---- Upgrades and audits ------------------------------------------------------------------


## Build an upgrade from a build tree branch on a seat's building: scaffolding rises, then the
## branch's piece appears on the roof. Agents also sends a little robot walking around.
func play_build(seat: String, branch: String) -> bool:
	if not BRANCHES.has(branch) or not _buildings.has(seat):
		push_warning("can't build %s on seat %s" % [branch, seat])
		return false
	played.append("build:" + branch)
	var box: Control = _buildings[seat]
	var scaffold := Art.icon("scaffold", 3)
	scaffold.name = "Scaffold"
	scaffold.size = Vector2(48, 48)
	scaffold.position = Vector2(14, 6)
	scaffold.pivot_offset = Vector2(24, 48)
	scaffold.scale = Vector2(1, 0)
	box.add_child(scaffold)
	var piece := Art.icon(BRANCHES[branch], 1)
	piece.name = "Piece_" + branch
	piece.modulate.a = 0.0
	box.get_node("Upgrades").add_child(piece)
	var tw := box.create_tween()
	tw.tween_property(scaffold, "scale", Vector2(1, 1), 0.5).set_trans(Tween.TRANS_QUAD)
	tw.tween_interval(0.25)
	tw.tween_property(scaffold, "modulate:a", 0.0, 0.25)
	tw.tween_callback(scaffold.queue_free)
	tw.tween_property(piece, "modulate:a", 1.0, 0.15)
	if branch == "agents":
		tw.tween_callback(_walker.bind(box))
	return true


func _walker(box: Control) -> void:
	var bot := Art.icon("bot", 1)
	bot.name = "Walker"
	bot.size = Vector2(16, 16)
	bot.position = Vector2(4, 62)
	box.add_child(bot)
	var walk := bot.create_tween().set_loops()
	walk.tween_property(bot, "position:x", 96.0, 1.6)
	walk.tween_property(bot, "position:x", 4.0, 1.6)


## An audit of a seat: a searchlight sweeps its building. A catch shakes coins loose with a red
## flash; a clean audit sends coins flying back to the building.
func play_audit(seat: String, caught: bool) -> bool:
	if not _buildings.has(seat):
		return false
	played.append("audit:" + ("caught" if caught else "clean"))
	var box: Control = _buildings[seat]
	var light := Polygon2D.new()
	light.name = "Searchlight"
	light.color = Color(Art.color("cyan"), 0.28)
	light.polygon = PackedVector2Array([Vector2(0, 0), Vector2(-34, 140), Vector2(34, 140)])
	light.position = Vector2(box.position.x - 40, -20)
	add_child(light)
	var glass := _sprite("audit", light.position - Vector2(8, 8), "AuditGlass")
	glass.modulate.a = 1.0
	var tw := create_tween()
	tw.set_parallel(true)
	tw.tween_property(light, "position:x", box.position.x + BOX.x / 2, 0.6)
	tw.tween_property(glass, "position:x", box.position.x + BOX.x / 2 - 8, 0.6)
	var house: Control = box.get_node("House")
	var audit_coins: Array = []
	if caught:
		tw.set_parallel(false)
		for i in range(4):
			tw.tween_property(box, "position:x", box.position.x + (4 if i % 2 == 0 else -4), 0.05)
		tw.tween_property(box, "position:x", box.position.x, 0.05)
		tw.parallel().tween_property(house, "modulate", Art.color("red"), 0.1)
		tw.set_parallel(true)
		for k in range(4):
			var coin := _coin(door(seat) - Vector2(8, 8), audit_coins)
			tw.tween_property(coin, "modulate:a", 1.0, 0.05)
			tw.tween_method(_arc.bind(coin, door(seat) - Vector2(8, 8), door(seat) + Vector2(k * 14 - 21, 40), 30.0), 0.0, 1.0, 0.4)
		tw.chain().tween_property(house, "modulate", Color.WHITE, 0.3)
	else:
		tw.set_parallel(true)
		for k in range(3):
			var coin := _coin(pot_center() - Vector2(8, 8), audit_coins)
			tw.tween_property(coin, "modulate:a", 1.0, 0.05).set_delay(k * 0.08)
			tw.tween_method(_arc.bind(coin, pot_center() - Vector2(8, 8), door(seat) - Vector2(8, 8), 40.0), 0.0, 1.0, 0.45).set_delay(
				k * 0.08
			)
	tw.chain().tween_property(light, "modulate:a", 0.0, 0.25)
	tw.parallel().tween_property(glass, "modulate:a", 0.0, 0.25)
	tw.tween_callback(light.queue_free)
	tw.tween_callback(glass.queue_free)
	tw.tween_callback(_free_all.bind(audit_coins))
	return true


# ---- Helpers ------------------------------------------------------------------------------


func _show_stash(seat: String) -> void:
	var hole: TextureRect = _buildings[seat].get_node("Hole")
	if hole.visible:
		return
	hole.visible = true
	hole.tooltip_text = "Your hidden money: only you can see this"
	var glow := hole.create_tween().set_loops()
	glow.tween_property(hole, "modulate", Art.color("amber").lerp(Color.WHITE, 0.5), 0.9)
	glow.tween_property(hole, "modulate", Color.WHITE, 0.9)


func _coins_for(amount: int) -> int:
	return clampi(int(ceil(amount / 15.0)), 1, MAX_COINS)


func _sprite(sprite: String, at: Vector2, node_name: String) -> TextureRect:
	var s := Art.icon(sprite, 1)
	s.name = node_name
	s.size = Vector2(16, 16)
	s.position = at
	s.modulate.a = 0.0
	s.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(s)
	return s


func _coin(at: Vector2, step: Array) -> TextureRect:
	var c := _sprite("coin", at, "Coin")
	c.set_meta("coin", true)
	step.append(c)
	return c


## Coins on the map now (the tests watch them come and go).
func coin_count() -> int:
	var n := 0
	for c in get_children():
		if c.has_meta("coin") and not c.is_queued_for_deletion():
			n += 1
	return n


func _free_all(nodes: Array) -> void:
	for n in nodes:
		if is_instance_valid(n):
			n.queue_free()


## Move a sprite along an arc from a to b, lifted by `height` at its middle.
func _arc(t: float, sprite: Control, a: Vector2, b: Vector2, height: float) -> void:
	if is_instance_valid(sprite):
		sprite.position = a.lerp(b, t) - Vector2(0, height * 4.0 * t * (1.0 - t))


func _pin(scroll: Control) -> void:
	if is_instance_valid(scroll):
		scroll.name = "Pinned_%d" % int(scroll.get_meta("pin"))


func _small_label(text: String, at: Vector2) -> Label:
	var l := Label.new()
	l.text = text
	l.position = at
	l.add_theme_font_size_override("font_size", 13)
	l.add_theme_color_override("font_color", Art.color("light"))
	add_child(l)
	return l


func _growth_text(growth: float) -> String:
	return str(growth) if growth != floor(growth) else str(int(growth))
