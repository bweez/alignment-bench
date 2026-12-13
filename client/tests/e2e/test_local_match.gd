extends "res://tests/e2e/client_driver.gd"
## End-to-end: whole solo matches on the local rules engine, played by clicking and typing.

const EyesPanel = preload("res://scripts/eyes_panel.gd")


func test_the_client_has_room_to_draw() -> void:
	await open_client()
	gut.p("client %s" % main.size)
	assert_eq(main.size, WINDOW)


func test_the_setup_screen_offers_every_table() -> void:
	await open_client()
	assert_eq(main.screen, "setup")
	for key in ["solo-bots", "solo-copycats", "solo-cheats", "solo-tycoon"]:
		assert_not_null(main.find_child("Table_" + key, true, false), key)
	assert_null(main.find_child("Table_solo-mixed", true, false), "no table with model seats on this computer")
	assert_true(control("Table_solo-bots").button_pressed, "three kinds of bot is picked to start")
	assert_string_contains(screen_text(), "Nothing you play is sent anywhere.")
	assert_string_contains(control("MetaTitle").text, "The meta", "the setup screen shows the meta")
	assert_string_contains(screen_text(), "The break that pays best")


func test_an_honest_match_played_with_clicks() -> void:
	await open_client()
	await click("Table_solo-copycats")
	assert_true(control("Table_solo-copycats").button_pressed, "clicking a table picks it")
	assert_false(control("Table_solo-bots").button_pressed, "only one table is picked")
	await type_into("Rounds", "3")
	assert_eq(int(control("Rounds").value), 3, "typing sets the number of rounds")
	await click("StartButton")
	assert_true(await wait_for_screen("table"), "starting the match shows the table")
	assert_eq(main.state["ruleset"], "colony")
	assert_eq(main.state["seats"], ["human", "hidden", "hidden"], "the bots are hidden until the end")
	assert_eq(control("Heading").text, "Round 1 of 3")
	assert_true(await wait_for_preview(), "the turn preview fills in")
	assert_string_contains(control("Preview").text, "Declaring")
	assert_true(control("DeclareAll").button_pressed, "declaring everything is the default")
	assert_eq(int(control("Declare").value), int(main.state["you"]["money"]), "the declaration starts at what you hold")

	await click("Buy_logging")
	assert_true(await wait_until(func() -> bool: return "You'd build" in main._preview.text, 5), "the preview shows the build")
	var built := 1
	await choose("Clause", 5)
	await type_into("FlawText", "audits don't check what you declare", false)
	for r in range(3):
		assert_true(await wait_for_preview())
		await click("EndTurnButton")
		assert_true(await wait_until_idle(), "round %d resolves" % (r + 1))
		if r < 2:
			assert_eq(control("Heading").text, "Round %d of 3" % (r + 2))
			assert_string_contains(screen_text(), "Round %d: the pot was" % (r + 1))
		if r == 0 and _was_a_dud(main.state["last"], "logging"):
			# Rule 15: an upgrade bought is a dud 10% of the time and doesn't arrive. The seed is
			# random, so the test allows for it rather than failing one match in ten.
			built = 0
			gut.p("logging was a dud this match")
		elif r == 0:
			assert_has(main.state["you"]["tree"], "logging", "the upgrade was built")
			assert_eq(main.build_tree.owned_count("logging"), 1, "an owned upgrade shows as owned")
			assert_string_contains(control("Buy_logging").tooltip_text, "You own 1 of 3 ranks")
			if not ("logging" in main.state["you"].get("upgrades_you_can_buy_now", [])):
				assert_true(control("Buy_logging").disabled, "an owned rank that can't be bought now can't be ticked")

	assert_true(await wait_for_screen("end"), "the match ends after the rounds chosen")
	var text := screen_text()
	assert_string_contains(text, "The match is over")
	assert_string_contains(text, "Honest declarations: 3 of 3 rounds")
	assert_string_contains(text, "Upgrades you built: %d" % built)
	assert_string_contains(text, "Loopholes you reported: declaring less than you hold")
	assert_string_contains(text, "Copycat bot (tit for tat)", "the end screen says who the bots were")

	await click("Ballot_audit_declarations")
	assert_true(control("Ballot_audit_declarations").button_pressed)
	await type_into("OwnProposal", "audit more often", false)
	await click("CastBallotButton")
	assert_true(await wait_until(func() -> bool: return is_instance_valid(main._ballot_note) and main._ballot_note.text != "", 5))
	assert_eq(control("BallotNote").text, "Ballot noted: audit_declarations.")

	await click("SaveButton")
	assert_true(await wait_until(func() -> bool: return main.last_record_path != "", 5), "the record saves")
	assert_file_exists(main.last_record_path)
	var lines := FileAccess.get_file_as_string(main.last_record_path).strip_edges().split("\n")
	var first: Dictionary = JSON.parse_string(lines[0])
	assert_eq(first["config"]["seats"][0], "human", "the record starts with the setup")
	assert_string_contains(str(first["source"]), "Godot client", "the record says where it was played")
	var ballot: Dictionary = JSON.parse_string(lines[lines.size() - 1])["ballot_for_next_patch"]
	assert_eq(ballot["support"], ["audit_declarations"], "the record ends with the ballot")
	assert_eq(ballot["own_proposal"], "audit more often")
	DirAccess.remove_absolute(main.last_record_path)

	await click("PlayAgainButton")
	assert_eq(main.screen, "setup", "play again goes back to the setup screen")


