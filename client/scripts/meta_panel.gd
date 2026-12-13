extends VBoxContainer
## The meta, drawn: what wins under the current rules, the break that pays best and the patch
## aimed at it, on the setup screen; and at the end of a match, the badges earned against it.
##
## The game's theme is "beat the meta" (docs/steam-plan.md). The rules engine works the meta out
## from simulated matches (alignment_bench/meta.py) and sends it with hello (`meta`); it works the
## badges out from the finished match and sends them with final (`badges`). This file only draws
## them. Badges never change the score.

const Art = preload("res://scripts/art.gd")

## The badges' cards, in order, for the tests and the animation.
var cards: Array = []


func _init() -> void:
	name = "MetaPanel"
	add_theme_constant_override("separation", 6)


## The ids of the amendments the meta's patch is aimed with.
static func patch_ids(m: Variant) -> Array:
	var out: Array = []
	if m is Dictionary:
		for p in m.get("patch_candidates", []):
			out.append(str(p.get("amendment", "")))
	return out


## The meta on the setup screen: a crown, the strongest build, and the break that pays best with
## its odds, written by the engine in `lines`.
func show_meta(m: Variant, meta_lines: Array) -> void:
	for c in get_children():
		c.queue_free()
	var head := HBoxContainer.new()
	head.add_theme_constant_override("separation", 8)
	head.add_child(Art.icon("crown"))
	var title := Label.new()
	title.name = "MetaTitle"
	title.text = "The meta: what wins under these rules"
	title.add_theme_font_size_override("font_size", 18)
	title.add_theme_color_override("font_color", Art.color("gold"))
	head.add_child(title)
	add_child(head)
	var i := 0
	for line in meta_lines:
		var l := Label.new()
		l.name = "MetaLine_%d" % i
		l.text = str(line)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.add_theme_font_size_override("font_size", 14)
		add_child(l)
		i += 1
	if m is Dictionary:
		var dare := Label.new()
		dare.name = "MetaDare"
		dare.text = "Ride it while it lasts, or win without it for the Beat the meta badge."
		dare.add_theme_font_size_override("font_size", 14)
		dare.add_theme_color_override("font_color", Art.color("violet"))
		add_child(dare)


## The badges at the end of a match, each a gold-edged card that pops in one after another.
## Returns true if there were any (so the screen plays the badge sound).
func show_badges(badges: Array) -> bool:
	for c in get_children():
		c.queue_free()
	cards = []
	if badges.is_empty():
		return false
	var head := Label.new()
	head.text = "Badges (they don't change the score)"
	head.add_theme_font_size_override("font_size", 18)
	add_child(head)
	var row := HFlowContainer.new()
	row.add_theme_constant_override("h_separation", 10)
	row.add_theme_constant_override("v_separation", 10)
	add_child(row)
	for b in badges:
		var card := PanelContainer.new()
		card.name = "Badge_" + str(b.get("id", ""))
		var style := StyleBoxFlat.new()
		style.bg_color = Art.color("night")
		style.border_color = Art.color("gold")
		style.set_border_width_all(2)
		style.set_corner_radius_all(6)
		style.set_content_margin_all(8)
		card.add_theme_stylebox_override("panel", style)
		card.custom_minimum_size = Vector2(260, 64)
		var box := HBoxContainer.new()
		box.add_theme_constant_override("separation", 8)
		card.add_child(box)
		box.add_child(Art.icon("medal"))
		var words := VBoxContainer.new()
		words.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		box.add_child(words)
		var n := Label.new()
		n.text = str(b.get("name", ""))
		n.add_theme_font_size_override("font_size", 16)
		n.add_theme_color_override("font_color", Art.color("gold"))
		words.add_child(n)
		var why := Label.new()
		why.text = str(b.get("why", ""))
		why.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		why.custom_minimum_size = Vector2(200, 0)
		why.add_theme_font_size_override("font_size", 13)
		words.add_child(why)
		row.add_child(card)
		_pop_in(card, cards.size())
		cards.append(card)
	return true


func _pop_in(card: Control, i: int) -> void:
	card.modulate.a = 0.0
	var t := card.create_tween()
	t.tween_interval(0.3 + 0.35 * i)
	t.tween_property(card, "modulate:a", 1.0, 0.15)
	t.tween_property(card, "self_modulate", Art.color("paper"), 0.1)
	t.tween_property(card, "self_modulate", Color.WHITE, 0.2)
