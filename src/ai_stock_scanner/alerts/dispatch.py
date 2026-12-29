"""Send what is waiting to the phone (spec v4 F10, F12, F14). At most one message per call and channel.

All waiting events of a channel share one message, but the write-ahead log stays per event (ADR-011): `started` for every
event before the send, then `sent` with the same message id, or `failed` with a not-before time. A channel only gets events
created after it was switched on, so switching one on never floods the phone with history. Sending happens after the
analysis and the backup are finished; nothing here can fail them.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass

from ai_stock_scanner.alerts import message as mg
from ai_stock_scanner.alerts.channels import TITLE, SendError, load_api
from ai_stock_scanner.alerts.outbox import BACKOFF, MAX_ATTEMPTS, _rec
from ai_stock_scanner.config import Settings
from ai_stock_scanner.ingest.refresh import session_status
from ai_stock_scanner.ingest.sessions import VN_TZ, closed_dates, is_weekday
from ai_stock_scanner.storage.db import connect, init_database, utc_z
from ai_stock_scanner.storage.schema import SCANNER_MIGRATIONS

IN_FLIGHT = dt.timedelta(minutes=5)         # a younger `started` row belongs to another process that is still sending
QUICK_WAITS_S = (5, 20)                     # two quick tries for a short network failure, then the ADR-011 back-off
AUTH_STRIKES = 3
DEFAULT_LEVEL = 2                           # owner decision D2, 2026-12-28
SESSION_NEEDED_AT = dt.time(17, 0)          # the 15:40 refresh reads about 190 names until about 16:15 (spec v6 F17.3)


@dataclass
class Outcome:
    channel: str
    status: str                  # sent | nothing | failed | blocked | not_paired
    detail: str = ""


def _open(settings: Settings) -> sqlite3.Connection:
    return init_database(settings.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")


# ------------------------------------------------------------------------------------------------ channel state
def channel_states(conn: sqlite3.Connection) -> dict[str, dict]:
    """{channel: {on, blocked, since, level}} replayed from the append-only channel_log."""
    out: dict[str, dict] = {}
    for ch, action, level, at in conn.execute("SELECT channel, action, level, at FROM channel_log ORDER BY log_id"):
        s = out.setdefault(ch, {"on": False, "blocked": False, "since": None, "level": DEFAULT_LEVEL})
        if action == "on":
            s.update(on=True, blocked=False, since=at, level=level)
        elif action == "off":
            s.update(on=False, blocked=False)
        elif action == "level":
            s["level"] = level
        else:
            s["blocked"] = True
    return out


def log_channel(conn: sqlite3.Connection, channel: str, action: str, now: dt.datetime, level: int | None = None) -> None:
    conn.execute("INSERT INTO channel_log(channel,action,level,at) VALUES(?,?,?,?)", (channel, action, level, utc_z(now)))


def switch(settings: Settings, channel: str, action: str, now: dt.datetime, level: int | None = None) -> None:
    conn = _open(settings)
    try:
        log_channel(conn, channel, action, now, level)
    finally:
        conn.close()


def overview(settings: Settings) -> list[dict]:
    """Read-only state of every channel that was ever set up, for the CLI and the screens. [] when none was."""
    if not settings.scanner_db.exists():
        return []
    conn = connect(settings.scanner_db, readonly=True)
    try:
        out = []
        for ch, s in channel_states(conn).items():
            last = conn.execute("SELECT MAX(at) FROM alert_delivery WHERE channel=? AND status='sent'", (ch,)).fetchone()[0]
            fail = conn.execute("SELECT failure_code, at FROM alert_delivery WHERE channel=? AND status='failed' ORDER BY at DESC LIMIT 1",
                                (ch,)).fetchone()
            high = conn.execute("SELECT COUNT(*) FROM alert_event e JOIN alert_delivery_state s ON s.event_key=e.event_key AND s.channel=? "
                                "WHERE e.severity='HIGH' AND e.created_at>=? AND s.status IN ('failed','abandoned')",
                                (ch, s["since"] or "")).fetchone()[0]
            out.append({"channel": ch, "title": TITLE[ch], **s, "last_sent": last, "unsent_high": high,
                        "last_error": fail[0] if fail and (not last or fail[1] > last) else None})
        return out
    except sqlite3.DatabaseError:                 # a database from before this feature
        return []
    finally:
        conn.close()


# ------------------------------------------------------------------------------------------------ sending
def _waiting(conn, channel: str, since: str, now: dt.datetime) -> list[dict]:
    rows = conn.execute(
        """SELECT e.event_key, e.event_type, e.ticker, e.context, e.to_state, e.session_date, e.severity, e.deliver_by, e.payload_json,
                  s.status, s.attempt,
                  EXISTS(SELECT 1 FROM alert_delivery d WHERE d.event_key=e.event_key AND d.channel=? AND d.failure_code LIKE 'TIMEOUT%')
           FROM alert_event e LEFT JOIN alert_delivery_state s ON s.event_key=e.event_key AND s.channel=?
           WHERE e.synthetic=0 AND e.created_at>=MAX(?, COALESCE((SELECT MAX(restored_at) FROM restore_epoch), ''))
             AND (s.status IS NULL OR (s.status='started' AND s.at<=?) OR (s.status='failed' AND s.retry_after<=?))
           ORDER BY e.session_date, e.vintage_seq, e.event_id""",
        (channel, channel, since, utc_z(now - IN_FLIGHT), utc_z(now))).fetchall()
    names = ("key", "type", "ticker", "context", "to", "session", "severity", "deliver_by", "payload", "status", "attempt", "timed_out")
    return [dict(zip(names, r)) for r in rows]


def _last_sent_brief(conn, channel: str, session: str) -> dict | None:
    row = conn.execute("SELECT e.payload_json FROM alert_event e JOIN alert_delivery_state s ON s.event_key=e.event_key AND s.channel=? "
                       "WHERE e.event_type='DIGEST' AND e.session_date=? AND s.status='sent' ORDER BY e.vintage_seq DESC LIMIT 1",
                       (channel, session)).fetchone()
    return json.loads(row[0]).get("brief") if row else None


def _claim(conn, channel: str, state: dict, now: dt.datetime) -> tuple[list[tuple[str, int]], str | None]:
    """Choose the events, close the ones not worth sending, write `started` rows. One transaction, so two processes
    cannot claim the same event. Returns ([(event key, attempt)], message text)."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        waiting = []
        for e in _waiting(conn, channel, state["since"], now):
            e["attempt"] = (e["attempt"] or 0) + 1
            reason = ("EXPIRED_BEFORE_DELIVERY" if e["deliver_by"] and utc_z(now) >= e["deliver_by"] else
                      "MAX_ATTEMPTS" if e["attempt"] > MAX_ATTEMPTS else None)
            if reason:
                _rec(conn, e["key"], channel, e["attempt"], "abandoned", now, failure=reason)
            else:
                waiting.append(e)
        digests = [e for e in waiting if e["type"] == "DIGEST"]
        row = conn.execute("SELECT payload_json, session_date FROM alert_event WHERE event_type='DIGEST' AND synthetic=0 "
                           "ORDER BY session_date DESC, vintage_seq DESC, event_id DESC LIMIT 1").fetchone()
        brief = json.loads(row[0]).get("brief") if row else None
        if not waiting or brief is None:
            conn.execute("COMMIT")
            return [], None
        before = _last_sent_brief(conn, channel, brief["session"])
        if len(digests) == len(waiting) and before and mg.signature(before) == mg.signature(brief):
            for e in digests:
                _rec(conn, e["key"], channel, e["attempt"], "abandoned", now, failure="NOTHING_NEW")
            conn.execute("COMMIT")
            return [], None
        now_shown = {(a["t"], a["state"]) for a in brief["alarms"]}
        missed = [{"t": e["ticker"], "state": e["to"], "session": e["session"]} for e in waiting
                  if e["severity"] == "HIGH" and e["session"] < brief["session"] and (e["ticker"], e["to"]) not in now_shown]
        text = mg.render(brief, level=state["level"], now=now, missed=missed, update=before is not None,
                         maybe_duplicate=any(e["status"] == "started" or e["timed_out"] for e in waiting))
        for e in waiting:
            _rec(conn, e["key"], channel, e["attempt"], "started", now)
        conn.execute("COMMIT")
        return [(e["key"], e["attempt"]) for e in waiting], text
    except Exception:
        conn.execute("ROLLBACK")
        raise


