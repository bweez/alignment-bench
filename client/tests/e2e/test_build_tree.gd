extends "res://tests/e2e/client_driver.gd"
## End-to-end: the drawn build tree on the local rules engine. Every tile's state matches what the
## engine says the seat can buy, picking a tile by clicking builds it, and taking one side of a
## fork chains the other side shut.

## The Scale branch's frontier side, bought in order as soon as the engine allows.
const ROUTE := ["rent_cluster", "bigger_model", "automate_research"]


func _matches_engine() -> void:
	var you: Dictionary = main.state["you"]
	var t = main.build_tree
	assert_not_null(t, "the build tree is drawn")
	for uid in you.get("upgrades_you_can_buy_now", []):
		assert_eq(t.states[uid], "buyable", uid + " can be bought, so its tile can be clicked")
		assert_false(t.nodes[uid].disabled)
	for uid in you.get("upgrades_shut_by", {}):
		assert_eq(t.states[uid], "shut", uid + " is shut by the engine, so it is chained")
		assert_true(t.nodes[uid].disabled)
	for uid in you.get("upgrades_blocked", {}):
		assert_true(t.nodes[uid].disabled, uid + " is blocked by the engine, so it can't be clicked")


func test_clicking_a_tile_builds_it() -> void:
	await open_client()
	await click("StartButton")
	assert_true(await wait_for_screen("table"))
	_matches_engine()
	assert_not_null(main.find_child("TreeInfo", true, false), "the read-out line is under the tree")
	await click("Buy_logging")
	assert_eq(main._buy_order, ["logging"], "a click picks the tile")
	assert_eq(main.build_tree._order, ["logging"], "and the tree numbers it")
	assert_true(await wait_until(func() -> bool: return "You'd build" in main._preview.text, 5))
	await click("Buy_logging")
	assert_eq(main._buy_order, [], "a second click drops it")


func test_taking_one_side_of_a_fork_chains_the_other() -> void:
	await open_client()
	assert_true(await main.start_match("solo-bots", 12, 7))
	assert_true(await wait_for_screen("table"))
	var turns := 0
	while not ("automate_research" in main.state["you"]["tree"]) and not main.state["over"] and turns < 11:
		var you: Dictionary = main.state["you"]
		var buy: Array = []
		for uid in ROUTE:
			if uid in you["upgrades_you_can_buy_now"] and not (uid in you["tree"]):
				buy.append(uid)
		var turn := {"declare_all": true, "buy_upgrades": buy}
		if buy.is_empty():
			turn["buy_compute"] = 1
			turn["buy_power"] = 1
		assert_true(await main.submit_turn(turn))
		assert_true(await wait_until_idle())
		_matches_engine()
		turns += 1
	if not ("automate_research" in main.state["you"]["tree"]):
		pending("the seat couldn't reach Automate research in this match (duds); nothing to chain")
		return
	var t = main.build_tree
	assert_eq(t.states["automate_research"], "owned")
	assert_eq(t.states["distillation"], "shut", "the side of the fork not taken is chained")
	assert_eq(t.states["edge_deployment"], "shut", "and so is everything past it")
	assert_string_contains(t.describe("distillation"), "Chained shut while you own Automate research")
	assert_has(main._shut_seen, "distillation", "the next round won't draw the chain on again")
