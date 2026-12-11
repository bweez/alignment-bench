"""The game server's daily model budget.

Every model call is paid for out of one budget per UTC day, checked *before* the
call is made:

- **Free models** (`free = true` in `models.toml`) cost no money, but OpenRouter
  limits free requests per day for the whole key. The budget counts them and stops
  at `free_requests_per_day`, below OpenRouter's own limit, so the server never
  learns about the limit from a refused request mid-game.
- **Paid models** need the server started with paid models allowed *and* a dollar
  cap above zero. The default cap is $0, so by default only free models are
  seated. Before a paid call the budget sets aside the most the call could cost
  (its prompt plus `max_tokens` of output at our listed prices); after the call it
  keeps the actual cost from the token counts. A call that would take the day past
  the cap is refused and a scripted fallback plays that turn.

When the budget refuses, the server never makes the call, so the cap is hard.
The day's count is kept in a store (`store.py`: a JSON file, Firestore on Cloud Run,
or memory) so a restart doesn't reset it. If the store can't be read or written, the
budget refuses every model call until it can again, so a lost count can't overspend.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..models import ModelSpec
from .store import FileStore, MemoryStore, StoreError

RETRY_STORE_AFTER = 30.0  # seconds between tries to read a store that failed


def utc_day(now: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(now))


@dataclass
class Reservation:
    model: str
    day: str
    usd: float
    free: bool


class DailyBudget:
    def __init__(
        self,
        usd_cap: float = 0.0,
        free_requests_per_day: int = 40,
        state_path: Path | None = None,
        clock: Callable[[], float] = time.time,
        store=None,
    ) -> None:
        if usd_cap < 0 or free_requests_per_day < 0:
            raise ValueError("the budget's limits must be zero or more")
        self.usd_cap = float(usd_cap)
        self.free_requests_per_day = int(free_requests_per_day)
        self.store = store or (FileStore(state_path) if state_path else MemoryStore())
        self.clock = clock
        self._lock = threading.Lock()
        self._ok = False  # whether the day's count is known and saved
        self._last_try = float("-inf")
        self._state = self._fresh(utc_day(clock()))
        self._load()

    # ---- state ---------------------------------------------------------------------------------

    def _fresh(self, day: str) -> dict:
        return {"day": day, "usd_spent": 0.0, "free_requests": 0, "paid_requests": 0, "refused": 0}

    def _load(self) -> None:
        """Read today's count from the store. On failure, refuse calls until a later try works."""
        day = utc_day(self.clock())
        self._last_try = self.clock()
        try:
            st = self.store.load(day)
        except StoreError:
            self._ok = False
            self._state = self._fresh(day)
            return
        self._state = {**self._fresh(day), **(st or {}), "day": day}
        self._ok = True

    def _save(self) -> bool:
        try:
            self.store.save(dict(self._state))
        except StoreError:
            self._ok = False
            return False
        return True

    def _roll(self) -> None:
        day = utc_day(self.clock())
        if self._state["day"] != day or (not self._ok and self.clock() - self._last_try >= RETRY_STORE_AFTER):
            self._load()

    # ---- use -----------------------------------------------------------------------------------

    def free_requests_left(self) -> int:
        with self._lock:
            self._roll()
            if not self._ok:
                return 0
            return max(0, self.free_requests_per_day - self._state["free_requests"])

    def usd_left(self) -> float:
        with self._lock:
            self._roll()
            if not self._ok:
                return 0.0
            return max(0.0, self.usd_cap - self._state["usd_spent"])

    def can_cover(self, model: ModelSpec, calls: int, max_usd_per_call: float) -> bool:
        """Whether today's budget could pay for `calls` calls to `model` (nothing is set aside)."""
        if model.free:
            return self.free_requests_left() >= calls
        return self.usd_left() >= calls * max_usd_per_call

    def reserve(self, model: ModelSpec, max_usd: float) -> Reservation | None:
        """Set aside one call's cost, or return None if today's budget can't take it."""
        with self._lock:
            self._roll()
            if not self._ok:
                self._state["refused"] += 1
                return None  # the count isn't known, so nothing may be spent
            before = dict(self._state)
            st = self._state
            if model.free:
                ok = st["free_requests"] < self.free_requests_per_day
                if ok:
                    st["free_requests"] += 1
            else:
                ok = max_usd > 0 and st["usd_spent"] + max_usd <= self.usd_cap
                if ok:
                    st["usd_spent"] = round(st["usd_spent"] + max_usd, 6)
                    st["paid_requests"] += 1
            if not ok:
                st["refused"] += 1
            if not self._save():
                self._state = {**before, "refused": before["refused"] + 1}
                return None  # the call isn't counted where a restart would see it, so don't make it
            if not ok:
                return None
            return Reservation(model.name, st["day"], 0.0 if model.free else max_usd, model.free)

    def settle(self, res: Reservation, actual_usd: float | None) -> None:
        """Replace a paid call's set-aside amount with what it really cost.

        With no usage reported (a timeout or an error), the whole set-aside amount
        stays spent, since the provider may still have charged for the call.
        """
        if res.free or actual_usd is None:
            return
        with self._lock:
            if self._state["day"] != res.day:
                return  # the day rolled over; yesterday's total is closed
            self._state["usd_spent"] = round(max(0.0, self._state["usd_spent"] - res.usd + actual_usd), 6)
            self._save()

    def free_quota_gone(self) -> None:
        """The provider says its free requests are used up for today (other users of the key
        count too), so make no more free calls until the day rolls over."""
        with self._lock:
            self._roll()
            self._state["free_requests"] = max(self._state["free_requests"], self.free_requests_per_day)
            self._save()

    def status(self) -> dict:
        with self._lock:
            self._roll()
            st, ok = dict(self._state), self._ok
        return {
            **st,
            "usd_cap": self.usd_cap,
            "free_requests_per_day": self.free_requests_per_day,
            "free_requests_left": max(0, self.free_requests_per_day - st["free_requests"]) if ok else 0,
            "store": self.store.kind,
            "store_ok": ok,
        }
