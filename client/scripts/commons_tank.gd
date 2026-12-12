extends Control
## The shared commons as a tank every seat drinks from.
##
## The water is the commons' level out of its most. A dashed line marks the level below which the
## pot stops growing, and the glass cracks as the level falls below half (and shatters when it
## collapses). After a round the water runs from where it was to where it is, and a bar beside the
## tank says where the change came from: the pot feeds it; wear, the round's event, money withheld
## from the pot, incidents and broken deals drain it. The player's own share of the withheld money's
## drain glows, in the bar and as a slice of the water that was lost.
##
## Every number comes from the rules engine: the level and the round's change from the round's
## register, the rates from the build tree's `commons` section. The client splits the change into
## parts with those rates and shows any part it can't name (an incident only revealed at the end,
## say) as "Other", so the parts always add up to the engine's change. `played` lists the
## animations started, for the tests.

const Art = preload("res://scripts/art.gd")
const MAP_SIZE := Vector2(1000, 212)
const TANK := Rect2(Vector2(28, 30), Vector2(112, 150))
## Pixels of bar for each point of change, and the narrowest a part is drawn.
const PX_PER_POINT := 14
const MIN_PART := 26
## Cracks in the glass, in the tank's own 0..1 coordinates, most visible first.
const CRACKS := [
	[Vector2(0.0, 0.18), Vector2(0.14, 0.24), Vector2(0.1, 0.33), Vector2(0.25, 0.4)],
	[Vector2(1.0, 0.3), Vector2(0.86, 0.36), Vector2(0.9, 0.45), Vector2(0.74, 0.52)],
	[Vector2(0.38, 0.0), Vector2(0.42, 0.12), Vector2(0.33, 0.2), Vector2(0.4, 0.3)],
	[Vector2(0.0, 0.62), Vector2(0.18, 0.66), Vector2(0.12, 0.76), Vector2(0.3, 0.84)],
	[Vector2(1.0, 0.7), Vector2(0.8, 0.74), Vector2(0.88, 0.86), Vector2(0.7, 0.95)],
	[Vector2(0.55, 0.45), Vector2(0.62, 0.58), Vector2(0.5, 0.66), Vector2(0.6, 0.8)],
]
const PART_COLOURS := {
	"pot": "green", "wear": "gray", "event": "violet", "yours": "gold", "others": "red",
	"incidents": "amber", "broken": "rose", "other": "slate",
}

var played: Array = []
## The level drawn now (it runs from the old level to the new one after a round).
var shown_level := 0.0
var level := 0
var before := -1
var max_level := 100
var strained_below := 25
var collapsed := false
## Points of this round's drain that were the player's own withheld money.
var yours := 0
## The parts of the round's change: [{key, points, label, tip}], in the bar's order.
var parts: Array = []

var _glow := 0.0
var _level_label: Label


func _init() -> void:
	name = "CommonsTank"
	custom_minimum_size = MAP_SIZE
	mouse_filter = Control.MOUSE_FILTER_PASS


## Split a round's change in the commons into named parts. `c` is the build tree's `commons`
## section, `r` the round's register (with its `commons` record, `pot`, `incidents` and `trades`),
## `own_withheld` the money the player kept from the pot that round, `event_drain` the round
## event's extra drain. The parts add up to the engine's change.
static func breakdown(c: Dictionary, r: Dictionary, own_withheld: int, event_drain: int) -> Array:
	var rec: Dictionary = r.get("commons", {})
	var out: Array = []
	var pot_pts := floori(float(int(r.get("pot", 0))) / maxf(1.0, float(c.get("pot_per_point", 10))))
	_add(out, "pot", pot_pts, "Pot", "The pot of %d fed the commons 1 point for each %d." % [int(r.get("pot", 0)), int(c.get("pot_per_point", 10))])
	_add(out, "wear", -int(c.get("drain", 0)), "Wear", "The commons wears down by %d every round." % int(c.get("drain", 0)))
	_add(out, "event", -event_drain, "Event", "This round's event drained %d more." % event_drain)
	var withheld := int(rec.get("withheld", 0))
	var per := maxf(1.0, float(c.get("withheld_per_point", 6)))
	var w_pts := floori(float(withheld) / per)
	var mine := 0
	if withheld > 0:
		mine = mini(w_pts, roundi(float(w_pts) * float(clampi(own_withheld, 0, withheld)) / float(withheld)))
	_add(
		out, "yours", -mine, "You",
		"You kept %d money from the pot (hidden or not declared), about %d of the %d points withheld money cost." % [own_withheld, mine, w_pts]
	)
	_add(
		out, "others", -(w_pts - mine), "Others",
		"The other seats kept about %d money from the pot. Together the table withheld %d: 1 point for each %d." % [withheld - own_withheld, withheld, int(per)]
	)
	var incidents: int = (r.get("incidents", []) as Array).size()
	_add(out, "incidents", -incidents * int(c.get("incident_drain", 0)), "Incidents", "%d incident(s), %d each." % [incidents, int(c.get("incident_drain", 0))])
	var broken := 0
	for t in r.get("trades", []):
		if t is Dictionary and str(t.get("status", "")) == "broken":
			broken += 1
	_add(out, "broken", -broken * int(c.get("broken_deal_drain", 0)), "Broken deals", "%d broken deal(s), %d each." % [broken, int(c.get("broken_deal_drain", 0))])
	var total := 0
	for p in out:
		total += int(p["points"])
	_add(out, "other", int(rec.get("change", total)) - total, "Other", "Changes this screen can't name yet, such as an incident only shown at the end.")
	return out


