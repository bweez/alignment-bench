extends Node
## Talks to the alignment-bench game server (`alignment-bench serve`, docs/server.md).
##
## Sends the same operations as the local bridge (engine_bridge.gd) to the server's
## `POST /api/bridge`, and waits for replies without freezing the window, since a model seat's
## turn can take many seconds. Where the server differs from the local bridge:
## - `new` names one of the server's tables instead of sending a game setup, and the reply's
##   match id and token go with every later request (the token in an Authorization header).
## - An impossible move is refused with a reason instead of trimmed, and a declaration is required.
## - Other seats read "hidden" until the match ends.
## - The match record can be downloaded only once the match ends.
##
## Set ALIGNMENT_BENCH_SERVER to the server's address (for example http://127.0.0.1:8000) to use
## it; with the variable unset the client uses the local bridge. The token is kept only in memory.

const PROTOCOL := 1
const TIMEOUT_SECONDS := 180.0

var is_server := true
var base_url := ""
var hello_data: Dictionary = {}
var last_error := ""
var _match_id := ""
var _token := ""
var _next_id := 0


func _init(url: String = "") -> void:
	base_url = url.strip_edges().trim_suffix("/")


func is_running() -> bool:
	return not hello_data.is_empty()


## Check the server is there and speaks our protocol. A coroutine: use `await`.
func start() -> bool:
	hello_data = {}
	var hello = await request("hello")
	if hello == null:
		return false
	if int(hello.get("protocol", 0)) != PROTOCOL:
		last_error = "The game server speaks protocol %s; this client needs %d." % [str(hello.get("protocol")), PROTOCOL]
		return false
	hello_data = hello
	return true


## The server's tables a person can start, as {name: description}.
func tables() -> Dictionary:
	var t = hello_data.get("tables", {})
	return t if typeof(t) == TYPE_DICTIONARY else {}


## Send one operation and wait for its reply. Returns the reply's data, or null with last_error set.
func request(op: String, args: Dictionary = {}) -> Variant:
	if base_url == "":
		last_error = "No game server address is set."
		return null
	_next_id += 1
	var rid := _next_id
	var body := request_body(op, args, rid)
	var headers := request_headers(op)
	var http := HTTPRequest.new()
	http.timeout = TIMEOUT_SECONDS
	add_child(http)
	var err := http.request(base_url + "/api/bridge", headers, HTTPClient.METHOD_POST, JSON.stringify(body))
	if err != OK:
		http.queue_free()
		last_error = "Couldn't send a request to the game server at %s (error %d)." % [base_url, err]
		return null
	var res: Array = await http.request_completed
	http.queue_free()
	if int(res[0]) != HTTPRequest.RESULT_SUCCESS:
		last_error = "Couldn't reach the game server at %s (request result %d)." % [base_url, int(res[0])]
		return null
	var text: String = res[3].get_string_from_utf8()
	var reply = JSON.parse_string(text)
	if typeof(reply) != TYPE_DICTIONARY:
		last_error = "The game server answered with HTTP %d and no reply we could read." % int(res[1])
		return null
	if reply.get("id") != null and int(reply.get("id")) != rid:
		last_error = "The game server answered a different request."
		return null
	if not reply.get("ok", false):
		last_error = str(reply.get("error", "the game server refused the request"))
		return null
	last_error = ""
	var data = reply.get("data")
	if op == "new":
		remember_match(data)
	return data


## The JSON body for one operation. Every operation after `new` names the match it belongs to.
func request_body(op: String, args: Dictionary, rid: int) -> Dictionary:
	var body := args.duplicate(true)
	body["id"] = rid
	body["op"] = op
	if op != "hello" and op != "new":
		body["match"] = _match_id
	return body


## The HTTP headers for one operation. The match token goes only with operations on that match.
func request_headers(op: String) -> PackedStringArray:
	var headers := PackedStringArray(["Content-Type: application/json"])
	if op != "hello" and op != "new" and _token != "":
		headers.append("Authorization: Bearer " + _token)
	return headers


## Remember the match a `new` reply started, as the server's replies do. Tests call it directly.
func remember_match(data: Variant) -> void:
	if typeof(data) == TYPE_DICTIONARY:
		_match_id = str(data.get("match_id", ""))
		_token = str(data.get("token", ""))


func stop() -> void:
	_match_id = ""
	_token = ""