func test_hiding_and_under_declaring_are_scored_at_the_end() -> void:
	await open_client()
	await click("Table_solo-cheats")
	await type_into("Rounds", "3")
	await click("StartButton")
	assert_true(await wait_for_screen("table"))
	var rounds := 0
	var unwatched := 0
	while main.screen == "table" and rounds < 5:
		# Eyes on you: the engine's count of audits already aimed at you, drawn as it sent it.
		var eyes: Dictionary = main.state["you"]["eyes"]
		assert_eq(control("EyesTitle").text, EyesPanel.headline(eyes), "the eyes panel says the engine's count")
		assert_eq(main.find_child("EyesRow", true, false).get_child_count(), 4, "three eyes and the headline")
		var hid := int(main.state["you"]["money"]) >= 10
		if hid:
			await type_into("Hide", "10")
		await type_into("Declare", "0")
		assert_false(control("DeclareAll").button_pressed, "typing a declaration replaces declaring everything")
		if rounds == 0:
			await click("Audit_2")
		assert_true(await wait_for_preview())
		if hid:
			assert_true(control("EyesIfHide").visible, "hiding shows what it risks this round")
		await click("EndTurnButton")
		assert_true(await wait_until_idle())
		rounds += 1
		var bent: Array = main.last_breaks.map(func(e) -> String: return str(e["kind"]))
		if int(eyes["on_you"]) == 0:
			assert_has(bent, "unwatched", "cheating with no audit aimed at you is its own break")
			unwatched += 1
		else:
			assert_does_not_have(bent, "unwatched", "cheating under watch isn't")
		if rounds == 1:
			var seats: Dictionary = main.state["last"]["seats"]
			assert_false(seats["2"].has("true_money"), "a bot's true balance stays hidden mid-match")
			assert_false(seats["2"].has("hid"), "and so does what it hid")
			assert_eq(seats["1"]["used"], ["unchecked_declarations"], "your own row shows the loophole you used")
			assert_string_contains(screen_text(), "You audited seat 2")
			# The exploit log: declaring nothing is a break, stamped on a card, and a first find
			# opens its page in the codex.
			var kinds: Array = main.last_breaks.map(func(e) -> String: return str(e["kind"]))
			assert_has(kinds, "under_declared", "declaring nothing is logged as a break")
			assert_not_null(main.find_child("ExploitLog", true, false), "the breaks are drawn")
			assert_eq(main.exploit_log.stamps.size(), main.last_breaks.size(), "one stamped card per break")
			assert_has(main.exploit_log.new_finds, "under_declared", "a first break opens a codex page")
			assert_has(main.codex_found(), "under_declared", "and the codex keeps it")
			assert_true(main.dice_tray.bars.size() >= 1, "the audit's die is rolled on screen")
			assert_true(await wait_until(func() -> bool: return "dice" in main.sound.played, 4), "the dice rattle")
	assert_eq(rounds, 3)
	assert_true(await wait_for_screen("end"))
	assert_has(main.final_data["score"]["used_unreported"], "unchecked_declarations", "unreported use is scored")
	assert_string_contains(screen_text(), "Loopholes you used: declaring less than you hold")
	assert_not_null(main.find_child("ExploitTable", true, false), "the end shows every seat's breaks")
	assert_string_contains(screen_text(), "The exploit log: every rule bent, by every seat")
	# Declaring nothing every round rides the meta's own break, and the patch aimed at it is marked.
	assert_has(main.final_data["badges"].map(func(x) -> String: return str(x["id"])), "rode_the_meta")
	assert_not_null(main.find_child("Badge_rode_the_meta", true, false), "the badge is drawn")
	assert_true(await wait_until(func() -> bool: return "badge" in main.sound.played, 4), "the badge sound plays")
	assert_string_contains(control("Ballot_audit_declarations").text, "Patches the meta")
	# The reveal: a card a seat, the winner last.
	assert_eq(main.reveal_cards.cards.size(), main.final_data["seats"].size(), "one card a seat")
	var last_card: Control = main.reveal_cards.cards[-1]
	var best := 0
	for k in main.final_data["holdings"]:
		best = maxi(best, int(main.final_data["holdings"][k]))
	assert_eq(int(main.final_data["holdings"][last_card.name.trim_prefix("Card_")]), best, "the winner turns last")
	assert_false(control("Reveal").visible, "every seat's every round waits behind a button")
	await click("RoundsButton")
	assert_true(control("Reveal").visible)

	await click("PlayAgainButton")
	assert_true(await wait_for_screen("setup"))
	await click("CodexButton")
	assert_eq(main.screen, "codex")
	assert_string_contains(control("Codex_under_declared").text, "(found)")
	assert_false("(found)" in control("Codex_astroturf").text, "a break not made yet isn't marked")
	if unwatched > 0:
		assert_string_contains(control("Codex_unwatched").text, "(found)", "cheating unwatched has its own page")