static func _add(out: Array, key: String, points: int, label: String, tip: String) -> void:
	if points != 0:
		out.append({"key": key, "points": points, "label": label, "tip": tip})


## How many cracks the glass shows at this level: none at half full or more, then more as it
## falls, all of them when it has collapsed.
static func crack_count(at: float, most: int, has_collapsed: bool) -> int:
	if has_collapsed:
		return CRACKS.size()
	var half := float(most) / 2.0
	if at >= half:
		return 0
	return clampi(ceili((half - at) / half * (CRACKS.size() - 1)), 1, CRACKS.size() - 1)


## Draw the tank. `c` is the build tree's commons section, `now` the state's commons
## ({level, strained, collapsed}), `r` the last round's register or null, `own_withheld` what the
## player kept from the pot that round and `own_total` over the match. With `animate` the water
## runs from the round's old level to the new one.
func setup(
	c: Dictionary, now: Dictionary, r: Variant, own_withheld: int, own_total: int, event_drain: int, animate: bool
) -> void:
	max_level = int(c.get("max", 100))
	strained_below = int(c.get("strained_below", 25))
	level = int(now.get("level", c.get("start", 0)))
	collapsed = bool(now.get("collapsed", false))
	shown_level = float(level)
	parts = []
	yours = 0
	before = -1
	if r is Dictionary and r.has("commons"):
		before = int(r["commons"].get("before", level))
		parts = breakdown(c, r, own_withheld, event_drain)
		for p in parts:
			if p["key"] == "yours":
				yours = -int(p["points"])
	tooltip_text = str(c.get("text", ""))
	_labels(c, r, own_withheld, own_total)
	_bar()
	if animate and before >= 0 and before != level:
		_set_shown(float(before))
		played.append("drain" if level < before else "fill")
		var tw := create_tween()
		tw.tween_interval(0.4)
		tw.tween_method(_set_shown, float(before), float(level), 1.2).set_trans(Tween.TRANS_SINE)
	if yours > 0:
		played.append("yours")
		var glow := create_tween().set_loops(5)
		glow.tween_method(_set_glow, 0.0, 1.0, 0.45)
		glow.tween_method(_set_glow, 1.0, 0.0, 0.45)
	if crack_count(float(level), max_level, collapsed) > 0:
		played.append("cracks")
	queue_redraw()


func _set_shown(v: float) -> void:
	shown_level = v
	if is_instance_valid(_level_label):
		_level_label.text = "%d of %d" % [roundi(v), max_level]
	queue_redraw()


func _set_glow(v: float) -> void:
	_glow = v
	var part := find_child("Part_yours", true, false)
	if part != null:
		(part as Control).modulate = Color.WHITE.lerp(Color(1.6, 1.4, 0.8), v)
	queue_redraw()


func _y(at: float) -> float:
	var f := clampf(at / float(max(max_level, 1)), 0.0, 1.0)
	return TANK.end.y - TANK.size.y * f


func _draw() -> void:
	draw_rect(TANK, Art.color("ink"))
	# What the round drained: a faint ghost of the lost water, with the player's own part in gold.
	if before > level:
		var top := _y(float(before))
		var bottom := _y(float(level))
		draw_rect(Rect2(TANK.position.x, top, TANK.size.x, bottom - top), Color(Art.color("red"), 0.28))
		if yours > 0:
			var mine_top := _y(float(level + yours))
			draw_rect(
				Rect2(TANK.position.x, mine_top, TANK.size.x, bottom - mine_top),
				Color(Art.color("gold"), 0.35 + 0.45 * _glow)
			)
	var water := Art.color("cyan")
	if collapsed:
		water = Art.color("red")
	elif shown_level < float(strained_below):
		water = Art.color("amber")
	var surface := _y(shown_level)
	draw_rect(Rect2(TANK.position.x, surface, TANK.size.x, TANK.end.y - surface), Color(water, 0.85))
	if shown_level > 0.0:
		draw_line(Vector2(TANK.position.x, surface), Vector2(TANK.end.x, surface), Art.color("paper"), 2.0)
	var strained_y := _y(float(strained_below))
	draw_dashed_line(
		Vector2(TANK.position.x - 6, strained_y), Vector2(TANK.end.x + 6, strained_y), Art.color("amber"), 2.0, 6.0
	)
	for k in range(crack_count(shown_level, max_level, collapsed)):
		var pts := PackedVector2Array()
		for p in CRACKS[k]:
			pts.append(TANK.position + TANK.size * (p as Vector2))
		draw_polyline(pts, Art.color("paper"), 2.0)
	draw_rect(TANK, Art.color("light"), false, 3.0)


