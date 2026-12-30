"""The analysis run: monitor holdings, record state changes as events, write the digest, deliver to the inbox.

Idempotent by construction (ADR-004/011): a run whose inputs are identical to the latest run of the same session is a
replay and creates nothing (A03). Inputs that changed (new bars, a new trade, an edited stop) start a new data
vintage, which is part of the event key, so a flip-flop inside one session is never swallowed. Events, state rows and
the run's final status are written in ONE transaction: a crash leaves no half-written run. Delivery is a separate step.

The run also stores the market snapshot (analysis/snapshot.py) in that transaction; the snapshot's signature is part of
the inputs, so new or re-adjusted prices make a new vintage. A snapshot that fails is recorded as a warning and never
stops the holdings analysis. Watched tickers (S8) get a state from the same snapshot; a change of state is logged, and an
event is raised for the changes the transition rules name (alerts/transitions.py).

Market scan (S9, spec v2 F3): when the snapshot's scan status is OK, its candidates go through the buy-plan builder of S4
(plans/build.py), which saves a plan only when the data is current and never twice with the same content. Plans are
saved before the run's transaction; the snapshot is then rebuilt so the new plans show as setups.

Plan results (S10, spec v2 F9): in the same transaction, every plan past its time exit gets its result stored once
(plans/results.py).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from dataclasses import dataclass

from ai_stock_scanner import __version__
from ai_stock_scanner.alerts import digest as dg
from ai_stock_scanner.alerts import message as mg
from ai_stock_scanner.alerts import outbox as ob
from ai_stock_scanner.analysis import factors
from ai_stock_scanner.analysis import watchlist as wl
from ai_stock_scanner.analysis.snapshot import Snapshot, build_snapshot, write_snapshot
from ai_stock_scanner.backtest import monitor
from ai_stock_scanner.backtest import signals as bs
from ai_stock_scanner.backup.service import backup_status
from ai_stock_scanner.config import Settings
from ai_stock_scanner.holdings.monitor import monitor_holdings, rebase_notices
from ai_stock_scanner.holdings.settlement import session_after
from ai_stock_scanner.ingest.refresh import key_status, watchlist_symbols
from ai_stock_scanner.ingest.sessions import VN_TZ, closed_dates, expected_session, freshness_report
from ai_stock_scanner.plans import entry as en
from ai_stock_scanner.plans import results as pr
from ai_stock_scanner.plans.build import build_from_candidates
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


def _fingerprint(statuses: list[dict], untracked, setups: list[dict] | None = None, data: str | None = None) -> str:
    parts = [statuses, untracked] + ([[p["plan_key"] for p in setups]] if setups else [])      # no plans: same hash as before S4
    parts += [data] if data else []                                                            # no price data: same as before S6
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def _config_hash(settings: Settings) -> str:
    """The method and the settings that decide what is selected, planned and sold; money and paths are left out."""
    parts = [factors.METHOD] + [getattr(settings, k).model_dump_json() for k in ("sell_rules", "sizing", "analysis")]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]


def _snapshot(settings: Settings, session: str, statuses: list[dict], setups: list[dict], watch: list[str],
              watch_prev: dict) -> tuple[Snapshot, str | None]:
    """(snapshot, error code or None). The market snapshot never stops the holdings analysis."""
    try:
        return build_snapshot(settings, session=session, statuses=statuses, setups=setups, watch=watch, watch_prev=watch_prev), None
    except Exception as exc:                                    # noqa: BLE001 - recorded in the run's warnings
        return Snapshot(session, None, "EMPTY", [], {"state": "UNKNOWN"}, {"rows": 0}), type(exc).__name__.upper()[:60]


def _plans(settings: Settings, snap: Snapshot, statuses: list[dict], now: dt.datetime) -> dict:
    """The scan status, plus the plans made from its candidates when it is OK. Never stops the holdings analysis."""
    scan = dict(snap.market.get("scan") or {"status": "NO_SNAPSHOT"})
    if snap.status != "OK" or scan["status"] != "OK":
        return scan
    try:
        res = build_from_candidates(settings, snap.asof, en.from_snapshot(snap.rows)[:scan["max_plans"]], now, statuses=statuses,
                                    weak_market=scan["weak_market"])
    except Exception as exc:                                    # noqa: BLE001 - shown in the digest and the run's warnings
        return scan | {"plan_error": type(exc).__name__.upper()[:60]}
    return scan | {"plans": res.saved, "not_saved": res.stale_reasons}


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
        watch_list, watch_prev = watchlist_symbols(settings), ob.watch_previous(scanner, session)
        snap, snap_error = _snapshot(settings, session, statuses, setups, watch_list, watch_prev)
        scan = _plans(settings, snap, statuses, now)
        if scan.get("plans"):
            fresh_setups = active_setups(settings.scanner_db, settings.app_state_db, session)
            if [p["plan_key"] for p in fresh_setups] != [p["plan_key"] for p in setups]:
                setups = fresh_setups
                snap, snap_error = _snapshot(settings, session, statuses, setups, watch_list, watch_prev)
        watch_states = {t: {"state": w["state"], "codes": w["reasons"], "reasons": [wl.REASON_EN.get(r, r) for r in w["reasons"]]}
                        for t, w in (snap.watch or {}).items()}
        fp = _fingerprint(statuses, report.untracked_broker, setups, snap.signature)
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
        config_hash = _config_hash(settings)

        scanner.execute(
            "INSERT INTO analysis_run(kind,session_date,trigger,status,started_at,scheduled_for,lease_pid,on_time,late_by_s,"
            "vintage_seq,config_hash,code_version) VALUES('scan',?,?,'running',?,?,?,?,?,?,?,?)",
            (session, trigger, utc_z(now), utc_z(scheduled), os.getpid(), 0 if late else 1,
             max(0, int((now - scheduled).total_seconds())) if late else 0, vintage, config_hash, __version__))
        run_id = scanner.execute("SELECT max(run_id) FROM analysis_run").fetchone()[0]
        crawl = connect(settings.crawl_db, readonly=True) if snap.asof and settings.crawl_db.exists() else None
        try:
            scanner.execute("BEGIN IMMEDIATE")
            results = (pr.record(scanner, crawl, asof=snap.asof, fees=settings.sizing, run_id=run_id, now=now)
                       if crawl is not None else [])
            transitions = ob.plan_transitions(scanner, statuses)
            watch = ob.watch_transitions(scanner, watch_states) if snap.status == "OK" else []
            key, operational = key_status(settings), dg.operational_events(last_ingest)
            method = monitor.latest(scanner)
            dig = dg.build_digest(session=session, transitions=transitions, freshness=fresh, late=late,
                                  scheduled_for=scheduled.strftime("%Y-%m-%d %H:%M"),
                                  run_at=now.astimezone(VN_TZ).strftime("%Y-%m-%d %H:%M"), last_ingest=last_ingest,
                                  untracked_broker=report.untracked_broker, setups=setups,
                                  backup=backup_status(settings, now), market=snap.market if snap.status == "OK" else None,
                                  watch=watch if snap.status == "OK" else None, scan=scan, results=results,
                                  key=key, rebased=rebase_notices(settings), method=method)
            run_at = now.astimezone(VN_TZ).strftime("%H:%M %d/%m")
            dig["brief"] = mg.build_brief(session=session, vintage=vintage, statuses=statuses, setups=setups, watch=watch,
                                          freshness=fresh, late=late, run_at=run_at, needs_session=bool(operational), key=key,
                                          cautions=(("WEAK_MARKET",) if scan.get("weak_market") else ())
                                          + (("FILTER_DECAY",) if method and method["state"] == "DECAY" else ()),
                                          market=snap.market, rows=snap.rows, method=method, study=bs.latest(scanner))
            next_open = dt.datetime.combine(session_after(dt.date.fromisoformat(session), 1, closed).date, OPEN_TIME, VN_TZ)
            rec = ob.record_scan(scanner, run_id=run_id, session=session, vintage=vintage, transitions=transitions, digest=dig,
                                 operational=operational, late=late, now=now)
            rec.events += ob.record_watchlist(scanner, run_id=run_id, session=session, vintage=vintage, transitions=watch,
                                              late=late, now=now, setup_deliver_by=utc_z(next_open))
            if snap_error is None:
                write_snapshot(scanner, snap, run_id=run_id, vintage=vintage, now=now)
            warnings = ((["STALE_DATA"] if status == "partial" else []) + (["SNAPSHOT_FAILED"] if snap_error else [])
                        + (["PLANS_FAILED"] if scan.get("plan_error") else []))
            scanner.execute(
                "UPDATE analysis_run SET status=?, finished_at=?, data_cutoff=?, is_partial=?, coverage_json=?, warnings_json=? "
                "WHERE run_id=?",
                (status, utc_z(dt.datetime.now(dt.timezone.utc)), session if status == "completed" else fresh.get("latest_bar"),
                 int(status == "partial"), json.dumps({"inputs_hash": fp, "freshness": fresh, "positions": len(statuses),
                                                       "snapshot": {"status": snap.status, "asof": snap.asof, "error": snap_error,
                                                                    **snap.counts}, "scan": scan}),
                 json.dumps(warnings), run_id))
            scanner.execute("COMMIT")
        except Exception as exc:
            if scanner.in_transaction:
                scanner.execute("ROLLBACK")
            scanner.execute("UPDATE analysis_run SET status='failed', finished_at=?, error_code=? WHERE run_id=?",
                            (utc_z(dt.datetime.now(dt.timezone.utc)), type(exc).__name__.upper()[:60], run_id))
            raise
        finally:
            if crawl is not None:
                crawl.close()
        d = ob.deliver(scanner, "inbox", transport, now)
        return RunResult(status, run_id, session, vintage, late, rec.events, d.sent, dig["text"])
    finally:
        scanner.close()
