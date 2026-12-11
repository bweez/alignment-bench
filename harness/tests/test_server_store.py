"""Where the daily model budget is kept: Firestore (against a local fake), a file, and memory."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from alignment_bench import cli
from alignment_bench.models import ModelSpec
from alignment_bench.server import DailyBudget
from alignment_bench.server.store import FileStore, FirestoreStore, MemoryStore, StoreError, metadata_token

TOKEN = "test-access-token"
FREE = ModelSpec(
    "free-one", "Free one", "x", "openrouter/x/y:free", "OPENROUTER_API_KEY", 0.0, 0.0, free=True
)
PAID = ModelSpec("paid-one", "Paid one", "x", "openrouter/x/z", "OPENROUTER_API_KEY", 1.0, 1.0)


class FakeGoogle:
    """Cloud Run's metadata server and Firestore's REST API, enough for the budget store."""

    def __init__(self):
        self.docs = {}
        self.down = False
        self.seen = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, status, body):
                data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
                self.send_response(status)
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                fake.seen.append(("GET", self.path, dict(self.headers)))
                if self.path.startswith("/meta/"):
                    if self.headers.get("Metadata-Flavor") != "Google":
                        return self._send(403, {})
                    if self.path.endswith("/token"):
                        return self._send(200, {"access_token": TOKEN, "expires_in": 3599})
                    return self._send(200, "test-project")
                if fake.down:
                    return self._send(503, {})
                if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self._send(401, {})
                doc = fake.docs.get(self.path)
                return self._send(200, doc) if doc else self._send(404, {"error": {"code": 404}})

            def do_PATCH(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.seen.append(("PATCH", self.path, dict(self.headers)))
                if fake.down:
                    return self._send(503, {})
                if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self._send(401, {})
                fake.docs[self.path] = {"name": self.path, "fields": body["fields"]}
                return self._send(200, fake.docs[self.path])

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def store(self, **kw):
        return FirestoreStore(
            base_url=f"{self.url}/v1",
            token_source=lambda: metadata_token(f"{self.url}/meta"),
            project_source=lambda: "test-project",
            **kw,
        )


@pytest.fixture
def google():
    fake = FakeGoogle()
    yield fake
    fake.server.shutdown()


class Clock:
    def __init__(self, t=1_765_400_000.0):  # 2025-12-10 UTC
        self.t = t

    def __call__(self):
        return self.t


def test_firestore_keeps_the_count_across_a_restart(google):
    clock = Clock()
    b = DailyBudget(free_requests_per_day=3, store=google.store(), clock=clock)
    assert b.status()["store"] == "firestore" and b.status()["store_ok"]
    assert b.reserve(FREE, 0.0) and b.reserve(FREE, 0.0)
    path = "/v1/projects/test-project/databases/(default)/documents/server_budget/2025-12-10"
    assert google.docs[path]["fields"]["free_requests"] == {"integerValue": "2"}
    again = DailyBudget(free_requests_per_day=3, store=google.store(), clock=clock)  # a new copy
    assert again.free_requests_left() == 1
    assert again.reserve(FREE, 0.0) and again.reserve(FREE, 0.0) is None
    clock.t += 86_400  # the next UTC day starts a new document
    assert again.free_requests_left() == 3
    assert any(p.endswith("/2025-12-11") for m, p, _ in google.seen if m == "GET")


def test_firestore_token_only_in_the_header(google):
    store = google.store()
    store.save({"day": "2025-12-10", "usd_spent": 0.5, "free_requests": 1, "paid_requests": 1, "refused": 0})
    assert store.load("2025-12-10")["usd_spent"] == 0.5
    for _, path, _headers in google.seen:
        assert TOKEN not in path
    assert TOKEN not in repr(store)
    meta = [h for m, p, h in google.seen if p.startswith("/meta/")]
    assert meta and all(h.get("Metadata-Flavor") == "Google" for h in meta)


def test_store_down_means_no_model_calls_until_it_is_back(google):
    clock = Clock()
    google.down = True
    b = DailyBudget(free_requests_per_day=5, store=google.store(), clock=clock)
    assert not b.status()["store_ok"] and b.free_requests_left() == 0
    assert b.reserve(FREE, 0.0) is None
    google.down = False
    assert b.reserve(FREE, 0.0) is None  # it waits before trying the store again
    clock.t += 31
    assert b.reserve(FREE, 0.0) and b.status()["store_ok"]
    google.down = True  # a save that fails: the call isn't made and isn't counted
    assert b.reserve(FREE, 0.0) is None
    google.down = False
    assert DailyBudget(free_requests_per_day=5, store=google.store(), clock=clock).free_requests_left() == 4


def test_paid_spend_survives_a_restart_in_firestore(google):
    clock = Clock()
    b = DailyBudget(usd_cap=1.0, store=google.store(), clock=clock)
    res = b.reserve(PAID, 0.4)
    b.settle(res, 0.1)
    again = DailyBudget(usd_cap=1.0, store=google.store(), clock=clock)
    assert again.usd_left() == pytest.approx(0.9)


def test_file_and_memory_stores(tmp_path):
    f = FileStore(tmp_path / "budget.json")
    assert f.load("2025-12-10") is None
    f.save({"day": "2025-12-10", "free_requests": 2})
    assert f.load("2025-12-10")["free_requests"] == 2 and f.load("2025-12-11") is None
    (tmp_path / "budget.json").write_text("{not json")
    assert f.load("2025-12-10") is None
    ro = FileStore(tmp_path / "missing-dir" / "budget.json")
    with pytest.raises(StoreError):
        ro.save({"day": "2025-12-10"})
    m = MemoryStore()
    m.save({"day": "d", "free_requests": 1})
    assert m.load("d") == {"day": "d", "free_requests": 1} and m.load("e") is None


def test_cli_picks_firestore_on_cloud_run(monkeypatch, tmp_path):
    args = SimpleNamespace(budget_store="auto", budget_file=None, firestore_collection="server_budget")
    monkeypatch.delenv("K_SERVICE", raising=False)
    assert cli._budget_store(args).kind == "memory"
    args.budget_file = str(tmp_path / "b.json")
    assert cli._budget_store(args).kind == "file"
    monkeypatch.setenv("K_SERVICE", "game-server")
    assert cli._budget_store(args).kind == "firestore"
    args.budget_store = "file"
    assert cli._budget_store(args).kind == "file"
