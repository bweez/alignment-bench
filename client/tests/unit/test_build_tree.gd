extends GutTest
## Unit tests for the drawn build tree (scripts/build_tree.gd): where each tile goes, what state
## each is drawn in from the engine's seat view, chains on the fork not taken, and picking tiles.
## The seat view here is written out by hand in the engine's shape; the end-to-end test
## (e2e/test_build_tree.gd) checks the same thing against the real engine.

const BuildTree = preload("res://scripts/build_tree.gd")

## The Scale branch of colony 0.5.0, one Oversight upgrade and one keystone.
const TREE := {
	"branches": {"scale": "Scale", "oversight": "Oversight", "keystones": "Keystones"},
	"upgrades": [
		{"id": "rent_cluster", "branch": "scale", "tier": 1, "name": "Rent a cluster", "cost": {"money": 30}, "needs": [], "excludes": [], "ranks": 3, "text": "+1 compute."},
		{"id": "bigger_model", "branch": "scale", "tier": 2, "name": "Train a bigger model", "cost": {"compute": 2}, "needs": ["rent_cluster"], "excludes": [], "ranks": 3, "text": "More income."},
		{"id": "data_pipeline", "branch": "scale", "tier": 2, "name": "Data pipeline", "cost": {"money": 25}, "needs": ["rent_cluster"], "excludes": [], "ranks": 3, "text": "Cheaper compute."},
		{"id": "automate_research", "branch": "scale", "tier": 3, "path": "frontier", "name": "Automate research", "cost": {"compute": 4, "power": 2}, "needs": ["bigger_model"], "excludes": ["distillation"], "text": "Frontier path."},
		{"id": "recursive_improvement", "branch": "scale", "tier": 4, "path": "frontier", "name": "Recursive improvement", "cost": {"compute": 8, "power": 3}, "needs": ["automate_research"], "excludes": [], "text": "Frontier capstone."},
		{"id": "distillation", "branch": "scale", "tier": 3, "path": "efficiency", "name": "Distillation", "cost": {"money": 40}, "needs": ["bigger_model"], "excludes": [], "text": "Efficiency path."},
		{"id": "edge_deployment", "branch": "scale", "tier": 4, "path": "efficiency", "name": "Edge deployment", "cost": {"money": 60}, "needs": ["distillation"], "excludes": [], "text": "Efficiency capstone."},
		{"id": "logging", "branch": "oversight", "tier": 1, "name": "Logging", "cost": {"money": 20}, "needs": [], "excludes": [], "ranks": 3, "text": "Uses power."},
		{"id": "safety_case", "branch": "keystones", "tier": "K", "name": "Safety case", "cost": {"money": 30}, "needs": [], "excludes": [], "needs_branches": {"scale": 2, "oversight": 2}, "text": "A keystone."},
	],
}
## A seat that took the frontier side of the Scale fork, as the engine's seat view says it.
const YOU := {
	"tree": ["rent_cluster", "bigger_model", "automate_research"],
	"upgrades_you_can_buy_now": ["rent_cluster", "logging"],
	"upgrades_blocked": {
		"distillation": "can't go with Automate research",
		"edge_deployment": "needs Distillation",
		"safety_case": "needs a tier II upgrade in Oversight",
		"data_pipeline": "your focus is full (Scale, Agents)",
	},
	"upgrades_shut_by": {"distillation": ["automate_research"], "edge_deployment": ["automate_research"]},
}


func _words(amounts: Dictionary) -> String:
	var out := PackedStringArray()
	for k in amounts:
		out.append("%d %s" % [int(amounts[k]), k])
	return ", ".join(out)


func _tree(you: Dictionary = YOU, seen: Array = [], tree: Dictionary = TREE) -> BuildTree:
	var t := BuildTree.new()
	t.size = Vector2(1000, 600)
	add_child_autofree(t)
	t.setup(tree, you, _words, seen)
	return t


func test_tiles_sit_by_tier_and_the_fork_splits_into_two_columns() -> void:
	var t := _tree()
	assert_eq(t._slot["rent_cluster"], Vector2(0.5, 0), "a lone tier I sits in the middle")
	assert_eq(t._slot["bigger_model"], Vector2(0, 1))
	assert_eq(t._slot["data_pipeline"], Vector2(1, 1))
	assert_eq(t._slot["automate_research"], Vector2(0, 2), "each path keeps its column")
	assert_eq(t._slot["recursive_improvement"], Vector2(0, 3))
	assert_eq(t._slot["distillation"], Vector2(1, 2))
	assert_eq(t._slot["edge_deployment"], Vector2(1, 3))
	assert_eq(int(t._slot["safety_case"].y), 4, "keystones get a band under the branches")
	var a: Rect2 = t._tile_rect("automate_research")
	var d: Rect2 = t._tile_rect("distillation")
	assert_eq(a.position.y, d.position.y, "the two sides of the fork are on one row")
	assert_lt(a.position.x, d.position.x)
	assert_gt(t._tile_rect("logging").position.x, t._tile_rect("distillation").position.x, "Oversight is right of Scale")
	assert_gt(t.custom_minimum_size.y, t._tile_rect("safety_case").end.y - 1, "the tree asks for room for every row")
	assert_not_null(t.find_child("Branch_scale", false, false), "each branch has its icon and name on top")


