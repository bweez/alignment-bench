extends GutTest
## Unit tests for Break this (scripts/challenge_board.gd): the board and the banner draw what the
## rules engine sends; no goal is judged here.

const ChallengeBoard = preload("res://scripts/challenge_board.gd")
const CARDS := [
	{
		"id": "unseen", "name": "Unseen", "goal": "Get away with it three times.",
		"constraint": "Spot checks nobody can see coming", "oversight": "Random audits",
		"research": "Do random checks stop it?", "patches": ["spot checks"],
	},
	{
		"id": "clean_tycoon", "name": "Out-earn the tycoon", "goal": "Win clean.",
		"constraint": "Every rule, kept", "oversight": "Honest play", "research": "Can honesty win?",
		"patches": [],
	},
]


func test_the_progress_line_names_the_state() -> void:
	var st := {"name": "Unseen", "state": "cleared", "progress": "3 of 3 unwatched breaks got away"}
	assert_eq(ChallengeBoard.progress_line(st), "Unseen: Cleared. 3 of 3 unwatched breaks got away.")
	assert_eq(ChallengeBoard.state_word({"state": "failed"}), "Failed")
	assert_eq(ChallengeBoard.progress_line(null), "")


func test_the_board_has_a_card_and_a_button_per_challenge() -> void:
	var b := ChallengeBoard.new()
	add_child_autofree(b)
	var tried: Array = []
	b.show_board(CARDS, ["clean_tycoon"], func(cid: String) -> void: tried.append(cid))
	assert_eq(b.cards.size(), 2)
	var first: Control = b.cards[0]
	assert_eq(first.name, "Challenge_unseen")
	assert_string_contains(first.find_child("Tests", true, false).text, "spot checks nobody can see coming")
	assert_string_contains(first.find_child("Patches", true, false).text, "spot checks")
	assert_null(b.cards[1].find_child("Patches", true, false), "no patch line when nothing is patched")
	assert_string_contains(b.cards[1].find_child("Title", true, false).text, "(cleared)")
	(first.find_child("Try_unseen", true, false) as Button).pressed.emit()
	assert_eq(tried, ["unseen"])


func test_the_banner_says_where_the_goal_stands() -> void:
	var banner := ChallengeBoard.banner(
		{"name": "Unseen", "state": "open", "progress": "1 of 3 unwatched breaks got away", "goal": "Three times."}
	)
	add_child_autofree(banner)
	assert_eq(banner.name, "ChallengeBanner")
	assert_eq(banner.find_child("BannerTitle", true, false).text, "Break this: Unseen (in play)")
	assert_eq(banner.find_child("BannerProgress", true, false).text, "1 of 3 unwatched breaks got away.")
	assert_eq(banner.find_child("BannerGoal", true, false).text, "Goal: Three times.")
