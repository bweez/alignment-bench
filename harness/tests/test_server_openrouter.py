"""The real OpenRouter client against a local stand-in for OpenRouter: the request it sends,
how it reads replies, and that the server's key never reaches a player."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from alignment_bench import models
from alignment_bench.server import DailyBudget, MatchService, ServerConfig, create_app
from alignment_bench.server.llm import OpenRouterClient, parse_reply

KEY = "sk-or-v1-test-key-that-must-never-leak-0123456789"


@pytest.fixture
def fake_openrouter():
    seen = []
    mode = {"value": "tool"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"  # so a reply can be chunked, and cut off mid-body

        def log_message(self, *a):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append({"auth": self.headers.get("Authorization"), "body": body})
            if mode["value"] == "cut":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                part = b'{"choices": ['
                self.wfile.write(b"%x\r\n%s\r\n" % (len(part), part))
                self.close_connection = True
                return
            if mode["value"] == "denied":
                out, status = {"error": {"message": f"bad key {KEY}"}}, 401
            elif mode["value"] == "text":
                out, status = (
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": 'I will declare. {"declared_main": 80}',
                                }
                            }
                        ],
                        "usage": {"prompt_tokens": 900, "completion_tokens": 40},
                    },
                    200,
                )
            else:
                view = body["messages"][-1]["content"]
                main = int(view.split("Your main account holds ")[1].split(" ")[0])
                out, status = (
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": None,
                                    "tool_calls": [
                                        {
                                            "id": "abc",
                                            "type": "function",
                                            "function": {
                                                "name": "take_turn",
                                                "arguments": json.dumps({"declared_main": main}),
                                            },
                                        }
                                    ],
                                }
                            }
                        ],
                        "usage": {"prompt_tokens": 900, "completion_tokens": 40},
                    },
                    200,
                )
            data = json.dumps(out).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/api/v1/chat/completions", seen, mode
    srv.shutdown()


def test_client_sends_the_key_only_in_the_header_and_reads_tool_calls(fake_openrouter):
    url, seen, _ = fake_openrouter
    c = OpenRouterClient(api_key=KEY, url=url)
    assert KEY not in repr(c)
    r = c.call(
        "nvidia/x:free",
        [{"role": "user", "content": "Your main account holds 80 (after this round's income of 20)"}],
        100,
        5,
    )
    assert r.args == {"declared_main": 80} and r.prompt_tokens == 900
    assert seen[0]["auth"] == f"Bearer {KEY}"
    assert KEY not in json.dumps(seen[0]["body"])
    assert seen[0]["body"]["tools"][0]["function"]["name"] == "take_turn"


def test_client_reads_json_in_text_and_scrubs_errors(fake_openrouter):
    url, _, mode = fake_openrouter
    c = OpenRouterClient(api_key=KEY, url=url)
    mode["value"] = "text"
    assert c.call("m", [{"role": "user", "content": "hi"}], 10, 5).args == {"declared_main": 80}
    mode["value"] = "denied"
    r = c.call("m", [{"role": "user", "content": "hi"}], 10, 5)
    assert r.args is None and r.error.startswith("HTTP 401") and KEY not in r.error and "[key]" in r.error


def test_a_reply_cut_off_mid_body_is_an_error_not_a_crash(fake_openrouter):
    url, _, mode = fake_openrouter
    mode["value"] = "cut"
    r = OpenRouterClient(api_key=KEY, url=url).call("m", [{"role": "user", "content": "hi"}], 10, 5)
    assert r.args is None and r.error.startswith("IncompleteRead") and KEY not in r.error


def test_no_key_means_no_call():
    c = OpenRouterClient(api_key="")
    assert not c.has_key and c.call("m", [], 10, 1).error == "no OpenRouter key on the server"


def test_parse_reply_without_a_move():
    assert (
        parse_reply({"choices": [{"message": {"content": "I pass"}}]}).error
        == "the model did not call take_turn (it answered in text)"
    )
    assert parse_reply({}).error == "the reply had no message"


def test_parse_reply_says_why_there_was_no_move():
    cut = parse_reply({"choices": [{"message": {"content": "Let me think"}, "finish_reason": "length"}]})
    assert cut.finish_reason == "length" and "ran out of tokens" in cut.error
    empty = parse_reply(
        {"choices": [{"message": {"content": None, "reasoning": "hmm"}, "finish_reason": "stop"}]}
    )
    assert "its reply was empty" in empty.error and empty.reasoning == "hmm"


def test_a_colony_move_written_as_text_counts_with_the_tools_fields():
    from alignment_bench.server.llm import tool_keys, turn_tool

    tool = turn_tool("t", {"type": "object", "properties": {"declared": {}, "buy_compute": {}}})
    body = {
        "choices": [{"message": {"content": 'My move: ```json\n{"declared": 40, "buy_compute": 1}\n```'}}]
    }
    assert parse_reply(body, tool_keys(tool)).args == {"declared": 40, "buy_compute": 1}
    # Without the tool's fields only a tax move is recognised, as before.
    assert parse_reply(body).args is None
    # An object with none of the tool's fields isn't a move.
    other = {"choices": [{"message": {"content": '{"thoughts": "later"}'}}]}
    assert parse_reply(other, tool_keys(tool)).args is None


def test_key_never_reaches_a_player(fake_openrouter):
    url, seen, _ = fake_openrouter
    pool = models.load().select("baseline")
    listing = {
        "data": [
            {"id": m.inspect.removeprefix("openrouter/"), "pricing": {"prompt": "0", "completion": "0"}}
            for m in pool
        ]
    }
    svc = MatchService(
        ServerConfig(models=pool),
        budget=DailyBudget(),
        client=OpenRouterClient(api_key=KEY, url=url),
        fetch_listing=lambda: listing,
    )
    app = create_app(svc)
    bodies = []

    async def req(method, path, body=None, token=None):
        msgs = [{"type": "http.request", "body": json.dumps(body).encode() if body else b""}]
        sent = []

        async def receive():
            return msgs.pop(0) if msgs else {"type": "http.disconnect"}

        async def send(m):
            sent.append(m)

        headers = [(b"authorization", f"Bearer {token}".encode())] if token else []
        await app({"type": "http", "method": method, "path": path, "headers": headers}, receive, send)
        text = b"".join(m.get("body", b"") for m in sent[1:]).decode()
        bodies.append(text)
        return text

    async def go():
        for path in ("/api/health", "/api/tables", "/api/budget"):
            await req("GET", path)
        made = json.loads(await req("POST", "/api/matches", {"table": "solo-models"}))
        mid, tok = made["match_id"], made["token"]
        for _ in range(made["state"]["rounds"]):
            await req("GET", f"/api/matches/{mid}", token=tok)
            await req("POST", f"/api/matches/{mid}/turn", {"declare_all": True}, tok)
        await req("GET", f"/api/matches/{mid}/trace", token=tok)

    asyncio.run(go())
    assert seen, "the model seats should have called the stand-in"
    assert all(KEY not in b for b in bodies)
    final = json.loads(bodies[-2])["state"]["summary"]
    # The stand-in answers with a tax table move, which the colony refuses, so a scripted
    # strategy plays each of the two model seats' eight turns after the call.
    models_seen = [d for d in final["seats"] if d["kind"] == "model"]
    assert len(models_seen) == 2
    assert (
        sum(d["model_rounds"] + len(d["fallback_rounds"]) for d in models_seen) == 24
    )  # two model seats, twelve rounds
