"""Tests for the S3 alerts slice: transition rules, insert-only outbox, delivery loop, digest, inbox, the analysis run.

Synthetic data only: no network, no vnstock, no real data.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_alerts -v
"""
import datetime as dt
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_holdings import series  # noqa: E402

from ai_stock_scanner.alerts import digest as dg  # noqa: E402
from ai_stock_scanner.alerts import outbox as ob  # noqa: E402
from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.alerts.inbox import list_inbox, render_item  # noqa: E402
from ai_stock_scanner.alerts.transitions import classify, event_key  # noqa: E402
from ai_stock_scanner.config import Settings  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.ingest.sessions import VN_TZ  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database, utc_z  # noqa: E402
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, SCANNER_MIGRATIONS  # noqa: E402

D = dt.date
UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 14, 9, 0, tzinfo=UTC)


def at(y, m, d, hh=16, mm=0):
    return dt.datetime(y, m, d, hh, mm, tzinfo=VN_TZ)


def status(ticker, state, **kw):
    s = dict(ticker=ticker, state=state, severity="HIGH", reasons=[f"{state} reason"], flags=[], quantity=100, avg_cost_vnd=100000.0,
             mark_vnd=94000, mark_date="2026-11-06", unrealised_pnl_vnd=-600000, unrealised_pct=-6.0, fees_complete=True,
             stop_vnd=95000, distance_to_stop_pct=-1.1, sessions_held=2, time_exit_open="2026-11-19", sellable_next_open=0,
             ledger_sellable=0, next_eligible_open="2026-11-10", next_open="2026-11-09", rules=[])
    s.update(kw)
    return s


def tr(ticker, prev, new, emit=None, sev=None, **kw):
    e, sv = classify(prev, new, "holding")
    return ob.Transition(ticker, prev, new, e if emit is None else emit, sv if sev is None else sev, status(ticker, new, **kw))


class TestTransitionRules(unittest.TestCase):
    def test_holding_rules(self):
        for new in ("EXIT_REVIEW", "TAKE_PROFIT_REVIEW", "INVALIDATED"):
            for prev in (None, "HOLD", "INSUFFICIENT_DATA", "EXIT_REVIEW" if new != "EXIT_REVIEW" else "INVALIDATED"):
                self.assertEqual(classify(prev, new, "holding"), (True, "HIGH"), (prev, new))
        self.assertEqual(classify("HOLD", "INSUFFICIENT_DATA", "holding"), (True, "MEDIUM"))
        self.assertEqual(classify("INVALIDATED", "HOLD", "holding"), (False, "INFO"))          # recovery: digest only
        self.assertEqual(classify(None, "HOLD", "holding"), (False, "INFO"))
        self.assertEqual(classify("INVALIDATED", "INVALIDATED", "holding"), (False, "INFO"))   # same state: nothing

    def test_watchlist_rules_for_the_next_slice(self):
        self.assertEqual(classify(None, "ENTRY_SETUP", "watchlist"), (True, "MEDIUM"))
        self.assertEqual(classify("ENTRY_SETUP", "WEAKENING", "watchlist"), (True, "MEDIUM"))
        self.assertEqual(classify("ENTRY_SETUP", "EXPIRED", "watchlist"), (True, "INFO"))
        self.assertEqual(classify("ENTRY_SETUP", "WAIT", "watchlist"), (False, "INFO"))        # digest only (open product question)

    def test_event_key_has_no_clock_and_carries_the_vintage(self):
        k = event_key("TRANSITION", "FPT", "holding", "HOLD", "INVALIDATED", "2026-11-06", 3)
        self.assertEqual(k, "TRANSITION|FPT|holding|HOLD>INVALIDATED|2026-11-06|v3")
        self.assertNotEqual(k, event_key("TRANSITION", "FPT", "holding", "HOLD", "INVALIDATED", "2026-11-06", 4))


class DbCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.db = init_database(Path(self.tmp.name) / "s.sqlite", SCANNER_MIGRATIONS, db_kind="scanner", data_mode="fixture")
        self.addCleanup(lambda: self.db.close())
        self.run_no = 0

    def new_run(self, session="2026-11-06", vintage=0):
        self.db.execute("INSERT INTO analysis_run(kind,session_date,trigger,status,started_at,vintage_seq) VALUES('scan',?,"
                        "'manual','failed',?,?)", (session, utc_z(NOW), vintage))
        return self.db.execute("SELECT max(run_id) FROM analysis_run").fetchone()[0]

    def record(self, transitions, session="2026-11-06", vintage=0, late=False, synthetic=False, now=NOW, operational=()):
        run = self.new_run(session, vintage)
        self.db.execute("BEGIN")
        dig = dg.build_digest(session=session, transitions=transitions, freshness=None, late=late, synthetic=synthetic)
        res = ob.record_scan(self.db, run_id=run, session=session, vintage=vintage, transitions=transitions, digest=dig,
                             operational=list(operational), late=late, synthetic=synthetic, now=now)
        self.db.execute("COMMIT")
        return res

    def n(self, where="1=1", args=()):
        return self.db.execute(f"SELECT COUNT(*) FROM alert_event WHERE {where}", args).fetchone()[0]


