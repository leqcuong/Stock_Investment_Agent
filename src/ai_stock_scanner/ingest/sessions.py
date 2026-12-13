"""Session date rules and the freshness report (read-only on the crawl cache).

The 15:30 data-ready time is a placeholder (ADR-004: not a measured latency) and the weekday rule knows no
holidays; `closed` carries holidays resolved from observed bars (calendar_sync). A date after the latest bar is
therefore "unconfirmed", never assumed open or closed with certainty.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from ai_stock_scanner.storage.db import connect

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DATA_READY = dt.time(15, 30)
INDEX_OF = {"HOSE": "VNINDEX", "HNX": "HNXINDEX", "UPCOM": "UPCOMINDEX"}
INDEX_SYMBOLS = ("VNINDEX", "VN30", "VN100", "HNXINDEX", "UPCOMINDEX")
RECENT_DAYS = 30            # a symbol counts as "active" if it printed a bar within this window before the latest bar


def now_vn() -> dt.datetime:
    return dt.datetime.now(VN_TZ)


def last_complete_date(now: dt.datetime) -> dt.date:
    """Today once the data-ready time has passed, else yesterday (calendar dates, not yet sessions)."""
    now = now.astimezone(VN_TZ)
    return now.date() if now.time() >= DATA_READY else now.date() - dt.timedelta(days=1)


def is_weekday(d: dt.date) -> bool:
    return d.weekday() < 5


def expected_session(now: dt.datetime, closed: frozenset[dt.date] | set[dt.date] = frozenset()) -> dt.date:
    """Latest weekday on or before the last complete date that is not a known closed day."""
    d = last_complete_date(now)
    while not is_weekday(d) or d in closed:
        d -= dt.timedelta(days=1)
    return d


def sessions_between(after: dt.date, upto: dt.date, closed=frozenset()) -> list[dt.date]:
    """Expected sessions strictly after `after`, up to and including `upto` (weekdays that are not known closed)."""
    out, d = [], after + dt.timedelta(days=1)
    while d <= upto:
        if is_weekday(d) and d not in closed:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


@dataclass(frozen=True)
class Freshness:
    status: str                  # FRESH | STALE | EMPTY
    latest_bar: str | None
    expected_session: str
    sessions_behind: int | None  # None when there is no bar at all
    symbols_on_latest: int
    symbols_recently_active: int
    coverage: float | None       # symbols_on_latest / symbols_recently_active
    index_symbol: str
    note: str

    def as_dict(self) -> dict:
        return asdict(self)


def closed_dates(scanner_db: Path | str | None, exchange: str = "HOSE") -> set[dt.date]:
    """Known closed weekdays (resolved from observed bars or notices), if the calendar has been synced."""
    if scanner_db is None or not Path(scanner_db).exists():
        return set()
    conn = connect(scanner_db, readonly=True)
    try:
        rows = conn.execute("SELECT session_date FROM exchange_session WHERE exchange=? AND state='closed'",
                            (exchange,)).fetchall()
    except sqlite3.DatabaseError:
        rows = []
    finally:
        conn.close()
    return {dt.date.fromisoformat(r[0]) for r in rows}


def freshness_report(crawl_db: Path | str, now: dt.datetime, closed=frozenset(), exchange: str = "HOSE") -> Freshness:
    exp = expected_session(now, closed)
    index = INDEX_OF[exchange]
    if not Path(crawl_db).exists():
        return Freshness("EMPTY", None, exp.isoformat(), None, 0, 0, None, index, "crawl cache not found")
    conn = connect(crawl_db, readonly=True)
    try:
        row = conn.execute("SELECT MAX(d) FROM daily_bars WHERE symbol=?", (index,)).fetchone()
        latest = row[0] if row and row[0] else None
        note = ""
        if latest is None:                         # no index bar: fall back to the newest bar of any symbol
            row = conn.execute("SELECT MAX(d) FROM daily_bars").fetchone()
            latest = row[0] if row and row[0] else None
            note = f"{index} has no bars; using the newest bar of any symbol"
        if latest is None:
            return Freshness("EMPTY", None, exp.isoformat(), None, 0, 0, None, index, "no daily bars")
        marks = ",".join("?" * len(INDEX_SYMBOLS))
        on_latest = conn.execute(
            f"SELECT COUNT(DISTINCT symbol) FROM daily_bars WHERE d=? AND symbol NOT IN ({marks})",
            (latest, *INDEX_SYMBOLS)).fetchone()[0]
        floor = (dt.date.fromisoformat(latest) - dt.timedelta(days=RECENT_DAYS)).isoformat()
        active = conn.execute(
            f"SELECT COUNT(DISTINCT symbol) FROM daily_bars WHERE d>? AND d<=? AND symbol NOT IN ({marks})",
            (floor, latest, *INDEX_SYMBOLS)).fetchone()[0]
    finally:
        conn.close()
    behind = len(sessions_between(dt.date.fromisoformat(latest), exp, closed))
    return Freshness("FRESH" if behind == 0 else "STALE", latest, exp.isoformat(), behind, on_latest, active,
                     round(on_latest / active, 4) if active else None, index,
                     note or ("holidays unknown until the calendar is synced" if not closed else ""))


def render_freshness(f: Freshness) -> str:
    if f.status == "EMPTY":
        return f"Data: EMPTY ({f.note}). Expected session {f.expected_session}."
    cov = f"{f.coverage:.1%}" if f.coverage is not None else "n/a"
    lines = [f"Data: {f.status}. Latest bar {f.latest_bar} ({f.index_symbol}); expected session {f.expected_session}; "
             f"{f.sessions_behind} session(s) behind (weekday count, holidays not subtracted unless synced).",
             f"Coverage on the latest bar: {f.symbols_on_latest} of {f.symbols_recently_active} recently active "
             f"symbols ({cov}); a stock that did not trade that day counts as missing, so this is not a defect rate."]
    if f.status == "STALE":
        lines.append("Nothing derived from this data may be presented as current.")
    if f.note:
        lines.append(f"Note: {f.note}")
    return "\n".join(lines)
