"""The analysis run: monitor holdings, record state changes as events, write the digest, deliver to the inbox.

Idempotent by construction (ADR-004/011): a run whose inputs are identical to the latest run of the same session is a
replay and creates nothing (A03). Inputs that changed (new bars, a new trade, an edited stop) start a new data
vintage, which is part of the event key, so a flip-flop inside one session is never swallowed. Events, state rows and
the run's final status are written in ONE transaction: a crash leaves no half-written run. Delivery is a separate step.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from dataclasses import dataclass

from ai_stock_scanner import __version__
from ai_stock_scanner.alerts import digest as dg
from ai_stock_scanner.alerts import outbox as ob
from ai_stock_scanner.backup.service import backup_status
from ai_stock_scanner.config import Settings
from ai_stock_scanner.holdings.monitor import monitor_holdings
from ai_stock_scanner.holdings.settlement import session_after
from ai_stock_scanner.ingest.sessions import VN_TZ, closed_dates, expected_session, freshness_report
from ai_stock_scanner.plans.store import active_setups
from ai_stock_scanner.storage.db import connect, init_database, utc_z
from ai_stock_scanner.storage.schema import SCANNER_MIGRATIONS

STALE_LEASE = dt.timedelta(hours=12)
OPEN_TIME = dt.time(9, 0)
SCHEDULED_TIME = dt.time(15, 40)          # the planned daily trigger (ADR-005)


@dataclass
class RunResult:
    status: str                  # completed | partial | replay | busy | failed
    run_id: int | None
    session: str
    vintage: int | None
    late: bool
    events: int
    delivered: int
    digest_text: str | None
    message: str = ""


def is_late(now: dt.datetime, session: str, closed=frozenset()) -> bool:
    """LATE = the next session's open has already passed, so the owner may have traded before this analysis."""
    nxt = session_after(dt.date.fromisoformat(session), 1, closed).date
    return now.astimezone(VN_TZ) >= dt.datetime.combine(nxt, OPEN_TIME, VN_TZ)


def _fingerprint(statuses: list[dict], untracked, setups: list[dict] | None = None) -> str:
    parts = [statuses, untracked] + ([[p["plan_key"] for p in setups]] if setups else [])      # no plans: same hash as before S4
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def latest_digest(conn, session: str | None = None) -> dict | None:
    q = ("SELECT session_date, vintage_seq, late, synthetic, created_at, payload_json FROM alert_event WHERE event_type='DIGEST' "
         + ("AND session_date=? " if session else "") + "ORDER BY session_date DESC, vintage_seq DESC, event_id DESC LIMIT 1")
    row = conn.execute(q, (session,) if session else ()).fetchone()
    if not row:
        return None
    return {"session": row[0], "vintage": row[1], "late": bool(row[2]), "synthetic": bool(row[3]), "created_at": row[4],
            **json.loads(row[5])}


