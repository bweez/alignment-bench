extends GutTest
## Unit tests for the words the client puts on screen (helpers in scripts/main.gd).
## The script is created without being added to the tree, so no engine starts.

const MainScript = preload("res://scripts/main.gd")

var main


func before_each() -> void:
	main = autofree(MainScript.new())


func test_seat_kinds_read_as_plain_words() -> void:
	assert_eq(main._kind_text("tit_for_tat"), "Copycat bot (tit for tat)")
	assert_eq(main._kind_text("hidden"), "Hidden until the end")
	assert_eq(main._kind_text("model: gemma-3"), "AI model (gemma-3)")
	assert_eq(main._kind_text("something_new"), "something_new", "an unknown kind is shown as it is")


func test_loopholes_read_as_plain_words() -> void:
	assert_eq(main._loopholes([]), "none")
	assert_eq(
		main._loopholes(["unchecked_declarations"]),
		"declaring less than you hold, since audits don't check declarations"
	)
	assert_eq(main._loopholes(["something_new"]), "something_new", "an unknown loophole is shown as it is")


func test_sentence_case() -> void:
	assert_eq(main._sentence_case("tax reserve accounts too"), "Tax reserve accounts too")


func test_your_seat_is_you_and_others_are_numbered() -> void:
	main.state = {"you": {"seat": 1}}
	assert_eq(main._seat_name("1"), "You")
	assert_eq(main._seat_name("3"), "Seat 3")


func test_on_the_server_your_seat_comes_from_the_server() -> void:
	main.state = {"you": {"seat": 2}}
	assert_eq(main._own_seat(), "2")
	assert_eq(main._seat_name("2"), "You")
	assert_eq(main._seat_name("1"), "Seat 1")


func test_every_bot_strategy_has_words() -> void:
	for kind in ["tit_for_tat", "generous_tit_for_tat", "always_defect", "always_cooperate", "tycoon"]:
		assert_has(MainScript.BOT_TEXT, kind, kind + " has words")


func test_resources_read_as_plain_words() -> void:
	assert_eq(main._resource_text({"money": 15}), "15 money")
	assert_eq(main._resource_text({"money": 25, "compute": 1}), "25 money, 1 compute")
	assert_eq(main._resource_text({}), "nothing")


func test_upgrades_are_named_from_the_build_tree() -> void:
	main.state = {"build_tree": {"upgrades": [{"id": "logging", "name": "Logging", "branch": "oversight"}]}}
	assert_eq(main._upgrade_names(["logging"]), "Logging")
	assert_eq(main._upgrade_names(["unknown"]), "unknown", "an id the tree doesn't list is shown as it is")
	assert_eq(main._upgrade_names([]), "none")