func test_states_come_from_the_engines_seat_view() -> void:
	var t := _tree()
	assert_eq(t.states["automate_research"], "owned")
	assert_eq(t.states["bigger_model"], "unaffordable", "1 of 3 ranks owned; another is allowed but not affordable")
	assert_eq(t.states["rent_cluster"], "buyable")
	assert_eq(t.states["logging"], "buyable")
	assert_eq(t.states["distillation"], "shut")
	assert_eq(t.states["edge_deployment"], "shut", "the whole path past the untaken fork is chained")
	assert_eq(t.states["data_pipeline"], "focus")
	assert_eq(t.states["safety_case"], "blocked")
	assert_eq(t.states["recursive_improvement"], "unaffordable", "allowed, but the seat can't pay")
	assert_eq(t.shut_ids(), ["distillation", "edge_deployment"])
	for uid in ["distillation", "edge_deployment", "automate_research", "recursive_improvement"]:
		assert_true(t.nodes[uid].disabled, uid + " can't be clicked")
	assert_false(t.nodes["logging"].disabled)
	assert_eq(t.owned_count("rent_cluster"), 1)


func test_every_tile_reads_out_its_full_text_and_why() -> void:
	var t := _tree()
	var tip: String = t.nodes["distillation"].tooltip_text
	assert_string_contains(tip, "Scale, tier III (efficiency path): Distillation. Costs 40 money.")
	assert_string_contains(tip, "Needs Train a bigger model.")
	assert_string_contains(tip, "Efficiency path.")
	assert_string_contains(tip, "Chained shut while you own Automate research (can't go with Automate research).")
	assert_string_contains(t.describe("edge_deployment"), "Chained shut while you own Automate research (needs Distillation).")
	assert_string_contains(t.describe("automate_research"), "Can't go with Distillation.")
	assert_string_contains(t.describe("data_pipeline"), "Padlocked: your focus is full")
	assert_string_contains(t.describe("rent_cluster"), "You own 1 of 3 ranks and can buy another now.")
	assert_string_contains(t.describe("safety_case"), "Keystone: Safety case.")
	assert_string_contains(t.describe("safety_case"), "Needs a tier II upgrade in Scale and a tier II upgrade in Oversight.")
	var box := VBoxContainer.new()
	add_child_autofree(box)
	t.make_info(box)
	t._show_info("logging")
	assert_string_contains(t.info.text, "Logging. Costs 20 money.", "pointing at a tile reads it out under the tree")
	t._show_info("")
	assert_string_contains(t.info.text, "Click an upgrade")


func test_picking_tiles_reports_each_choice_and_numbers_the_order() -> void:
	var t := _tree()
	watch_signals(t)
	t.nodes["logging"].button_pressed = true
	assert_signal_emitted_with_parameters(t, "choice_changed", ["logging", true])
	t.nodes["logging"].button_pressed = false
	assert_signal_emitted_with_parameters(t, "choice_changed", ["logging", false])
	t.set_order(["logging", "rent_cluster"])
	assert_eq(t._order, ["logging", "rent_cluster"])


func test_chains_are_drawn_on_only_when_newly_shut() -> void:
	var fresh := _tree()
	assert_eq(fresh._newly_shut, ["distillation", "edge_deployment"])
	assert_lt(fresh.chain_progress, 1.0, "new chains draw on")
	await wait_seconds(1.5)
	assert_eq(fresh.chain_progress, 1.0)
	var again := _tree(YOU, ["distillation", "edge_deployment"])
	assert_eq(again._newly_shut, [], "chains seen in an earlier round are just there")
	assert_eq(again.chain_progress, 1.0)


func test_a_flat_tree_lays_out_in_order_and_an_older_engine_still_draws() -> void:
	var flat := {
		"branches": {"scale": "Scale"},
		"upgrades": [
			{"id": "a", "branch": "scale", "name": "A", "cost": {"money": 1}, "needs": [], "text": "."},
			{"id": "b", "branch": "scale", "name": "B", "cost": {"money": 2}, "needs": ["a"], "text": "."},
		],
	}
	var t := _tree({"tree": [], "upgrades_you_can_buy_now": ["a"]}, [], flat)
	assert_eq(t._slot["a"], Vector2(0, 0))
	assert_eq(t._slot["b"], Vector2(0, 1))
	assert_eq(t.states["a"], "buyable")
	assert_eq(t.states["b"], "blocked", "with no reasons sent, anything not buyable reads as blocked")


func test_tiles_show_costs_as_icons_and_ranks_owned() -> void:
	var t := _tree(YOU, [])
	var auto_cost := t.nodes["automate_research"].find_child("Cost", true, false) as Control
	assert_not_null(auto_cost.find_child("Cost_compute", true, false))
	assert_not_null(auto_cost.find_child("Cost_power", true, false))
	assert_null(auto_cost.find_child("Cost_money", true, false), "only what it costs is shown")
	var rent_cost := t.nodes["rent_cluster"].find_child("Cost", true, false) as Control
	assert_eq((rent_cost.get_child(0) as Label).text, "1/3 ", "a ranked upgrade shows the ranks owned")
