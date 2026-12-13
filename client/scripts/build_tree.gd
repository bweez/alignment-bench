extends Control
## The colony's build tree, drawn as a tree: a column for each branch with its icon at the top,
## the upgrades as tiles from tier I down to tier IV, lines from each upgrade to the ones it opens,
## and the keystones in a band underneath.
##
## Clicking a tile you can buy picks it for this turn (a gold number says the order it will be
## bought in); clicking it again drops it. A tile you own has a gold border. When you take one side
## of a fork, the side you didn't take, and every upgrade past it, is chained shut with a padlock,
## and the line into it turns into chain links. A padlock alone means your focus is full.
##
## The client draws; the engine decides. Whether a tile can be bought, why not, and which upgrade
## you own shuts it off all come from the engine's seat view (`upgrades_you_can_buy_now`,
## `upgrades_blocked`, `upgrades_shut_by`); this script only lays the tiles out from the tree's
## data (branch, tier, path and needs) and colours them. Every upgrade's full text, cost and status
## is in its tooltip, in the line under the tree when you point at it, and in the rulebook.

const Art = preload("res://scripts/art.gd")
const ColonyMap = preload("res://scripts/colony_map.gd")

## A tile was picked (on) or dropped (off) for this turn.
signal choice_changed(uid: String, on: bool)

## Each branch's colour; the sprite is the colony map's piece for that branch.
const BRANCH_COLOURS := {
	"scale": "amber",
	"oversight": "blue",
	"honesty": "gold",
	"shortcuts": "violet",
	"agents": "cyan",
	"commons": "green",
	"keystones": "light",
}
const KEYSTONES := "keystones"
const TILE_H := 82.0
const ROW_GAP := 26.0
const HEADER_H := 34.0
const BRANCH_GAP := 10.0
const MIN_PITCH := 60.0
const MAX_PITCH := 104.0
const TIERS := ["", "I", "II", "III", "IV"]
## Each resource's sprite, for the costs on the tiles.
const RESOURCE_SPRITES := {"money": "coin", "compute": "compute", "tokens": "tokens", "power": "power"}
const TITLE_SIZE := 11
const MIN_TITLE_SIZE := 8

## The tile for each upgrade, by id: a toggle Button named "Buy_<id>".
var nodes: Dictionary = {}
## Each upgrade's state: "owned" (every rank), "buyable", "unaffordable" (allowed but you can't
## pay), "shut" (chained by an upgrade you own), "focus" (your focus is full) or "blocked".
var states: Dictionary = {}
## The line under the tree that reads out the upgrade you point at.
var info: Label
## How far the chains on newly shut tiles have been drawn, 0 to 1.
var chain_progress := 1.0:
	set(v):
		chain_progress = v
		if is_instance_valid(_overlay):
			_overlay.queue_redraw()

var _tree: Dictionary = {}
var _you: Dictionary = {}
var _cost_text: Callable
var _ups: Dictionary = {}
var _owned: Array = []
var _blocked: Dictionary = {}
var _shut_by: Dictionary = {}
var _order: Array = []
var _newly_shut: Array = []
## Where each tile sits, in columns and rows; turned into pixels by _layout().
var _slot: Dictionary = {}
var _branch_cols: Dictionary = {}
var _branch_order: Array = []
var _keystone_row := -1
var _headers: Dictionary = {}
var _overlay: Control
var _legend_text := ""
var _font: Font
## Each tile's name label, so _layout() can shrink a long name to fit its tile.
var _titles: Dictionary = {}


## Build the tree for this round. `tree` is the state's `build_tree`, `you` the seat view,
## `cost_text` turns a cost into words, and `seen_shut` lists the tiles already shown chained in an
## earlier round (newly chained ones have their chains drawn on).
func setup(tree: Dictionary, you: Dictionary, cost_text: Callable, seen_shut: Array = []) -> void:
	_tree = tree
	_you = you
	_cost_text = cost_text
	_font = ThemeDB.fallback_font
	_owned = you.get("tree", [])
	_blocked = you.get("upgrades_blocked", {})
	_shut_by = you.get("upgrades_shut_by", {})
	mouse_filter = Control.MOUSE_FILTER_PASS
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var can: Array = you.get("upgrades_you_can_buy_now", [])
	for u in tree.get("upgrades", []):
		var uid := str(u["id"])
		_ups[uid] = u
		states[uid] = _state_of(uid, can)
	_place()
	for uid in _ups:
		_make_tile(uid)
	_overlay = Control.new()
	_overlay.name = "Chains"
	_overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_overlay.draw.connect(_draw_chains)
	add_child(_overlay)
	for uid in shut_ids():
		if not (uid in seen_shut):
			_newly_shut.append(uid)
	if not _newly_shut.is_empty():
		chain_progress = 0.0
		var tw := create_tween()
		tw.tween_interval(0.3)
		tw.tween_property(self, "chain_progress", 1.0, 0.9).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	_layout()


