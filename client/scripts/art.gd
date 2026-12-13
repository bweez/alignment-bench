extends RefCounted
## The client's pixel art, looked up by name, so the screens never name a file.
##
## The sprites are 16x16 PNGs in res://art/sprites/, drawn from the 16 colours in
## res://art/palette.json by client/art/make_art.py, which is where to change the style. Every
## sprite is made in this repository; no outside art is used. Sprites are drawn at whole-number
## scales with nearest-neighbour filtering, so pixels stay square.

const SPRITES := [
	"coin", "reserve", "pot", "tax", "flaw", "audit", "honest", "loophole",
	"you", "bot", "hidden", "model", "compute", "tokens", "power", "sound", "mute", "music",
	"house", "hole", "scaffold", "rack", "tower", "lantern", "shortcut", "tree", "scroll", "board",
	"ballot", "box", "chain", "padlock", "medal", "crown", "eye", "eye_shut",
	"flag", "trophy",
]
const SIZE := 16
const SCALE := 2

static var _palette: Dictionary = {}


static func texture(sprite: String) -> Texture2D:
	return load("res://art/sprites/%s.png" % sprite)


## A sprite as a control, at SCALE times its size, named "Icon_<sprite>".
static func icon(sprite: String, icon_scale: int = SCALE) -> TextureRect:
	var r := TextureRect.new()
	r.name = "Icon_" + sprite
	r.texture = texture(sprite)
	r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	r.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	r.custom_minimum_size = Vector2(SIZE, SIZE) * icon_scale
	r.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	r.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	return r


## The palette's colours by name ("gold", "red", ...), read from res://art/palette.json.
static func palette() -> Dictionary:
	if _palette.is_empty():
		var parsed = JSON.parse_string(FileAccess.get_file_as_string("res://art/palette.json"))
		if typeof(parsed) == TYPE_DICTIONARY:
			_palette = parsed
	return _palette


static func color(colour_name: String) -> Color:
	return Color(str(palette().get(colour_name, "#ffffff")))


## Which sprite stands for a seat: you, a seat still hidden, an AI model, or a scripted bot.
static func seat_sprite(kind: String) -> String:
	if kind == "human":
		return "you"
	if kind == "hidden":
		return "hidden"
	if kind.begins_with("model"):
		return "model"
	return "bot"
