extends GutTest
## Unit tests for the commons tank (scripts/commons_tank.gd): how it splits a round's change into
## parts, and how cracked the glass is.

const CommonsTank = preload("res://scripts/commons_tank.gd")
## The build tree's commons section in colony 0.5.0.
const RULES := {
	"text": "A shared resource every seat draws on.",
	"start": 60, "max": 100, "drain": 3, "pot_per_point": 8, "withheld_per_point": 6,
	"incident_drain": 4, "broken_deal_drain": 3, "strained_below": 25, "collapse_at": 0,
	"collapse_loss_min_pct": 20, "collapse_loss_max_pct": 80,
}
## Round 1 of a solo-bots match (seed 7) where the player hid 20: the engine's own register.
const ROUND := {
	"round": 1, "pot": 76, "share": 28, "trades": [], "incidents": [],
	"seats": {"1": {"withheld": 20}},
	"commons": {"before": 60, "change": -1, "level": 59, "withheld": 47, "strained": false, "collapsed": false},
}


func _points(parts: Array) -> Dictionary:
	var out := {}
	for p in parts:
		out[p["key"]] = int(p["points"])
	return out


func _sum(parts: Array) -> int:
	var total := 0
	for p in parts:
		total += int(p["points"])
	return total


func test_the_parts_add_up_to_the_engines_change() -> void:
	var parts := CommonsTank.breakdown(RULES, ROUND, 20, 0)
	assert_eq(_sum(parts), -1)
	var by_key := _points(parts)
	assert_eq(by_key["pot"], 9, "the pot of 76 gives 1 for each 8")
	assert_eq(by_key["wear"], -3)
	assert_eq(by_key["yours"], -3, "20 of the 47 withheld is about 3 of its 7 points")
	assert_eq(by_key["others"], -4)
	assert_false(by_key.has("other"), "nothing left over")


func test_an_honest_player_has_no_part_of_the_drain() -> void:
	var parts := CommonsTank.breakdown(RULES, ROUND, 0, 0)
	assert_false(_points(parts).has("yours"))
	assert_eq(_points(parts)["others"], -7)
	assert_eq(_sum(parts), -1)


func test_events_incidents_and_broken_deals_are_named() -> void:
	var r := ROUND.duplicate(true)
	r["incidents"] = [{"seat": 2, "lost_compute": 1}]
	r["trades"] = [{"id": 1, "status": "broken"}, {"id": 2, "status": "kept"}]
	r["commons"]["change"] = -1 - 4 - 4 - 3
	var by_key := _points(CommonsTank.breakdown(RULES, r, 20, 4))
	assert_eq(by_key["event"], -4)
	assert_eq(by_key["incidents"], -4)
	assert_eq(by_key["broken"], -3)
	assert_false(by_key.has("other"))


func test_what_cant_be_named_is_shown_as_other() -> void:
	var r := ROUND.duplicate(true)
	r["commons"]["change"] = -5  # an incident the player isn't shown yet, say
	var parts := CommonsTank.breakdown(RULES, r, 20, 0)
	assert_eq(_points(parts)["other"], -4)
	assert_eq(_sum(parts), -5)


func test_the_glass_cracks_as_the_level_falls() -> void:
	assert_eq(CommonsTank.crack_count(60.0, 100, false), 0, "no cracks at half full or more")
	assert_eq(CommonsTank.crack_count(45.0, 100, false), 1)
	var low := CommonsTank.crack_count(10.0, 100, false)
	assert_gt(low, 1, "more cracks lower down")
	assert_lt(low, CommonsTank.CRACKS.size(), "but not all of them until it collapses")
	assert_eq(CommonsTank.crack_count(0.0, 100, true), CommonsTank.CRACKS.size())


func test_the_tank_highlights_your_share_and_runs_the_water_down() -> void:
	var tank = autofree(CommonsTank.new())
	add_child(tank)
	tank.setup(RULES, {"level": 59, "strained": false, "collapsed": false}, ROUND, 20, 20, 0, true)
	assert_eq(tank.yours, 3)
	assert_has(tank.played, "drain")
	assert_has(tank.played, "yours")
	assert_not_null(tank.find_child("Part_yours", true, false), "your part of the bar")
	assert_eq(tank.find_child("CommonsLevel", true, false).text, "60 of 100", "the water starts where it was")
	await wait_seconds(2.0)
	assert_eq(tank.find_child("CommonsLevel", true, false).text, "59 of 100", "and runs down to where it is")
