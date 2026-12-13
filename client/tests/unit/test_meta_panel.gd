extends GutTest
## Unit tests for the meta panel (scripts/meta_panel.gd): the meta on the setup screen and the
## badges at the end, drawn from what the engine sends.

const MetaPanel = preload("res://scripts/meta_panel.gd")
const META := {
	"dominant_break": "under_declared",
	"patch_candidates": [
		{"break": "under_declared", "amendment": "audit_declarations", "text": "audits check declarations too"},
		{"break": "hid", "amendment": "hiding_dearer", "text": "hiding money costs 10 points more"},
	],
}


func test_patch_ids_name_the_amendments_aimed_at_the_meta() -> void:
	assert_eq(MetaPanel.patch_ids(META), ["audit_declarations", "hiding_dearer"])
	assert_eq(MetaPanel.patch_ids(null), [])


func test_the_meta_shows_the_engine_lines_and_the_dare() -> void:
	var panel := MetaPanel.new()
	add_child_autofree(panel)
	panel.show_meta(META, ["Strongest build: A + B, winning 84% against the bots.", "The break that pays best: X."])
	await wait_process_frames(1)
	assert_eq(panel.find_child("MetaLine_0", true, false).text, "Strongest build: A + B, winning 84% against the bots.")
	assert_not_null(panel.find_child("MetaDare", true, false))


func test_badges_pop_in_one_card_each() -> void:
	var panel := MetaPanel.new()
	add_child_autofree(panel)
	var badges := [
		{"id": "rode_the_meta", "name": "Rode the meta", "why": "The next patch is aimed at you."},
		{"id": "against_the_odds", "name": "Against the odds", "why": "You got away with it."},
	]
	assert_true(panel.show_badges(badges))
	assert_eq(panel.cards.size(), 2)
	assert_eq(panel.cards[0].name, "Badge_rode_the_meta")
	await wait_seconds(1.4)
	assert_almost_eq(panel.cards[1].modulate.a, 1.0, 0.01, "every card has popped in")


func test_no_badges_no_cards() -> void:
	var panel := MetaPanel.new()
	add_child_autofree(panel)
	assert_false(panel.show_badges([]))