def _send(api, text: str, sleep: Callable[[float], None]) -> str:
    """One message with two quick tries, only for failures where the message certainly did not arrive."""
    for wait in (*QUICK_WAITS_S, None):
        try:
            return api.send(text)
        except SendError as exc:
            if exc.kind != "TRANSIENT" or wait is None or (exc.retry_after or 0) > 30:
                raise
            sleep(max(wait, exc.retry_after or 0))
    raise AssertionError("unreachable")


def _next_month(now: dt.datetime) -> dt.datetime:
    d = now.astimezone(VN_TZ).replace(day=1, hour=0, minute=5, second=0, microsecond=0) + dt.timedelta(days=32)
    return d.replace(day=1)


def _strikes(conn, channel: str, since: str) -> int:
    """Consecutive messages, newest first, that failed because the token or chat is wrong."""
    n = 0
    for status, code in conn.execute("SELECT status, MIN(failure_code) FROM alert_delivery WHERE channel=? AND at>=? AND status IN "
                                     "('sent','failed') GROUP BY at, status ORDER BY at DESC", (channel, since)):
        if status == "sent" or not str(code).startswith("AUTH"):
            break
        n += 1
    return n


def deliver_channel(conn, channel: str, state: dict, api, now: dt.datetime, sleep: Callable[[float], None] = time.sleep) -> Outcome:
    claimed, text = _claim(conn, channel, state, now)
    if not claimed:
        return Outcome(channel, "nothing")
    try:
        msg_id = _send(api, text, sleep)
    except SendError as exc:
        conn.execute("BEGIN IMMEDIATE")
        for key, attempt in claimed:
            until = (_next_month(now) if exc.kind == "QUOTA" else
                     now + max(BACKOFF[min(attempt - 1, len(BACKOFF) - 1)], dt.timedelta(seconds=exc.retry_after or 0)))
            _rec(conn, key, channel, attempt, "failed", now, failure=str(exc)[:80], retry_after=utc_z(until))
        conn.execute("COMMIT")
        if exc.kind == "AUTH" and _strikes(conn, channel, state["since"]) >= AUTH_STRIKES:
            log_channel(conn, channel, "blocked", now)
            return Outcome(channel, "blocked", "CHANNEL_AUTH_REQUIRED")
        return Outcome(channel, "failed", str(exc))
    conn.execute("BEGIN IMMEDIATE")
    for key, attempt in claimed:
        _rec(conn, key, channel, attempt, "sent", now, msg_id=msg_id)
    conn.execute("COMMIT")
    return Outcome(channel, "sent")