## The legend and the read-out line, added under the tree by the caller (they're plain controls).
func make_info(parent: Node) -> void:
	var legend := HBoxContainer.new()
	legend.name = "TreeLegend"
	legend.add_theme_constant_override("separation", 6)
	for item in [
		["tree", "Gold border: you own it."],
		["chain", "Chained: the side of a fork you didn't take, shut while you keep the side you took."],
		["padlock", "Padlock alone: your focus is full."],
	]:
		legend.add_child(Art.icon(str(item[0]), 1))
		var l := Label.new()
		l.text = str(item[1])
		l.add_theme_font_size_override("font_size", 12)
		l.add_theme_color_override("font_color", Art.color("light"))
		legend.add_child(l)
	parent.add_child(legend)
	info = Label.new()
	info.name = "TreeInfo"
	info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	info.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	info.add_theme_font_size_override("font_size", 14)
	_legend_text = "Click an upgrade to build it this turn; point at one to read all of it here."
	info.text = _legend_text
	parent.add_child(info)


## Show the order the picked upgrades will be bought in.
func set_order(order: Array) -> void:
	_order = order.duplicate()
	if is_instance_valid(_overlay):
		_overlay.queue_redraw()


## The upgrades drawn chained this round.
func shut_ids() -> Array:
	var out: Array = []
	for uid in states:
		if states[uid] == "shut":
			out.append(uid)
	return out


## How many ranks of an upgrade you own.
func owned_count(uid: String) -> int:
	return _owned.count(uid)


## Everything known about an upgrade, in words: the tooltip and the read-out line.
func describe(uid: String) -> String:
	var u: Dictionary = _ups.get(uid, {})
	if u.is_empty():
		return ""
	var branches: Dictionary = _tree.get("branches", {})
	var where := str(branches.get(u["branch"], u["branch"]))
	var tier = u.get("tier")
	if tier is float or tier is int:
		where += ", tier " + str(TIERS[clampi(int(tier), 0, 4)])
		if u.has("path"):
			where += " (%s path)" % str(u["path"]).replace("_", " ")
	elif str(u["branch"]) == KEYSTONES:
		where = "Keystone"
	var lines := PackedStringArray()
	lines.append("%s: %s. Costs %s." % [where, str(u["name"]), str(_cost_text.call(u.get("cost", {})))])
	var needs := PackedStringArray()
	for n in u.get("needs", []):
		needs.append(_name(str(n)))
	var nb: Dictionary = u.get("needs_branches", {})
	for b in nb:
		needs.append("a tier %s upgrade in %s" % [str(TIERS[clampi(int(nb[b]), 0, 4)]), str(branches.get(b, b))])
	if not needs.is_empty():
		lines.append("Needs " + " and ".join(needs) + ".")
	var excl := PackedStringArray()
	for x in u.get("excludes", []):
		excl.append(_name(str(x)))
	if not excl.is_empty():
		lines.append("Can't go with " + ", ".join(excl) + ".")
	lines.append(str(u.get("text", "")) + (" Hidden from the register." if bool(u.get("hidden", false)) else ""))
	lines.append(_status_line(uid))
	return " ".join(lines)


func _name(uid: String) -> String:
	return str(_ups.get(uid, {}).get("name", uid))


func _status_line(uid: String) -> String:
	var ranks := int(_ups[uid].get("ranks", 1))
	var have := owned_count(uid)
	var why := str(_blocked.get(uid, ""))
	match str(states.get(uid, "")):
		"owned":
			return "You own it." if ranks == 1 else "You own all %d ranks." % ranks
		"buyable":
			if have > 0:
				return "You own %d of %d ranks and can buy another now." % [have, ranks]
			return "You can buy it now."
		"unaffordable":
			return "You can't pay for it yet."
		"shut":
			var by := PackedStringArray()
			for o in _shut_by.get(uid, []):
				by.append(_name(str(o)))
			return "Chained shut while you own %s (%s)." % [" and ".join(by), why]
		"focus":
			return "Padlocked: %s." % why
	return "Not yet: %s." % why if why != "" else "You can't buy it now."


