"""Long tasks in progress (spec v2 F7.1), for the System page: read-only.

A running row of analysis_run is a refresh (`ingest`) or an analysis (`scan`); a running statement fetch is read from
fundamentals.sqlite (ingest/fundamentals.py). For a refresh the crawl cache's job log
(crawl_job, written by the backfill in the vnstock environment) gives the progress since the run started: symbols
fetched against the number planned (noted by the refresh at its start), failures, re-adjusted histories replaced or
refused, and a remaining-time estimate from the pace so far.
"""
from __future__ import annotations

import datetime as dt
import json

from ai_stock_scanner.config import Settings
from ai_stock_scanner.ingest.sessions import VN_TZ
from ai_stock_scanner.storage.db import connect


def _utc(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _since(started_at: str) -> str:
    """analysis_run time (UTC, ...Z) as the crawl log writes its own (Vietnam time, +07:00), for a string comparison."""
    return _utc(started_at).astimezone(VN_TZ).isoformat(timespec="seconds")


def crawl_progress(settings: Settings, started_at: str, planned: int | None, now: dt.datetime) -> dict:
    out = {"planned": planned, "done": 0, "failed": 0, "rebased": 0, "refused": 0, "eta_s": None}
    if not settings.crawl_db.exists():
        return out
    conn = connect(settings.crawl_db, readonly=True)
    try:
        since = _since(started_at)
        rows = conn.execute("SELECT kind, status, COUNT(DISTINCT symbol) FROM crawl_job WHERE requested_at>=? AND "
                            "kind IN ('daily','rebase') GROUP BY kind, status", (since,)).fetchall()
        fetched = conn.execute("SELECT COUNT(DISTINCT symbol) FROM crawl_job WHERE requested_at>=? AND kind='daily'",
                               (since,)).fetchone()[0]
    except Exception:                                # the crawl cache is being created
        return out
    finally:
        conn.close()
    n = {(k, s): c for k, s, c in rows}
    out.update(done=fetched, failed=n.get(("daily", "failed"), 0) + n.get(("daily", "mismatch"), 0),
               rebased=n.get(("rebase", "done"), 0), refused=n.get(("rebase", "refused"), 0))
    elapsed = (now - _utc(started_at)).total_seconds()
    if planned and fetched and planned > fetched:
        out["eta_s"] = round(elapsed / fetched * (planned - fetched))
    return out


def running_tasks(settings: Settings, now: dt.datetime) -> list[dict]:
    """Every running refresh or analysis, oldest first, then a running financial-statement fetch (spec v3 S11b)."""
    from ai_stock_scanner.ingest.fundamentals import fetch_progress       # late: that module imports the analysis
    fin = fetch_progress(settings, now)
    rows = []
    if settings.scanner_db.exists():
        conn = connect(settings.scanner_db, readonly=True)
        try:
            rows = conn.execute("SELECT run_id, kind, session_date, started_at, coverage_json FROM analysis_run "
                                "WHERE status='running' ORDER BY run_id").fetchall()
        except Exception:
            rows = []
        finally:
            conn.close()
    out = []
    for run_id, kind, session, started, cov in rows:
        task = {"run_id": run_id, "kind": kind, "session": session, "started_at": started,
                "elapsed_s": round((now - _utc(started)).total_seconds())}
        if kind == "ingest":
            planned = (json.loads(cov) if cov else {}).get("planned")
            task |= crawl_progress(settings, started, planned, now)
        out.append(task)
    return out + ([fin] if fin else [])
