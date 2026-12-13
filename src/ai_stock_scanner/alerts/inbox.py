"""Read side of the local inbox. Events live in scanner.sqlite (written by the run); acknowledgements live in
app_state.sqlite (written only through holdings/commands.py). Acknowledging hides an item from the unread list; it never
deletes it and never suppresses a later event for a new transition (ADR-011)."""
from __future__ import annotations

import json
import sqlite3

from ai_stock_scanner.config import Settings
from ai_stock_scanner.storage.db import connect

ORDER = "CASE e.severity WHEN 'HIGH' THEN 0 WHEN 'MEDIUM' THEN 1 ELSE 2 END"


def list_inbox(settings: Settings, *, include_acked: bool = False, limit: int = 50) -> list[dict]:
    if not settings.scanner_db.exists():
        return []
    sc = connect(settings.scanner_db, readonly=True)
    acked: set[str] = set()
    if settings.app_state_db.exists():
        app = connect(settings.app_state_db, readonly=True)
        try:
            acked = {r[0] for r in app.execute("SELECT event_key FROM alert_ack")}
        except sqlite3.DatabaseError:
            pass
        finally:
            app.close()
    try:
        rows = sc.execute(
            f"""SELECT e.event_key,e.severity,e.event_type,e.ticker,e.from_state,e.to_state,e.session_date,e.late,e.synthetic,
                       e.created_at,e.payload_json, s.at
                FROM alert_event e JOIN alert_delivery_state s ON s.event_key=e.event_key AND s.channel='inbox' AND s.status='sent'
                WHERE e.event_type <> 'DIGEST'
                ORDER BY e.session_date DESC, {ORDER}, e.event_id DESC""").fetchall()
    except sqlite3.DatabaseError:
        rows = []
    finally:
        sc.close()
    out = []
    for r in rows:
        item = {"key": r[0], "severity": r[1], "type": r[2], "ticker": r[3], "from": r[4], "to": r[5], "session": r[6],
                "late": bool(r[7]), "synthetic": bool(r[8]), "created_at": r[9], "payload": json.loads(r[10]),
                "delivered_at": r[11], "acked": r[0] in acked}
        if include_acked or not item["acked"]:
            out.append(item)
    return out[:limit]


def render_item(i: dict) -> str:
    head = f"[{i['severity']}] {i['session']}  " + (f"{i['ticker']}  {i['from'] or 'new'} -> {i['to']}" if i["type"] == "TRANSITION"
                                                   else f"{i['to']}")
    flags = (" LATE" if i["late"] else "") + (" SYNTHETIC" if i["synthetic"] else "") + (" (acknowledged)" if i["acked"] else "")
    lines = [head + flags]
    p = i["payload"]
    for r in p.get("reasons", [])[:3]:
        lines.append(f"    {r}")
    if p.get("message"):
        lines.append(f"    {p['message']}")
    lines.append(f"    id: {i['key']}")
    return "\n".join(lines)
