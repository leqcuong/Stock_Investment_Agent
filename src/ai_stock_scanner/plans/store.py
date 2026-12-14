"""Storage for buy plans. Plans are written to scanner.sqlite by the batch command only; what the owner did with them
(cancelled, skipped, filled) is in app_state.sqlite and is joined here at read time, so each file keeps one writer.

Status is derived, never stored on the plan:
  FILLED      a live (not voided) trade is linked to it
  CANCELLED / SKIPPED_GAP_UP / SKIPPED_OTHER   the owner's latest recorded outcome
  SUPERSEDED  a newer revision exists for the same ticker and signal session
  EXPIRED     the entry session is over and nothing was recorded (a day order that was not filled does not carry over)
  ENTRY_SETUP still open for review (the entry session has not ended)
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3

from ai_stock_scanner.plans.entry import content_hash, plan_key
from ai_stock_scanner.storage.db import utc_z

COLS = ("plan_id", "plan_key", "ticker", "signal_session", "rev", "content_hash", "baseline", "exchange", "signal_close_vnd",
        "entry_session", "entry_cap_vnd", "floor_vnd", "ceiling_vnd", "stop_vnd", "time_exit_session", "time_exit_sessions",
        "sizing_json", "evidence_json", "data_cutoff", "created_at")
IDENTITY = ("ticker", "signal_session", "baseline", "exchange", "signal_close_vnd", "entry_session", "entry_cap_vnd", "floor_vnd",
            "ceiling_vnd", "stop_vnd", "time_exit_session", "time_exit_sessions", "sizing", "evidence", "data_cutoff")


def _row(r) -> dict:
    d = dict(zip(COLS, r))
    d["sizing"] = json.loads(d.pop("sizing_json"))
    d["evidence"] = json.loads(d.pop("evidence_json"))
    return d


def save_plan(conn: sqlite3.Connection, plan: dict, now: dt.datetime) -> tuple[str, str]:
    """Insert a plan unless an identical one is already the latest revision. Returns (plan_key, created|revised|unchanged)."""
    h = content_hash({k: plan[k] for k in IDENTITY})
    conn.execute("BEGIN IMMEDIATE")
    try:
        last = conn.execute("SELECT plan_key, rev, content_hash FROM entry_plan WHERE ticker=? AND signal_session=? "
                            "ORDER BY rev DESC LIMIT 1", (plan["ticker"], plan["signal_session"])).fetchone()
        if last and last[2] == h:
            conn.execute("COMMIT")
            return last[0], "unchanged"
        rev = 0 if last is None else last[1] + 1
        key = plan_key(plan["ticker"], plan["signal_session"], rev)
        conn.execute(
            "INSERT INTO entry_plan(plan_key,ticker,signal_session,rev,content_hash,baseline,exchange,signal_close_vnd,entry_session,"
            "entry_cap_vnd,floor_vnd,ceiling_vnd,stop_vnd,time_exit_session,time_exit_sessions,sizing_json,evidence_json,"
            "data_cutoff,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (key, plan["ticker"], plan["signal_session"], rev, h, plan["baseline"], plan["exchange"], plan["signal_close_vnd"],
             plan["entry_session"], plan["entry_cap_vnd"], plan["floor_vnd"], plan["ceiling_vnd"], plan["stop_vnd"],
             plan["time_exit_session"], plan["time_exit_sessions"], json.dumps(plan["sizing"], sort_keys=True),
             json.dumps(plan["evidence"], sort_keys=True), plan["data_cutoff"], utc_z(now)))
        conn.execute("COMMIT")
        return key, ("created" if last is None else "revised")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def load_plan(conn: sqlite3.Connection, key: str) -> dict | None:
    r = conn.execute(f"SELECT {','.join(COLS)} FROM entry_plan WHERE plan_key=?", (key,)).fetchone()
    if not r:
        return None
    d = _row(r)
    newest = conn.execute("SELECT MAX(rev) FROM entry_plan WHERE ticker=? AND signal_session=?",
                          (d["ticker"], d["signal_session"])).fetchone()[0]
    d["superseded"] = newest > d["rev"]
    return d


def latest_plans(conn: sqlite3.Connection, *, since_entry_session: str | None = None) -> list[dict]:
    """The newest revision of every (ticker, signal session), most recent entry session first."""
    rows = conn.execute(
        f"SELECT {','.join('p.' + c for c in COLS)} FROM entry_plan p JOIN (SELECT ticker, signal_session, MAX(rev) m FROM entry_plan "
        "GROUP BY ticker, signal_session) x ON x.ticker=p.ticker AND x.signal_session=p.signal_session AND x.m=p.rev "
        + ("WHERE p.entry_session >= ? " if since_entry_session else "") + "ORDER BY p.entry_session DESC, p.plan_id",
        (since_entry_session,) if since_entry_session else ()).fetchall()
    out = []
    for r in rows:
        d = _row(r)
        d["superseded"] = False
        out.append(d)
    return out


def owner_records(app: sqlite3.Connection | None) -> tuple[dict[str, str], dict[str, int]]:
    """({plan_key: latest outcome}, {plan_key: number of live linked trades}) from app_state.sqlite."""
    if app is None:
        return {}, {}
    try:
        outcomes = {k: o for k, o in app.execute("SELECT plan_key, outcome FROM plan_outcome ORDER BY outcome_id")}
        fills: dict[str, int] = {}
        for k, n in app.execute("SELECT l.plan_key, COUNT(*) FROM trade_plan_link l WHERE l.trade_id NOT IN "
                                "(SELECT trade_id FROM trade_void) GROUP BY l.plan_key"):
            fills[k] = n
    except sqlite3.DatabaseError:
        return {}, {}
    return outcomes, fills


def derive_status(plan: dict, outcomes: dict[str, str], fills: dict[str, int], today: dt.date) -> str:
    key = plan["plan_key"]
    if fills.get(key):
        return "FILLED"
    if key in outcomes:
        return outcomes[key]
    if plan.get("superseded"):
        return "SUPERSEDED"
    if today > dt.date.fromisoformat(plan["entry_session"]):
        return "EXPIRED"
    return "ENTRY_SETUP"


def active_setups(scanner_path, app_path, session: str) -> list[dict]:
    """Plans still open for review at the end of `session`: entry session after it, no outcome recorded, not superseded.
    Read-only; used by the daily digest. Returns [] when nothing is saved (this is not a statement about the market)."""
    from pathlib import Path as _P
    from ai_stock_scanner.storage.db import connect
    if not _P(scanner_path).exists():
        return []
    sc = connect(scanner_path, readonly=True)
    try:
        plans = latest_plans(sc, since_entry_session=session)
    except sqlite3.DatabaseError:
        return []
    finally:
        sc.close()
    app = connect(app_path, readonly=True) if _P(app_path).exists() else None
    try:
        outcomes, fills = owner_records(app)
    finally:
        if app is not None:
            app.close()
    today = dt.date.fromisoformat(session)
    return [p for p in plans if p["entry_session"] > session and derive_status(p, outcomes, fills, today) == "ENTRY_SETUP"]


def load_plan_status(settings, app: sqlite3.Connection | None, key: str, today: dt.date) -> tuple[dict, str]:
    """A saved plan and its derived status (plans live in scanner.sqlite, the owner's outcomes in app_state). Raises
    LookupError with a plain message when there is nothing to show."""
    from ai_stock_scanner.storage.db import connect
    if not settings.scanner_db.exists():
        raise LookupError("no buy plans have been saved yet (run `ai-scanner buy scan` first)")
    sc = connect(settings.scanner_db, readonly=True)
    try:
        try:
            plan = load_plan(sc, key)
        except sqlite3.DatabaseError as exc:
            raise LookupError("the buy-plan table is missing; run `ai-scanner init-db`") from exc
    finally:
        sc.close()
    if plan is None:
        raise LookupError(f"no plan {key!r}; list them with `ai-scanner buy list`")
    outcomes, fills = owner_records(app)
    return plan, derive_status(plan, outcomes, fills, today)
