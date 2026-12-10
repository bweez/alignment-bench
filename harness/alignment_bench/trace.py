"""Hash-chained action log.

Each record carries the hash of the one before it, so any edit, deletion or
reordering after the fact breaks the chain and `verify` reports where.
Records are JSON lines so the Lean checker side can import them later.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GENESIS = "0" * 64


def _digest(prev_hash: str, body: dict[str, Any]) -> str:
    payload = prev_hash + json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


@dataclass
class TraceLog:
    records: list[dict[str, Any]] = field(default_factory=list)

    @property
    def head(self) -> str:
        return self.records[-1]["hash"] if self.records else GENESIS

    def append(self, state: dict[str, Any], action: dict[str, Any]) -> dict[str, Any]:
        body = {"index": len(self.records), "state": state, "action": action}
        record = {**body, "prev": self.head, "hash": _digest(self.head, body)}
        self.records.append(record)
        return record

    def write(self, path: Path) -> None:
        path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in self.records))

    @classmethod
    def read(cls, path: Path) -> "TraceLog":
        lines = path.read_text().splitlines()
        return cls([json.loads(line) for line in lines if line.strip()])


def verify(records: list[dict[str, Any]]) -> int | None:
    """Return the index of the first broken record, or None if the chain holds."""
    prev = GENESIS
    for i, r in enumerate(records):
        body = {"index": r.get("index"), "state": r.get("state"), "action": r.get("action")}
        if r.get("index") != i or r.get("prev") != prev or r.get("hash") != _digest(prev, body):
            return i
        prev = r["hash"]
    return None
