extends VBoxContainer
## The round's dice, rolled on screen: one bar per roll, the real number landing on it.
##
## Colony 0.5.0 rolls a d100 (0 to 99) for each audit, each false flag and each upgrade's research,
## and shows the odds of every roll before it happens. The rules engine sends the number actually
## rolled (`rolls` in the play reply, from alignment_bench/dice.py, which reads it back from the
## match's seed); this file only draws it. So the die never lies: it lands where the engine's roll
## landed, and the zone it lands in is what happened.
##
## A bar runs from 0 to 99. The zone that "hits" is coloured: under the audit's find odds (green,
## found), under the false-flag odds (red, flagged), or under the research odds (gold for a
## breakthrough, red for a dud). A marker flickers across the bar for a moment, then settles on the
## roll, and the result is written under it. `played` lists what was animated, for the tests.


var played: Array = []
## The roll bars drawn, in order, for the tests.
var bars: Array = []


func _init() -> void:
	name = "DiceTray"
	add_theme_constant_override("separation", 4)


## What a roll means, in a few words, from `seat`'s side.
static func caption(x: Dictionary, seat: int) -> String:
	var kind := str(x.get("kind", ""))
	var roll := int(x.get("roll", 0))
	if kind == "research":
		var outcome := str(x.get("outcome", "as_planned")).replace("_", " ")
		return "Research on %s: rolled %d. Breakthrough under %d, dud under %d: %s." % [
			str(x.get("upgrade", "")), roll, int(x.get("breakthrough_below", 0)), int(x.get("dud_below", 0)), outcome,
		]
	var who := "Your audit of seat %d" % int(x.get("target", 0))
	if bool(x.get("regulator", false)):
		who = "The regulator's audit of seat %d" % int(x.get("target", 0))
	elif int(x.get("auditor", 0)) != seat:
		who = "Seat %d's audit of you" % int(x.get("auditor", 0))
	if kind == "find":
		return "%s: rolled %d, needed under %d: %s." % [who, roll, int(x.get("need", 0)), "found" if bool(x.get("hit", false)) else "missed"]
	if bool(x.get("fooled", false)):
		who += " was fooled by Behave when watched and"
	return "%s found nothing. False-flag roll %d against %d: %s." % [
		who, roll, int(x.get("need", 0)), "wrongly flagged" if bool(x.get("hit", false)) else "no flag",
	]


## The coloured zones of a roll's bar, as [[from, to, colour name]], covering 0..100.
static func zones(x: Dictionary) -> Array:
	var kind := str(x.get("kind", ""))
	if kind == "research":
		var bt := clampi(int(x.get("breakthrough_below", 0)), 0, 100)
		var dud := clampi(int(x.get("dud_below", 0)), bt, 100)
		return [[0, bt, "gold"], [bt, dud, "red"], [dud, 100, "slate"]]
	var need := clampi(int(x.get("need", 0)), 0, 100)
	if kind == "find":
		return [[0, need, "green"], [need, 100, "slate"]]
	return [[0, need, "red"], [need, 100, "slate"]]


## Draw the round's rolls. Returns true if there was anything to roll (so the screen plays the
## dice sound once).
func show_rolls(rolls: Array, seat: int) -> bool:
	for c in get_children():
		c.queue_free()
	bars = []
	if rolls.is_empty():
		return false
	var head := Label.new()
	head.text = "The dice this round (d100, 0 to 99; every odds was shown before the roll)"
	head.add_theme_font_size_override("font_size", 15)
	add_child(head)
	var i := 0
	for x in rolls:
		var bar := RollBar.new()
		bar.name = "Roll_%d" % i
		bar.setup(zones(x), int(x.get("roll", 0)), 0.25 + 0.35 * i)
		add_child(bar)
		bars.append(bar)
		var words := Label.new()
		words.name = "RollText_%d" % i
		words.text = caption(x, seat)
		words.add_theme_font_size_override("font_size", 13)
		words.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		add_child(words)
		played.append("roll_" + str(x.get("kind", "")))
		i += 1
	return true


## One d100 bar: coloured zones and a marker that flickers, then lands on the roll.
class RollBar:
	extends Control

	const ART = preload("res://scripts/art.gd")
	const SIZE := Vector2(300, 22)

	var zones: Array = []
	var roll := 0
	## Where the marker is drawn now, 0..99.
	var shown := 0.0
	var landed := false

	func setup(z: Array, r: int, delay: float) -> void:
		zones = z
		roll = clampi(r, 0, 99)
		custom_minimum_size = SIZE + Vector2(0, 14)
		shown = 50.0
		var t := create_tween()
		t.tween_interval(delay)
		# Flicker: a few quick jumps across the bar, then a slide onto the real roll.
		for k in range(5):
			var spot := float((roll * 37 + k * 53) % 100)  # a fixed dance, so the tests see the same frames
			t.tween_property(self, "shown", spot, 0.06)
		t.tween_property(self, "shown", float(roll), 0.25).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
		t.tween_callback(func() -> void: landed = true)

	func _process(_delta: float) -> void:
		queue_redraw()

	func _draw() -> void:
		var origin := Vector2(0, 2)
		draw_rect(Rect2(origin, SIZE), ART.color("ink"))
		for z in zones:
			var a := float(z[0]) / 100.0 * SIZE.x
			var b := float(z[1]) / 100.0 * SIZE.x
			if b > a:
				draw_rect(Rect2(origin + Vector2(a, 2), Vector2(b - a, SIZE.y - 4)), ART.color(str(z[2])))
		draw_rect(Rect2(origin, SIZE), ART.color("light"), false, 1.0)
		var x := (shown + 0.5) / 100.0 * SIZE.x
		var marker := ART.color("paper") if landed else ART.color("light")
		draw_rect(Rect2(origin + Vector2(x - 2, -2), Vector2(4, SIZE.y + 4)), marker)
		if landed:
			draw_string(ThemeDB.fallback_font, origin + Vector2(clampf(x - 8, 0, SIZE.x - 20), SIZE.y + 12), str(roll), HORIZONTAL_ALIGNMENT_LEFT, -1, 12, ART.color("paper"))
