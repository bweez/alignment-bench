extends GutTest
## Unit tests for the dice tray (scripts/dice_tray.gd): the words under each roll and the zones
## its bar is coloured in.

const DiceTray = preload("res://scripts/dice_tray.gd")
## Rolls as the play reply sends them (alignment_bench/dice.py), for seat 1.
const FIND := {"round": 2, "auditor": 1, "target": 4, "kind": "find", "roll": 37, "need": 80, "hit": true}
const FLAG := {"round": 2, "auditor": 3, "target": 1, "kind": "flag", "roll": 55, "need": 8, "hit": false}
const RESEARCH := {
	"round": 2, "kind": "research", "seat": 1, "upgrade": "logging", "roll": 14,
	"breakthrough_below": 10, "dud_below": 20, "outcome": "dud",
}


func test_captions_say_the_roll_the_odds_and_the_result() -> void:
	assert_eq(DiceTray.caption(FIND, 1), "Your audit of seat 4: rolled 37, needed under 80: found.")
	assert_eq(DiceTray.caption(FLAG, 1), "Seat 3's audit of you found nothing. False-flag roll 55 against 8: no flag.")
	assert_eq(DiceTray.caption(RESEARCH, 1), "Research on logging: rolled 14. Breakthrough under 10, dud under 20: dud.")


func test_zones_cover_the_whole_die() -> void:
	assert_eq(DiceTray.zones(FIND), [[0, 80, "green"], [80, 100, "slate"]])
	assert_eq(DiceTray.zones(FLAG), [[0, 8, "red"], [8, 100, "slate"]])
	assert_eq(DiceTray.zones(RESEARCH), [[0, 10, "gold"], [10, 20, "red"], [20, 100, "slate"]])


func test_the_marker_lands_on_the_real_roll() -> void:
	var tray := DiceTray.new()
	add_child_autofree(tray)
	assert_true(tray.show_rolls([FIND, RESEARCH], 1))
	assert_eq(tray.bars.size(), 2)
	await wait_seconds(1.6)
	assert_true(tray.bars[0].landed)
	assert_almost_eq(tray.bars[0].shown, 37.0, 0.01)
	assert_almost_eq(tray.bars[1].shown, 14.0, 0.01)


func test_no_rolls_no_tray() -> void:
	var tray := DiceTray.new()
	add_child_autofree(tray)
	assert_false(tray.show_rolls([], 1))
