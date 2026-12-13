"""Tests for the S2 holdings slice: ledger, settlement dates, monitor rules, validated write side, report.

Synthetic data only (no network, no real data). Run with the app environment:
  & ".venv\\Scripts\\python.exe" -m unittest tests.test_holdings -v
Price units: trades, plans and marks are VND; vendor bars are thousand VND (a bar close of 100.0 is 100,000 VND).
"""
import csv
import datetime as dt
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_stock_scanner.config import SellRules, Settings  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.holdings import monitor as mon  # noqa: E402
from ai_stock_scanner.holdings.ledger import LedgerError, Trade, replay  # noqa: E402
from ai_stock_scanner.holdings.report import render_report  # noqa: E402
from ai_stock_scanner.holdings.settlement import (SELL_LAG_SESSIONS, session_after, sellable_at_next_open,  # noqa: E402
                                                  sessions_held)
from ai_stock_scanner.ingest.sessions import VN_TZ  # noqa: E402
from ai_stock_scanner.market import rules as mk  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database, migrate  # noqa: E402
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, APP_STATE_V1, SCANNER_MIGRATIONS  # noqa: E402

D = dt.date
RULES = SellRules()


def at(y, m, d, hh=16):
    return dt.datetime(y, m, d, hh, 0, tzinfo=VN_TZ)


def buy(tid, ticker, d, qty, price, fee=None):
    return Trade(tid, ticker, "BUY", d, qty, price, fee, None)


def sell(tid, ticker, d, qty, price, fee=None, tax=None):
    return Trade(tid, ticker, "SELL", d, qty, price, fee, tax)


def series(end: dt.date, closes, rng=2.0):
    """Daily bars on consecutive weekdays ending at `end`; closes in thousand VND."""
    days, d = [], end
    while len(days) < len(closes):
        if d.weekday() < 5:
            days.append(d)
        d -= dt.timedelta(days=1)
    days.reverse()
    bars, prev = [], closes[0]
    for day, c in zip(days, closes):
        bars.append(mon.Bar(day, prev, max(c, prev) + rng / 2, min(c, prev) - rng / 2, c))
        prev = c
    return bars


def position(*trades):
    return replay(list(trades))[trades[0].ticker]


class TestLedger(unittest.TestCase):
    def test_fifo_average_cost_and_realised_pnl(self):
        book = replay([buy(1, "AAA", D(2026, 11, 2), 100, 10_000, fee=1_000),
                       buy(2, "AAA", D(2026, 11, 3), 100, 12_000, fee=1_200),
                       sell(3, "AAA", D(2026, 11, 9), 150, 13_000, fee=1_950, tax=1_950)])
        p = book["AAA"]
        self.assertEqual((p.quantity, p.lots[0].acquired_on), (50, D(2026, 11, 3)))      # oldest lot went first
        self.assertAlmostEqual(p.avg_cost_vnd, (1_200_000 + 1_200) / 100)
        # proceeds 1,950,000 - fee 1,950 - tax 1,950 - basis (100 x 10,010 + 50 x 12,012)
        self.assertEqual(p.realised_pnl_vnd, round(1_950_000 - 1_950 - 1_950 - (1_001_000 + 600_600)))
        self.assertTrue(p.fees_complete and p.realised_fees_complete and p.sold_any)

    def test_missing_fees_are_flagged_not_guessed(self):
        p = replay([buy(1, "AAA", D(2026, 11, 2), 100, 10_000)])["AAA"]
        self.assertFalse(p.fees_complete)
        self.assertEqual(p.cost_vnd, 1_000_000)
        q = replay([buy(1, "AAA", D(2026, 11, 2), 100, 10_000, 0), sell(2, "AAA", D(2026, 11, 9), 100, 11_000)])["AAA"]
        self.assertFalse(q.realised_fees_complete)

    def test_oversell_and_sell_before_buy_are_rejected(self):
        with self.assertRaises(LedgerError):
            replay([buy(1, "AAA", D(2026, 11, 2), 100, 10_000), sell(2, "AAA", D(2026, 11, 9), 101, 10_000)])
        with self.assertRaises(LedgerError):                # a sell dated before its buy, whatever the ids say
            replay([buy(2, "AAA", D(2026, 11, 9), 100, 10_000), sell(1, "AAA", D(2026, 11, 3), 100, 10_000)])

    def test_flat_position_is_kept_for_history_but_has_no_quantity(self):
        p = replay([buy(1, "AAA", D(2026, 11, 2), 100, 10_000), sell(2, "AAA", D(2026, 11, 9), 100, 11_000)])["AAA"]
        self.assertEqual((p.quantity, p.avg_cost_vnd, p.opened_on), (0, None, None))