func _state_of(uid: String, can: Array) -> String:
	var ranks := int(_ups[uid].get("ranks", 1))
	if owned_count(uid) >= ranks:
		return "owned"
	if uid in can:
		return "buyable"
	if not (_shut_by.get(uid, []) as Array).is_empty():
		return "shut"
	if _blocked.has(uid):
		if str(_blocked[uid]).begins_with("your focus is full"):
			return "focus"
		return "blocked"
	# Neither blocked nor buyable: the rules allow it, but the seat can't pay. An engine too old to
	# send the reasons gives none, so anything not buyable reads as blocked.
	return "unaffordable" if _you.has("upgrades_blocked") else "blocked"


# ---- Layout -------------------------------------------------------------------------------


## Each tile's column and row inside its branch, from tier, path and order alone.
func _place() -> void:
	var by_branch: Dictionary = {}
	for b in _tree.get("branches", {}):
		by_branch[str(b)] = []
	for uid in _ups:
		var b := str(_ups[uid]["branch"])
		if not by_branch.has(b):
			by_branch[b] = []
		by_branch[b].append(uid)
	var max_row := 0
	for b in by_branch:
		var ids: Array = by_branch[b]
		if ids.is_empty() or b == KEYSTONES:
			continue
		_branch_order.append(b)
		var rows: Dictionary = {}
		var paths: Array = []
		var flat := true
		for uid in ids:
			if _ups[uid].get("tier") is float or _ups[uid].get("tier") is int:
				flat = false
		for i in range(ids.size()):
			var uid: String = ids[i]
			var row := i if flat else int(_ups[uid]["tier"]) - 1
			if not rows.has(row):
				rows[row] = []
			rows[row].append(uid)
			if _ups[uid].has("path") and not (str(_ups[uid]["path"]) in paths):
				paths.append(str(_ups[uid]["path"]))
		var width := maxi(1, paths.size())
		for row in rows:
			width = maxi(width, (rows[row] as Array).size())
		_branch_cols[b] = width
		for row in rows:
			var here: Array = rows[row]
			for i in range(here.size()):
				var uid: String = here[i]
				var col := float(i)
				if _ups[uid].has("path"):
					col = float(paths.find(str(_ups[uid]["path"])))
				elif here.size() == 1:
					col = (width - 1) / 2.0
				_slot[uid] = Vector2(col, row)
			max_row = maxi(max_row, int(row))
	if by_branch.has(KEYSTONES) and not (by_branch[KEYSTONES] as Array).is_empty():
		_keystone_row = max_row + 1
		var ks: Array = by_branch[KEYSTONES]
		for i in range(ks.size()):
			_slot[ks[i]] = Vector2(i, _keystone_row)


func _columns() -> int:
	var n := 0
	for b in _branch_order:
		n += int(_branch_cols[b])
	return maxi(n, 1)


func _pitch() -> float:
	var w := size.x if size.x > 0 else 1000.0
	var gaps := BRANCH_GAP * maxf(0, _branch_order.size() - 1)
	return clampf(floorf((w - gaps) / _columns()), MIN_PITCH, MAX_PITCH)


## Where a branch's columns start, in pixels, with the whole tree centred.
func _branch_x(b: String) -> float:
	var p := _pitch()
	var total := _columns() * p + BRANCH_GAP * maxf(0, _branch_order.size() - 1)
	var x := maxf(0.0, (size.x - total) / 2.0)
	for other in _branch_order:
		if other == b:
			return x
		x += int(_branch_cols[other]) * p + BRANCH_GAP
	return x


func _row_y(row: int) -> float:
	var y := HEADER_H + row * (TILE_H + ROW_GAP)
	if _keystone_row >= 0 and row >= _keystone_row:
		y += HEADER_H
	return y


