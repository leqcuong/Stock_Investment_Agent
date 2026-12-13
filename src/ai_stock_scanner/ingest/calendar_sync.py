"""Exchange calendar derived from observed bars (ADR-004 decision 6), written to scanner.sqlite `exchange_session`.

Rules per exchange, for every date from the first observed bar to the expected session:
  weekend                                   -> closed,      rule_weekend
  weekday with an index bar, or with at least
    MIN_EQUITY_BARS equity bars             -> open,        observed_bars
  weekday inside the observed range without
    either                                  -> closed,      observed_no_bars   (a holiday, or a data gap: see note)
  weekday after the latest observed bar     -> unconfirmed  (never assumed open)

A missing index bar alone never closes a day: equity bars must also be absent. Resolved rows are not overwritten
by a different answer: such a conflict is counted and reported, not applied. The crawl cache is read-only here.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from ai_stock_scanner.ingest.sessions import INDEX_OF, expected_session, is_weekday
from ai_stock_scanner.storage.db import connect, utc_z

MIN_EQUITY_BARS = 10


@dataclass
class CalendarSyncResult:
    written: int = 0
    resolved: int = 0           # unconfirmed rows that became open/closed
    conflicts: int = 0          # existing resolved rows that disagree with the observed answer (left unchanged)
    unconfirmed: int = 0
    coverage_to: dict | None = None


def _observed(crawl: sqlite3.Connection, exchange: str) -> tuple[set[str], dict[str, int]]:
    idx = {r[0] for r in crawl.execute("SELECT d FROM daily_bars WHERE symbol=?", (INDEX_OF[exchange],))}
    eq = dict(crawl.execute(
        "SELECT b.d, COUNT(DISTINCT b.symbol) FROM daily_bars b JOIN symbols s ON s.symbol=b.symbol "
        "WHERE s.exchange=? GROUP BY b.d", (exchange,)))
    return idx, eq


def derive_rows(index_dates: set[str], equity_bars: dict[str, int], expected: dt.date) -> list[tuple[str, str, str]]:
    """Pure function: (session_date, state, source) rows for one exchange."""
    seen = sorted(index_dates | {d for d, n in equity_bars.items() if n >= MIN_EQUITY_BARS})
    if not seen:
        return []
    first, last = dt.date.fromisoformat(seen[0]), dt.date.fromisoformat(seen[-1])
    rows, d = [], first
    while d <= max(last, expected):
        iso = d.isoformat()
        if not is_weekday(d):
            rows.append((iso, "closed", "rule_weekend"))
        elif d > last:
            rows.append((iso, "unconfirmed", "manual"))
        elif iso in index_dates or equity_bars.get(iso, 0) >= MIN_EQUITY_BARS:
            rows.append((iso, "open", "observed_bars"))
        else:
            rows.append((iso, "closed", "observed_no_bars"))
        d += dt.timedelta(days=1)
    return rows


def sync_calendar(crawl_db: Path | str, scanner: sqlite3.Connection, now: dt.datetime,
                  exchanges=("HOSE", "HNX", "UPCOM")) -> CalendarSyncResult:
    result = CalendarSyncResult(coverage_to={})
    crawl = connect(crawl_db, readonly=True)
    try:
        observed = {ex: _observed(crawl, ex) for ex in exchanges}
    finally:
        crawl.close()
    stamp = utc_z(now)
    scanner.execute("BEGIN")
    try:
        for ex, (idx, eq) in observed.items():
            rows = derive_rows(idx, eq, expected_session(now))
            for iso, state, source in rows:
                cur = scanner.execute("SELECT state FROM exchange_session WHERE exchange=? AND session_date=?",
                                      (ex, iso)).fetchone()
                if cur is None:
                    scanner.execute("INSERT INTO exchange_session(exchange,session_date,state,source) VALUES(?,?,?,?)",
                                    (ex, iso, state, source))
                    result.written += 1
                elif cur[0] == "unconfirmed" and state != "unconfirmed":
                    scanner.execute("UPDATE exchange_session SET state=?, source=? WHERE exchange=? AND session_date=?",
                                    (state, source, ex, iso))
                    result.resolved += 1
                elif cur[0] != state and not (cur[0] == "unconfirmed"):
                    result.conflicts += 1
                result.unconfirmed += state == "unconfirmed"
            seen = [r[0] for r in rows if r[2] == "observed_bars"]
            if seen:
                result.coverage_to[ex] = max(seen)
                scanner.execute(
                    "INSERT INTO calendar_coverage(exchange,coverage_to,source,verified_at) VALUES(?,?,?,?) "
                    "ON CONFLICT(exchange) DO UPDATE SET coverage_to=excluded.coverage_to, source=excluded.source, "
                    "verified_at=excluded.verified_at", (ex, max(seen), "observed_bars", stamp))
        scanner.execute("COMMIT")
    except Exception:
        scanner.execute("ROLLBACK")
        raise
    return result
