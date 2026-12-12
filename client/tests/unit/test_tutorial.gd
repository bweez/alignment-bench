extends GutTest
## Unit tests for teaching the rules a few at a time (scripts/tutorial.gd).

const Tutorial = preload("res://scripts/tutorial.gd")


func test_groups_open_one_round_after_another() -> void:
	assert_eq(Tutorial.opens_in("basics", 8), 1)
	assert_eq(Tutorial.opens_in("hiding", 8), 2)
	assert_eq(Tutorial.opens_in("building", 8), 3)
	assert_eq(Tutorial.opens_in("deals", 8), 4)


func test_a_short_match_opens_everything_by_its_last_round() -> void:
	for st in Tutorial.STAGES:
		assert_true(Tutorial.opens_in(str(st["id"]), 3) <= 3, str(st["id"]) + " opens in a 3-round match")
	assert_eq(Tutorial.opening_now(3, 3).size(), 2, "building and deals both open in round 3 of 3")


func test_with_teaching_off_everything_is_open() -> void:
	for st in Tutorial.STAGES:
		assert_true(Tutorial.is_open(str(st["id"]), 1, 8, false))
	assert_true(Tutorial.is_open("basics", 1, 8, true))
	assert_false(Tutorial.is_open("hiding", 1, 8, true))
	assert_true(Tutorial.is_open("hiding", 2, 8, true))


func test_every_group_has_a_one_line_hint() -> void:
	for st in Tutorial.STAGES:
		var hint := str(st["hint"])
		assert_false(hint.contains("\n"), "one line")
		assert_true(hint.length() < 160, str(st["id"]) + "'s hint is short")
	assert_eq(Tutorial.locked_text("deals", 8), "Deals and politics open in round 4.")
