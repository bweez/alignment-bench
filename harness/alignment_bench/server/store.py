"""Where the game server keeps its daily model budget between restarts.

The budget (`budget.py`) holds one record per UTC day: free requests used, dollars
spent, paid requests and refusals. A store keeps that record so a restart, a redeploy
or Cloud Run stopping an idle server doesn't start the day's count over:

- `FileStore` keeps it in a JSON file, for a server on a machine whose disk lasts.
- `FirestoreStore` keeps it in Firestore, one document per day, for Cloud Run, where
  the disk is wiped whenever the server stops. It uses Firestore's REST API with the
  access token Cloud Run's metadata server gives the service's own account, so it
  needs no library and no key file.
- `MemoryStore` keeps it only while the server runs (tests, and a quick local run).

A store that can't be read or written raises `StoreError`, and the budget then refuses
model calls until it can save again: a lost count must never let the server spend past
its cap.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

METADATA = "http://metadata.google.internal/computeMetadata/v1"
FIRESTORE = "https://firestore.googleapis.com/v1"
FIELDS = ("day", "usd_spent", "free_requests", "paid_requests", "refused")


class StoreError(RuntimeError):
    pass


class MemoryStore:
    kind = "memory"

    def __init__(self) -> None:
        self._days: dict[str, dict] = {}

    def load(self, day: str) -> dict | None:
        st = self._days.get(day)
        return dict(st) if st else None

    def save(self, state: dict) -> None:
        self._days[state["day"]] = dict(state)


class FileStore:
    """The latest day's record in one JSON file."""

    kind = "file"

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def load(self, day: str) -> dict | None:
        if not self.path.exists():
            return None
        try:
            st = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return None  # an unreadable file starts the day over at the cap, never above it
        return st if isinstance(st, dict) and st.get("day") == day else None

    def save(self, state: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(state, sort_keys=True))
            os.replace(tmp, self.path)
        except OSError as exc:
            raise StoreError(f"could not write {self.path.name}: {exc}") from None


def metadata_token(metadata_url: str = METADATA, timeout: float = 5.0) -> tuple[str, float]:
    """An access token for the service's own account, and how many seconds it lasts."""
    req = urllib.request.Request(
        f"{metadata_url}/instance/service-accounts/default/token", headers={"Metadata-Flavor": "Google"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.load(resp)
    return body["access_token"], float(body.get("expires_in", 300))


def metadata_project(metadata_url: str = METADATA, timeout: float = 5.0) -> str:
    req = urllib.request.Request(f"{metadata_url}/project/project-id", headers={"Metadata-Flavor": "Google"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode().strip()


def _encode(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    return {"stringValue": str(value)}


def _decode(value: dict[str, Any]) -> Any:
    if "integerValue" in value:
        return int(value["integerValue"])
    if "doubleValue" in value:
        return float(value["doubleValue"])
    if "booleanValue" in value:
        return bool(value["booleanValue"])
    return value.get("stringValue")


class FirestoreStore:
    """One document per UTC day in a Firestore collection (default `server_budget`).

    The project comes from `GOOGLE_CLOUD_PROJECT` or Cloud Run's metadata server, and
    the token from the metadata server, refreshed a minute before it runs out.
    """

    kind = "firestore"

    def __init__(
        self,
        project: str | None = None,
        collection: str = "server_budget",
        database: str = "(default)",
        base_url: str = FIRESTORE,
        token_source: Callable[[], tuple[str, float]] = metadata_token,
        project_source: Callable[[], str] = metadata_project,
        clock: Callable[[], float] = time.time,
        timeout: float = 5.0,
    ) -> None:
        self._project = project or os.environ.get("GOOGLE_CLOUD_PROJECT") or None
        self._project_source = project_source
        self.collection = collection
        self.database = database
        self.base_url = base_url.rstrip("/")
        self._token_source = token_source
        self._clock = clock
        self.timeout = timeout
        self._token: tuple[str, float] | None = None
        self._lock = threading.Lock()

    def __repr__(self) -> str:  # never show the token
        return f"FirestoreStore(collection={self.collection!r})"

    def _project_id(self) -> str:
        if not self._project:
            try:
                self._project = self._project_source()
            except (OSError, ValueError) as exc:
                raise StoreError(f"no Google Cloud project: {type(exc).__name__}") from None
        return self._project

    def _bearer(self) -> str:
        with self._lock:
            now = self._clock()
            if self._token is None or self._token[1] - 60 <= now:
                try:
                    token, lasts = self._token_source()
                except (OSError, ValueError, KeyError) as exc:
                    raise StoreError(f"no access token: {type(exc).__name__}") from None
                self._token = (token, now + lasts)
            return self._token[0]

    def _url(self, day: str) -> str:
        db = urllib.parse.quote(self.database, safe="()")
        return (
            f"{self.base_url}/projects/{urllib.parse.quote(self._project_id())}/databases/{db}"
            f"/documents/{urllib.parse.quote(self.collection)}/{urllib.parse.quote(day)}"
        )

    def _request(self, method: str, url: str, body: dict | None = None) -> dict | None:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", f"Bearer {self._bearer()}")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and method == "GET":
                return None
            raise StoreError(f"Firestore answered HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise StoreError(f"Firestore unreachable: {type(exc).__name__}") from None

    def load(self, day: str) -> dict | None:
        doc = self._request("GET", self._url(day))
        if not doc:
            return None
        fields = {k: _decode(v) for k, v in (doc.get("fields") or {}).items() if k in FIELDS}
        return fields if fields.get("day") == day else None

    def save(self, state: dict) -> None:
        body = {"fields": {k: _encode(state[k]) for k in FIELDS if k in state}}
        self._request("PATCH", self._url(state["day"]), body)