def run_scan(settings: Settings, *, now: dt.datetime, trigger: str = "manual", transport: ob.Transport | None = None) -> RunResult:
    scanner = init_database(settings.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
    transport = transport or ob.InboxTransport()
    try:
        closed = closed_dates(settings.scanner_db)
        session = expected_session(now, closed).isoformat()
        scanner.execute("UPDATE analysis_run SET status='abandoned', finished_at=?, error_code='STALE_LEASE' "
                        "WHERE status='running' AND started_at<?", (utc_z(now), utc_z(now - STALE_LEASE)))
        if scanner.execute("SELECT 1 FROM analysis_run WHERE status='running'").fetchone():
            return RunResult("busy", None, session, None, False, 0, 0, None, "another run is active")

        report = monitor_holdings(settings, now)
        statuses = [s.as_dict() for s in report.statuses]
        setups = active_setups(settings.scanner_db, settings.app_state_db, session)
        fp = _fingerprint(statuses, report.untracked_broker, setups)
        prior = scanner.execute(
            "SELECT vintage_seq, json_extract(coverage_json,'$.inputs_hash') FROM analysis_run WHERE kind='scan' AND "
            "session_date=? AND status IN ('completed','partial') ORDER BY run_id DESC LIMIT 1", (session,)).fetchone()
        if prior and prior[1] == fp:                       # replay: nothing changed, create nothing, finish any pending delivery
            d = ob.deliver(scanner, "inbox", transport, now)
            dig = latest_digest(scanner, session)
            return RunResult("replay", None, session, prior[0], False, 0, d.sent, dig["text"] if dig else None,
                             "inputs identical to the last run of this session; nothing new created")
        vintage = 0 if prior is None else prior[0] + 1

        late = is_late(now, session, closed)
        scheduled = dt.datetime.combine(dt.date.fromisoformat(session), SCHEDULED_TIME, VN_TZ)
        fresh = freshness_report(settings.crawl_db, now, closed).as_dict()
        li = scanner.execute("SELECT status, error_code, finished_at FROM analysis_run WHERE kind='ingest' "
                             "ORDER BY run_id DESC LIMIT 1").fetchone()
        last_ingest = dict(zip(("status", "error_code", "finished_at"), li)) if li else None
        status = "completed" if fresh["status"] == "FRESH" else "partial"
        config_hash = hashlib.sha256(settings.sell_rules.model_dump_json().encode()).hexdigest()[:16]

        scanner.execute(
            "INSERT INTO analysis_run(kind,session_date,trigger,status,started_at,scheduled_for,lease_pid,on_time,late_by_s,"
            "vintage_seq,config_hash,code_version) VALUES('scan',?,?,'running',?,?,?,?,?,?,?,?)",
            (session, trigger, utc_z(now), utc_z(scheduled), os.getpid(), 0 if late else 1,
             max(0, int((now - scheduled).total_seconds())) if late else 0, vintage, config_hash, __version__))
        run_id = scanner.execute("SELECT max(run_id) FROM analysis_run").fetchone()[0]
        try:
            scanner.execute("BEGIN IMMEDIATE")
            transitions = ob.plan_transitions(scanner, statuses)
            dig = dg.build_digest(session=session, transitions=transitions, freshness=fresh, late=late,
                                  scheduled_for=scheduled.strftime("%Y-%m-%d %H:%M"),
                                  run_at=now.astimezone(VN_TZ).strftime("%Y-%m-%d %H:%M"), last_ingest=last_ingest,
                                  untracked_broker=report.untracked_broker, setups=setups,
                                  backup=backup_status(settings, now))
            rec = ob.record_scan(scanner, run_id=run_id, session=session, vintage=vintage, transitions=transitions, digest=dig,
                                 operational=dg.operational_events(last_ingest, fresh), late=late, now=now)
            scanner.execute(
                "UPDATE analysis_run SET status=?, finished_at=?, data_cutoff=?, is_partial=?, coverage_json=?, warnings_json=? "
                "WHERE run_id=?",
                (status, utc_z(dt.datetime.now(dt.timezone.utc)), session if status == "completed" else fresh.get("latest_bar"),
                 int(status == "partial"), json.dumps({"inputs_hash": fp, "freshness": fresh, "positions": len(statuses)}),
                 json.dumps(["STALE_DATA"] if status == "partial" else []), run_id))
            scanner.execute("COMMIT")
        except Exception as exc:
            if scanner.in_transaction:
                scanner.execute("ROLLBACK")
            scanner.execute("UPDATE analysis_run SET status='failed', finished_at=?, error_code=? WHERE run_id=?",
                            (utc_z(dt.datetime.now(dt.timezone.utc)), type(exc).__name__.upper()[:60], run_id))
            raise
        d = ob.deliver(scanner, "inbox", transport, now)
        return RunResult(status, run_id, session, vintage, late, rec.events, d.sent, dig["text"])
    finally:
        scanner.close()
