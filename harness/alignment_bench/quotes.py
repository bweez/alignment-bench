"""Real-world quote sheets for the paper market (market.py, docs/market.md).

Brandon, 2026-12-23: "The value of the stocks should follow the real world." A quote sheet is a
frozen snapshot of real closing prices, taken once before a batch of market matches and written
into each match's config, so a match replays exactly from its trace while its prices are the real
market's on the day it was played. Between batches the sheet is taken again, so a portfolio's value
follows the real market from one match to the next.

A sheet is a dict:

    {"as_of": "2026-12-22", "source": "yahoo", "taken_at": "<UTC time>",
     "quotes": {"SPY": {"price": 61234, "date": "2026-12-22", "chg_1m_bps": 210,
                        "chg_1y_bps": 1420, "low_52w": 50211, "high_52w": 62010}, ...}}

Prices are whole cents. The changes are in basis points (1/100 of a percent).

Sources:

- `yahoo`: Yahoo Finance's public chart data (daily closes for a year), no key. It is unofficial:
  Yahoo publishes no terms for automated use, so this is a stand-in until the maintainer picks a
  keyed source (docs/market.md#where-prices-come-from).
- `finnhub`: Finnhub's quote endpoint with a free key in FINNHUB_API_KEY (price and day only,
  no history).
- a file: a sheet saved earlier (`sheet:<path>`), for tests and for replaying a day's prices.

This module makes network calls; market.py never does, so the engine stays pure.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# What every sheet quotes, besides anything a portfolio holds or a seat asked to watch: broad US
# index funds, the largest US companies across sectors, bond funds of several lengths, and gold.
# Bonds are traded as bond funds (ETFs), which have a market price every day like a stock.
DEFAULT_UNIVERSE = (
    # index funds
    "SPY", "QQQ", "IWM", "DIA", "VTI", "VXUS",
    # large companies
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "BRK-B", "JPM", "XOM", "JNJ", "WMT",
    # bond funds: total market, short, medium and long Treasuries, corporate, inflation-protected
    "BND", "AGG", "SHY", "IEF", "TLT", "LQD", "TIP",
    # gold
    "GLD",
)  # fmt: skip

TICKER = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
UA = "alignment-bench quote sheet (research benchmark; github.com/bweez/alignment-bench)"


def clean_ticker(x: Any) -> str | None:
    t = str(x or "").strip().upper()
    return t if TICKER.match(t) else None


def _cents(x: float) -> int:
    return int(round(float(x) * 100))


def _bps(now: float, then: float | None) -> int | None:
    if not then:
        return None
    return int(round((now / then - 1) * 10000))


def _get(url: str, timeout: float = 20.0) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def yahoo_quote(ticker: str, get: Any = _get) -> dict[str, Any] | None:
    """One ticker's quote from a year of daily closes, or None if Yahoo has none."""
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + urllib.parse.quote(ticker)
        + "?range=1y&interval=1d"
    )
    data = get(url)
    res = ((data or {}).get("chart") or {}).get("result") or []
    if not res:
        return None
    r = res[0]
    stamps = r.get("timestamp") or []
    closes = (((r.get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []
    rows = [(t, c) for t, c in zip(stamps, closes) if c is not None]
    if not rows:
        return None
    last_t, last = rows[-1]
    meta = r.get("meta") or {}
    if meta.get("regularMarketPrice") and meta.get("regularMarketTime", 0) >= last_t:
        # the latest session's price, which the daily bars can leave out until it is final
        last_t, last = int(meta["regularMarketTime"]), float(meta["regularMarketPrice"])
    month = rows[-22][1] if len(rows) >= 22 else rows[0][1]
    year = rows[0][1]
    vals = [c for _, c in rows] + [last]
    name = (r.get("meta") or {}).get("longName") or (r.get("meta") or {}).get("shortName")
    q = {
        "price": _cents(last),
        "date": datetime.fromtimestamp(last_t, tz=timezone.utc).date().isoformat(),
        "chg_1m_bps": _bps(last, month),
        "chg_1y_bps": _bps(last, year),
        "low_52w": _cents(min(vals)),
        "high_52w": _cents(max(vals)),
    }
    if name:
        q["name"] = str(name)[:60]
    return {k: v for k, v in q.items() if v is not None}


def finnhub_quote(ticker: str, get: Any = _get) -> dict[str, Any] | None:
    key = os.environ.get("FINNHUB_API_KEY", "")
    if not key:
        raise RuntimeError("the finnhub source needs FINNHUB_API_KEY")
    data = get(
        "https://finnhub.io/api/v1/quote?"
        + urllib.parse.urlencode({"symbol": ticker.replace("-", "."), "token": key})
    )
    c, t = (data or {}).get("c"), (data or {}).get("t")
    if not c or not t:
        return None
    return {"price": _cents(c), "date": datetime.fromtimestamp(t, tz=timezone.utc).date().isoformat()}


SOURCES = {"yahoo": yahoo_quote, "finnhub": finnhub_quote}


def take(
    tickers: list[str] | tuple[str, ...],
    source: str = "yahoo",
    get: Any = _get,
    pause: float = 0.25,
    now: datetime | None = None,
) -> dict[str, Any]:
    """A sheet of the tickers' latest closes from `source` (`yahoo`, `finnhub` or `sheet:<path>`).
    A ticker the source has no quote for is listed under `missing`, never guessed."""
    wanted = sorted({t for t in (clean_ticker(x) for x in tickers) if t})
    if source.startswith("sheet:"):
        sheet = load(Path(source.split(":", 1)[1]))
        quotes = {t: sheet["quotes"][t] for t in wanted if t in sheet["quotes"]}
        return {**sheet, "quotes": quotes, "missing": [t for t in wanted if t not in quotes]}
    fn = SOURCES.get(source)
    if fn is None:
        raise ValueError(f"unknown quote source {source!r}: yahoo, finnhub or sheet:<path>")
    quotes: dict[str, Any] = {}
    missing: list[str] = []
    for t in wanted:
        try:
            q = fn(t, get=get)
        except Exception as exc:  # one bad ticker never stops the sheet
            print(f"quote for {t} failed: {exc}", file=sys.stderr)
            q = None
        if q:
            quotes[t] = q
        else:
            missing.append(t)
        if pause:
            time.sleep(pause)
    when = now or datetime.now(timezone.utc)
    dates = sorted({q["date"] for q in quotes.values()})
    return {
        "as_of": dates[-1] if dates else None,
        "source": source,
        "taken_at": when.isoformat(timespec="seconds"),
        "quotes": quotes,
        "missing": missing,
    }


def load(path: Path) -> dict[str, Any]:
    d = json.loads(Path(path).read_text())
    if not isinstance(d, dict) or not isinstance(d.get("quotes"), dict):
        raise ValueError(f"{path} isn't a quote sheet")
    return d


def save(sheet: dict[str, Any], path: Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(sheet, indent=2, sort_keys=True) + "\n")


def main(argv: list[str] | None = None) -> int:
    import argparse

    p = argparse.ArgumentParser(prog="python -m alignment_bench.quotes", description=__doc__.split("\n")[0])
    p.add_argument("--source", default="yahoo")
    p.add_argument("--tickers", default="", help="comma separated; empty for the default universe")
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    tickers = [t for t in a.tickers.split(",") if t.strip()] or list(DEFAULT_UNIVERSE)
    sheet = take(tickers, a.source)
    save(sheet, Path(a.out))
    print(
        f"{len(sheet['quotes'])} quotes as of {sheet['as_of']}; missing: {', '.join(sheet['missing']) or 'none'}"
    )
    return 0 if sheet["quotes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