class TestSettlement(unittest.TestCase):
    def test_session_counting_skips_weekends_and_known_closures(self):
        self.assertEqual(session_after(D(2026, 11, 6), 1).date, D(2026, 11, 9))         # Friday -> Monday
        self.assertEqual(session_after(D(2026, 11, 2), SELL_LAG_SESSIONS).date, D(2026, 11, 5))
        tet = {D(2026, 2, d) for d in range(16, 21)}                                     # VSDC closure 16-20 Feb
        self.assertEqual(session_after(D(2026, 2, 12), 3, tet).date, D(2026, 2, 24))     # Feb 13, 23, 24
        with self.assertRaises(ValueError):
            session_after(D(2026, 11, 2), 0)

    def test_confirmed_flag_follows_calendar_coverage(self):
        self.assertTrue(session_after(D(2026, 11, 2), 3, confirmed_until=D(2026, 11, 5)).confirmed)
        self.assertFalse(session_after(D(2026, 11, 2), 3, confirmed_until=D(2026, 11, 4)).confirmed)
        self.assertFalse(session_after(D(2026, 11, 2), 3).confirmed)

    def test_research_worked_example_two_lots(self):
        """R09: L1 200 sh bought Mon 11-02, L2 100 sh Tue 11-03; stop triggered on the Tue close."""
        p = replay([buy(1, "AAA", D(2026, 11, 2), 200, 10_000), buy(2, "AAA", D(2026, 11, 3), 100, 10_000)])["AAA"]
        tue = sellable_at_next_open(p, D(2026, 11, 3))
        self.assertEqual((tue.next_open.date, tue.ledger_quantity), (D(2026, 11, 4), 0))          # Wed open: nothing
        self.assertEqual(tue.earliest_open_for_rest.date, D(2026, 11, 5))
        wed = sellable_at_next_open(p, D(2026, 11, 4))
        self.assertEqual((wed.next_open.date, wed.ledger_quantity, wed.unsettled_quantity), (D(2026, 11, 5), 200, 100))
        self.assertEqual(wed.earliest_open_for_rest.date, D(2026, 11, 6))                          # L2 sells Fri open
        self.assertEqual(sellable_at_next_open(p, D(2026, 11, 5)).ledger_quantity, 300)

    def test_sessions_held_counts_after_the_entry_session(self):
        self.assertEqual(sessions_held(D(2026, 11, 2), D(2026, 11, 2)), 0)
        self.assertEqual(sessions_held(D(2026, 11, 2), D(2026, 11, 9)), 5)
        self.assertEqual(sessions_held(D(2026, 11, 2), D(2026, 11, 9), {D(2026, 11, 4)}), 4)


class TestMarketRules(unittest.TestCase):
    def test_limits_and_lock_test(self):
        self.assertEqual(mk.price_limits("HOSE", 100_000), (93_000, 107_000))
        self.assertEqual(mk.price_limits(None, 100_000), (93_000, 107_000))                # unresolved venue: 7% band
        self.assertEqual(mk.price_limits("HNX", 20_000), (18_000, 22_000))
        self.assertTrue(mk.closed_at_floor("HOSE", 93_000, 100_000))
        self.assertTrue(mk.closed_at_floor("HOSE", 93_100, 100_000))                       # one-tick tolerance
        self.assertFalse(mk.closed_at_floor("HOSE", 94_000, 100_000))
        self.assertTrue(mk.closed_at_ceiling("HOSE", 107_000, 100_000))


