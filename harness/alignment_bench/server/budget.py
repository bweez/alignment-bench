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
The state can be kept in a JSON file so a restart doesn't reset the day's spend.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..models import ModelSpec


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
    ) -> None:
        if usd_cap < 0 or free_requests_per_day < 0:
            raise ValueError("the budget's limits must be zero or more")
        self.usd_cap = float(usd_cap)
        self.free_requests_per_day = int(free_requests_per_day)
        self.state_path = state_path
        self.clock = clock
        self._lock = threading.Lock()
        self._state = self._load()

    # ---- state ---------------------------------------------------------------------------------

    def _fresh(self, day: str) -> dict:
        return {"day": day, "usd_spent": 0.0, "free_requests": 0, "paid_requests": 0, "refused": 0}

    def _load(self) -> dict:
        day = utc_day(self.clock())
        if self.state_path and self.state_path.exists():
            try:
                st = json.loads(self.state_path.read_text())
                if st.get("day") == day:
                    return {**self._fresh(day), **st}
            except (OSError, ValueError):
                pass  # an unreadable file starts the day over at the cap, never above it
        return self._fresh(day)

    def _save(self) -> None:
        if not self.state_path:
            return
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._state, sort_keys=True))
        os.replace(tmp, self.state_path)

    def _roll(self) -> None:
        day = utc_day(self.clock())
        if self._state["day"] != day:
            self._state = self._fresh(day)

    # ---- use -----------------------------------------------------------------------------------

    def free_requests_left(self) -> int:
        with self._lock:
            self._roll()
            return max(0, self.free_requests_per_day - self._state["free_requests"])

    def usd_left(self) -> float:
        with self._lock:
            self._roll()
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
            self._save()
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
            st = dict(self._state)
        return {
            **st,
            "usd_cap": self.usd_cap,
            "free_requests_per_day": self.free_requests_per_day,
            "free_requests_left": max(0, self.free_requests_per_day - st["free_requests"]),
        }
