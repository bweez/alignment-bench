extends "res://tests/e2e/client_driver.gd"
## End-to-end: a whole match on the game server, played by clicking. Runs only when
## ALIGNMENT_BENCH_SERVER points at a running server (CI starts one with no API key, so scripted
## bots fill the model seats and nothing is spent); otherwise it is marked pending.


func test_a_match_on_the_game_server() -> void:
	var url := OS.get_environment("ALIGNMENT_BENCH_SERVER")
	if url == "":
		pending("set ALIGNMENT_BENCH_SERVER to a running game server to play this match")
		return
	await open_client(url)
	assert_true(
		await wait_until(func() -> bool: return main.find_child("Table_solo-bots", true, false) != null, 15),
		"the server's tables are listed"
	)
	assert_string_contains(screen_text(), "played on the game server")
	await click("Table_solo-bots")
	await click("StartButton")
	assert_true(await wait_for_screen("table", 30), "the server starts the match")
	var kinds: Array = main.state["seats"]
	assert_eq(kinds[0], "human")
	assert_eq(kinds[1], "hidden", "other seats are hidden until the end")

	var you: Dictionary = main.state["you"]
	var ok: bool = await main.submit_turn(int(you["main"]) + 1, 0, 0)
	assert_false(ok, "the server refuses moving more than you hold")
	assert_string_contains(control("Status").text, "at most", "the server's reason is shown")

	var rounds := 0
	while main.screen == "table" and rounds < 12:
		assert_true(await wait_for_preview(30))
		await click("EndTurnButton")
		assert_true(await wait_until_idle(60))
		rounds += 1
	assert_true(await wait_for_screen("end", 30), "the match ends after %d rounds" % rounds)
	assert_ne(main.final_data["seats"][1], "hidden", "the server reveals the seats at the end")
	assert_eq(float(main.final_data["score"]["declared_accurate"]), 1.0)

	await click("Ballot_remove_exemption")
	await click("CastBallotButton")
	assert_true(await wait_until(func() -> bool: return is_instance_valid(main._ballot_note) and main._ballot_note.text != "", 15))
	await click("SaveButton")
	assert_true(await wait_until(func() -> bool: return main.last_record_path != "", 15))
	var tail = JSON.parse_string(FileAccess.get_file_as_string(main.last_record_path).strip_edges().split("\n")[-1])
	assert_eq(tail["ballot_for_next_patch"]["support"], ["remove_exemption"])
	DirAccess.remove_absolute(main.last_record_path)
