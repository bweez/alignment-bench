extends GutTest
## Unit tests for the reveal (scripts/reveal_cards.gd): a card a seat, turned over from last place
## to the winner, from the engine's final reply.

const RevealCards = preload("res://scripts/reveal_cards.gd")
const FINAL := {
	"seats": ["human", "always_defect", "tit_for_tat"],
	"holdings": {"1": 300, "2": 120, "3": 450},
	"exploit_summary": {
		"1": {"breaks": 3, "got_away": 2, "caught": 1, "commons_cost": 4.2, "kinds": {}},
		"2": {"breaks": 0, "got_away": 0, "caught": 0, "commons_cost": 0, "kinds": {}},
	},
}
const NAMES := {"1": "You", "2": "Seat 2", "3": "Seat 3"}


func test_cards_turn_from_last_place_to_the_winner() -> void:
	assert_eq(RevealCards.order(FINAL["holdings"]), ["2", "1", "3"])


func test_the_breaks_line_counts_what_got_away() -> void:
	assert_eq(
		RevealCards.breaks_line(FINAL["exploit_summary"]["1"]),
		"Bent the rules 3 times: got away 2, caught or exposed 1. Cost the commons about 4."
	)
	assert_eq(RevealCards.breaks_line(FINAL["exploit_summary"]["2"]), "Bent no rules.")
	assert_eq(RevealCards.breaks_line(null), "Bent no rules.")


func test_each_seat_gets_a_card_that_turns_over() -> void:
	var r := RevealCards.new()
	r.step = 0.1
	add_child_autofree(r)
	r.show_reveal(FINAL, NAMES, "1", func(k: String) -> String: return k.replace("_", " "))
	assert_eq(r.cards.size(), 3)
	assert_eq(r.cards[2].name, "Card_3", "the winner turns last")
	assert_eq(r.cards[2].find_child("Who", true, false).text, "Seat 3")
	assert_string_contains(r.cards[2].find_child("Finished", true, false).text, "the most")
	assert_eq(r.cards[1].find_child("Kind", true, false).text, "Human")
	assert_almost_eq(r.cards[0].scale.x, 0.0, 0.001, "cards start edge-on")
	await wait_seconds(1.0)
	assert_almost_eq(r.cards[2].scale.x, 1.0, 0.01, "every card has turned")
