"""R11 throwaway prototype: transactional outbox for alerts on top of the R05 schema.

Stdlib only, in-memory SQLite, synthetic data, a FAKE transport. Sends nothing real.
Run:  python -I research/notes/R11_evidence/outbox_proto.py
Not application code (research rule 3); it only checks that the proposed design holds.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

# ---------------------------------------------------------------- schema (R05 + R11 additions)
SCHEMA = """
CREATE TABLE alert_event(
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_key TEXT NOT NULL UNIQUE,
  run_id INTEGER NOT NULL,
  event_type TEXT NOT NULL,            -- R11: TRANSITION | DIGEST | OPERATIONAL
  security_id INTEGER,                 -- R11: NULL for DIGEST / OPERATIONAL
  context TEXT NOT NULL,               -- holding | watchlist | discovery | system
  from_state TEXT, to_state TEXT,      -- R11: the transition, queryable without parsing payload
  session_date TEXT NOT NULL,          -- R11: exchange session, never wall clock
  vintage_seq INTEGER NOT NULL,        -- R11: data vintage of the run that produced it
  severity TEXT NOT NULL CHECK(severity IN ('HIGH','MEDIUM','INFO')),
  late INTEGER NOT NULL DEFAULT 0,
  synthetic INTEGER NOT NULL DEFAULT 0,
  deliver_by TEXT,                     -- R11: after this, a non-holding event is not sent externally
  payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TRIGGER ae_no_update BEFORE UPDATE ON alert_event BEGIN SELECT RAISE(ABORT,'alert_event immutable'); END;
CREATE TRIGGER ae_no_delete BEFORE DELETE ON alert_event BEGIN SELECT RAISE(ABORT,'alert_event immutable'); END;

-- R05 had (event_key, channel, attempt) -> status in sent/failed/abandoned.
-- R11 adds a write-ahead 'started' row, retry_after and the transport's message id.
CREATE TABLE alert_delivery(
  event_key TEXT NOT NULL REFERENCES alert_event(event_key),
  channel TEXT NOT NULL,
  attempt INTEGER NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('started','sent','failed','abandoned')),
  at TEXT NOT NULL,
  failure_code TEXT,
  retry_after TEXT,
  transport_msg_id TEXT,
  PRIMARY KEY(event_key, channel, attempt, status)) WITHOUT ROWID;
CREATE TRIGGER ad_no_update BEFORE UPDATE ON alert_delivery BEGIN SELECT RAISE(ABORT,'alert_delivery append-only'); END;
CREATE TRIGGER ad_no_delete BEFORE DELETE ON alert_delivery BEGIN SELECT RAISE(ABORT,'alert_delivery append-only'); END;
-- structural guard: a synthetic event can only ever go to the local inbox
CREATE TRIGGER ad_no_synthetic_external BEFORE INSERT ON alert_delivery
  WHEN NEW.channel <> 'inbox' AND (SELECT synthetic FROM alert_event WHERE event_key = NEW.event_key) = 1
  BEGIN SELECT RAISE(ABORT,'synthetic event cannot use an external channel'); END;

-- stand-in for the R05 plan table: latest state per (security, context)
CREATE TABLE plan_state(security_id INTEGER, context TEXT, state TEXT, session_date TEXT, vintage_seq INTEGER,
  PRIMARY KEY(security_id, context));

-- latest attempt per (event, channel): the delivery state is DERIVED, never UPDATEd
CREATE VIEW alert_delivery_state AS
SELECT event_key, channel, attempt, status, retry_after, at
FROM (SELECT d.*, ROW_NUMBER() OVER (PARTITION BY event_key, channel
        ORDER BY attempt DESC, CASE status WHEN 'sent' THEN 4 WHEN 'abandoned' THEN 3
                                           WHEN 'failed' THEN 2 ELSE 1 END DESC) rn
      FROM alert_delivery d) WHERE rn = 1;
