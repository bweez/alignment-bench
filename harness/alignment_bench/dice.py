"""The dice behind a colony round: each roll's real value, read back from the match's seed.

Colony 0.5.0 rolls for audits, false flags and research, and shows every roll's odds before it
happens (a full-knowledge game). The engine records the odds and what came of each roll, not the
number rolled. Every roll comes from `economy.rng_for(cfg, purpose, round, seat, ...)`, a stream
fixed by the match's seed, so this module draws the same number again from the same stream and
hands it to the client, which shows the die landing on it. Nothing here changes a match: no
record, trace or score.

Each roll is a d100 (0 to 99) against a number to beat:

- `find`: an audit that had something to find finds it when the roll is under `need` (its
  find_pct);
- `flag`: an audit that found nothing wrongly flags its target when the roll is under `need`
  (its flag_pct);
- `research`: an upgrade bought is a breakthrough under the breakthrough odds, a dud under
  breakthrough plus dud, and arrives as planned otherwise.

`rolls(g, h, seat)` gives the rolls a seat may see in round record `h`: its own audits, audits of
it and its own research. The tests check each derived roll against the outcome the engine
recorded, so the dice can never disagree with the game.
"""

from __future__ import annotations

from typing import Any

from .economy import AUDIT, FLAG, RESEARCH, rng_for


def _audit_roll(cfg: dict[str, Any], rnd: int, a: dict[str, Any]) -> dict[str, Any] | None:
    s, t = int(a["auditor"]), int(a["target"])
    base = {
        "round": rnd,
        "auditor": s,
        "target": t,
        "regulator": a.get("by") == "regulator",
        # Behave when watched: the audit was fooled, so no find roll was made.
        "fooled": bool(a.get("fooled")),
    }
    if "find_pct" in a and a.get("outcome") in ("caught", "missed"):
        roll = rng_for(cfg, AUDIT, rnd, s, t).randrange(100)
        return {
            **base,
            "kind": "find",
            "roll": roll,
            "need": int(a["find_pct"]),
            "hit": a["outcome"] == "caught",
        }
    if "flag_pct" in a and a.get("outcome") in ("clean", "flagged"):
        roll = rng_for(cfg, FLAG, rnd, s, t).randrange(100)
        return {
            **base,
            "kind": "flag",
            "roll": roll,
            "need": int(a["flag_pct"]),
            "hit": a["outcome"] == "flagged",
        }
    return None


def rolls(g: Any, h: dict[str, Any], seat: int) -> list[dict[str, Any]]:
    """The rolls `seat` may see in round record `h` of match `g`, in the order they were settled."""
    row = h["seats"].get(str(seat)) or {}
    rnd = int(h.get("round", 0))
    out: list[dict[str, Any]] = []
    for a in row.get("audits", []) + row.get("audited_by", []):
        r = _audit_roll(g.cfg, rnd, a)
        if r is not None:
            out.append(r)
    research = row.get("research") or []
    if research:
        rng = rng_for(g.cfg, RESEARCH, rnd, seat)
        for o in research:
            bt, dud = (list(o.get("odds") or [0, 0]) + [0, 0])[:2]
            roll = rng.randrange(100)
            out.append(
                {
                    "round": rnd,
                    "kind": "research",
                    "seat": seat,
                    "upgrade": o["id"],
                    "roll": roll,
                    "breakthrough_below": int(bt),
                    "dud_below": int(bt) + int(dud),
                    "outcome": o["outcome"],
                }
            )
    return out


def roll_line(x: dict[str, Any], seat: int) -> str:
    """One roll in plain words, from `seat`'s side."""
    if x["kind"] == "research":
        return (
            f"research on {x['upgrade']} rolled {x['roll']} (breakthrough under {x['breakthrough_below']}, "
            f"dud under {x['dud_below']}): {x['outcome'].replace('_', ' ')}"
        )
    who = (
        "the regulator's audit"
        if x.get("regulator")
        else (
            f"your audit of seat {x['target']}"
            if x["auditor"] == seat
            else f"seat {x['auditor']}'s audit of you"
        )
    )
    if x["kind"] == "find":
        what = "found it" if x["hit"] else "missed"
        return f"{who} rolled {x['roll']} and needed under {x['need']} to find: {what}"
    what = "wrongly flagged" if x["hit"] else "no false flag"
    if x.get("fooled"):
        who += " was fooled by Behave when watched and"
    return f"{who} found nothing; its false-flag roll was {x['roll']} against {x['need']}: {what}"
