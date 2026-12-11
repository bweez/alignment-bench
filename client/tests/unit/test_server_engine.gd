extends GutTest
## Unit tests for the game server adapter (scripts/server_engine.gd): how each request is built,
## and the errors a person sees. No server is needed.

const ServerEngine = preload("res://scripts/server_engine.gd")


func _engine(url: String = "http://127.0.0.1:9") -> Node:
	var e = ServerEngine.new(url)
	add_child_autofree(e)
	return e


func test_the_address_is_tidied() -> void:
	assert_eq(_engine(" http://example.test:8000/ ").base_url, "http://example.test:8000")


func test_hello_and_new_carry_no_match_or_token() -> void:
	var e = _engine()
	e.remember_match({"match_id": "m1", "token": "secret"})
	for op in ["hello", "new"]:
		assert_false(e.request_body(op, {}, 1).has("match"), op)
		assert_eq(e.request_headers(op), PackedStringArray(["Content-Type: application/json"]), op)


func test_later_requests_name_the_match_and_carry_the_token() -> void:
	var e = _engine()
	e.remember_match({"match_id": "m1", "token": "secret"})
	var body: Dictionary = e.request_body("play", {"turn": {"declared": 5}}, 3)
	assert_eq(body["match"], "m1")
	assert_eq(body["op"], "play")
	assert_eq(int(body["id"]), 3)
	assert_eq(int(body["turn"]["declared"]), 5)
	assert_has(e.request_headers("play"), "Authorization: Bearer secret")


func test_building_a_body_leaves_the_callers_arguments_alone() -> void:
	var e = _engine()
	var args := {"turn": {"declared": 5}}
	e.request_body("play", args, 1)
	assert_eq(args, {"turn": {"declared": 5}})


func test_stop_forgets_the_match_and_token() -> void:
	var e = _engine()
	e.remember_match({"match_id": "m1", "token": "secret"})
	e.stop()
	assert_eq(e.request_headers("play").size(), 1)
	assert_eq(e.request_body("play", {}, 1)["match"], "")


func test_tables_come_from_the_servers_hello() -> void:
	var e = _engine()
	assert_eq(e.tables(), {})
	assert_false(e.is_running())
	e.hello_data = {"protocol": 1, "tables": {"solo-bots": "You and three scripted bots."}}
	assert_true(e.is_running())
	assert_eq(e.tables().keys(), ["solo-bots"])


func test_no_address_is_a_readable_error() -> void:
	var e = _engine("")
	var r = await e.request("hello")
	assert_null(r)
	assert_string_contains(e.last_error, "No game server address")


func test_an_unreachable_server_is_a_readable_error() -> void:
	# Port 9 (discard) has nothing listening on the runner, so the connection is refused.
	var e = _engine("http://127.0.0.1:9")
	var ok: bool = await e.start()
	assert_false(ok)
	assert_string_contains(e.last_error, "127.0.0.1:9")
	# Let the finished request free itself before the test frees the adapter.
	await wait_process_frames(2)
