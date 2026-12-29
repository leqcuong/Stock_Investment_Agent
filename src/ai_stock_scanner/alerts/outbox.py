"""Insert-only alert outbox (ADR-011).

Creation and delivery are separate. `record_scan` runs inside the analysis run's transaction and only inserts
(state log rows, events, one digest); the delivery loop reads events and appends delivery rows. Nothing is updated
or deleted, and state is derived by a view. Guarantee: at-least-once delivery; exactly-once *effect* only where the
channel dedupes by the idempotency token. A crash between send and acknowledgement can cause one re-send with the
same token.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from dataclasses import dataclass, field
from typing import Protocol

from ai_stock_scanner.alerts.transitions import classify, event_key
from ai_stock_scanner.storage.db import utc_z

BACKOFF = (dt.timedelta(minutes=5), dt.timedelta(minutes=30), dt.timedelta(hours=2), dt.timedelta(hours=6))
MAX_ATTEMPTS = 5


class TransportError(Exception):
    """A send failed. Only the short message is stored, never a payload or credential."""


class Transport(Protocol):
    def send(self, idempotency_token: str, text: str) -> str: ...


class InboxTransport:
    """The local inbox: delivery means the event is shown in the app. It cannot fail and needs no credential."""
    def send(self, idempotency_token: str, text: str) -> str:
        return "local"


@dataclass
class Transition:
    ticker: str
    prev: str | None
    new: str
    emit: bool
    severity: str
    status: dict


@dataclass
class Operational:
    code: str
    severity: str
    message: str


@dataclass
class RecordResult:
    events: int = 0
    digests: int = 0
    transitions: list[Transition] = field(default_factory=list)


def plan_transitions(conn: sqlite3.Connection, statuses: list[dict], context: str = "holding") -> list[Transition]:
    """Compare each current status with the stored latest state, and mark vanished positions CLOSED (no event)."""
    prev_rows = dict(conn.execute("SELECT ticker, state FROM holding_state_latest"))
    out = []
    for s in sorted(statuses, key=lambda x: x["ticker"]):
        prev = prev_rows.get(s["ticker"])
        if prev == "CLOSED":
            prev = None                                   # a re-bought name starts fresh, not from its old alarm
        emit, sev = classify(prev, s["state"], context)
        out.append(Transition(s["ticker"], prev, s["state"], emit, sev, s))
    return out


def vanished(conn: sqlite3.Connection, current: set[str]) -> list[str]:
    return [t for t, st in conn.execute("SELECT ticker, state FROM holding_state_latest") if st != "CLOSED" and t not in current]


def watch_previous(conn: sqlite3.Connection, session: str) -> dict[str, str]:
    """Each watched ticker's latest state in a session BEFORE `session` (the WEAKENING rule looks one session back)."""
    return dict(conn.execute("SELECT l.ticker, l.state FROM watchlist_state_log l JOIN (SELECT ticker, MAX(log_id) m FROM "
                             "watchlist_state_log WHERE session_date<? GROUP BY ticker) x ON x.m=l.log_id", (session,)))


def watch_transitions(conn: sqlite3.Connection, states: dict[str, dict]) -> list[Transition]:
    """Compare each watched ticker's state with its latest stored one; a ticker taken off the list becomes REMOVED."""
    prev_rows = dict(conn.execute("SELECT ticker, state FROM watchlist_state_latest"))
    out = []
    for t in sorted(states):
        prev = prev_rows.get(t)
        prev = None if prev == "REMOVED" else prev
        emit, sev = classify(prev, states[t]["state"], "watchlist")
        out.append(Transition(t, prev, states[t]["state"], emit, sev, {"ticker": t, **states[t]}))
    out += [Transition(t, st, "REMOVED", False, "INFO", {"ticker": t}) for t, st in sorted(prev_rows.items())
            if st != "REMOVED" and t not in states]
    return out


def record_watchlist(conn: sqlite3.Connection, *, run_id: int, session: str, vintage: int, transitions: list[Transition],
                     late: bool = False, synthetic: bool = False, now: dt.datetime, setup_deliver_by: str | None = None) -> int:
    """State rows and events (context 'watchlist') inside the caller's transaction. Returns the number of new events.
    The payload has reasons and no quantity: a watched name is never treated as owned (A-F2-b).
    `setup_deliver_by`: a new setup is not pushed outside after this instant (spec v4 F10.3)."""
    stamp, n = utc_z(now), 0
    for t in transitions:
        conn.execute("INSERT INTO watchlist_state_log(run_id,ticker,session_date,vintage_seq,state,status_json,created_at) "
                     "VALUES(?,?,?,?,?,?,?)", (run_id, t.ticker, session, vintage, t.new, json.dumps(t.status), stamp))
        if t.emit:
            n += _insert_event(conn, event_key("TRANSITION", t.ticker, "watchlist", t.prev, t.new, session, vintage), run_id,
                               "TRANSITION", t.ticker, "watchlist", t.prev, t.new, session, vintage, t.severity, late, synthetic,
                               t.status, stamp, setup_deliver_by if t.new == "ENTRY_SETUP" else None)
    return n


def digest_key(session: str, vintage: int) -> str:
    return event_key("DIGEST", None, "system", None, None, session, vintage)


