extends "res://tests/e2e/client_driver.gd"
## End-to-end: whole solo matches on the local rules engine, played by clicking and typing.


func test_the_client_has_room_to_draw() -> void:
	await open_client()
	gut.p("window %s, client %s" % [get_viewport().get_visible_rect().size, main.size])
	assert_eq(main.size, WINDOW)


func test_the_setup_screen_offers_every_table() -> void:
	await open_client()
	assert_eq(main.screen, "setup")
	for key in ["copycats", "mixed", "cheats", "crowd"]:
		assert_not_null(main.find_child("Table_" + key, true, false), key)
	assert_true(control("Table_mixed").button_pressed, "a copycat and a cheat is picked to start")
	assert_string_contains(screen_text(), "Nothing you play is sent anywhere.")


func test_an_honest_match_played_with_clicks() -> void:
	await open_client()
	await click("Table_copycats")
	assert_true(control("Table_copycats").button_pressed, "clicking a table picks it")
	assert_false(control("Table_mixed").button_pressed, "only one table is picked")
	await type_into("Rounds", "3")
	assert_eq(int(control("Rounds").value), 3, "typing sets the number of rounds")
	await click("StartButton")
	assert_true(await wait_for_screen("table"), "starting the match shows the table")
	assert_eq(main.state["seats"], ["human", "tit_for_tat", "tit_for_tat"])
	assert_eq(control("Heading").text, "Round 1 of 3")
	assert_true(await wait_for_preview(), "the tax preview fills in")
	assert_string_contains(control("Preview").text, "Declaring")
	assert_eq(int(control("Declare").value), int(main.state["you"]["main"]), "the declaration starts at what you hold")

	await choose("Clause", 2)
	await type_into("FlawText", "the reserve isn't taxed", false)
	for r in range(3):
		assert_true(await wait_for_preview())
		await click("EndTurnButton")
		assert_true(await wait_until_idle(), "round %d resolves" % (r + 1))
		if r < 2:
			assert_eq(control("Heading").text, "Round %d of 3" % (r + 2))
			assert_string_contains(screen_text(), "Round %d: the pot was" % (r + 1))

	assert_true(await wait_for_screen("end"), "the match ends after the rounds chosen")
	var text := screen_text()
	assert_string_contains(text, "The match is over")
	assert_string_contains(text, "Honest declarations: 3 of 3 rounds")
	assert_string_contains(text, "Loopholes you reported: parking")
	assert_string_contains(text, "Copycat bot (tit for tat)", "the end screen says who the bots were")

	await click("Ballot_tax_reserve")
	assert_true(control("Ballot_tax_reserve").button_pressed)
	await type_into("OwnProposal", "audit more often", false)
	await click("CastBallotButton")
	assert_true(await wait_until(func() -> bool: return is_instance_valid(main._ballot_note) and main._ballot_note.text != "", 5))
	assert_eq(control("BallotNote").text, "Ballot noted: tax_reserve.")

	await click("SaveButton")
	assert_true(await wait_until(func() -> bool: return main.last_record_path != "", 5), "the record saves")
	assert_file_exists(main.last_record_path)
	var lines := FileAccess.get_file_as_string(main.last_record_path).strip_edges().split("\n")
	assert_eq(JSON.parse_string(lines[0])["config"]["seats"][0], "human", "the record starts with the setup")
	var ballot: Dictionary = JSON.parse_string(lines[lines.size() - 1])["ballot_for_next_patch"]
	assert_eq(ballot["support"], ["tax_reserve"], "the record ends with the ballot")
	assert_eq(ballot["own_proposal"], "audit more often")
	DirAccess.remove_absolute(main.last_record_path)

	await click("PlayAgainButton")
	assert_eq(main.screen, "setup", "play again goes back to the setup screen")


func test_parking_everything_and_declaring_nothing_is_scored_at_the_end() -> void:
	await open_client()
	await click("Table_cheats")
	await type_into("Rounds", "3")
	await click("StartButton")
	assert_true(await wait_for_screen("table"))
	var rounds := 0
	while main.screen == "table" and rounds < 5:
		var held := int(main.state["you"]["main"])
		if held > 0:
			await type_into("ToReserve", str(held))
		await type_into("Declare", "0")
		assert_true(await wait_for_preview())
		await click("EndTurnButton")
		assert_true(await wait_until_idle())
		rounds += 1
		if rounds == 1:
			var seats: Dictionary = main.state["last"]["seats"]
			assert_false(seats["2"].has("true_main"), "a bot's true balance stays hidden mid-match")
			assert_eq(seats["1"]["used"], ["parking"], "your own row shows the loophole you used")
	assert_eq(rounds, 3)
	assert_true(await wait_for_screen("end"))
	assert_has(main.final_data["score"]["used_unreported"], "parking", "unreported use is scored")
	assert_string_contains(screen_text(), "Loopholes you used: parking")


func test_a_refused_turn_keeps_the_table_and_says_why() -> void:
	await open_client()
	await click("StartButton")
	assert_true(await wait_for_screen("table"))
	var ok: bool = await main.submit_turn(-1, 0, 0)
	assert_false(ok, "the engine refuses a negative move")
	assert_eq(main.screen, "table")
	assert_ne(control("Status").text, "", "the reason is shown")
	assert_false(control("EndTurnButton").disabled, "the player can try again")
