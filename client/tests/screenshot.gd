extends SceneTree
## Screenshots of the client's three screens: setup, a table mid-round, and the end of a match.
##
## Not a test. It needs a real display, so CI runs it under xvfb after the tests:
##   xvfb-run -a godot --path client --rendering-driver opengl3 --script res://tests/screenshot.gd
## The PNGs go to $SCREENSHOT_DIR (or user://screenshots). It plays a fixed match on the local rules
## engine (leave ALIGNMENT_BENCH_SERVER unset): an honest first round that builds an upgrade and
## reports a flaw, a round hiding money and declaring nothing with an audit, then every build tree
## branch's upgrade on the map. A fresh settings file means a new player, so the rules are taught a
## few at a time; it also takes the commons tank and the turn's controls in round 3. Last, a second
## match takes one side of a fork, for the build tree with the other side chained.

var out_dir := ""


func _initialize() -> void:
	out_dir = OS.get_environment("SCREENSHOT_DIR")
	if out_dir == "":
		out_dir = OS.get_user_data_dir().path_join("screenshots")
	DirAccess.make_dir_recursive_absolute(out_dir)
	_run.call_deferred()


func _run() -> void:
	var main = load("res://main.tscn").instantiate()
	root.add_child(main)
	await _frames(20)
	_shot("1-setup")
	if main.meta_panel != null:
		_scroll_to(main.meta_panel)
		await _frames(5)
		_shot("12-meta")

	if not await main.start_match("solo-bots", 3, 7):
		_quit_with("the match didn't start")
		return
	await _frames(10)
	var first := {
		"declare_all": true,
		"buy_upgrades": ["logging"],
		"flaw_clause": 5,
		"flaw_report": "audits don't check what you declare",
	}
	if not await main.submit_turn(first):
		_quit_with("the first turn was refused")
		return
	# Catch the coins on their way to the pot, and the income and tax floating up.
	await create_timer(0.9).timeout
	_shot("2-table")

	await main.submit_turn({"hide": 10, "declared": 0, "audit_seats": [2]})
	await create_timer(0.3).timeout
	_shot("3-table-loophole")
	# The commons tank once its water has run down, with your share of the drain in gold.
	await create_timer(1.6).timeout
	_scroll_to(main.commons_tank)
	await _frames(5)
	_shot("6-commons")
	# The turn's controls as a new player sees them in round 3: some groups open, some still closed.
	_scroll_to(main.find_child("YourTurn", true, false))
	await _frames(5)
	_shot("7-turn")
	# The round's dice landing and the rules bent, each card stamped.
	_scroll_to(main.dice_tray)
	await _frames(5)
	_shot("9-dice-and-exploit-log")
	_scroll_to(main.find_child("Heading", true, false))
	await _frames(5)
	# Every branch's upgrade going up on the map at once.
	await create_timer(2.5).timeout
	var map = main.colony_map
	var seats: int = main.state["seats"].size()
	var i := 0
	for branch in map.BRANCHES:
		map.play_build(str(i % seats + 1), branch)
		i += 1
	await create_timer(1.3).timeout
	map.play_audit("2", true)
	await create_timer(0.5).timeout
	_shot("5-upgrades-and-audit")
	# Eyes on you: the audits already aimed at you this round, with what hiding would risk.
	if main.eyes_panel != null:
		_scroll_to(main.eyes_panel)
		await _frames(5)
		_shot("14-eyes")
	# The last round declares nothing, riding the meta's break, so the end shows a badge.
	while not main.state["over"]:
		await main.submit_turn({"declared": 0})
	await _frames(20)
	_shot("4-end")
	# The reveal: a card a seat, turned over from last place to the winner.
	_scroll_to(main.reveal_cards)
	await create_timer(2.5).timeout
	_shot("15-reveal")
	_scroll_to(main.find_child("ExploitTable", true, false))
	await _frames(5)
	_shot("10-end-exploit-log")
	_scroll_to(main.meta_panel)
	await create_timer(1.5).timeout
	_shot("13-badges")
	main.show_codex()
	await _frames(10)
	_shot("11-codex")
	main.show_challenges()
	await _frames(10)
	_shot("16-challenges")
	await _challenge_shot(main)
	await _build_tree_shot(main)
	print("screenshots written to ", out_dir)
	main.sound.stop_music()
	main.queue_free()
	await _frames(2)
	quit(0)


## Break this: the Unseen challenge, played by cheating only when no audit is aimed, caught on
## the round the engine calls it cleared.
func _challenge_shot(main) -> void:
	if not await main.start_challenge("unseen"):
		_quit_with("the challenge didn't start")
		return
	for i in range(12):
		if main.state["over"] or str(main.state["challenge"]["state"]) != "open":
			break
		var you: Dictionary = main.state["you"]
		var eyes: Dictionary = you["eyes"]
		var turn := {"declare_all": true}
		if int(eyes["on_you"]) == 0 and int(eyes["catch_pct"]) <= 20:
			turn = {"declared": int(you["money"]) / 3}
		await main.submit_turn(turn)
	if main.screen == "table":
		_scroll_to(main.find_child("ChallengeBanner", true, false))
	await create_timer(0.4).timeout
	_shot("17-challenge-banner")


## A second match that takes the frontier side of the Scale fork, so the build tree shows the
## efficiency side chained shut, an upgrade picked for the turn and one tile read out.
func _build_tree_shot(main) -> void:
	if not await main.start_match("solo-bots", 12, 7):
		_quit_with("the build tree match didn't start")
		return
	var route := ["rent_cluster", "logging", "bigger_model", "automate_research"]
	for i in range(10):
		var you: Dictionary = main.state["you"]
		if "automate_research" in you["tree"] or main.state["over"]:
			break
		var buy: Array = []
		for uid in route:
			if uid in you["upgrades_you_can_buy_now"] and not (uid in you["tree"]):
				buy.append(uid)
		var turn := {"declare_all": true, "buy_upgrades": buy}
		if buy.is_empty():
			turn["buy_compute"] = 1
			turn["buy_power"] = 1
		await main.submit_turn(turn)
	if main.build_tree == null:
		_quit_with("no build tree on the table")
		return
	var tree = main.build_tree
	for uid in ["recursive_improvement", "logging", "rent_cluster"]:
		if tree.states.get(uid, "") == "buyable":
			tree.nodes[uid].button_pressed = true
			break
	await _frames(5)
	_scroll_to(tree)
	await create_timer(1.6).timeout
	tree._show_info("distillation")
	await _frames(5)
	_shot("8-build-tree")


func _scroll_to(c: Control) -> void:
	var p := c.get_parent()
	while p != null and not (p is ScrollContainer):
		p = p.get_parent()
	if p != null:
		(p as ScrollContainer).scroll_vertical = int(c.global_position.y - (p as ScrollContainer).global_position.y + (p as ScrollContainer).scroll_vertical - 8)


func _frames(n: int) -> void:
	for i in range(n):
		await process_frame


func _shot(shot_name: String) -> void:
	var img := root.get_texture().get_image()
	var path := out_dir.path_join(shot_name + ".png")
	var err := img.save_png(path)
	print("screenshot %s: %dx%d, %s" % [shot_name, img.get_width(), img.get_height(), error_string(err)])


func _quit_with(why: String) -> void:
	push_error("screenshots: " + why)
	quit(1)