"""

# ---------------------------------------------------------------- transition table (Q2)
HOLD_ALARM = {"EXIT_REVIEW", "TAKE_PROFIT_REVIEW", "INVALIDATED"}


def classify(prev: str | None, new: str, context: str) -> tuple[bool, str]:
    """Return (emit_event, severity). Digest repeats state regardless; this is only the event rule."""
    if prev == new:
        return False, "INFO"
    if context == "holding":
        if new in HOLD_ALARM:
            return True, "HIGH"                       # never suppressed (handoff 10.1)
        if new == "INSUFFICIENT_DATA":
            return True, "MEDIUM"                     # cannot evaluate a real holding
        return False, "INFO"                          # recovery / de-escalation: digest only
    # watchlist / discovery: ownership is not assumed
    if new == "ENTRY_SETUP":
        return True, "MEDIUM"
    if new == "WEAKENING" and prev == "ENTRY_SETUP":
        return True, "MEDIUM"                         # the user may have prepared an order
    if new in ("INVALIDATED", "EXPIRED") and prev == "ENTRY_SETUP":
        return True, "INFO"
    return False, "INFO"                              # WAIT, INSUFFICIENT_DATA etc.: digest footer only


def event_key(kind: str, sec: int | None, context: str, frm: str | None, to: str | None,
              session: str, vintage: int) -> str:
    # No wall-clock time anywhere in the key (spec trap).
    return "|".join([kind, str(sec if sec is not None else "-"), context, f"{frm or 'NONE'}>{to or '-'}",
                     session, f"v{vintage}"])


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Outbox:
    def __init__(self, now: datetime, max_attempts: int = 5, new_setup_cap: int = 3):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(SCHEMA)
        self.now = now
        self.max_attempts = max_attempts
        self.new_setup_cap = new_setup_cap
        self.backoff = [timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2), timedelta(hours=6)]

    # ---- generation: runs inside the analysis run's transaction, never in the delivery loop
    def record_run(self, run_id, session, vintage, plans, late=False, synthetic=False, deliver_by=None):
        """plans: list of (security_id, context, new_state). Emits events only on transitions."""
        emitted_setups = 0
        with self.db:
            for sec, ctx, new in plans:
                row = self.db.execute("SELECT state FROM plan_state WHERE security_id=? AND context=?",
                                      (sec, ctx)).fetchone()
                prev = row[0] if row else None
                emit, sev = classify(prev, new, ctx)
                if emit and new == "ENTRY_SETUP":
                    emitted_setups += 1
                    if emitted_setups > self.new_setup_cap:      # alert-fatigue cap: rest go to digest only
                        emit = False
                if emit:
                    key = event_key("TRANSITION", sec, ctx, prev, new, session, vintage)
                    self._insert_event(key, run_id, "TRANSITION", sec, ctx, prev, new, session, vintage,
                                       sev, late, synthetic, {"sec": sec},
                                       deliver_by=None if ctx == "holding" else deliver_by)
                self.db.execute("INSERT INTO plan_state VALUES(?,?,?,?,?) ON CONFLICT(security_id,context) "
                                "DO UPDATE SET state=excluded.state, session_date=excluded.session_date, "
                                "vintage_seq=excluded.vintage_seq", (sec, ctx, new, session, vintage))
            # the digest is one event per (session, vintage) even when nothing qualifies (A25)
            n_setups = sum(1 for _, c, s in plans if s == "ENTRY_SETUP" and c != "holding")
            self._insert_event(event_key("DIGEST", None, "system", None, None, session, vintage), run_id,
                               "DIGEST", None, "system", None, None, session, vintage, "INFO", late, synthetic,
                               {"setups": n_setups, "text": "No eligible opportunities today." if not n_setups else ""})

    def _insert_event(self, key, run_id, etype, sec, ctx, frm, to, session, vintage, sev, late, synth, payload,
                      deliver_by=None):
        self.db.execute(
            "INSERT INTO alert_event(event_key,run_id,event_type,security_id,context,from_state,to_state,"
            "session_date,vintage_seq,severity,late,synthetic,deliver_by,payload_json,created_at) "
            "SELECT ?,?,?,?,?,?,?,?,?,?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM alert_event WHERE event_key=?)",
            (key, run_id, etype, sec, ctx, frm, to, session, vintage, sev, int(late), int(synth),
             deliver_by, str(payload), iso(self.now), key))

    # ---- delivery: separate loop, write-ahead 'started', bounded retries
    def due(self, channel):
        q = """SELECT e.event_key, e.deliver_by FROM alert_event e
               LEFT JOIN alert_delivery_state s ON s.event_key=e.event_key AND s.channel=?
               WHERE e.synthetic=0 AND (s.status IS NULL
                     OR (s.status='started')                       -- crash recovery: ambiguous, resend
                     OR (s.status='failed' AND s.retry_after<=?))
               ORDER BY CASE e.severity WHEN 'HIGH' THEN 0 WHEN 'MEDIUM' THEN 1 ELSE 2 END, e.event_id"""
        return [(r[0], r[1]) for r in self.db.execute(q, (channel, iso(self.now)))]

    def deliver(self, channel, transport, crash_after_send_for=None):
        for key, deliver_by in self.due(channel):
            last = self.db.execute("SELECT MAX(attempt) FROM alert_delivery WHERE event_key=? AND channel=?",
                                   (key, channel)).fetchone()[0] or 0
            attempt = last + 1
            if deliver_by and iso(self.now) > deliver_by:       # stale setup: not sent, still in the inbox
                self._rec(key, channel, attempt, "abandoned", failure="EXPIRED_BEFORE_DELIVERY")
                continue
            if attempt > self.max_attempts:
                self._rec(key, channel, last, "abandoned", failure="MAX_ATTEMPTS")
                continue
            self._rec(key, channel, attempt, "started")              # write-ahead intent
            try:
                msg_id = transport.send(idempotency_token=key, text=key)
            except TransportError as exc:
                back = self.backoff[min(attempt - 1, len(self.backoff) - 1)]
                self._rec(key, channel, attempt, "failed", failure=str(exc), retry_after=iso(self.now + back))
                continue
            if crash_after_send_for == key:                          # simulate power loss before the ack is stored
                raise SimulatedCrash(key)
            self._rec(key, channel, attempt, "sent", msg_id=msg_id)  # delivered_at = transport ack only

    def _rec(self, key, channel, attempt, status, failure=None, retry_after=None, msg_id=None):
        with self.db:
            self.db.execute("INSERT INTO alert_delivery VALUES(?,?,?,?,?,?,?,?)",
                            (key, channel, attempt, status, iso(self.now), failure, retry_after, msg_id))


class TransportError(Exception):
    pass


class SimulatedCrash(Exception):
    pass


class FakeTransport:
    """Records what the *recipient* would see. dedupe=True models a channel that honours an idempotency token."""
    def __init__(self, dedupe: bool, fail_times: int = 0):
        self.dedupe, self.fail_times, self.seen, self.tokens, self.calls = dedupe, fail_times, [], set(), 0

    def send(self, idempotency_token, text):
        self.calls += 1
        if self.fail_times:
            self.fail_times -= 1
            raise TransportError("HTTP_503")
        if self.dedupe and idempotency_token in self.tokens:
            return f"m-{idempotency_token}"
        self.tokens.add(idempotency_token)
        self.seen.append(text)
        return f"m-{idempotency_token}"


# ---------------------------------------------------------------- checks
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        raise SystemExit(1)


def count(ob, where="1=1", args=()):
    return ob.db.execute(f"SELECT COUNT(*) FROM alert_event WHERE {where}", args).fetchone()[0]


def main():
    t0 = datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc)
    plans1 = [(1, "watchlist", "WAIT"), (2, "watchlist", "ENTRY_SETUP"), (3, "holding", "EXIT_REVIEW")]

    # A03: replaying the same session and vintage adds nothing
    ob = Outbox(t0)
    ob.record_run(1, "2026-12-11", 0, plans1)
    n1 = count(ob)
    ob.record_run(2, "2026-12-11", 0, plans1)
    check("A03 replay of same session/vintage adds no events", count(ob) == n1 == 3)  # 2 transitions + 1 digest

    # same state on the next session: no new TRANSITION, only a new digest
    ob.record_run(3, "2026-12-14", 0, plans1)
    check("same state next session: digest only (holding warning stays in banner/digest, not re-alerted)",
          count(ob, "event_type='TRANSITION'") == 2 and count(ob, "event_type='DIGEST'") == 2)

    # late corrections inside ONE session: WAIT->ENTRY_SETUP (v0), ->WAIT (v1, digest only), ->ENTRY_SETUP (v2).
    # Without the vintage in the key, the second WAIT>ENTRY_SETUP would collide with the first and be swallowed.
    obf = Outbox(t0)
    obf.record_run(1, "2026-12-14", 0, [(2, "watchlist", "WAIT")])
    obf.record_run(2, "2026-12-14", 0, [(2, "watchlist", "ENTRY_SETUP")])
    obf.record_run(3, "2026-12-14", 1, [(2, "watchlist", "WAIT")])
    obf.record_run(4, "2026-12-14", 2, [(2, "watchlist", "ENTRY_SETUP")])
    check("flip-flop within one session on new vintages yields a second event (vintage is in the key)",
          count(obf, "event_type='TRANSITION' AND to_state='ENTRY_SETUP'") == 2)

    # A25: empty scan is a valid result
    ob2 = Outbox(t0)
    ob2.record_run(1, "2026-12-11", 0, [(1, "watchlist", "WAIT")])
    check("A25 empty scan: digest event says no candidates, no transition events",
          count(ob2, "event_type='TRANSITION'") == 0 and "No eligible" in ob2.db.execute(
              "SELECT payload_json FROM alert_event WHERE event_type='DIGEST'").fetchone()[0])

    # alert-fatigue cap on new setups
    ob3 = Outbox(t0, new_setup_cap=3)
    ob3.record_run(1, "2026-12-11", 0, [(i, "discovery", "ENTRY_SETUP") for i in range(10, 20)])
    check("fatigue cap: at most 3 new-setup events, the rest only in the digest",
          count(ob3, "event_type='TRANSITION'") == 3)

    # A22: transient failures, bounded retries, original event never lost
    ob4 = Outbox(t0, max_attempts=3)
    ob4.record_run(1, "2026-12-11", 0, [(3, "holding", "EXIT_REVIEW")])
    tr = FakeTransport(dedupe=True, fail_times=99)
    for step in range(6):
        ob4.now = t0 + timedelta(hours=8 * step)
        ob4.deliver("telegram", tr)
    states = [r[0] for r in ob4.db.execute("SELECT status FROM alert_delivery_state WHERE channel='telegram'")]
    check("A22 retries stop at the cap and end in 'abandoned'; the event row is intact",
          set(states) == {"abandoned"} and count(ob4) == 2 and tr.calls == 6)  # 2 events x 3 attempts

    # A22: crash after send, before the ack is stored -> resend with the same token
    dd, nd = FakeTransport(dedupe=True), FakeTransport(dedupe=False)
    for tp in (dd, nd):
        o = Outbox(t0)
        o.record_run(1, "2026-12-11", 0, [(3, "holding", "EXIT_REVIEW")])
        key = o.db.execute("SELECT event_key FROM alert_event WHERE event_type='TRANSITION'").fetchone()[0]
        try:
            o.deliver("x", tp, crash_after_send_for=key)
        except SimulatedCrash:
            pass
        o.now = t0 + timedelta(minutes=10)
        o.deliver("x", tp)
        check("crash recovery reaches 'sent' for every event", all(
            r[0] == "sent" for r in o.db.execute("SELECT status FROM alert_delivery_state")))
    check("exactly-once EFFECT only when the channel dedupes by token (else at-least-once: 2 copies)",
          dd.seen.count(key) == 1 and nd.seen.count(key) == 2)

    # synthetic events: structurally blocked from external channels, fine for the inbox
    ob6 = Outbox(t0)
    ob6.record_run(1, "2026-12-11", 0, [(2, "watchlist", "ENTRY_SETUP")], synthetic=True)
    check("synthetic events are never 'due' for an external channel",
          ob6.due("telegram") == [])
    skey = ob6.db.execute("SELECT event_key FROM alert_event WHERE event_type='TRANSITION'").fetchone()[0]
    blocked = False
    try:
        ob6.db.execute("INSERT INTO alert_delivery VALUES(?,?,?,?,?,?,?,?)",
                       (skey, "telegram", 1, "started", iso(t0), None, None, None))
    except sqlite3.DatabaseError:
        blocked = True
    check("trigger blocks a synthetic event even if the dispatcher has a bug", blocked)

    # A27: catch-up run: created_at is real time, flagged late, delivered only on transport ack
    ob7 = Outbox(t0 + timedelta(days=3))       # machine slept 3 days
    ob7.record_run(1, "2026-12-11", 0, [(3, "holding", "EXIT_REVIEW")], late=True)
    created, late = ob7.db.execute("SELECT created_at, late FROM alert_event WHERE event_type='TRANSITION'").fetchone()
    check("A27 catch-up event: created_at is the real time, late=1 (no backdating)",
          created.startswith("2026-12-17") and late == 1)
    check("A27 nothing is 'delivered' until a transport ack row exists",
          ob7.db.execute("SELECT COUNT(*) FROM alert_delivery WHERE status='sent'").fetchone()[0] == 0)

    # severity/ordering: HIGH first
    ob8 = Outbox(t0)
    ob8.record_run(1, "2026-12-11", 0, [(2, "watchlist", "ENTRY_SETUP"), (3, "holding", "EXIT_REVIEW")])
    first = ob8.due("telegram")[0][0]
    check("holding warning is dispatched before new setups and the digest", "|3|holding|" in first)

    # stale-setup rule: a setup is not pushed after the next open; a holding warning always is (labelled late)
    ob9 = Outbox(datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc))
    ob9.record_run(1, "2026-12-11", 0, [(2, "watchlist", "ENTRY_SETUP"), (3, "holding", "EXIT_REVIEW")],
                   late=True, deliver_by="2026-12-14T02:00:00Z")
    tr9 = FakeTransport(dedupe=True)
    ob9.deliver("telegram", tr9)
    st = dict(ob9.db.execute("SELECT e.context, s.status FROM alert_event e JOIN alert_delivery_state s "
                             "USING(event_key) WHERE e.event_type='TRANSITION'").fetchall())
    check("stale setup is abandoned (EXPIRED_BEFORE_DELIVERY); the late holding warning is still sent",
          st == {"watchlist": "abandoned", "holding": "sent"})

    print("ALL OK")


if __name__ == "__main__":
    main()
