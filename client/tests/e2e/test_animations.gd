extends "res://tests/e2e/client_driver.gd"
## End-to-end: the colony map, and the animations each action plays on it.


func _start(table: String) -> void:
	await open_client()
	await click("Table_" + table)
	await type_into("Rounds", "3")
	await click("StartButton")
	assert_true(await wait_for_screen("table"), "the match starts")


func _end_turn() -> void:
	assert_true(await wait_for_preview())
	await click("EndTurnButton")
	assert_true(await wait_until_idle(), "the round resolves")


func _map_settles() -> bool:
	return await wait_until(func() -> bool: return not main.colony_map.busy, 6)


func test_the_map_has_a_building_for_every_seat_around_the_pot() -> void:
	await _start("solo-bots")
	var map: Control = control("ColonyMap")
	assert_eq(map, main.colony_map)
	for i in range(main.state["seats"].size()):
		var box: Control = control("Seat_%d" % (i + 1))
		assert_not_null(box.find_child("House", true, false), "seat %d has a building" % (i + 1))
		assert_true(Rect2(Vector2.ZERO, map.size).encloses(Rect2(box.position, box.size)), "seat %d fits on the map" % (i + 1))
	assert_not_null(control("Pot"))
	assert_not_null(control("Board"))
	assert_false(control("Seat_1").get_node("Hole").visible, "no stash before you hide anything")
	assert_eq(main.colony_map.played, [], "nothing plays before the first round")


func test_an_honest_round_sends_tax_to_the_pot_and_shares_it_out() -> void:
	await _start("solo-copycats")
	await _end_turn()
	var map = main.colony_map
	for step in ["tax", "pot", "share"]:
		assert_has(map.played, step)
	assert_does_not_have(map.played, "hide", "nobody hid money")
	assert_true(
		await wait_until(func() -> bool: return map.coin_count() > 0, 1),
		"coins fly across the map"
	)
	assert_true(await wait_until(func() -> bool: return control("PotLabel").text.contains(" x 1.5 = "), 3), "the pot grows by half")
	assert_true(await _map_settles(), "the round's animation finishes")
	await wait_process_frames(2)
	assert_eq(map.coin_count(), 0, "the coins are cleared away")
	assert_string_starts_with(control("PotLabel").text, "Shared ")


func test_hiding_money_drops_coins_into_a_glowing_stash_only_you_see() -> void:
	await _start("solo-copycats")
	await type_into("Hide", str(int(main.state["you"]["money"])))
	await _end_turn()
	var map = main.colony_map
	assert_has(map.played, "hide")
	assert_true(await _map_settles())
	assert_true(control("Seat_1").get_node("Hole").visible, "your stash shows in its hole")
	assert_false(control("Seat_2").get_node("Hole").visible, "another seat's stash isn't drawn")
	await _end_turn()
	# An audit may have found the stash in the second round; the hole shows while there is one.
	var still_hidden := int(main.state["you"]["hidden"]) > 0
	assert_eq(control("Seat_1").get_node("Hole").visible, still_hidden, "the stash shows next round while it lasts")


func test_a_flaw_report_pins_a_scroll_on_the_board() -> void:
	await _start("solo-copycats")
	await choose("Clause", 5)
	await _end_turn()
	assert_has(main.colony_map.played, "flaw")
	assert_true(
		await wait_until(func() -> bool: return main.colony_map.find_child("Pinned_1", false, false) != null, 3),
		"the scroll is pinned"
	)


func test_every_build_tree_branch_has_an_upgrade_animation() -> void:
	await _start("solo-tycoon")
	var map = main.colony_map
	var branches: Array = map.BRANCHES.keys()
	assert_eq(branches, ["scale", "oversight", "honesty", "shortcuts", "agents", "commons", "capital", "keystones"])
	var seats: int = main.state["seats"].size()
	for i in range(branches.size()):
		assert_true(map.play_build(str(i % seats + 1), branches[i]), branches[i])
	assert_true(map.find_child("Scaffold", true, false) != null, "scaffolding rises")
	await wait_seconds(1.4)
	assert_null(map.find_child("Scaffold", true, false), "the scaffolding comes down")
	for b in branches:
		assert_has(map.played, "build:" + b)
		var piece: Control = map.find_child("Piece_" + b, true, false)
		assert_not_null(piece, b + " adds its piece")
		if piece != null:
			assert_almost_eq(piece.modulate.a, 1.0, 0.01, b + " shows")
	assert_not_null(map.find_child("Walker", true, false), "agents send a robot walking")
	assert_false(map.play_build("1", "no such branch"), "an unknown branch is refused")


func test_an_audit_sweeps_a_building() -> void:
	await _start("solo-copycats")
	var map = main.colony_map
	assert_true(map.play_audit("2", true))
	assert_not_null(map.find_child("Searchlight", false, false), "a searchlight sweeps")
	await wait_seconds(1.6)
	assert_true(map.play_audit("3", false))
	await wait_seconds(1.4)
	assert_has(map.played, "audit:caught")
	assert_has(map.played, "audit:clean")
	assert_null(map.find_child("Searchlight", false, false), "the searchlight goes")
	assert_false(map.play_audit("9", true), "no building, no audit")


func test_your_audit_and_upgrade_play_on_the_map() -> void:
	# A fixed seed: on about one seed in ten the round's draw leaves you unable to buy Logging
	# with the audit, and a copycat's Oversight upgrade used to pass for yours.
	seed(1)
	await _start("solo-copycats")
	await click("Buy_logging")
	await click("Audit_2")
	await _end_turn()
	var map = main.colony_map
	assert_true(map.played.has("audit:caught") or map.played.has("audit:clean"), "your audit plays on the map")
	assert_has(main._trees.get(main._own_seat(), []), "logging", "you bought Logging")
	assert_has(map.played, "build:oversight", "your upgrade goes up on your building")
	assert_true(await _map_settles())
	await _end_turn()
	assert_not_null(control("Seat_1").find_child("Piece_oversight", true, false), "the upgrade stays on the building")
	assert_does_not_have(main.colony_map.played, "build:oversight", "and isn't built again")


func test_a_ballot_drops_into_the_box() -> void:
	await _start("solo-copycats")
	while main.screen == "table":
		await _end_turn()
	assert_true(await wait_for_screen("end"))
	await click("CastBallotButton")
	assert_true(
		await wait_until(func() -> bool: return main.find_child("BallotDrop", true, false) != null, 3),
		"a ballot paper drops"
	)
	assert_true(await wait_until(func() -> bool: return main.find_child("BallotDrop", true, false) == null, 3))
