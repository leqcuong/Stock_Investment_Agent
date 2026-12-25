"""Financial statements of the names of interest (spec v3 S11b), fetched by scripts/fundamentals/fetch.py in the vnstock
environment into data/fundamentals.sqlite (its only writer; this app reads it read-only).

Scope, in this order, at most `fundamentals.max_symbols`: held names, open buy setups, the watchlist, then the latest
snapshot's candidates and near names (highest RS20 percentile first). A name whose four statements were all read within
`fundamentals.refetch_days` is skipped unless forced. A run is recorded in the file's own fin_run table, not in
analysis_run: an hour of statements must never block the daily refresh or analysis.
"""
from __future__ import annotations

import datetime as dt
import subprocess
from dataclasses import dataclass
from typing import Callable

from ai_stock_scanner.analysis import snapshot as sn
from ai_stock_scanner.analysis.features import ORDINARY_TICKER
from ai_stock_scanner.config import ROOT, Settings
from ai_stock_scanner.holdings.commands import load_trades, watchlist_tickers
from ai_stock_scanner.holdings.ledger import replay
from ai_stock_scanner.ingest.sessions import closed_dates, expected_session
from ai_stock_scanner.plans.store import active_setups
from ai_stock_scanner.storage.db import connect

FETCH = ROOT / "scripts" / "fundamentals" / "fetch.py"
STATEMENTS = ("IS", "BS", "CF", "RATIO_Y")
SECONDS_PER_SYMBOL = 75
EXIT_STATUS = {0: "completed", 2: "blocked", 3: "busy", 4: "partial"}


@dataclass
class FundamentalsResult:
    status: str               # completed | partial | blocked | busy | nothing_due | failed
    symbols: list[str]
    skipped: int              # fetched within refetch_days
    message: str


def _read(path, fn, default):
    if not path.exists():
        return default
    conn = connect(path, readonly=True)
    try:
        return fn(conn)
    except Exception:                                     # noqa: BLE001 - a table not created yet is "nothing there"
        return default
    finally:
        conn.close()


def interest(settings: Settings, now: dt.datetime) -> list[str]:
    """Names of interest, most important first, without duplicates (ordinary shares only)."""
    held = _read(settings.app_state_db, lambda c: sorted(t for t, p in replay(load_trades(c)).items() if p.quantity > 0), [])
    watched = _read(settings.app_state_db, watchlist_tickers, [])
    session = expected_session(now, closed_dates(settings.scanner_db)).isoformat()
    setups = [p["ticker"] for p in active_setups(settings.scanner_db, settings.app_state_db, session)]

    def scan(c):
        ctx = sn.latest_context(c)
        if not ctx:
            return []
        rows = sn.group_rows(c, ctx, "candidate") + sn.group_rows(c, ctx, "near")
        return [r["symbol"] for r in sorted(rows, key=lambda r: -(r["metrics"].get("rs20_pct") or 0))]
    out: list[str] = []
    for t in held + setups + watched + _read(settings.scanner_db, scan, []):
        if t not in out and ORDINARY_TICKER.match(t):
            out.append(t)
    return out


def last_fetched(settings: Settings) -> dict[str, str]:
    """Symbol: when its four statements were last all read successfully (the oldest of the four latest reads)."""
    def q(c):
        rows = c.execute("SELECT symbol, statement, MAX(fetched_at) FROM fin_fetch WHERE status='done' GROUP BY symbol, statement")
        by: dict[str, dict[str, str]] = {}
        for s, st, at in rows:
            by.setdefault(s, {})[st] = at
        return {s: min(v.values()) for s, v in by.items() if set(v) >= set(STATEMENTS)}
    return _read(settings.fundamentals_db, q, {})


def plan(settings: Settings, now: dt.datetime, symbols: list[str] | None = None, force: bool = False) -> tuple[list[str], int]:
    """(symbols to fetch now, number skipped as recent). Explicit `symbols` are fetched as given, up to the cap."""
    cap = settings.fundamentals.max_symbols
    if symbols:
        return symbols[:cap], 0
    wanted = interest(settings, now)
    if force:
        return wanted[:cap], 0
    floor = (now - dt.timedelta(days=settings.fundamentals.refetch_days)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    seen = last_fetched(settings)
    due = [t for t in wanted if seen.get(t, "") < floor]
    return due[:cap], len(wanted) - len(due)


def fetch_statements(settings: Settings, symbols: list[str]) -> int:
    cmd = [str(settings.vnstock.resolved_python()), "-X", "utf8", str(FETCH), "run", "--source", str(settings.fundamentals.source),
           "--symbols", ",".join(symbols), "--db", str(settings.fundamentals_db)]
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def run_fundamentals(settings: Settings, *, now: dt.datetime, symbols: list[str] | None = None, force: bool = False,
                     fetch: Callable[[Settings, list[str]], int] = fetch_statements) -> FundamentalsResult:
    if not settings.fundamentals.source:
        return FundamentalsResult("blocked", [], 0, "no statement source: set fundamentals.source (fhsc) in the config file")
    if not settings.vnstock.resolved_python().exists():
        return FundamentalsResult("blocked", [], 0, "the vnstock environment is missing (VNSTOCK_ENV_MISSING)")
    todo, skipped = plan(settings, now, symbols, force)
    if not todo:
        return FundamentalsResult("nothing_due", [], skipped, f"nothing due: {skipped} name(s) read within "
                                  f"{settings.fundamentals.refetch_days} day(s)")
    status = EXIT_STATUS.get(fetch(settings, todo), "failed")
    last = _read(settings.fundamentals_db, lambda c: c.execute(
        "SELECT error_code FROM fin_run ORDER BY run_id DESC LIMIT 1").fetchone(), None)
    msg = {"completed": f"{len(todo)} name(s) read", "partial": f"{len(todo)} name(s) read; some statements failed and are retried next run",
           "busy": "another statement fetch is running", "failed": "the fetch script failed (see logs/fundamentals.log)",
           "blocked": "stopped by the source" + (f" ({last[0]})" if last and last[0] else "")
           + f": check the key with `vnstock keys check {settings.fundamentals.source}` in your own terminal"}[status]
    return FundamentalsResult(status, todo, skipped, msg)


def fetch_progress(settings: Settings, now: dt.datetime) -> dict | None:
    """The running statement fetch, for System's "Running now": None when none runs."""
    def q(c):
        r = c.execute("SELECT run_id, started_at, planned FROM fin_run WHERE status='running' ORDER BY run_id DESC LIMIT 1").fetchone()
        if not r:
            return None
        done, failed = c.execute("SELECT COUNT(DISTINCT CASE WHEN statement='RATIO_Y' THEN symbol END), "
                                 "SUM(status<>'done') FROM fin_fetch WHERE run_id=?", (r[0],)).fetchone()
        return {"run_id": r[0], "started_at": r[1], "planned": r[2], "done": done or 0, "failed": failed or 0}
    t = _read(settings.fundamentals_db, q, None)
    if t is None:
        return None
    started = dt.datetime.fromisoformat(t["started_at"].replace("Z", "+00:00"))
    elapsed = round((now - started).total_seconds())
    left = t["planned"] - t["done"]
    eta = round(elapsed / t["done"] * left) if t["done"] and left > 0 else (left * SECONDS_PER_SYMBOL if left > 0 else None)
    return t | {"kind": "fundamentals", "session": None, "elapsed_s": elapsed, "eta_s": eta}