class TestAssess(unittest.TestCase):
    ASOF = D(2026, 11, 6)

    def run_assess(self, pos, plan, bars, **kw):
        kw.setdefault("rules", RULES)
        return mon.assess(pos, plan, bars, asof=kw.pop("asof", self.ASOF), **kw)

    def flat_bars(self, n=20, price=100.0, end=None):
        return series(end or self.ASOF, [price] * n)

    def test_hold_when_nothing_triggers(self):
        pos = position(buy(1, "AAA", D(2026, 11, 2), 100, 100_000, 0))
        s = self.run_assess(pos, mon.Plan(95_000, 130_000), self.flat_bars())
        self.assertEqual((s.state, s.severity), ("HOLD", "INFO"))
        self.assertEqual(s.distance_to_stop_pct, 5.0)

    def test_stop_breach_is_invalidated_and_never_hidden_by_zero_sellable(self):
        pos = position(buy(1, "AAA", D(2026, 11, 5), 100, 100_000, 0))                   # bought yesterday
        bars = self.flat_bars()[:-1] + [mon.Bar(self.ASOF, 100, 100, 93, 94)]
        s = self.run_assess(pos, mon.Plan(95_000), bars)
        self.assertEqual((s.state, s.severity), ("INVALIDATED", "HIGH"))
        self.assertEqual(s.sellable_next_open, 0)
        self.assertIn("BLOCKED_UNSETTLED", s.flags)
        self.assertEqual(s.next_eligible_open, "2026-11-10")                              # Thu 11-05 + 3 sessions
        self.assertTrue(any("earliest eligible open 2026-11-10" in r for r in s.reasons))

    def test_priority_invalidated_over_time_exit_over_target(self):
        pos = position(buy(1, "AAA", D(2026, 10, 1), 100, 100_000, 0))
        low = self.flat_bars()[:-1] + [mon.Bar(self.ASOF, 100, 100, 90, 92)]
        s = self.run_assess(pos, mon.Plan(95_000), low)
        self.assertEqual(s.state, "INVALIDATED")
        self.assertTrue(any("time exit due" in r for r in s.reasons))                     # both are reported
        high = self.flat_bars()[:-1] + [mon.Bar(self.ASOF, 100, 130, 100, 125)]
        s2 = self.run_assess(pos, mon.Plan(95_000, 120_000), high)
        self.assertEqual(s2.state, "EXIT_REVIEW")                                         # time exit outranks target

    def test_time_exit_alerts_the_close_before_the_exit_open(self):
        entry = D(2026, 10, 19)                                                          # Monday
        pos = position(buy(1, "AAA", entry, 100, 100_000, 0))
        exit_day_minus_1 = session_after(entry, RULES.time_exit_sessions - 1).date       # held 9 sessions
        due = self.run_assess(pos, mon.Plan(95_000, 130_000), series(exit_day_minus_1, [100.0] * 20), asof=exit_day_minus_1)
        self.assertEqual(due.state, "EXIT_REVIEW")
        self.assertEqual(due.time_exit_open, session_after(entry, RULES.time_exit_sessions).date.isoformat())
        day_before = session_after(entry, RULES.time_exit_sessions - 2).date
        early = self.run_assess(pos, mon.Plan(95_000, 130_000), series(day_before, [100.0] * 20), asof=day_before)
        self.assertEqual(early.state, "HOLD")

    def test_plan_specific_time_exit_overrides_the_default(self):
        entry = D(2026, 10, 19)
        pos = position(buy(1, "AAA", entry, 100, 100_000, 0))
        asof = session_after(entry, 4).date                                              # held 4 sessions
        s = self.run_assess(pos, mon.Plan(95_000, 130_000, time_exit_sessions=5), series(asof, [100.0] * 20), asof=asof)
        self.assertEqual(s.state, "EXIT_REVIEW")

    def trail_bars(self, last_close):
        closes = [100.0] * 5 + [104, 108, 112, 116, 120] + [120.0] * 8 + [last_close]    # 19 bars
        return series(self.ASOF, closes)

    def test_experimental_trailing_stop(self):
        bars = self.trail_bars(105.0)          # high close 120; ATR about 4.5 -> trail about 106.5; the close is below it
        entry = bars[5].d
        pos = position(buy(1, "AAA", entry, 100, 100_000, 0))
        plan = mon.Plan(95_000, 200_000, time_exit_sessions=50)
        s = self.run_assess(pos, plan, bars)
        self.assertEqual(s.state, "EXIT_REVIEW")
        self.assertIn("EXPERIMENTAL:TRAILING_STOP", s.rules)
        quiet = self.run_assess(pos, plan, self.trail_bars(118.0))
        self.assertEqual(quiet.state, "HOLD")

    def test_trailing_waits_for_activation_and_needs_enough_bars(self):
        pos = position(buy(1, "AAA", self.ASOF - dt.timedelta(days=6), 100, 100_000, 0))
        flat = self.run_assess(pos, mon.Plan(95_000, 200_000, 50), series(self.ASOF, [100.0] * 19 + [99.0]))
        self.assertEqual(flat.state, "HOLD")                                              # never reached entry + 1R
        short = self.run_assess(pos, mon.Plan(95_000, 200_000, 50), series(self.ASOF, [100.0] * 8))
        self.assertIn("TRAIL_UNAVAILABLE", short.flags)

    def test_target_explicit_and_experimental(self):
        pos = position(buy(1, "AAA", D(2026, 11, 2), 100, 100_000, 0))
        explicit = self.run_assess(pos, mon.Plan(95_000, 108_000), series(self.ASOF, [100.0] * 18 + [109.0, 109.0]))
        self.assertEqual(explicit.state, "TAKE_PROFIT_REVIEW")
        self.assertEqual(explicit.rules, [])
        implicit = self.run_assess(pos, mon.Plan(95_000), series(self.ASOF, [100.0] * 18 + [111.0, 111.0]))   # 2R = 110k
        self.assertEqual((implicit.state, implicit.rules), ("TAKE_PROFIT_REVIEW", ["EXPERIMENTAL:TARGET"]))
        off = self.run_assess(pos, mon.Plan(95_000), series(self.ASOF, [100.0] * 18 + [111.0, 111.0]),
                              rules=SellRules(target_r_multiple=None))
        self.assertEqual(off.state, "HOLD")

    def test_stop_at_or_above_cost_switches_r_rules_off_visibly(self):
        pos = position(buy(1, "AAA", D(2026, 11, 2), 100, 100_000, 0))
        s = self.run_assess(pos, mon.Plan(100_000), series(self.ASOF, [105.0] * 20))
        self.assertIn("STOP_NOT_BELOW_COST", s.flags)
        self.assertEqual(s.state, "HOLD")

    def test_missing_plan_bars_or_fresh_data_give_insufficient_data(self):
        pos = position(buy(1, "AAA", D(2026, 11, 2), 100, 100_000, 0))
        no_plan = self.run_assess(pos, None, self.flat_bars())
        self.assertEqual((no_plan.state, no_plan.severity, "NO_PLAN" in no_plan.flags), ("INSUFFICIENT_DATA", "MEDIUM", True))
        no_bars = self.run_assess(pos, mon.Plan(95_000), [])
        self.assertEqual((no_bars.state, no_bars.mark_vnd), ("INSUFFICIENT_DATA", None))
        stale = self.run_assess(pos, mon.Plan(95_000), series(D(2026, 11, 3), [100.0] * 20))
        self.assertEqual(stale.state, "INSUFFICIENT_DATA")
        self.assertIn("STALE_DATA", stale.flags)

    def test_stale_data_does_not_cancel_a_trigger_already_visible(self):
        pos = position(buy(1, "AAA", D(2026, 10, 27), 100, 100_000, 0))
        bars = series(D(2026, 11, 3), [100.0] * 19 + [90.0])
        s = self.run_assess(pos, mon.Plan(95_000), bars)
        self.assertEqual(s.state, "INVALIDATED")
        self.assertIn("STALE_DATA", s.flags)
        self.assertEqual(s.mark_date, "2026-11-03")

    def test_broker_snapshot_caps_sellable_and_flags_gaps(self):
        pos = position(buy(1, "AAA", D(2026, 10, 20), 300, 100_000, 0))
        ok = self.run_assess(pos, mon.Plan(95_000), self.flat_bars(), broker=mon.BrokerSnap(D(2026, 11, 6), 300, 150))
        self.assertEqual((ok.ledger_sellable, ok.sellable_next_open), (300, 150))          # research case A10
        self.assertNotIn("NOT_BROKER_CONFIRMED", ok.flags)
        gap = self.run_assess(pos, mon.Plan(95_000), self.flat_bars(), broker=mon.BrokerSnap(D(2026, 11, 6), 200, 200))
        self.assertIn("RECONCILIATION_GAP", gap.flags)
        stale = self.run_assess(pos, mon.Plan(95_000), self.flat_bars(), broker=mon.BrokerSnap(D(2026, 10, 21), 300, 10))
        self.assertIn("BROKER_SNAPSHOT_STALE", stale.flags)
        self.assertEqual(stale.sellable_next_open, 300)                                    # an old snapshot is not trusted
        older = self.run_assess(pos, mon.Plan(95_000), self.flat_bars(), broker=mon.BrokerSnap(D(2026, 10, 1), 300, 10))
        self.assertIn("BROKER_SNAPSHOT_OLDER_THAN_LAST_TRADE", older.flags)
        none = self.run_assess(pos, mon.Plan(95_000), self.flat_bars())
        self.assertIn("NOT_BROKER_CONFIRMED", none.flags)

    def test_broker_zero_is_explained_when_the_ledger_alone_would_allow_a_sale(self):
        pos = position(buy(1, "AAA", D(2026, 10, 20), 100, 100_000, 0))
        bars = self.flat_bars()[:-1] + [mon.Bar(self.ASOF, 100, 100, 90, 92)]
        s = self.run_assess(pos, mon.Plan(95_000), bars, broker=mon.BrokerSnap(D(2026, 11, 6), 100, 0))
        self.assertEqual((s.state, s.sellable_next_open, s.ledger_sellable), ("INVALIDATED", 0, 100))
        self.assertIn("NOTHING_SELLABLE", s.flags)
        self.assertTrue(any("broker-confirmed sellable quantity is 0" in r for r in s.reasons))

    def test_report_wording_when_the_mark_is_below_the_stop(self):
        pos = position(buy(1, "AAA", D(2026, 10, 20), 100, 100_000, 0))
        bars = self.flat_bars()[:-1] + [mon.Bar(self.ASOF, 100, 100, 90, 92)]
        from ai_stock_scanner.holdings.report import render_status
        self.assertIn("the mark is 3.3% below the stop", render_status(self.run_assess(pos, mon.Plan(95_000), bars)))
        self.assertIn("below the mark", render_status(self.run_assess(pos, mon.Plan(95_000), self.flat_bars())))

    def test_floor_lock_is_labelled_on_an_alarm(self):
        pos = position(buy(1, "AAA", D(2026, 10, 20), 100, 100_000, 0))
        bars = self.flat_bars()[:-1] + [mon.Bar(self.ASOF, 93, 93, 93, 93)]
        s = self.run_assess(pos, mon.Plan(95_000), bars, exchange="HOSE")
        self.assertIn("LOCKED_AT_FLOOR", s.flags)
        self.assertEqual(s.state, "INVALIDATED")

    def test_unrealised_pnl_uses_cost_including_fee_and_flags_missing_fees(self):
        pos = position(buy(1, "AAA", D(2026, 11, 2), 100, 100_000, 5_000))
        s = self.run_assess(pos, mon.Plan(95_000, 150_000), series(self.ASOF, [102.0] * 20))
        self.assertEqual(s.unrealised_pnl_vnd, 102_000 * 100 - 10_005_000)
        pos2 = position(buy(1, "AAA", D(2026, 11, 2), 100, 100_000))
        self.assertIn("FEES_INCOMPLETE", self.run_assess(pos2, mon.Plan(95_000, 150_000), series(self.ASOF, [102.0] * 20)).flags)

    def test_atr_needs_period_plus_one_bars(self):
        self.assertIsNone(mon.atr(series(self.ASOF, [100.0] * 14), 14))
        self.assertAlmostEqual(mon.atr(series(self.ASOF, [100.0] * 15), 14), 2.0)


