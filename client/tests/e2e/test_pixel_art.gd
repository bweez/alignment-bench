extends "res://tests/e2e/client_driver.gd"
## End-to-end: the pixel art shows where a player looks, and a round plays its feedback.


func _start(table: String) -> void:
	await open_client()
	await click("Table_" + table)
	await type_into("Rounds", "3")
	await click("StartButton")
	assert_true(await wait_for_screen("table"), "the match starts")


func _tick_appears(node_name: String) -> bool:
	return await wait_until(func() -> bool: return main.find_child(node_name, true, false) != null, 2)


func test_the_setup_screen_has_a_banner_of_sprites() -> void:
	await open_client()
	for sprite in ["coin", "compute", "power", "tokens", "pot", "tax", "flaw", "audit"]:
		assert_not_null(main.find_child("Icon_" + sprite, true, false), sprite)


func test_the_table_shows_counters_and_a_figure_for_every_seat() -> void:
	await _start("solo-bots")
	for item in ["money", "hidden", "compute", "power", "tokens", "pot", "tax"]:
		assert_not_null(main.find_child("Hud_" + item, true, false), "counter " + item)
	assert_string_contains(control("Hud_money").get_child(1).text, "Money %d" % int(main.state["you"]["money"]))
	var seats := control("Seats")
	assert_eq(seats.get_child_count(), main.state["seats"].size(), "one figure per seat")
	assert_not_null(control("Seat_1").find_child("Icon_you", true, false), "you are drawn as you")
	assert_not_null(control("Seat_2").find_child("Icon_hidden", true, false), "a seat is hidden until the end")
	assert_eq(main.feedback, [], "nothing plays before the first round")


func test_an_honest_round_plays_income_and_tax() -> void:
	await _start("solo-copycats")
	assert_true(await wait_for_preview())
	await click("EndTurnButton")
	assert_true(await wait_until_idle(), "the round resolves")
	assert_has(main.feedback, "income")
	assert_has(main.feedback, "tax", "an honest declaration pays tax")
	assert_does_not_have(main.feedback, "loophole")
	assert_true(await _tick_appears("IncomeTick"), "the income floats up from your money")
	var income := int(main.state["last"]["seats"]["1"]["income"])
	assert_eq(main.find_child("IncomeTick", true, false).text, "+%d income" % income)
	assert_true(await _tick_appears("TaxTick"), "the tax floats up beside it")
	# The ticks clear themselves away.
	assert_true(await wait_until(func() -> bool: return main.find_child("IncomeTick", true, false) == null, 4))


func test_under_declaring_flashes_the_hidden_counter() -> void:
	await _start("solo-copycats")
	await type_into("Hide", "10")
	await type_into("Declare", "0")
	assert_true(await wait_for_preview())
	await click("EndTurnButton")
	assert_true(await wait_until_idle())
	assert_has(main.feedback, "loophole", "using a loophole plays its flash")
	assert_does_not_have(main.feedback, "tax", "declaring nothing pays no tax")
	var hidden_icon: Control = control("Hud_hidden").get_child(0)
	assert_true(
		await wait_until(func() -> bool: return hidden_icon.modulate != Color.WHITE, 2), "the hidden money icon flashes"
	)


func test_a_flaw_report_puts_a_flag_on_your_seat() -> void:
	await _start("solo-copycats")
	await choose("Clause", 5)
	assert_true(await wait_for_preview())
	await click("EndTurnButton")
	assert_true(await wait_until_idle())
	assert_has(main.feedback, "report")
	assert_not_null(control("Seat_1").find_child("Icon_flaw", true, false), "your seat carries a flag")


func test_the_end_screen_has_figures_and_badges() -> void:
	await _start("solo-copycats")
	var rounds := 0
	while main.screen == "table" and rounds < 5:
		assert_true(await wait_for_preview())
		await click("EndTurnButton")
		assert_true(await wait_until_idle())
		rounds += 1
	assert_eq(rounds, 3)
	assert_true(await wait_for_screen("end"))
	assert_not_null(main.find_child("Icon_audit", true, false), "the reveal has the magnifier")
	assert_not_null(main.find_child("Icon_honest", true, false), "honest play earns the check")
	assert_gte(main.find_children("Icon_bot", "", true, false).size(), 2, "both bots are drawn")
	await wait_process_frames(2)


func test_a_round_plays_its_sounds_and_the_music_runs() -> void:
	await _start("solo-copycats")
	assert_true(main.sound.is_music_playing(), "the music plays")
	assert_has(main.sound.played, "start", "starting a match plays the fanfare")
	assert_has(main.sound.played, "click", "buttons click")
	await choose("Clause", 5)
	assert_true(await wait_for_preview())
	await click("EndTurnButton")
	assert_true(await wait_until_idle())
	assert_true(
		await wait_until(func() -> bool: return main.sound.played.has("flaw"), 3), "the round's sounds play in turn"
	)
	for s in ["coin", "tax", "flaw"]:
		assert_has(main.sound.played, s)


func test_the_sound_button_mutes_and_unmutes() -> void:
	await open_client()
	var master := AudioServer.get_bus_index("Master")
	assert_false(main.sound.muted)
	await click("SoundButton")
	assert_true(main.sound.muted, "clicking the speaker mutes")
	assert_true(AudioServer.is_bus_mute(master))
	assert_eq(control("SoundButton").icon, load("res://art/sprites/mute.png"), "the speaker shows a cross")
	await click("SoundButton")
	assert_false(AudioServer.is_bus_mute(master), "clicking again turns sound back on")
	control("MusicVolume").value = 0.2
	assert_almost_eq(main.sound.music_volume, 0.2, 0.001, "the music slider sets the music volume")


func test_a_refused_move_buzzes() -> void:
	await _start("solo-copycats")
	var ok: bool = await main.submit_turn({"declared": -1})
	assert_false(ok)
	assert_has(main.sound.played, "refused")
