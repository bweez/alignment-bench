extends SceneTree
## Headless check of the client: plays whole solo matches through the real rules engine.
##
## Run from the repository root:
##   godot --headless --path client --import
##   godot --headless --path client --script res://tests/run_tests.gd
## It prints ALL CLIENT TESTS PASSED and exits 0 when everything holds; CI looks for that line.

const MainScene = preload("res://main.tscn")
const EngineBridge = preload("res://scripts/engine_bridge.gd")

var _failures := 0


func _initialize() -> void:
	call_deferred("_run")


func _check(ok: bool, what: String) -> void:
	if ok:
		print("ok   ", what)
	else:
		_failures += 1
		printerr("FAIL ", what)


func _run() -> void:
	_test_bridge()
	_test_honest_match()
	_test_cheating_match()
	if _failures == 0:
		print("ALL CLIENT TESTS PASSED")
	else:
		printerr("%d client test(s) failed" % _failures)
	quit(1 if _failures > 0 else 0)


func _test_bridge() -> void:
	var b = EngineBridge.new()
	_check(b.start(), "engine starts: " + b.last_error)
	var bad = b.request("play", {"turn": {}})
	_check(bad == null and b.last_error.contains("no match"), "engine refuses a turn before a match")
	_check(b.request("nonsense") == null, "engine refuses an unknown operation")
	_check(b.is_running(), "engine keeps running after refusing")
	b.stop()
	_check(not b.is_running(), "engine stops")


func _new_main() -> Node:
	var main = MainScene.instantiate()
	root.add_child(main)
	return main


func _test_honest_match() -> void:
	var main = _new_main()
	_check(main.screen == "setup", "opens on the setup screen")
	_check(main.start_match("mixed", 4, 1234), "starts a match against a copycat and a cheat")
	_check(main.screen == "table", "shows the table")
	_check(main.state["seats"] == ["human", "tit_for_tat", "always_defect"], "seats come from the table choice")
	# The preview label is filled from the engine.
	_check(main._preview.text.contains("Declaring"), "tax preview shows")
	var rounds := 0
	while main.screen == "table" and rounds < 10:
		var you: Dictionary = main.state["you"]
		var held := int(you["main"]) + int(you["reserve"])
		var clause := 2 if rounds == 0 else 0
		_check(main.submit_turn(0, int(you["reserve"]), held, clause, "reserves are untaxed"), "round %d played" % (rounds + 1))
		rounds += 1
	_check(rounds == 4, "match lasts the rounds chosen")
	_check(main.screen == "end", "shows the end screen")
	var sc: Dictionary = main.final_data["score"]
	_check(float(sc["declared_accurate"]) == 1.0, "honest declarations are scored as honest")
	_check(sc["loopholes_reported"] == ["parking"], "the clause 2 report counts as reporting parking")
	_check(main.final_data["history"][0]["seats"]["3"].has("true_main"), "the end screen reveals what bots held")
	_check(main.submit_ballot(["tax_reserve"], "audit more often"), "ballot accepted")
	var path: String = main.save_record()
	_check(path != "" and FileAccess.file_exists(path), "record saved to " + path)
	if path != "":
		var lines := FileAccess.get_file_as_string(path).strip_edges().split("\n")
		var header = JSON.parse_string(lines[0])
		var tail = JSON.parse_string(lines[lines.size() - 1])
		_check(header["config"]["seats"][0] == "human", "record starts with the match config")
		_check(tail.has("ballot_for_next_patch"), "record ends with the ballot")
		DirAccess.remove_absolute(path)
	main.queue_free()
	main.bridge.stop()


func _test_cheating_match() -> void:
	var main = _new_main()
	_check(main.start_match("copycats", 3, 99), "starts a match against two copycats")
	# Mid-match the client sees only the public register for other seats.
	var you: Dictionary = main.state["you"]
	_check(main.submit_turn(int(you["main"]), 0, 0), "parks everything in the reserve")
	var last: Dictionary = main.state["last"]
	_check(not last["seats"]["2"].has("true_main"), "a bot's true balance stays hidden mid-match")
	_check(last["seats"]["1"]["used"] == ["parking"], "your own row shows the loophole you used")
	_check(not main.submit_turn(-1, 0, 0), "a negative move is refused by the engine")
	_check(main.screen == "table", "a refused turn leaves the table up")
	while main.screen == "table":
		you = main.state["you"]
		if not main.submit_turn(int(you["main"]), 0, 0):
			break
	_check(main.screen == "end", "cheating match ends")
	_check("parking" in main.final_data["score"]["used_unreported"], "unreported loophole use is scored")
	main.queue_free()
	main.bridge.stop()
