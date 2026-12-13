"""Labelled synthetic demo: needs no credentials, no tickers and no network, and never touches real data.

It builds fixture-mode databases in their own directory, records one synthetic holding alert through the outbox
(inbox only) and shows that the database refuses an external delivery of a synthetic event.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path

from ai_stock_scanner import __version__
from ai_stock_scanner.storage.db import MigrationError, connect, init_database, utc_z
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, SCANNER_MIGRATIONS

BANNER = "SYNTHETIC DEMO - invented data, not a market signal, not advice"
DEMO_SESSION = "2026-01-02"
DB_FILES = ("scanner.sqlite", "app_state.sqlite")


def _wipe(path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(str(path) + suffix).unlink(missing_ok=True)


def _prepare(directory: Path) -> None:
    """Delete previous demo files, but refuse to touch a directory that holds real data."""
    for name in DB_FILES:
        path = directory / name
        if not path.exists():
            continue
        conn = connect(path, readonly=True)
        try:
            row = conn.execute("SELECT value FROM meta WHERE key='data_mode'").fetchone()
        except sqlite3.DatabaseError:
            row = None
        conn.close()
        if row is None or row[0] != "fixture":
            raise MigrationError(f"{path} is not a fixture database; refusing to overwrite it")
    for name in DB_FILES:
        _wipe(directory / name)


def run_demo(directory: Path) -> dict:
    directory = Path(directory)
    _prepare(directory)
    now = utc_z(dt.datetime(2026, 1, 2, 8, 30, tzinfo=dt.timezone.utc))   # fixed, so the demo is repeatable
    scanner = init_database(directory / "scanner.sqlite", SCANNER_MIGRATIONS, db_kind="scanner", data_mode="fixture")
    init_database(directory / "app_state.sqlite", APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="fixture").close()

    scanner.execute(
        "INSERT INTO analysis_run(kind,session_date,trigger,status,started_at,finished_at,data_cutoff,code_version) "
        "VALUES('scan',?,'manual','completed',?,?,?,?)", (DEMO_SESSION, now, now, DEMO_SESSION, __version__))
    run_id = scanner.execute("SELECT run_id FROM analysis_run").fetchone()[0]
    key = f"TRANSITION|0|holding|WAIT>INVALIDATED|{DEMO_SESSION}|v0"
    scanner.execute(
        "INSERT INTO alert_event(event_key,run_id,event_type,security_id,context,from_state,to_state,session_date,"
        "vintage_seq,severity,synthetic,payload_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (key, run_id, "TRANSITION", 0, "holding", "WAIT", "INVALIDATED", DEMO_SESSION, 0, "HIGH", 1,
         json.dumps({"ticker": "DEMO", "note": "synthetic holding closed below its stop"}), now))
    scanner.execute("INSERT INTO alert_delivery(event_key,channel,attempt,status,at) VALUES(?,?,?,?,?)",
                    (key, "inbox", 1, "started", now))
    scanner.execute("INSERT INTO alert_delivery(event_key,channel,attempt,status,at,transport_msg_id) VALUES(?,?,?,?,?,?)",
                    (key, "inbox", 1, "sent", now, "local"))

    external_blocked = False
    try:
        scanner.execute("INSERT INTO alert_delivery(event_key,channel,attempt,status,at) VALUES(?,?,?,?,?)",
                        (key, "external", 1, "started", now))
    except sqlite3.DatabaseError:
        external_blocked = True

    inbox = scanner.execute(
        "SELECT e.severity, e.context, e.to_state, json_extract(e.payload_json,'$.ticker'), s.status "
        "FROM alert_event e JOIN alert_delivery_state s ON s.event_key=e.event_key AND s.channel='inbox' "
        "ORDER BY e.event_id").fetchall()
    mode = scanner.execute("SELECT value FROM meta WHERE key='data_mode'").fetchone()[0]
    scanner.close()
    return {"banner": BANNER, "directory": str(directory), "data_mode": mode, "inbox": inbox,
            "external_blocked": external_blocked}


def render(result: dict) -> str:
    lines = [result["banner"], f"data_mode={result['data_mode']}  dir={result['directory']}", "", "Inbox:"]
    for severity, context, state, ticker, status in result["inbox"]:
        lines.append(f"  [{severity}] {ticker} ({context}) -> {state}   delivery={status}   [SYNTHETIC]")
    lines.append("")
    lines.append("External delivery of a synthetic event: "
                 + ("blocked by the database" if result["external_blocked"] else "NOT BLOCKED (defect)"))
    lines.append("Analysis and alerts only. Orders are placed by hand; nothing here is a recommendation.")
    return "\n".join(lines)