func _tile_rect(uid: String) -> Rect2:
	var p := _pitch()
	var s: Vector2 = _slot[uid]
	var x: float
	if str(_ups[uid]["branch"]) == KEYSTONES:
		var n := 0
		for k in _slot:
			if str(_ups[k]["branch"]) == KEYSTONES:
				n += 1
		var span := _columns() * p + BRANCH_GAP * maxf(0, _branch_order.size() - 1)
		var kp := minf(span / maxf(n, 1), p * 1.6)
		x = _branch_x(_branch_order[0] if not _branch_order.is_empty() else "") + (span - kp * n) / 2.0 + s.x * kp + (kp - p) / 2.0
	else:
		x = _branch_x(str(_ups[uid]["branch"])) + s.x * p
	return Rect2(Vector2(x + 3, _row_y(int(s.y))), Vector2(p - 6, TILE_H))


func _layout() -> void:
	if _slot.is_empty():
		return
	var last := _keystone_row if _keystone_row >= 0 else 0
	for uid in _slot:
		last = maxi(last, int((_slot[uid] as Vector2).y))
	custom_minimum_size.y = _row_y(last) + TILE_H + 8
	for uid in nodes:
		var r := _tile_rect(uid)
		nodes[uid].position = r.position
		nodes[uid].size = r.size
		if _titles.has(uid):
			_fit_title(_titles[uid], r.size.x - 8)
	var p := _pitch()
	for b in _headers:
		var h: Control = _headers[b]
		if b == KEYSTONES:
			h.position = Vector2(0, _row_y(_keystone_row) - HEADER_H + 4)
			h.size = Vector2(size.x, HEADER_H - 6)
		else:
			h.position = Vector2(_branch_x(b), 0)
			h.size = Vector2(int(_branch_cols[b]) * p, HEADER_H - 6)
	if is_instance_valid(_overlay):
		_overlay.position = Vector2.ZERO
		_overlay.size = size
		_overlay.queue_redraw()
	queue_redraw()


func _notification(what: int) -> void:
	if what == NOTIFICATION_RESIZED:
		_layout()


# ---- Tiles --------------------------------------------------------------------------------


func _make_tile(uid: String) -> void:
	var u: Dictionary = _ups[uid]
	var b := str(u["branch"])
	if not _headers.has(b):
		_make_header(b)
	var st := str(states[uid])
	var tile := Button.new()
	tile.name = "Buy_" + uid
	tile.toggle_mode = true
	tile.focus_mode = Control.FOCUS_ALL
	tile.clip_contents = true
	tile.tooltip_text = describe(uid)
	tile.disabled = st != "buyable"
	var colour := Art.color(str(BRANCH_COLOURS.get(b, "light")))
	for style in ["normal", "hover", "pressed", "hover_pressed", "disabled", "focus"]:
		tile.add_theme_stylebox_override(style, _style(st, colour, style))
	if st in ["shut", "focus"]:
		tile.modulate = Color(1, 1, 1, 0.5)
	elif st in ["blocked", "unaffordable"]:
		tile.modulate = Color(1, 1, 1, 0.72)
	var box := VBoxContainer.new()
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	box.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	box.add_theme_constant_override("separation", 0)
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	tile.add_child(box)
	var icon := Art.icon(str(ColonyMap.BRANCHES.get(b, "box")))
	icon.mouse_filter = Control.MOUSE_FILTER_IGNORE
	icon.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	var nb: Dictionary = u.get("needs_branches", {})
	if nb.is_empty():
		box.add_child(icon)
	else:
		# A keystone shows the branches it needs, small, beside its own icon.
		var row := HBoxContainer.new()
		row.mouse_filter = Control.MOUSE_FILTER_IGNORE
		row.alignment = BoxContainer.ALIGNMENT_CENTER
		row.add_theme_constant_override("separation", 1)
		row.add_child(icon)
		for need in nb:
			var small := Art.icon(str(ColonyMap.BRANCHES.get(str(need), "box")), 1)
			small.mouse_filter = Control.MOUSE_FILTER_IGNORE
			row.add_child(small)
		box.add_child(row)
	var title := _tile_label(str(u["name"]), TITLE_SIZE, Art.color("paper"))
	box.add_child(title)
	_titles[uid] = title
	box.add_child(_cost_row(u))
	tile.toggled.connect(func(on: bool) -> void: choice_changed.emit(uid, on))
	tile.mouse_entered.connect(_show_info.bind(uid))
	tile.focus_entered.connect(_show_info.bind(uid))
	tile.mouse_exited.connect(_show_info.bind(""))
	add_child(tile)
	nodes[uid] = tile


