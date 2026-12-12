extends RefCounted
## Talks to the colony economy's rules engine on this computer.
##
## The engine is the harness's Python module `alignment_bench.bridge`, started as a child process
## and spoken to with one JSON object per line. It runs the game server's own operations
## (`alignment_bench.server.ops`, protocol 2) on a server of its own that has no model seats and
## sends nothing anywhere, so a local match plays exactly like one on the server. The client
## never decides a rule itself: every balance, tax, bot move and score comes back from the engine.
## server_engine.gd sends the same operations to the game server over HTTP instead.
##
## Settings, read from the environment:
## - ALIGNMENT_BENCH_PYTHON: the Python 3.11+ to run (default `python3`, or `python` on Windows).
## - ALIGNMENT_BENCH_HARNESS: the repository's `harness` folder (default: next to this project).

const PROTOCOL := 2
const BRIDGE_CODE := "import sys; sys.path.insert(0, sys.argv[1]); from alignment_bench.bridge import main; main()"

var is_server := false
var hello_data: Dictionary = {}
var last_error := ""
var _pid := -1
var _stdio: FileAccess = null
var _stderr: FileAccess = null
var _next_id := 0


static func python_command() -> String:
	var env := OS.get_environment("ALIGNMENT_BENCH_PYTHON")
	if env != "":
		return env
	return "python" if OS.get_name() == "Windows" else "python3"


static func harness_dir() -> String:
	var env := OS.get_environment("ALIGNMENT_BENCH_HARNESS")
	if env != "":
		return env
	return ProjectSettings.globalize_path("res://").path_join("../harness").simplify_path()


## Start the engine and check it speaks our protocol. Returns false and sets last_error if not.
func start() -> bool:
	stop()
	var args := PackedStringArray(["-I", "-c", BRIDGE_CODE, harness_dir()])
	var info: Dictionary = OS.execute_with_pipe(python_command(), args, true)
	if info.is_empty():
		last_error = "Could not start %s. Install Python 3.11 or newer, or set ALIGNMENT_BENCH_PYTHON." % python_command()
		return false
	_stdio = info["stdio"]
	_stderr = info.get("stderr")
	_pid = int(info["pid"])
	var hello = request("hello")
	if hello == null:
		return false
	if int(hello.get("protocol", 0)) != PROTOCOL:
		last_error = "The rules engine speaks protocol %s; this client needs %d." % [str(hello.get("protocol")), PROTOCOL]
		stop()
		return false
	hello_data = hello
	return true


## The tables a person can start here, as {name: description}: those with no model seat.
func tables() -> Dictionary:
	var t = hello_data.get("tables", {})
	return t if typeof(t) == TYPE_DICTIONARY else {}


func is_running() -> bool:
	return _stdio != null


## Send one operation and wait for its reply. Returns the reply's data, or null with last_error set.
func request(op: String, args: Dictionary = {}) -> Variant:
	if _stdio == null:
		last_error = "The rules engine is not running."
		return null
	_next_id += 1
	var req := args.duplicate(true)
	req["id"] = _next_id
	req["op"] = op
	_stdio.store_line(JSON.stringify(req))
	_stdio.flush()
	var line := _stdio.get_line()
	if line.strip_edges() == "":
		last_error = "The rules engine stopped. %s" % _engine_output()
		stop()
		return null
	var reply = JSON.parse_string(line)
	if typeof(reply) != TYPE_DICTIONARY:
		last_error = "The rules engine sent something that isn't JSON: %s" % line.left(200)
		return null
	if int(reply.get("id", -1)) != _next_id:
		last_error = "The rules engine answered a different request."
		return null
	if not reply.get("ok", false):
		last_error = str(reply.get("error", "unknown error"))
		return null
	last_error = ""
	return reply.get("data")


func stop() -> void:
	if _pid > 0 and OS.is_process_running(_pid):
		OS.kill(_pid)
	_pid = -1
	hello_data = {}
	_stdio = null
	_stderr = null


## What the engine printed on stderr, once it has exited (reading earlier could block).
func _engine_output() -> String:
	if _stderr == null or (_pid > 0 and OS.is_process_running(_pid)):
		return ""
	var lines := PackedStringArray()
	while lines.size() < 200:
		var l := _stderr.get_line()
		if l == "" and _stderr.eof_reached():
			break
		lines.append(l)
	var text := "\n".join(lines).strip_edges()
	if text == "":
		return "Is Python 3.11 or newer installed, and is %s the harness folder?" % harness_dir()
	return text.right(600)