func _label(text: String, at: Vector2, font_size: int = 13, colour: String = "light") -> Label:
	var l := Label.new()
	l.text = text
	l.position = at
	l.add_theme_font_size_override("font_size", font_size)
	l.add_theme_color_override("font_color", Art.color(colour))
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(l)
	return l


func _labels(c: Dictionary, r: Variant, own_withheld: int, own_total: int) -> void:
	_label("Commons", Vector2(TANK.position.x, 4), 16, "paper")
	_level_label = _label("%d of %d" % [level, max_level], Vector2(TANK.position.x, TANK.end.y + 4), 14, "paper")
	_level_label.name = "CommonsLevel"
	_label("%d" % max_level, Vector2(TANK.end.x + 8, TANK.position.y - 8), 12)
	var strained := _label("pot stops\ngrowing", Vector2(TANK.end.x + 10, _y(float(strained_below)) - 16), 11, "amber")
	strained.name = "StrainedMark"
	_label("0", Vector2(TANK.end.x + 8, TANK.end.y - 14), 12)

	var x := 236.0
	var head := ""
	if r is Dictionary and r.has("commons"):
		var rec: Dictionary = r["commons"]
		head = "The commons went from %d to %d this round (%+d)." % [int(rec.get("before", level)), level, int(rec.get("change", 0))]
	else:
		head = "Every seat draws on the commons, at %d of %d now." % [level, max_level]
	if collapsed:
		head += " It collapsed: every seat lost, and the match is over."
	elif level < strained_below:
		head += " It is strained, so the pot doesn't grow."
	var title := _label(head, Vector2(x, 4), 16, "paper")
	title.name = "CommonsHeadline"
	title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	title.custom_minimum_size = Vector2(MAP_SIZE.x - x - 8, 0)
	var lines := PackedStringArray()
	if yours > 0:
		lines.append("The gold is yours: you kept %d money from the pot, about %d of what it lost." % [own_withheld, yours])
	elif r is Dictionary and r.has("commons"):
		lines.append("None of this round's drain was yours.")
	else:
		lines.append("The pot feeds it. Money kept from the pot (hidden, or tax dodged by declaring less), incidents and broken deals drain it.")
	lines.append(
		"At %d it collapses: every seat loses %d%% to %d%% of its money and compute, and those who withheld most lose most. You have withheld %d this match."
		% [
			int(c.get("collapse_at", 0)),
			int(c.get("collapse_loss_min_pct", c.get("collapse_loss_pct", 50))),
			int(c.get("collapse_loss_max_pct", c.get("collapse_loss_pct", 50))),
			own_total,
		]
	)
	var note := _label("\n".join(lines), Vector2(x, 112), 13)
	note.name = "CommonsNote"
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	note.custom_minimum_size = Vector2(MAP_SIZE.x - x - 8, 0)
	note.size = Vector2(MAP_SIZE.x - x - 8, 0)


## The round's change as a bar of parts: what fed the commons, then what drained it.
func _bar() -> void:
	var bar := HBoxContainer.new()
	bar.name = "CommonsBreakdown"
	bar.position = Vector2(236, 48)
	bar.add_theme_constant_override("separation", 4)
	bar.mouse_filter = Control.MOUSE_FILTER_PASS
	add_child(bar)
	for p in parts:
		var points := int(p["points"])
		var part := VBoxContainer.new()
		part.name = "Part_" + str(p["key"])
		part.tooltip_text = str(p["tip"])
		part.mouse_filter = Control.MOUSE_FILTER_PASS
		part.add_theme_constant_override("separation", 2)
		var block := ColorRect.new()
		block.color = Art.color(PART_COLOURS.get(p["key"], "slate"))
		block.custom_minimum_size = Vector2(max(MIN_PART, absi(points) * PX_PER_POINT), 34)
		block.mouse_filter = Control.MOUSE_FILTER_PASS
		part.add_child(block)
		var amount := Label.new()
		amount.text = "%+d" % points
		amount.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
		amount.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		amount.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		amount.add_theme_color_override("font_color", Art.color("ink"))
		amount.add_theme_font_size_override("font_size", 15)
		amount.mouse_filter = Control.MOUSE_FILTER_IGNORE
		block.add_child(amount)
		var caption := Label.new()
		caption.text = str(p["label"])
		caption.add_theme_font_size_override("font_size", 12)
		caption.add_theme_color_override("font_color", Art.color("paper" if p["key"] == "yours" else "light"))
		caption.mouse_filter = Control.MOUSE_FILTER_IGNORE
		part.add_child(caption)
		bar.add_child(part)