def record_scan(conn: sqlite3.Connection, *, run_id: int, session: str, vintage: int, transitions: list[Transition],
                digest: dict, operational: list[Operational] = (), late: bool = False, synthetic: bool = False,
                now: dt.datetime, context: str = "holding") -> RecordResult:
    """Insert state rows, events and the digest. The caller owns the transaction. A key that already exists inserts
    nothing (replay of the same session and vintage collides with itself)."""
    stamp, res = utc_z(now), RecordResult(transitions=transitions)
    for t in transitions:
        conn.execute("INSERT INTO holding_state_log(run_id,ticker,session_date,vintage_seq,state,status_json,created_at) "
                     "VALUES(?,?,?,?,?,?,?)", (run_id, t.ticker, session, vintage, t.new, json.dumps(t.status), stamp))
        if t.emit:
            res.events += _insert_event(conn, event_key("TRANSITION", t.ticker, context, t.prev, t.new, session, vintage),
                                        run_id, "TRANSITION", t.ticker, context, t.prev, t.new, session, vintage,
                                        t.severity, late, synthetic, t.status, stamp)
    for ticker in vanished(conn, {t.ticker for t in transitions}):
        conn.execute("INSERT INTO holding_state_log(run_id,ticker,session_date,vintage_seq,state,status_json,created_at) "
                     "VALUES(?,?,?,?,'CLOSED',?,?)", (run_id, ticker, session, vintage, "{}", stamp))
    for op in operational:
        if conn.execute("SELECT 1 FROM alert_event WHERE event_type='OPERATIONAL' AND to_state=? AND session_date=?",
                        (op.code, session)).fetchone():
            continue                                      # once per session, whatever the vintage (ADR-011 item 8)
        res.events += _insert_event(conn, event_key("OPERATIONAL", None, "system", None, op.code, session, vintage), run_id,
                                    "OPERATIONAL", None, "system", None, op.code, session, vintage, op.severity, late,
                                    synthetic, {"code": op.code, "message": op.message}, stamp)
    res.digests = _insert_event(conn, digest_key(session, vintage), run_id, "DIGEST", None, "system", None, None, session,
                                vintage, "INFO", late, synthetic, digest, stamp)
    return res


def _insert_event(conn, key, run_id, etype, ticker, context, frm, to, session, vintage, severity, late, synthetic,
                  payload, stamp, deliver_by=None) -> int:
    cur = conn.execute(
        "INSERT INTO alert_event(event_key,run_id,event_type,ticker,context,from_state,to_state,session_date,vintage_seq,"
        "severity,late,synthetic,payload_json,created_at,deliver_by) "
        "SELECT ?,?,?,?,?,?,?,?,?,?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM alert_event WHERE event_key=?)",
        (key, run_id, etype, ticker, context, frm, to, session, vintage, severity, int(late), int(synthetic),
         json.dumps(payload), stamp, deliver_by, key))
    return cur.rowcount


# ------------------------------------------------------------------------------------------------ delivery
def due(conn: sqlite3.Connection, channel: str, now: dt.datetime) -> list[tuple[str, str | None]]:
    """Events to send now on `channel`: never attempted, crashed mid-attempt (ambiguous: resend), or failed and past
    its not-before time. HIGH first. Synthetic events are only ever offered to the local inbox."""
    rows = conn.execute(
        """SELECT e.event_key, e.deliver_by FROM alert_event e
           LEFT JOIN alert_delivery_state s ON s.event_key=e.event_key AND s.channel=?
           WHERE (e.synthetic=0 OR ?='inbox')
             AND (?='inbox' OR e.created_at >= COALESCE((SELECT MAX(restored_at) FROM restore_epoch), ''))
             AND (s.status IS NULL OR s.status='started' OR (s.status='failed' AND s.retry_after<=?))
           ORDER BY CASE e.severity WHEN 'HIGH' THEN 0 WHEN 'MEDIUM' THEN 1 ELSE 2 END, e.event_id""",
        (channel, channel, channel, utc_z(now))).fetchall()
    return [(r[0], r[1]) for r in rows]


@dataclass
class DeliveryResult:
    sent: int = 0
    failed: int = 0
    abandoned: int = 0


def deliver(conn: sqlite3.Connection, channel: str, transport: Transport, now: dt.datetime, *,
            max_attempts: int = MAX_ATTEMPTS, backoff=BACKOFF) -> DeliveryResult:
    """Send due events. A write-ahead `started` row precedes every send; `sent` records the transport acknowledgement."""
    res = DeliveryResult()
    for key, deliver_by in due(conn, channel, now):
        last = conn.execute("SELECT MAX(attempt) FROM alert_delivery WHERE event_key=? AND channel=?", (key, channel)).fetchone()[0] or 0
        attempt = last + 1
        if channel != "inbox" and deliver_by and utc_z(now) > deliver_by:   # a stale setup is not pushed, but stays in the inbox
            _rec(conn, key, channel, attempt, "abandoned", now, failure="EXPIRED_BEFORE_DELIVERY")
            res.abandoned += 1
            continue
        if attempt > max_attempts:
            _rec(conn, key, channel, last, "abandoned", now, failure="MAX_ATTEMPTS")
            res.abandoned += 1
            continue
        _rec(conn, key, channel, attempt, "started", now)
        try:
            payload = conn.execute("SELECT payload_json FROM alert_event WHERE event_key=?", (key,)).fetchone()[0]
            msg_id = transport.send(key, payload)
        except TransportError as exc:
            wait = backoff[min(attempt - 1, len(backoff) - 1)]
            _rec(conn, key, channel, attempt, "failed", now, failure=str(exc)[:80], retry_after=utc_z(now + wait))
            res.failed += 1
            continue
        _rec(conn, key, channel, attempt, "sent", now, msg_id=msg_id)
        res.sent += 1
    return res


def _rec(conn, key, channel, attempt, status, now, failure=None, retry_after=None, msg_id=None) -> None:
    conn.execute("INSERT INTO alert_delivery(event_key,channel,attempt,status,at,failure_code,retry_after,transport_msg_id) "
                 "VALUES(?,?,?,?,?,?,?,?)", (key, channel, attempt, status, utc_z(now), failure, retry_after, msg_id))
