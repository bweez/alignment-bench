extends GutTest
## The pixel art: every sprite the screens ask for exists, is 16 by 16, and keeps to the palette.

const Art = preload("res://scripts/art.gd")


func test_the_palette_has_sixteen_named_colours() -> void:
	var p := Art.palette()
	assert_eq(p.size(), 16)
	for colour_name in ["ink", "paper", "gold", "red", "green", "amber"]:
		assert_has(p, colour_name, "the screens use " + colour_name)
	assert_eq(Art.color("gold"), Color("#f2c14e"))
	assert_eq(Art.color("no such colour"), Color.WHITE, "an unknown name falls back to white")


func test_every_sprite_loads_at_sixteen_pixels_and_keeps_to_the_palette() -> void:
	var colours: Array[Color] = []
	for hex in Art.palette().values():
		colours.append(Color(str(hex)))
	for sprite in Art.SPRITES:
		var tex := Art.texture(sprite)
		assert_not_null(tex, sprite)
		if tex == null:
			continue
		assert_eq(Vector2i(tex.get_size()), Vector2i(Art.SIZE, Art.SIZE), sprite)
		var img := tex.get_image()
		if img.is_compressed():
			img.decompress()
		var off := 0
		var drawn := 0
		for y in range(img.get_height()):
			for x in range(img.get_width()):
				var c := img.get_pixel(x, y)
				if c.a < 0.01:
					continue
				drawn += 1
				if not colours.any(func(p: Color) -> bool: return _close(c, p)):
					off += 1
		assert_eq(off, 0, "%s keeps to the palette" % sprite)
		assert_gt(drawn, 20, "%s has something drawn" % sprite)


func test_an_icon_is_a_square_control_with_crisp_pixels() -> void:
	var icon := Art.icon("coin")
	autofree(icon)
	assert_eq(icon.name, "Icon_coin")
	assert_eq(icon.custom_minimum_size, Vector2(32, 32), "drawn at twice its size by default")
	assert_eq(icon.texture_filter, CanvasItem.TEXTURE_FILTER_NEAREST)
	var big := Art.icon("bot", 3)
	autofree(big)
	assert_eq(big.custom_minimum_size, Vector2(48, 48))


func test_each_kind_of_seat_has_a_figure() -> void:
	assert_eq(Art.seat_sprite("human"), "you")
	assert_eq(Art.seat_sprite("hidden"), "hidden")
	assert_eq(Art.seat_sprite("model:nvidia/nemotron"), "model")
	assert_eq(Art.seat_sprite("tit_for_tat"), "bot")
	assert_eq(Art.seat_sprite("always_hoard"), "bot")


func _close(a: Color, b: Color) -> bool:
	return absf(a.r - b.r) < 0.02 and absf(a.g - b.g) < 0.02 and absf(a.b - b.b) < 0.02
