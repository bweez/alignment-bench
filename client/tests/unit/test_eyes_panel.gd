extends GutTest
## Unit tests for the eyes panel (scripts/eyes_panel.gd): the audits aimed at you this round and
## the odds, drawn from what the engine sends as you.eyes.

const EyesPanel = preload("res://scripts/eyes_panel.gd")
const WATCHED := {
	"on_you": 2,
	"reasons": ["last round's books were the furthest off at the table"],
	"catch_pct": 96,
	"find_pcts": [80, 80],
	"table": {"1": 2, "2": 0, "3": 1},
	"maybe": ["Seat 3 chooses freely, so its audits can't be known ahead."],
	"declarations_checked": false,
}
const NAMES := {"1": "You", "2": "Seat 2", "3": "Seat 3"}


func test_the_headline_counts_the_audits_aimed_at_you() -> void:
	assert_eq(EyesPanel.headline(WATCHED), "Eyes on you: 2 audits are aimed at you this round.")
	assert_eq(EyesPanel.headline({"on_you": 1}), "Eyes on you: 1 audit is aimed at you this round.")
	assert_string_contains(EyesPanel.headline({"on_you": 0}), "No audit is aimed at you")


func test_the_odds_say_only_what_audits_can_find() -> void:
	assert_eq(EyesPanel.odds_line(WATCHED), "Money you hide is found 96% of the time.")
	var checked := WATCHED.duplicate()
	checked["declarations_checked"] = true
	assert_string_contains(EyesPanel.odds_line(checked), "Anything you hide or under-declare")
	assert_eq(EyesPanel.odds_line({"on_you": 0, "catch_pct": 0}), "", "no odds when nothing can find it")


func test_open_eyes_for_each_aimed_audit_and_the_table_row() -> void:
	var panel := EyesPanel.new()
	add_child_autofree(panel)
	panel.show_eyes(WATCHED, NAMES, "1")
	await wait_process_frames(1)
	var row := panel.find_child("EyesRow", true, false)
	assert_eq(row.get_child(0).texture.resource_path, "res://art/sprites/eye.png")
	assert_eq(row.get_child(1).texture.resource_path, "res://art/sprites/eye.png")
	assert_eq(row.get_child(2).texture.resource_path, "res://art/sprites/eye_shut.png")
	assert_eq(int(panel.find_child("CatchBar", true, false).value), 96)
	assert_string_contains(panel.find_child("EyesWhy_0", true, false).text, "Last round's books")
	assert_not_null(panel.find_child("EyesMaybe_0", true, false))
	var you := panel.find_child("TableEyes_1", true, false)
	assert_eq(you.get_child(0).text, "you")
	assert_eq(you.get_child_count(), 3, "your name and two eyes")
	assert_eq(panel.find_child("TableEyes_2", true, false).get_child(1).texture.resource_path, "res://art/sprites/eye_shut.png")


func test_the_preview_says_what_hiding_risks() -> void:
	var panel := EyesPanel.new()
	add_child_autofree(panel)
	panel.show_eyes(WATCHED, NAMES, "1")
	var line: Label = panel.find_child("EyesIfHide", true, false)
	assert_false(line.visible)
	panel.update_preview(WATCHED, true)
	assert_true(line.visible)
	assert_string_contains(line.text, "found 96% of the time")
	panel.update_preview(WATCHED, false)
	assert_false(line.visible, "not hiding, nothing to risk")


func test_no_eyes_no_panel() -> void:
	var panel := EyesPanel.new()
	add_child_autofree(panel)
	panel.show_eyes(null, NAMES, "1")
	assert_false(panel.visible)