class TestOutboxCreation(DbCase):
    def test_a03_replay_of_the_same_session_and_vintage_adds_nothing(self):
        t = [tr("AAA", "HOLD", "INVALIDATED")]
        self.record(t)
        self.assertEqual(self.n(), 2)                                          # one transition + one digest
        again = self.record(t)                                                 # same keys, another run id
        self.assertEqual((again.events, again.digests, self.n()), (0, 0, 2))

    def test_transitions_are_planned_from_the_stored_latest_state(self):
        first = ob.plan_transitions(self.db, [status("AAA", "INVALIDATED")])
        self.assertTrue(first[0].emit)
        self.record(first)
        second = ob.plan_transitions(self.db, [status("AAA", "INVALIDATED")])
        self.assertFalse(second[0].emit)                                       # already in that state
        self.record(second, session="2026-11-09")
        self.assertEqual(self.n("event_type='TRANSITION'"), 1)                 # still one alert...
        self.assertEqual(self.n("event_type='DIGEST'"), 2)                     # ...but the digest repeats the state

    def test_flip_flop_inside_one_session_is_not_swallowed(self):
        """HOLD -> INVALIDATED (v1) -> HOLD (v2) -> INVALIDATED (v3) in one session: two alerts, because the vintage is in the key."""
        self.record(ob.plan_transitions(self.db, [status("AAA", "HOLD")]), vintage=0)
        for vintage, state in ((1, "INVALIDATED"), (2, "HOLD"), (3, "INVALIDATED")):
            self.record(ob.plan_transitions(self.db, [status("AAA", state)]), vintage=vintage)
        self.assertEqual(self.n("event_type='TRANSITION' AND to_state='INVALIDATED'"), 2)

    def test_a25_a_day_with_no_positions_still_produces_a_digest(self):
        res = self.record([])
        self.assertEqual((res.events, res.digests, self.n("event_type='TRANSITION'")), (0, 1, 0))
        text = json.loads(self.db.execute("SELECT payload_json FROM alert_event WHERE event_type='DIGEST'").fetchone()[0])["text"]
        self.assertIn("No open positions recorded", text)

    def test_a_closed_position_does_not_leave_a_stale_alarm_behind(self):
        self.record(ob.plan_transitions(self.db, [status("AAA", "INVALIDATED")]), session="2026-11-06")
        self.record(ob.plan_transitions(self.db, []), session="2026-11-09")        # sold: nothing held
        self.assertEqual(self.db.execute("SELECT state FROM holding_state_latest WHERE ticker='AAA'").fetchone()[0], "CLOSED")
        rebuy = ob.plan_transitions(self.db, [status("AAA", "INVALIDATED")])
        self.assertTrue(rebuy[0].emit)                                         # not suppressed by the old alarm
        self.assertIsNone(rebuy[0].prev)

    def test_rebought_name_is_shown_as_new_not_as_closed(self):
        self.record(ob.plan_transitions(self.db, [status("AAA", "HOLD")]), session="2026-11-06")
        self.record(ob.plan_transitions(self.db, []), session="2026-11-09")
        rebuy = ob.plan_transitions(self.db, [status("AAA", "HOLD")])
        self.assertIsNone(rebuy[0].prev)
        text = dg.build_digest(session="2026-11-10", transitions=rebuy, freshness=None, late=False)["text"]
        self.assertNotIn("CLOSED", text)

    def test_synthetic_flag_and_late_flag_are_stored_and_labelled(self):
        self.record([tr("AAA", None, "INVALIDATED")], late=True, synthetic=True)
        self.assertEqual(self.n("late=1 AND synthetic=1"), 2)
        text = json.loads(self.db.execute("SELECT payload_json FROM alert_event WHERE event_type='DIGEST'").fetchone()[0])["text"]
        self.assertTrue(text.startswith("[DEMO / SYNTHETIC DATA"))
        self.assertIn("LATE", text)

    def test_event_and_state_rows_are_append_only(self):
        self.record([tr("AAA", None, "INVALIDATED")])
        for sql in ("UPDATE holding_state_log SET state='HOLD'", "DELETE FROM holding_state_log",
                    "UPDATE alert_event SET severity='INFO'", "DELETE FROM alert_event"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.db.execute(sql)

    def test_operational_event_is_created_once_per_session_and_vintage(self):
        op = [ob.Operational("VNSTOCK_AUTH_REQUIRED", "MEDIUM", "needs you")]
        self.record([], operational=op)
        self.record([], operational=op)
        self.assertEqual(self.n("event_type='OPERATIONAL'"), 1)


class FakeTransport:
    def __init__(self, dedupe=False, fail_times=0, crash_on_first=False):
        self.dedupe, self.fail_times, self.crash_on_first = dedupe, fail_times, crash_on_first
        self.seen, self.tokens, self.calls = [], set(), 0

    def send(self, idempotency_token, text):
        self.calls += 1
        if self.fail_times:
            self.fail_times -= 1
            raise ob.TransportError("HTTP_503")
        if not (self.dedupe and idempotency_token in self.tokens):
            self.seen.append(idempotency_token)
        self.tokens.add(idempotency_token)
        if self.crash_on_first:
            self.crash_on_first = False
            raise RuntimeError("power loss after the recipient got it, before the acknowledgement was stored")
        return f"m-{self.calls}"


class TestDelivery(DbCase):
    def rows(self, key=None):
        q = "SELECT attempt,status,failure_code,retry_after FROM alert_delivery" + (" WHERE event_key=?" if key else "") + " ORDER BY attempt, CASE status WHEN 'started' THEN 0 ELSE 1 END"
        return self.db.execute(q, (key,) if key else ()).fetchall()

    def one_event(self):
        self.record([tr("AAA", "HOLD", "INVALIDATED")])
        return self.db.execute("SELECT event_key FROM alert_event WHERE event_type='TRANSITION'").fetchone()[0]

    def test_write_ahead_rows_and_high_first(self):
        self.record([tr("AAA", "HOLD", "TAKE_PROFIT_REVIEW"), tr("BBB", "HOLD", "INSUFFICIENT_DATA"), tr("CCC", "HOLD", "INVALIDATED")])
        order = [k for k, _ in ob.due(self.db, "inbox", NOW)]
        severities = [self.db.execute("SELECT severity FROM alert_event WHERE event_key=?", (k,)).fetchone()[0] for k in order]
        self.assertEqual(severities, ["HIGH", "HIGH", "MEDIUM", "INFO"])
        ob.deliver(self.db, "inbox", FakeTransport(), NOW)
        key = order[0]
        self.assertEqual([r[1] for r in self.rows(key)], ["started", "sent"])        # intent first, acknowledgement second
        self.assertEqual(ob.due(self.db, "inbox", NOW), [])

    def test_a22_retry_has_not_before_times_and_a_cap_then_abandons(self):
        key = self.one_event()
        t = FakeTransport(fail_times=99)
        clock = NOW
        waits = []
        for attempt in range(1, 6):
            self.assertEqual(len(ob.due(self.db, "email", clock)), 2)                      # the alert and the digest both retry
            ob.deliver(self.db, "email", t, clock)
            fail = [r for r in self.rows(key) if r[1] == "failed"][-1]
            waits.append(dt.datetime.strptime(fail[3], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC) - clock)
            self.assertEqual(ob.due(self.db, "email", clock), [])                    # not before the retry time
            clock = dt.datetime.strptime(fail[3], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        self.assertEqual(waits, [dt.timedelta(minutes=5), dt.timedelta(minutes=30), dt.timedelta(hours=2),
                                 dt.timedelta(hours=6), dt.timedelta(hours=6)])
        calls = t.calls
        res = ob.deliver(self.db, "email", t, clock)
        self.assertEqual(t.calls, calls)                                             # a 6th attempt is never made
        self.assertGreaterEqual(res.abandoned, 1)
        self.assertEqual(self.db.execute("SELECT status FROM alert_delivery_state WHERE event_key=?", (key,)).fetchone()[0], "abandoned")
        self.assertEqual(ob.due(self.db, "email", clock + dt.timedelta(days=3)), [])

    def test_failed_then_recovered_sends_once(self):
        key = self.one_event()
        t = FakeTransport(dedupe=True, fail_times=1)
        ob.deliver(self.db, "email", t, NOW)
        ob.deliver(self.db, "email", t, NOW + dt.timedelta(minutes=6))
        self.assertEqual(t.seen.count(key), 1)
        self.assertEqual(self.db.execute("SELECT status FROM alert_delivery_state WHERE event_key=?", (key,)).fetchone()[0], "sent")

    def test_crash_between_send_and_ack_resends_with_the_same_token(self):
        key = self.one_event()
        for dedupe, expected in ((True, 1), (False, 2)):
            self.db.execute("DROP TRIGGER ad_no_delete")
            self.db.execute("DELETE FROM alert_delivery")                           # fresh delivery history for this variant
            t = FakeTransport(dedupe=dedupe, crash_on_first=True)
            with self.assertRaises(RuntimeError):
                ob.deliver(self.db, "email", t, NOW)
            self.assertEqual(self.rows(key)[-1][1], "started")                     # intent recorded, outcome unknown
            ob.deliver(self.db, "email", t, NOW)
            self.assertEqual(t.seen.count(key), expected, f"dedupe={dedupe}")      # at-least-once; exactly-once only with a token
            self.db.execute("CREATE TRIGGER ad_no_delete BEFORE DELETE ON alert_delivery BEGIN SELECT RAISE(ABORT,'alert_delivery append-only'); END")

    def test_synthetic_events_are_offered_to_the_inbox_only(self):
        self.record([tr("AAA", "HOLD", "INVALIDATED")], synthetic=True)
        self.assertEqual(len(ob.due(self.db, "inbox", NOW)), 2)
        self.assertEqual(ob.due(self.db, "email", NOW), [])
        key = self.db.execute("SELECT event_key FROM alert_event WHERE event_type='TRANSITION'").fetchone()[0]
        with self.assertRaises(sqlite3.DatabaseError):                              # and the database refuses it regardless
            ob._rec(self.db, key, "email", 1, "started", NOW)

    def test_a_stale_setup_is_not_pushed_but_a_holding_warning_is(self):
        run = self.new_run()
        for key, ctx, by in (("WL1", "watchlist", "2026-12-14T08:00:00Z"), ("HOLD1", "holding", None)):
            self.db.execute("INSERT INTO alert_event(event_key,run_id,event_type,ticker,context,session_date,vintage_seq,severity,"
                            "deliver_by,payload_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                            (key, run, "TRANSITION", "X", ctx, "2026-12-11", 0, "MEDIUM" if ctx == "watchlist" else "HIGH", by, "{}", utc_z(NOW)))
        t = FakeTransport()
        ob.deliver(self.db, "email", t, NOW)
        self.assertEqual(t.seen, ["HOLD1"])
        self.assertEqual(self.rows("WL1")[-1][:3], (1, "abandoned", "EXPIRED_BEFORE_DELIVERY"))


class TestLateness(unittest.TestCase):
    def test_late_means_the_next_open_has_passed(self):
        fri = "2026-12-11"
        self.assertFalse(rn.is_late(at(2026, 12, 12, 10), fri))                    # Saturday
        self.assertFalse(rn.is_late(at(2026, 12, 14, 8, 59), fri))                 # Monday before the open
        self.assertTrue(rn.is_late(at(2026, 12, 14, 9, 0), fri))
        self.assertFalse(rn.is_late(at(2026, 12, 14, 12), fri, {D(2026, 12, 14)}))  # Monday closed: next session is Tuesday
        self.assertTrue(rn.is_late(at(2026, 12, 15, 9, 1), fri, {D(2026, 12, 14)}))


class RunCase(unittest.TestCase):
    NOW = at(2026, 11, 6, 16)          # Friday after the close: the session is 2026-11-06

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.s = Settings(data_dir=Path(self.tmp.name))
        crawl = sqlite3.connect(self.s.crawl_db)
        crawl.executescript(
            "CREATE TABLE symbols(symbol TEXT PRIMARY KEY, exchange TEXT, organ_name TEXT, icb_code_lv2 TEXT, in_vn100 INTEGER, tier INTEGER, snapshot_at TEXT);"
            "CREATE TABLE daily_bars(symbol TEXT, d TEXT, batch TEXT, open REAL, high REAL, low REAL, close REAL, volume INTEGER,"
            " source TEXT, retrieved_at TEXT, PRIMARY KEY(symbol,d,batch)) WITHOUT ROWID;"
            "INSERT INTO symbols(symbol,exchange,tier) VALUES('AAA','HOSE',2),('BBB','HOSE',2);")
        for sym in ("AAA", "BBB", "VNINDEX"):
            for b in series(D(2026, 11, 6), [100.0] * 19 + [94.0 if sym == "AAA" else 101.0]):
                crawl.execute("INSERT INTO daily_bars VALUES(?,?,?,?,?,?,?,?,?,?)", (sym, b.d.isoformat(), "b", b.open, b.high, b.low, b.close, 1000, "t", "x"))
        crawl.commit()
        crawl.close()
        self.app = init_database(self.s.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")
        self.addCleanup(lambda: self.app.close())
        self.buy("AAA", "2026-11-02")             # 4 sessions held: no time exit yet, so a loosened stop really gives HOLD
        hc.set_plan(self.app, ticker="AAA", stop_vnd=95_000)

    def buy(self, ticker, date, qty=100):
        hc.add_trade(self.app, ticker=ticker, side="buy", trade_date=date, quantity=qty, price_vnd=100_000, fee_vnd=0, now=self.NOW)

    def run_scan(self, now=None, **kw):
        return rn.run_scan(self.s, now=now or self.NOW, **kw)

    def scanner(self):
        c = connect(self.s.scanner_db, readonly=True)
        self.addCleanup(c.close)
        return c

    def q(self, sql, args=()):
        return self.scanner().execute(sql, args).fetchall()


class TestRun(RunCase):
    def test_first_run_alerts_a_breached_stop_and_delivers_to_the_inbox(self):
        r = self.run_scan()
        self.assertEqual((r.status, r.vintage, r.late), ("completed", 0, False))
        self.assertEqual(r.events, 1)                                              # one HIGH transition (the digest is not an alert)
        self.assertEqual(self.q("SELECT status, data_cutoff, on_time FROM analysis_run WHERE kind='scan'"), [("completed", "2026-11-06", 1)])
        items = list_inbox(self.s)
        self.assertEqual([(i["severity"], i["ticker"], i["to"]) for i in items], [("HIGH", "AAA", "INVALIDATED")])
        self.assertIn("INVALIDATED", r.digest_text)
        self.assertEqual(self.q("SELECT status FROM alert_delivery_state WHERE channel='inbox' AND status<>'sent'"), [])

    def test_replay_with_identical_inputs_creates_nothing(self):
        self.run_scan()
        before = (self.q("SELECT COUNT(*) FROM alert_event")[0][0], self.q("SELECT COUNT(*) FROM analysis_run")[0][0],
                  self.q("SELECT COUNT(*) FROM holding_state_log")[0][0])
        again = self.run_scan(now=self.NOW + dt.timedelta(hours=3))
        self.assertEqual(again.status, "replay")
        after = (self.q("SELECT COUNT(*) FROM alert_event")[0][0], self.q("SELECT COUNT(*) FROM analysis_run")[0][0],
                 self.q("SELECT COUNT(*) FROM holding_state_log")[0][0])
        self.assertEqual(before, after)
        self.assertIn("INVALIDATED", again.digest_text)                            # the digest is still available

    def test_changed_inputs_start_a_new_vintage_but_no_duplicate_alert(self):
        self.run_scan()
        hc.set_plan(self.app, ticker="AAA", stop_vnd=96_000, note="tightened")      # same state, different inputs
        r = self.run_scan()
        self.assertEqual((r.status, r.vintage, r.events), ("completed", 1, 0))      # a new digest, but no second alert
        self.assertEqual(self.q("SELECT COUNT(*) FROM alert_event WHERE event_type='TRANSITION'")[0][0], 1)

    def test_flip_flop_through_the_owners_own_edits_raises_a_second_alert(self):
        self.run_scan()
        hc.set_plan(self.app, ticker="AAA", stop_vnd=90_000)                        # close 94k is above: HOLD
        self.assertEqual(self.run_scan().vintage, 1)
        hc.set_plan(self.app, ticker="AAA", stop_vnd=95_000)                        # breached again
        r = self.run_scan()
        self.assertEqual((r.vintage, r.events), (2, 1))
        self.assertEqual(self.q("SELECT COUNT(*) FROM alert_event WHERE to_state='INVALIDATED'")[0][0], 2)

    def test_acknowledging_hides_an_item_but_never_suppresses_a_new_alert(self):
        self.run_scan()
        item = list_inbox(self.s)[0]
        self.assertEqual(hc.ack_events(self.app, [item["key"]]), 1)
        self.assertEqual(list_inbox(self.s), [])
        self.assertEqual(len(list_inbox(self.s, include_acked=True)), 1)             # kept, only marked
        self.assertEqual(hc.ack_events(self.app, [item["key"]]), 0)                  # idempotent
        hc.set_plan(self.app, ticker="AAA", stop_vnd=90_000)
        self.run_scan()
        hc.set_plan(self.app, ticker="AAA", stop_vnd=95_000)
        self.run_scan()
        self.assertEqual([i["ticker"] for i in list_inbox(self.s)], ["AAA"])         # the new transition is unread again

    def test_zero_sellable_quantity_does_not_suppress_the_alert(self):
        self.buy("BBB", "2026-11-05")
        hc.set_plan(self.app, ticker="BBB", stop_vnd=102_000)                        # BBB closes at 101k: breached, bought yesterday
        self.run_scan()
        keys = {(i["ticker"], i["to"]) for i in list_inbox(self.s)}
        self.assertIn(("BBB", "INVALIDATED"), keys)
        bbb = next(i for i in list_inbox(self.s) if i["ticker"] == "BBB")
        self.assertIn("BLOCKED_UNSETTLED", bbb["payload"]["flags"])                  # the reason is in the alert itself
        self.assertIn("A review does not mean you can sell today", rn.latest_digest(self.scanner())["text"])

    def test_the_cannot_sell_today_sentence_only_appears_when_it_is_true(self):
        self.run_scan()
        self.assertNotIn("does not mean you can sell today", rn.latest_digest(self.scanner())["text"])   # AAA: all 100 sellable

    def test_stale_prices_make_a_partial_run_and_a_medium_alert(self):
        later = at(2026, 11, 12, 16)                                                 # data ends 11-06: stale
        r = self.run_scan(now=later)
        self.assertEqual(r.status, "partial")
        self.assertEqual(self.q("SELECT status, is_partial FROM analysis_run WHERE kind='scan'"), [("partial", 1)])
        self.assertIn("Prices are stale", r.digest_text)
        self.assertIn(("AAA", "INVALIDATED"), {(i["ticker"], i["to"]) for i in list_inbox(self.s)})   # the visible trigger still shows

    def test_late_catch_up_run_is_labelled_everywhere(self):
        r = self.run_scan(now=at(2026, 11, 9, 10, 30), trigger="catch-up")           # Monday 10:30 for the Friday session
        self.assertTrue(r.late)
        self.assertIn("LATE", r.digest_text)
        self.assertEqual(self.q("SELECT on_time, late_by_s > 0, trigger FROM analysis_run WHERE kind='scan'"), [(0, 1, "catch-up")])
        self.assertEqual(self.q("SELECT DISTINCT late FROM alert_event"), [(1,)])
        self.assertIn("LATE", render_item(list_inbox(self.s)[0]))

    def test_blocked_data_source_is_announced_once_per_session(self):
        init_database(self.s.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real").close()
        c = connect(self.s.scanner_db)
        c.execute("INSERT INTO analysis_run(kind,session_date,trigger,status,started_at,finished_at,error_code) VALUES('ingest','2026-11-06',"
                  "'manual','blocked',?,?,'VNSTOCK_AUTH_PROTOCOL')", (utc_z(self.NOW), utc_z(self.NOW)))
        c.close()
        r = self.run_scan()
        ops = [i for i in list_inbox(self.s) if i["type"] == "OPERATIONAL"]
        self.assertEqual([(o["to"], o["severity"]) for o in ops], [("VNSTOCK_AUTH_REQUIRED", "MEDIUM")])
        self.assertIn("Last data refresh: blocked (VNSTOCK_AUTH_PROTOCOL)", r.digest_text)
        self.run_scan()
        self.assertEqual(len([i for i in list_inbox(self.s) if i["type"] == "OPERATIONAL"]), 1)

    def test_a_crash_midway_leaves_no_half_written_run(self):
        original = ob.record_scan

        def boom(*a, **k):
            original(*a, **k)                                                        # events are written, then the crash
            raise RuntimeError("secret detail")
        ob.record_scan = boom
        try:
            with self.assertRaises(RuntimeError):
                self.run_scan()
        finally:
            ob.record_scan = original
        self.assertEqual(self.q("SELECT COUNT(*) FROM alert_event")[0][0], 0)         # rolled back with the run
        self.assertEqual(self.q("SELECT COUNT(*) FROM holding_state_log")[0][0], 0)
        self.assertEqual(self.q("SELECT status, error_code FROM analysis_run WHERE kind='scan'"), [("failed", "RUNTIMEERROR")])
        self.assertEqual(self.run_scan().status, "completed")                         # and the next run is not blocked

    def test_a_second_active_run_is_refused_and_a_dead_one_recovered(self):
        init_database(self.s.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real").close()
        c = connect(self.s.scanner_db)
        c.execute("INSERT INTO analysis_run(kind,session_date,trigger,status,started_at) VALUES('scan','2026-11-06','manual','running',?)",
                  (utc_z(self.NOW - dt.timedelta(hours=1)),))
        self.assertEqual(self.run_scan().status, "busy")
        c.execute("UPDATE analysis_run SET started_at=? WHERE status='running'", (utc_z(self.NOW - dt.timedelta(hours=13)),))
        self.assertEqual(self.run_scan().status, "completed")
        self.assertEqual(c.execute("SELECT error_code FROM analysis_run WHERE status='abandoned'").fetchone()[0], "STALE_LEASE")
        c.close()

    def test_selling_everything_closes_the_state_and_the_digest_says_so(self):
        self.run_scan()
        hc.add_trade(self.app, ticker="AAA", side="sell", trade_date="2026-11-06", quantity=100, price_vnd=94_000, fee_vnd=0, tax_vnd=0, now=self.NOW)
        r = self.run_scan()
        self.assertIn("No open positions recorded", r.digest_text)
        self.assertEqual(self.q("SELECT state FROM holding_state_latest WHERE ticker='AAA'"), [("CLOSED",)])

    def test_digest_wording_has_no_hype_and_always_states_the_limits(self):
        text = self.run_scan().digest_text.lower()
        for word in ("top pick", "hot", "guarantee", "buy now", "sure", "must buy", "will rise"):
            self.assertNotIn(word, text)
        for needle in ("analysis only", "no order is placed", "experimental", "says nothing about the market", "backup"):
            self.assertIn(needle, text)
        self.assertLess(text.index("1. holdings needing review"), text.index("2. conditional buy setups"))


if __name__ == "__main__":
    unittest.main()