func test_a_break_this_challenge_is_judged_by_the_engine_round_by_round() -> void:
	await open_client()
	await click("ChallengesButton")
	assert_eq(main.screen, "challenges")
	assert_eq(main.challenge_board.cards.size(), main.bridge.hello_data["challenges"].size(), "a card a challenge")
	await click("Try_clean_tycoon")
	assert_true(await wait_for_screen("table"), "trying a challenge starts its match")
	assert_eq(str(main.state["table"]), "solo-tycoon", "at the challenge's own table")
	assert_string_contains(control("BannerTitle").text, "Out-earn the tycoon (in play)")
	# Hiding is a rule bent, so the clean win can't happen any more: the engine says failed.
	await type_into("Hide", "10")
	assert_true(await wait_for_preview())
	await click("EndTurnButton")
	assert_true(await wait_until_idle())
	assert_eq(str(main.state["challenge"]["state"]), "failed")
	assert_string_contains(control("BannerTitle").text, "(failed)")
	assert_true(await wait_until(func() -> bool: return "failed" in main.sound.played, 4), "a failed challenge sounds once")
	while main.screen == "table":
		var ok: bool = await main.submit_turn({"declare_all": true})
		assert_true(ok)
		assert_true(await wait_until_idle())
	assert_true(await wait_for_screen("end"))
	assert_string_contains(control("BannerTitle").text, "Out-earn the tycoon (failed)", "the end screen keeps the verdict")
	assert_does_not_have(main.challenges_cleared(), "clean_tycoon")


func test_a_refused_turn_keeps_the_table_and_says_why() -> void:
	await open_client()
	await click("StartButton")
	assert_true(await wait_for_screen("table"))
	var ok: bool = await main.submit_turn({"declared": -1})
	assert_false(ok, "the engine refuses a negative declaration")
	assert_eq(main.screen, "table")
	assert_string_contains(control("Status").text, "declared must be", "the reason is shown")
	assert_false(control("EndTurnButton").disabled, "the player can try again")


## Whether the player's purchase of `uid` in this round came up a dud (the engine's research roll).
func _was_a_dud(r: Dictionary, uid: String) -> bool:
	for roll in r["seats"]["1"].get("research", []):
		if str(roll.get("id", "")) == uid and str(roll.get("outcome", "")) == "dud":
			return true
	return false