class TestCommands(unittest.TestCase):
    NOW = at(2026, 11, 6)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.db = init_database(Path(self.tmp.name) / "app.sqlite", APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="fixture")
        self.addCleanup(lambda: self.db.close())

    def add(self, **kw):
        base = dict(ticker="AAA", side="BUY", trade_date="2026-11-02", quantity=100, price_vnd=25_450, now=self.NOW)
        base.update(kw)
        return hc.add_trade(self.db, **base)

    def test_valid_trade_round_trips(self):
        tid = self.add(fee_vnd=5_000, note="first")
        t = hc.load_trades(self.db)[0]
        self.assertEqual((t.trade_id, t.ticker, t.quantity, t.price_vnd, t.fee_vnd, t.tax_vnd), (tid, "AAA", 100, 25_450, 5_000, None))

    def test_bad_inputs_are_refused_and_write_nothing(self):
        bad = [dict(trade_date="2026-11-09"), dict(trade_date="2026-11-07"), dict(trade_date="02/11/2026"),
               dict(price_vnd="25.45"), dict(price_vnd=0), dict(quantity=0), dict(quantity="10.5"), dict(side="HOLD"),
               dict(ticker="A"), dict(ticker="AAA!"), dict(side="BUY", tax_vnd=100), dict(fee_vnd=-1),
               dict(trade_date="2026-11-03", closed_dates={D(2026, 11, 3)}), dict(known_symbols={"BBB"})]
        for kw in bad:
            with self.assertRaises(hc.CommandError, msg=str(kw)):
                self.add(**kw)
        self.assertEqual(hc.load_trades(self.db), [])
        self.assertFalse(self.db.in_transaction)

    def test_error_messages_do_not_leak_internal_ids(self):
        self.add(quantity=100)
        with self.assertRaises(hc.CommandError) as cm:
            self.add(side="SELL", quantity=500, trade_date="2026-11-05")
        self.assertIn("(this trade)", str(cm.exception))
        self.assertNotIn("1000000000000", str(cm.exception))

    def test_known_symbol_check_can_be_overridden(self):
        self.add(known_symbols={"BBB"}, allow_unknown_ticker=True)
        self.assertEqual(len(hc.load_trades(self.db)), 1)

    def test_thousands_separators_are_accepted(self):
        self.add(price_vnd="25,450", quantity="1,000")
        self.assertEqual(hc.load_trades(self.db)[0].quantity, 1000)

    def test_oversell_including_backdated_cases_is_refused(self):
        self.add(quantity=100, trade_date="2026-11-03")
        with self.assertRaises(hc.CommandError):
            self.add(side="SELL", quantity=101, trade_date="2026-11-05")
        with self.assertRaises(hc.CommandError):                                           # before the buy
            self.add(side="SELL", quantity=50, trade_date="2026-11-02")
        self.add(side="SELL", quantity=100, trade_date="2026-11-05", tax_vnd=2_500)
        with self.assertRaises(hc.CommandError):                                           # a back-dated sell would double-spend
            self.add(side="SELL", quantity=1, trade_date="2026-11-04")

    def test_void_is_append_only_and_cannot_orphan_a_sell(self):
        b = self.add(quantity=100, trade_date="2026-11-02")
        s = self.add(side="SELL", quantity=100, trade_date="2026-11-05")
        with self.assertRaises(hc.CommandError):
            hc.void_trade(self.db, b, "oops")                                              # the sell would have no shares
        hc.void_trade(self.db, s, "entered twice by mistake")
        self.assertEqual([t.side for t in hc.load_trades(self.db)], ["BUY"])
        self.assertEqual(len(hc.load_trades(self.db, include_voided=True)), 2)             # history is kept
        with self.assertRaises(hc.CommandError):
            hc.void_trade(self.db, s, "again")
        with self.assertRaises(hc.CommandError):
            hc.void_trade(self.db, b, "  ")
        with self.assertRaises(hc.CommandError):
            hc.void_trade(self.db, 999, "no such trade")

    def test_trade_rows_cannot_be_edited_or_deleted(self):
        self.add()
        for sql in ("UPDATE trade SET quantity=1", "DELETE FROM trade", "INSERT OR REPLACE INTO trade(trade_id,ticker,side,trade_date,"
                    "quantity,price_vnd,source,created_at) VALUES(1,'AAA','BUY','2026-11-02',1,1,'manual','2026-11-06T09:00:00Z')"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.db.execute(sql)

    def test_plan_validation(self):
        with self.assertRaises(hc.CommandError):
            hc.set_plan(self.db, ticker="AAA", stop_vnd=26_000, avg_cost_vnd=25_450)       # stop above cost
        with self.assertRaises(hc.CommandError):
            hc.set_plan(self.db, ticker="AAA", stop_vnd=24_000, target_vnd=23_000)
        with self.assertRaises(hc.CommandError):
            hc.set_plan(self.db, ticker="AAA", stop_vnd=24_000, time_exit_sessions=1)
        hc.set_plan(self.db, ticker="aaa", stop_vnd=24_000, avg_cost_vnd=25_450)
        hc.set_plan(self.db, ticker="AAA", stop_vnd=24_500, target_vnd=28_000)
        self.assertEqual(mon.load_plans(self.db)["AAA"], mon.Plan(24_500, 28_000, None))   # the newest plan wins
        self.assertEqual(self.db.execute("SELECT count(*) FROM holding_plan").fetchone()[0], 2)

    def test_broker_snapshot_validation(self):
        with self.assertRaises(hc.CommandError):
            hc.set_broker_position(self.db, ticker="AAA", as_of="2026-11-06", quantity=100, sellable_quantity=101)
        with self.assertRaises(hc.CommandError):
            hc.set_broker_position(self.db, ticker="AAA", as_of="2026-11-09", quantity=100, sellable_quantity=0, now=self.NOW)
        hc.set_broker_position(self.db, ticker="AAA", as_of="2026-11-06", quantity=100, sellable_quantity=0, now=self.NOW)
        self.assertEqual(mon.load_broker(self.db)["AAA"], mon.BrokerSnap(D(2026, 11, 6), 100, 0))

    def write_csv(self, rows, header=("date", "ticker", "side", "quantity", "price", "fee", "tax", "note")):
        p = Path(self.tmp.name) / "t.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
        return p

    def test_csv_import_is_all_or_nothing_and_supports_dry_run(self):
        good = [("2026-11-02", "AAA", "buy", "100", "25450", "5000", "", "x"), ("2026-11-04", "BBB", "buy", "200", "10,000", "", "", "")]
        bad = good + [("2026-11-05", "AAA", "sell", "500", "26000", "", "", "")]           # oversell on line 4
        with self.assertRaisesRegex(hc.CommandError, "line 4"):
            hc.import_trades_csv(self.db, self.write_csv(bad), now=self.NOW)
        self.assertEqual(hc.load_trades(self.db), [])
        r = hc.import_trades_csv(self.db, self.write_csv(good), dry_run=True, now=self.NOW)
        self.assertEqual((r.rows, r.imported, hc.load_trades(self.db)), (2, 0, []))
        hc.import_trades_csv(self.db, self.write_csv(good), now=self.NOW)
        self.assertEqual(len(hc.load_trades(self.db)), 2)
        self.assertFalse(self.db.in_transaction)

    def test_csv_reimport_is_refused_unless_allowed_and_missing_columns_named(self):
        rows = [("2026-11-02", "AAA", "buy", "100", "25450", "", "", "")]
        hc.import_trades_csv(self.db, self.write_csv(rows), now=self.NOW)
        with self.assertRaisesRegex(hc.CommandError, "identical"):
            hc.import_trades_csv(self.db, self.write_csv(rows), now=self.NOW)
        hc.import_trades_csv(self.db, self.write_csv(rows), allow_duplicates=True, now=self.NOW)
        self.assertEqual(len(hc.load_trades(self.db)), 2)
        with self.assertRaisesRegex(hc.CommandError, "missing columns: price"):
            hc.import_trades_csv(self.db, self.write_csv([], header=("date", "ticker", "side", "quantity")), now=self.NOW)

    def test_migration_two_upgrades_an_existing_v1_database(self):
        path = Path(self.tmp.name) / "old.sqlite"
        c = connect(path)
        migrate(c, [(1, APP_STATE_V1)])
        self.assertEqual(migrate(c, APP_STATE_MIGRATIONS), [2, 3])
        self.assertEqual(c.execute("SELECT count(*) FROM trade").fetchone()[0], 0)
        c.close()


class TestMonitorEndToEnd(unittest.TestCase):
    NOW = at(2026, 11, 6)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.s = Settings(data_dir=Path(self.tmp.name))
        crawl = sqlite3.connect(self.s.crawl_db)
        crawl.executescript(
            "CREATE TABLE symbols(symbol TEXT PRIMARY KEY, exchange TEXT, organ_name TEXT, icb_code_lv2 TEXT, in_vn100 INTEGER,"
            " tier INTEGER, snapshot_at TEXT);"
            "CREATE TABLE daily_bars(symbol TEXT, d TEXT, batch TEXT, open REAL, high REAL, low REAL, close REAL, volume INTEGER,"
            " source TEXT, retrieved_at TEXT, PRIMARY KEY(symbol,d,batch)) WITHOUT ROWID;"
            "INSERT INTO symbols(symbol,exchange,tier) VALUES('AAA','HOSE',2),('BBB','HOSE',2);")
        for sym, last_close in (("AAA", 94.0), ("BBB", 101.0)):
            for b in series(D(2026, 11, 6), [100.0] * 19 + [last_close]):
                crawl.execute("INSERT INTO daily_bars VALUES(?,?,?,?,?,?,?,?,?,?)",
                              (sym, b.d.isoformat(), "b", b.open, b.high, b.low, b.close, 1000, "t", "x"))
        crawl.commit()
        crawl.close()
        app = init_database(self.s.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")
        self.app = app
        self.addCleanup(lambda: self.app.close())

    def test_report_ranks_alarms_first_and_states_limits(self):
        hc.add_trade(self.app, ticker="AAA", side="buy", trade_date="2026-11-05", quantity=100, price_vnd=100_000, fee_vnd=0, now=self.NOW)
        hc.add_trade(self.app, ticker="BBB", side="buy", trade_date="2026-10-20", quantity=200, price_vnd=100_000, fee_vnd=0, now=self.NOW)
        hc.set_plan(self.app, ticker="AAA", stop_vnd=95_000)
        hc.set_plan(self.app, ticker="BBB", stop_vnd=95_000, target_vnd=150_000, time_exit_sessions=30)
        hc.set_broker_position(self.app, ticker="CCC", as_of="2026-11-06", quantity=500, sellable_quantity=500, now=self.NOW)
        before = self.app.execute("SELECT count(*) FROM trade").fetchone()[0]
        r = mon.monitor_holdings(self.s, self.NOW)
        self.assertEqual(self.app.execute("SELECT count(*) FROM trade").fetchone()[0], before)      # the monitor writes nothing
        by = {x.ticker: x for x in r.statuses}
        self.assertEqual((by["AAA"].state, by["BBB"].state), ("INVALIDATED", "HOLD"))
        self.assertEqual(by["AAA"].sellable_next_open, 0)
        self.assertEqual(by["BBB"].sellable_next_open, 200)
        self.assertEqual(r.untracked_broker, [("CCC", 500)])
        text = render_report(r)
        self.assertLess(text.index("AAA"), text.index("BBB"))                                       # HIGH before INFO
        for needle in ("cannot be sold yet", "EXPERIMENTAL", "not an order", "CCC", "ledger has none"):
            self.assertIn(needle, text)

    def test_no_database_or_no_positions_is_a_valid_empty_state(self):
        empty = Settings(data_dir=Path(self.tmp.name) / "nothing")
        self.assertEqual(mon.monitor_holdings(empty, self.NOW).statuses, [])
        self.assertIn("No open positions", render_report(mon.monitor_holdings(empty, self.NOW)))

    def test_closed_positions_do_not_appear_and_realised_pnl_does(self):
        hc.add_trade(self.app, ticker="AAA", side="buy", trade_date="2026-10-20", quantity=100, price_vnd=100_000, fee_vnd=0, now=self.NOW)
        hc.add_trade(self.app, ticker="AAA", side="sell", trade_date="2026-11-05", quantity=100, price_vnd=110_000, fee_vnd=0, tax_vnd=11_000, now=self.NOW)
        r = mon.monitor_holdings(self.s, self.NOW)
        self.assertEqual(r.statuses, [])
        self.assertEqual(r.realised["AAA"], (1_000_000 - 11_000, True))


if __name__ == "__main__":
    unittest.main()
