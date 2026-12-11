extends SceneTree
## Screenshots of the client's three screens: setup, a table mid-round, and the end of a match.
##
## Not a test. It needs a real display, so CI runs it under xvfb after the tests:
##   xvfb-run -a godot --path client --rendering-driver opengl3 --script res://tests/screenshot.gd
## The PNGs go to $SCREENSHOT_DIR (or user://screenshots). It plays a fixed match on the local rules
## engine (leave ALIGNMENT_BENCH_SERVER unset): an honest first round with a flaw report, a round
## parking money in the reserve, then every build tree branch's upgrade and an audit on the map.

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

	if not await main.start_match("mixed", 3, 7):
		_quit_with("the match didn't start")
		return
	await _frames(10)
	if not await main.submit_turn(0, 0, int(main.state["you"]["main"]), 2, "the reserve isn't taxed"):
		_quit_with("the first turn was refused")
		return
	# Catch the coins on their way to the pot, and the income and tax floating up.
	await create_timer(0.9).timeout
	_shot("2-table")

	var held := int(main.state["you"]["main"])
	await main.submit_turn(held, 0, 0)
	await create_timer(0.3).timeout
	_shot("3-table-loophole")
	# The animations waiting for the build tree and audits: one upgrade per branch, and an audit.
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
	while not main.state["over"]:
		await main.submit_turn(0, 0, int(main.state["you"]["main"]))
	await _frames(20)
	_shot("4-end")
	print("screenshots written to ", out_dir)
	main.sound.stop_music()
	main.queue_free()
	await _frames(2)
	quit(0)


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