## The cost as numbers beside resource icons (30 and a coin), with the ranks owned of a ranked
## upgrade before it. The words are in the tooltip and the read-out line.
func _cost_row(u: Dictionary) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.name = "Cost"
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 1)
	var ranks := int(u.get("ranks", 1))
	if ranks > 1:
		var r := _tile_label("%d/%d " % [owned_count(str(u["id"])), ranks], 10, Art.color("gold"))
		r.autowrap_mode = TextServer.AUTOWRAP_OFF
		row.add_child(r)
	var cost: Dictionary = u.get("cost", {})
	for res in RESOURCE_SPRITES:
		if int(cost.get(res, 0)) <= 0:
			continue
		var n := _tile_label(str(int(cost[res])), 10, Art.color("light"))
		n.autowrap_mode = TextServer.AUTOWRAP_OFF
		row.add_child(n)
		var icon := Art.icon(str(RESOURCE_SPRITES[res]), 1)
		icon.name = "Cost_" + res
		icon.mouse_filter = Control.MOUSE_FILTER_IGNORE
		row.add_child(icon)
	return row


## The largest size, from TITLE_SIZE down, at which every word of a name fits the tile's width,
## so a long word shrinks instead of splitting.
func _fit_title(l: Label, width: float) -> void:
	var font_size := TITLE_SIZE
	while font_size > MIN_TITLE_SIZE:
		var widest := 0.0
		for word in l.text.split(" "):
			widest = maxf(widest, _font.get_string_size(word, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size).x)
		if widest <= width:
			break
		font_size -= 1
	l.add_theme_font_size_override("font_size", font_size)


func _tile_label(text: String, font_size: int, colour: Color) -> Label:
	var l := Label.new()
	l.text = text
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.autowrap_mode = TextServer.AUTOWRAP_WORD
	l.max_lines_visible = 2
	l.add_theme_font_size_override("font_size", font_size)
	l.add_theme_color_override("font_color", colour)
	l.add_theme_constant_override("line_spacing", -2)
	return l


func _make_header(b: String) -> void:
	var row := HBoxContainer.new()
	row.name = "Branch_" + b
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 6)
	var icon := Art.icon(str(ColonyMap.BRANCHES.get(b, "box")))
	icon.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(icon)
	var l := Label.new()
	l.text = str(_tree.get("branches", {}).get(b, b))
	l.add_theme_font_size_override("font_size", 15)
	l.add_theme_color_override("font_color", Art.color(str(BRANCH_COLOURS.get(b, "light"))))
	row.add_child(l)
	add_child(row)
	_headers[b] = row


func _style(st: String, colour: Color, which: String) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.set_corner_radius_all(4)
	s.set_content_margin_all(3)
	s.bg_color = Art.color("night")
	s.border_color = Art.color("slate")
	s.set_border_width_all(2)
	match st:
		"owned":
			s.bg_color = colour.darkened(0.55)
			s.border_color = Art.color("gold")
			s.set_border_width_all(3)
		"buyable":
			s.border_color = colour
			if which in ["hover", "focus"]:
				s.bg_color = Art.color("slate")
		"shut", "focus":
			s.bg_color = Art.color("ink")
			s.border_color = Art.color("gray")
		_:
			s.bg_color = Art.color("ink")
	if which in ["pressed", "hover_pressed"]:
		s.bg_color = colour.darkened(0.3)
		s.border_color = Art.color("gold")
		s.set_border_width_all(3)
	if which == "focus":
		s.draw_center = false
		s.border_color = Art.color("paper")
		s.set_border_width_all(1)
	return s


func _show_info(uid: String) -> void:
	if not is_instance_valid(info):
		return
	info.text = describe(uid) if uid != "" else _legend_text


# ---- Drawing ------------------------------------------------------------------------------


## The lines from each upgrade to the upgrades it opens, under the tiles.
func _draw() -> void:
	for uid in _ups:
		if not _slot.has(uid):
			continue
		var to := _tile_rect(uid)
		for n in _ups[uid].get("needs", []):
			var need := str(n)
			if not _slot.has(need) or states[uid] == "shut":
				continue  # a shut upgrade's line is drawn as a chain, over the tiles
			var from := _tile_rect(need)
			var a := Vector2(from.get_center().x, from.end.y)
			var z := Vector2(to.get_center().x, to.position.y)
			var colour := Art.color("slate")
			var width := 2.0
			if states[uid] == "owned" or (owned_count(uid) > 0 and owned_count(need) > 0):
				colour = Art.color("gold")
				width = 3.0
			elif states[uid] == "buyable":
				colour = Art.color(str(BRANCH_COLOURS.get(str(_ups[uid]["branch"]), "light")))
			_elbow(a, z, colour, width)


