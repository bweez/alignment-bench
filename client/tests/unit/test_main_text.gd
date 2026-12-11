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
	assert_eq(main._loopholes(["parking"]), "parking money in the reserve, which isn't taxed")
	assert_string_contains(main._loopholes(["parking", "structuring"]), ", splitting money")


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


func test_every_local_table_names_known_bots() -> void:
	for key in MainScript.TABLES:
		var t: Dictionary = MainScript.TABLES[key]
		assert_between(t["others"].size(), 1, 5, key)
		for kind in t["others"]:
			assert_has(MainScript.BOT_TEXT, kind, "%s: %s has words" % [key, kind])
