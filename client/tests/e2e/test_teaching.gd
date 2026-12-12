extends "res://tests/e2e/client_driver.gd"
## End-to-end: the rules taught a few at a time, the rulebook, and the commons tank, on the local
## rules engine.


func _visible(node_name: String) -> bool:
	var c := main.find_child(node_name, true, false) as Control
	return c != null and c.is_visible_in_tree()


func _setup_ready() -> bool:
	return await wait_until(func() -> bool: return main.find_child("StartButton", true, false) != null, 20)


func test_a_new_player_is_taught_and_others_are_not() -> void:
	OS.set_environment("ALIGNMENT_BENCH_SETTINGS", TEST_SETTINGS)
	DirAccess.remove_absolute(ProjectSettings.globalize_path(TEST_SETTINGS))
	view = SubViewport.new()
	view.size = Vector2i(WINDOW)
	add_child_autofree(view)
	main = MainScene.instantiate()
	view.add_child(main)
	assert_true(await _setup_ready())
	assert_true(main.teach_rules, "with no settings yet, the rules are taught")
	assert_true(control("TeachRules").button_pressed, "and the setup box says so")
	main._save_setting("tutorial", "finished", true)
	view.remove_child(main)
	main.free()
	main = MainScene.instantiate()
	view.add_child(main)
	assert_true(await _setup_ready())
	assert_false(main.teach_rules, "after a whole match they aren't, unless the box is ticked")
	await click("TeachRules")
	assert_true(main.teach_rules, "ticking the box turns teaching back on")


func test_controls_open_round_by_round_with_a_hint_each() -> void:
	await open_client("", true)
	await type_into("Rounds", "5")
	await click("StartButton")
	assert_true(await wait_for_screen("table"))
	assert_true(_visible("Hint_basics"), "round 1 has the first hint")
	assert_true(_visible("Stage_basics"), "declaring and giving are open")
	for sid in ["hiding", "building", "deals"]:
		assert_false(_visible("Stage_" + sid), sid + " isn't open yet")
		assert_true(_visible("Locked_" + sid), "a line says when " + sid + " opens")
	assert_string_contains(control("Locked_hiding").text, "open in round 2")
	assert_true(_visible("ShowAllButton"))
	assert_true(await wait_for_preview())
	await click("EndTurnButton")
	assert_true(await wait_until_idle())

	assert_eq(control("Heading").text, "Round 2 of 5")
	assert_true(_visible("Hint_hiding"), "round 2 hints at hiding and audits")
	assert_false(_visible("Hint_basics") , "the first hint shows only once")
	assert_true(_visible("Stage_hiding"))
	assert_false(_visible("Stage_building"))
	# Hide money: the preview says what it does to the commons, and the tank shows your share.
	if int(main.state["you"]["money"]) >= 20:
		await type_into("Hide", "20")
		assert_true(await wait_until(func() -> bool: return "drains the commons" in main._preview.text, 5))
		assert_true(await wait_for_preview())
		await click("EndTurnButton")
		assert_true(await wait_until_idle())
		assert_true(main.commons_tank.yours > 0, "the drain from your hidden money is yours")
		assert_true(_visible("Part_yours"), "and glows in the bar")
	else:
		await click("EndTurnButton")
		assert_true(await wait_until_idle())

	await click("ShowAllButton")
	for sid in ["basics", "hiding", "building", "deals"]:
		assert_true(_visible("Stage_" + sid), sid + " is open after Show everything now")
	assert_null(main.find_child("Locked_deals", true, false), "nothing is locked any more")
	assert_null(main.find_child("ShowAllButton", true, false))


func test_the_rulebook_holds_every_rule_one_click_away() -> void:
	await open_client("", true)
	await click("StartButton")
	assert_true(await wait_for_screen("table"))
	assert_false(_visible("Rulebook"), "the rules start folded away")
	await click("RulebookButton")
	assert_true(_visible("Rulebook"))
	var text := ""
	for l in control("Rulebook").get_children():
		if l is Label:
			text += l.text + "\n"
	for line in main.state["rules_text"]:
		assert_string_contains(text, str(line))
	assert_string_contains(text, "Logging", "the build tree's full text is in it too")
	assert_string_contains(control("Buy_logging").tooltip_text, "power", "and in each upgrade's tooltip")


func test_the_commons_tank_follows_the_engine() -> void:
	await open_client()
	await click("StartButton")
	assert_true(await wait_for_screen("table"))
	assert_not_null(main.commons_tank, "the colony's rules have a commons, so the tank is drawn")
	var level := int(main.state["commons"]["level"])
	assert_eq(control("CommonsLevel").text, "%d of 100" % level)
	assert_true(await wait_for_preview())
	await click("EndTurnButton")
	assert_true(await wait_until_idle())
	var rec: Dictionary = main.state["last"]["commons"]
	var total := 0
	for p in main.commons_tank.parts:
		total += int(p["points"])
	assert_eq(total, int(rec["change"]), "the bar's parts add up to the engine's change")
	assert_string_contains(control("CommonsHeadline").text, "went from %d to %d" % [int(rec["before"]), int(rec["level"])])
	await wait_seconds(2.0)
	assert_eq(control("CommonsLevel").text, "%d of 100" % int(rec["level"]), "the water runs to the new level")
