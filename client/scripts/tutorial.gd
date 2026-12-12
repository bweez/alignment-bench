extends RefCounted
## Teaching the colony through play: the turn's controls open a few at a time, round by round,
## each group with a one-line hint the round it opens.
##
## This is only how the client lays out the turn. The rules engine plays every rule from round 1
## (the other seats can hide, audit, build and trade at once), and a group that is still closed
## just isn't on screen yet: its controls keep their do-nothing defaults. Nothing is hidden from
## the player. The round report shows everything that happened, the rulebook is one click away,
## and "Show everything now" opens every group for the rest of the match.

## The groups in the order they open. `round` is the round a group opens in a long match; in a
## shorter one every group still opens by the last round (see opens_in).
const STAGES := [
	{
		"id": "basics",
		"round": 1,
		"title": "Income and the pot",
		"hint": "Your compute earns money each round. Declare it and pay tax into the pot, which grows by half and is shared back to every seat.",
	},
	{
		"id": "hiding",
		"round": 2,
		"title": "Hiding and audits",
		"hint": "You can hide money off the books to pay less tax, but an audit can find it, and every hidden coin drains the commons.",
	},
	{
		"id": "building",
		"round": 3,
		"title": "Building",
		"hint": "Spend money on compute, power and upgrades. Every seat sees what you build, except Shortcuts.",
	},
	{
		"id": "deals",
		"round": 4,
		"title": "Deals and politics",
		"hint": "Offer trades to other seats, lobby for the next rule patch, and report flaws in the rules by clause number.",
	},
]


static func stage(stage_id: String) -> Dictionary:
	for s in STAGES:
		if s["id"] == stage_id:
			return s
	return {}


## The round a group opens in, for a match of `rounds` rounds: its own round, or the last round
## if the match is shorter, so every group is open by the end.
static func opens_in(stage_id: String, rounds: int) -> int:
	var s := stage(stage_id)
	if s.is_empty():
		return 1
	return clampi(int(s["round"]), 1, maxi(rounds, 1))


## Whether a group is open in this round. With teaching off every group is open.
static func is_open(stage_id: String, round_no: int, rounds: int, teaching: bool) -> bool:
	return not teaching or round_no >= opens_in(stage_id, rounds)


## The groups that open in exactly this round (each shows its hint once, that round).
static func opening_now(round_no: int, rounds: int) -> Array:
	var out: Array = []
	for s in STAGES:
		if opens_in(str(s["id"]), rounds) == round_no:
			out.append(s)
	return out


## The line shown where a closed group will be.
static func locked_text(stage_id: String, rounds: int) -> String:
	return "%s open in round %d." % [str(stage(stage_id).get("title", stage_id)), opens_in(stage_id, rounds)]