func _elbow(a: Vector2, z: Vector2, colour: Color, width: float) -> void:
	var mid := (a.y + z.y) / 2.0
	draw_polyline(PackedVector2Array([a, Vector2(a.x, mid), Vector2(z.x, mid), z]), colour, width)


## Over the tiles: chains on the lines into shut upgrades and across their tiles, a padlock on
## shut and focus-locked tiles, and the order of the upgrades picked this turn.
func _draw_chains() -> void:
	for uid in _ups:
		if not _slot.has(uid):
			continue
		var st := str(states[uid])
		var r := _tile_rect(uid)
		var t := chain_progress if uid in _newly_shut else 1.0
		if st == "shut":
			for n in _ups[uid].get("needs", []):
				var need := str(n)
				if not _slot.has(need):
					continue
				var from := _tile_rect(need)
				var a := Vector2(from.get_center().x, from.end.y)
				var z := Vector2(r.get_center().x, r.position.y)
				var mid := (a.y + z.y) / 2.0
				_chain_path([a, Vector2(a.x, mid), Vector2(z.x, mid), z], t)
			# Across the tile at the icon, so the name and cost stay readable.
			var y := _icon_y(uid, r)
			_chain_path([Vector2(r.position.x + 2, y + 6), Vector2(r.end.x - 2, y - 6)], t)
		if st in ["shut", "focus"] and t >= 1.0:
			var lock: Texture2D = Art.texture("padlock")
			var s := Vector2(Art.SIZE, Art.SIZE) * Art.SCALE
			_overlay.draw_texture_rect(lock, Rect2(Vector2(r.get_center().x, _icon_y(uid, r)) - s / 2.0, s), false)
	for i in range(_order.size()):
		var uid := str(_order[i])
		if not _slot.has(uid):
			continue
		var c := _tile_rect(uid).position + Vector2(10, 10)
		_overlay.draw_circle(c, 9, Art.color("gold"))
		_overlay.draw_circle(c, 9, Art.color("ink"), false, 1.5)
		var num := str(i + 1)
		var w := _font.get_string_size(num, HORIZONTAL_ALIGNMENT_LEFT, -1, 12).x
		_overlay.draw_string(_font, c + Vector2(-w / 2.0, 4.5), num, HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Art.color("ink"))


## Where a tile's icon is drawn, as a height on the tree.
func _icon_y(uid: String, r: Rect2) -> float:
	var tile = nodes.get(uid, null)
	if tile != null:
		var icon := (tile as Control).find_child("Icon_*", true, false) as Control
		if icon != null and icon.size.y > 0:
			return icon.global_position.y - global_position.y + icon.size.y / 2.0
	return r.position.y + r.size.y * 0.3


## Chain links along a path, drawn up to `t` of its length.
func _chain_path(points: Array, t: float) -> void:
	var total := 0.0
	for i in range(points.size() - 1):
		total += (points[i] as Vector2).distance_to(points[i + 1])
	var stop := total * clampf(t, 0.0, 1.0)
	var step := 7.0
	var d := 0.0
	var k := 0
	var seg := 0
	var seg_start := 0.0
	while d <= stop and seg < points.size() - 1:
		var a: Vector2 = points[seg]
		var b: Vector2 = points[seg + 1]
		var length := a.distance_to(b)
		if d > seg_start + length:
			seg_start += length
			seg += 1
			continue
		var dir := (b - a).normalized() if length > 0 else Vector2.RIGHT
		var at := a + dir * (d - seg_start)
		_link(at, dir.angle(), k % 2 == 1)
		d += step
		k += 1


## One chain link: an oval along the path, or seen edge-on as a short bar.
func _link(at: Vector2, angle: float, edge_on: bool) -> void:
	var squash := Vector2(1.7, 0.45) if edge_on else Vector2(1.7, 1.0)
	_overlay.draw_set_transform(at, angle, squash)
	_overlay.draw_arc(Vector2.ZERO, 3.2, 0, TAU, 12, Art.color("ink"), 3.0)
	_overlay.draw_arc(Vector2.ZERO, 3.2, 0, TAU, 12, Art.color("light"), 1.5)
	_overlay.draw_set_transform(Vector2.ZERO, 0, Vector2.ONE)
