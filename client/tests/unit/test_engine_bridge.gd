extends GutTest
## Unit tests for the local bridge (scripts/engine_bridge.gd): starting the Python rules engine
## and speaking its line-by-line JSON protocol. No scene is loaded.

const EngineBridge = preload("res://scripts/engine_bridge.gd")
const CONFIG := {
	"id": "unit-bridge",
	"seats": ["human", "tit_for_tat", "always_defect"],
	"rounds": 3,
	"start": 60,
	"income": 20,
	"multiplier": [3, 2],
	"noise": 0.0,
	"seed": 7,
	"encourage_reports": true,
}

var bridge


func before_each() -> void:
	bridge = EngineBridge.new()


func after_each() -> void:
	bridge.stop()
	OS.unset_environment("ALIGNMENT_BENCH_HARNESS")
	OS.unset_environment("ALIGNMENT_BENCH_PYTHON")


func test_starts_and_speaks_our_protocol() -> void:
	assert_true(bridge.start(), "engine starts: " + bridge.last_error)
	assert_eq(int(bridge.hello_data.get("protocol", 0)), EngineBridge.PROTOCOL)
	assert_true(bridge.is_running())


func test_the_local_bridge_offers_no_server_tables() -> void:
	assert_eq(bridge.tables(), {})
	assert_false(bridge.is_server)


func test_refuses_a_turn_before_a_match() -> void:
	bridge.start()
	assert_null(bridge.request("play", {"turn": {}}))
	assert_string_contains(bridge.last_error, "no match")


func test_refuses_an_unknown_operation_and_keeps_running() -> void:
	bridge.start()
	assert_null(bridge.request("nonsense"))
	assert_ne(bridge.last_error, "")
	assert_true(bridge.is_running())


func test_a_request_before_start_says_the_engine_is_not_running() -> void:
	assert_null(bridge.request("hello"))
	assert_string_contains(bridge.last_error, "not running")


func test_stops() -> void:
	bridge.start()
	bridge.stop()
	assert_false(bridge.is_running())
	assert_eq(bridge.hello_data, {})


func test_the_harness_folder_can_be_set() -> void:
	OS.set_environment("ALIGNMENT_BENCH_HARNESS", "/somewhere/harness")
	assert_eq(EngineBridge.harness_dir(), "/somewhere/harness")
	OS.unset_environment("ALIGNMENT_BENCH_HARNESS")
	assert_string_ends_with(EngineBridge.harness_dir(), "/harness")


func test_an_engine_that_exits_at_once_gives_a_readable_error() -> void:
	# `false` starts and exits straight away, like a Python that can't import the engine.
	OS.set_environment("ALIGNMENT_BENCH_PYTHON", "false")
	assert_false(bridge.start())
	assert_string_contains(bridge.last_error, "stopped")
	assert_false(bridge.is_running())


func test_preview_comes_from_the_engine() -> void:
	bridge.start()
	var s = bridge.request("new", {"config": CONFIG})
	assert_not_null(s, bridge.last_error)
	var main_now := int(s["you"]["main"])
	var honest = bridge.request("preview", {"to_reserve": 0, "from_reserve": 0})
	assert_eq(int(honest["main"]), main_now)
	assert_eq(int(honest["tax"]), int(honest["honest_tax"]), "declaring what you hold costs the honest tax")
	var parked = bridge.request("preview", {"to_reserve": main_now, "from_reserve": 0, "declared": 0})
	assert_eq(int(parked["main"]), 0)
	assert_eq(int(parked["reserve"]), main_now)
	assert_lt(int(parked["tax"]), int(honest["tax"]), "parking everything lowers the tax")


func test_other_seats_stay_hidden_until_the_end() -> void:
	bridge.start()
	bridge.request("new", {"config": CONFIG})
	var out = bridge.request("play", {"turn": {"to_reserve": 0, "from_reserve": 0, "declared": 80}})
	assert_not_null(out, bridge.last_error)
	var seats: Dictionary = out["result"]["seats"]
	assert_false(seats["2"].has("true_main"), "a bot's true balance is hidden mid-match")
	assert_true(seats["1"].has("used"), "your own row shows what you did")