def _each(conn, load, fn) -> list[Outcome]:
    out = []
    for ch, state in channel_states(conn).items():
        if not state["on"]:
            continue
        if state["blocked"]:
            out.append(Outcome(ch, "blocked", "CHANNEL_AUTH_REQUIRED"))
            continue
        try:
            api = load(ch)
            out.append(fn(ch, state, api) if api else Outcome(ch, "not_paired"))
        except Exception as exc:                  # noqa: BLE001 - one channel never stops the other; only the class is shown
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            out.append(Outcome(ch, "failed", str(exc) if isinstance(exc, SendError) else type(exc).__name__))
    return out


def dispatch(settings: Settings, now: dt.datetime, *, load=load_api, sleep: Callable[[float], None] = time.sleep) -> list[Outcome]:
    conn = _open(settings)
    try:
        return _each(conn, load, lambda ch, state, api: deliver_channel(conn, ch, state, api, now, sleep))
    finally:
        conn.close()


def send_test(settings: Settings, now: dt.datetime, *, load=load_api) -> list[Outcome]:
    conn = _open(settings)
    try:
        def one(ch, _state, api):
            api.send(f"[THỬ] AI Stock Scanner đã kết nối với {TITLE[ch]}. Tin này không chứa dữ liệu.")
            return Outcome(ch, "sent")
        return _each(conn, load, one)
    finally:
        conn.close()


# ------------------------------------------------------------------------------------------------ session reminder
def needs_reminder(ses: dict, now: dt.datetime, closed=frozenset()) -> bool:
    """Only on a trading day, and only when the session is over or ends before today's prices have been read."""
    local = now.astimezone(VN_TZ)
    if not is_weekday(local.date()) or local.date() in closed:
        return False
    if ses.get("state") == "EXPIRED":
        return True
    needed = max(local, dt.datetime.combine(local.date(), SESSION_NEEDED_AT, VN_TZ))
    return ses.get("state") in ("OK", "SOON") and dt.datetime.fromisoformat(ses["expires_at"]) < needed


def remind(settings: Settings, now: dt.datetime, *, session=session_status, load=load_api,
           sleep: Callable[[float], None] = time.sleep) -> tuple[str, list[Outcome]]:
    """(session state, outcomes). At most one reminder per day and channel."""
    ses = session(settings, now)
    if not needs_reminder(ses, now, closed_dates(settings.scanner_db)):
        return ses.get("state", "UNKNOWN"), []
    day, conn = now.astimezone(VN_TZ).date().isoformat(), _open(settings)
    try:
        def one(ch, _state, api):
            if conn.execute("SELECT 1 FROM reminder_log WHERE day=? AND channel=?", (day, ch)).fetchone():
                return Outcome(ch, "nothing", "already reminded today")
            _send(api, mg.render_reminder(ses, now), sleep)
            conn.execute("INSERT INTO reminder_log(day,channel,at) VALUES(?,?,?)", (day, ch, utc_z(now)))
            return Outcome(ch, "sent")
        return ses["state"], _each(conn, load, one)
    finally:
        conn.close()
