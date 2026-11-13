"""A23 Given/When/Then tests. Run: python test_a23.py  (unittest). Amounts in integer VND; M = 1,000,000."""
import unittest
from decimal import Decimal as D
from perf_ref import (Tracker, Flow, naive_drawdown, gate_state, modified_dietz, irr_period,
                      twr_sod_return)

M = 1_000_000


def mk(mode="cap"):
    return Tracker(withdrawal_mode=mode)


class A23(unittest.TestCase):

    # T01 -- the spec case: equity 1,000m = 500 positions + 100 settled + 400 receivable, withdraw 300m
    def test_01_withdrawal_capped_at_settled_cash(self):
        t = mk("cap")
        t.day("d0", 500 * M, 100 * M, 400 * M)
        r = t.day("d1", 500 * M, 100 * M, 400 * M, flows=[Flow("W", 300 * M)])
        self.assertEqual(r.equity_pre, 1000 * M)
        self.assertEqual(r.withdrawn_executed, 100 * M)
        self.assertEqual(r.withdrawal_shortfall, 200 * M)
        self.assertIn("WITHDRAWAL_CAPPED", r.flags)
        self.assertEqual(r.settled_cash_post, 0)            # not negative
        self.assertEqual(r.equity_post, 900 * M)
        self.assertEqual(r.u, D(1))                         # flow is not performance
        self.assertEqual(r.r, D(0))

    # T02 -- same, but the user reports a withdrawal that already happened (record mode)
    def test_02_record_mode_negative_cash_flagged_equity_unchanged_by_flow_rule(self):
        t = mk("record")
        t.day("d0", 500 * M, 100 * M, 400 * M)
        r = t.day("d1", 500 * M, 100 * M, 400 * M, flows=[Flow("W", 300 * M)])
        self.assertEqual(r.withdrawn_executed, 300 * M)
        self.assertEqual(r.settled_cash_post, -200 * M)     # shown as -200m, never as 0
        self.assertIn("NEGATIVE_CASH", r.flags)
        self.assertEqual(r.equity_post, 700 * M)            # receivable still counted: 500 - 200 + 400
        self.assertEqual(r.u, D(1))

    # T03 -- receivable settles: internal transfer, not a return, and it unlocks the withdrawal
    def test_03_receivable_release_is_not_return_and_unlocks_withdrawal(self):
        t = mk("cap")
        t.day("d0", 500 * M, 100 * M, 400 * M)
        r = t.day("d3", 500 * M, 500 * M, 0)                # T+3 open: 400m moves to settled cash
        self.assertEqual(r.r, D(0))
        self.assertEqual(r.u, D(1))
        r = t.day("d3b", 500 * M, 500 * M, 0, flows=[Flow("W", 300 * M)])
        self.assertEqual((r.withdrawn_executed, r.withdrawal_shortfall), (300 * M, 0))
        self.assertEqual(r.equity_post, 700 * M)

    # T04 -- deposit during a 10% drawdown: naive 0%, TWR 10%
    def test_04_deposit_during_drawdown(self):
        t = mk()
        t.day("d0", 100 * M, 0, 0)                           # fully invested, equity 100m
        r1 = t.day("d1", 90 * M, 0, 0, flows=[Flow("D", 100 * M)])   # -10%, then +100m at the close
        self.assertEqual(r1.dd, D("0.1"))
        self.assertEqual(r1.equity_post, 190 * M)
        self.assertEqual(r1.u, D("0.9"))
        r2 = t.day("d2", 90 * M, 100 * M, 0)                 # flat next day
        self.assertEqual(r2.dd, D("0.1"))                    # still 10% underwater
        naive = naive_drawdown([100 * M, 190 * M, 190 * M])
        self.assertEqual(naive[-1], D(0))                    # naive says 0%
        self.assertEqual(r2.gate, "PAUSE")                   # TWR gate: 10% >= 6%

    # T05 -- withdrawal during a drawdown: naive says 60%, TWR stays 10%
    def test_05_withdrawal_during_drawdown(self):
        t = mk()
        t.day("d0", 40 * M, 60 * M, 0)
        r1 = t.day("d1", 36 * M, 54 * M, 0, flows=[Flow("W", 50 * M)])   # 100 -> 90 (-10%), withdraw 50m
        self.assertEqual((r1.withdrawn_executed, r1.withdrawal_shortfall), (50 * M, 0))
        self.assertEqual(r1.equity_post, 40 * M)
        self.assertEqual(r1.dd, D("0.1"))
        self.assertEqual(r1.gate, "PAUSE")
        self.assertEqual(naive_drawdown([100 * M, 40 * M])[-1], D("0.6"))   # naive: 60%, wrong

    # T06 -- withdrawal at a new high does not create a false drawdown
    def test_06_withdrawal_at_peak_no_false_drawdown(self):
        t = mk()
        t.day("d0", 50 * M, 50 * M, 0)
        r1 = t.day("d1", 60 * M, 50 * M, 0, flows=[Flow("W", 50 * M)])   # 100 -> 110 (+10%), withdraw 50m
        self.assertEqual((r1.u, r1.dd, r1.equity_post), (D("1.1"), D(0), 60 * M))
        self.assertEqual(naive_drawdown([100 * M, 60 * M])[-1], D("0.4"))   # naive: false 40%

    # T07 -- a deposit never moves the running peak; a later -4% unit-value move is exactly HALF
    def test_07_deposit_does_not_move_peak(self):
        t = mk()
        t.day("d0", 100 * M, 0, 0)
        r1 = t.day("d1", 100 * M, 0, 0, flows=[Flow("D", 900 * M)])      # flat day, 900m deposited at close
        self.assertEqual((r1.u, r1.peak, r1.equity_post), (D(1), D(1), 1000 * M))
        r2 = t.day("d2", 100 * M, 864 * M, 0)    # equity 964m vs 1000m post-flow: -3.6% on the day
        self.assertEqual(r2.dd, D("0.036"))
        self.assertEqual(r2.gate, "FULL")
        r3 = t.day("d3", 100 * M, 860 * M, 0)    # 960m = exactly -4% from peak unit value 1
        self.assertEqual(r3.dd, D("0.04"))
        self.assertEqual(r3.gate, "HALF")

    # T08 -- threshold boundaries are inclusive (>=), exact in Decimal
    def test_08_gate_boundaries(self):
        cases = [(D("0.0399999"), "FULL"), (D("0.04"), "HALF"), (D("0.0599999"), "HALF"),
                 (D("0.06"), "PAUSE"), (D("0.5"), "PAUSE"), (None, "UNKNOWN")]
        for dd, want in cases:
            self.assertEqual(gate_state(dd), want)
        # in VND: 100,000,000 -> 96,000,000 is dd 4% exactly; 96,000,001 is FULL; 95,999,999 is HALF
        for eq, want in [(96_000_001, "FULL"), (96_000_000, "HALF"), (94_000_000, "PAUSE"),
                         (94_000_001, "HALF")]:
            t = mk()
            t.day("a", 100_000_000, 0, 0)         # inception 100m
            t.day("b", eq, 0, 0)                  # close equity = eq, u = eq/100m
            self.assertEqual(t.history[-1].gate, want, eq)

    # T09 -- flow timing: end-of-day booking vs start-of-day sensitivity (documented example)
    def test_09_flow_timing_sensitivity(self):
        # equity 100m (30m stocks + 70m cash); deposit 100m; stocks +10% that day
        # EOD: deposit after the close, r = 103/100 - 1 = 3%
        t = mk()
        t.day("d0", 30 * M, 70 * M, 0)
        r = t.day("d1", 33 * M, 70 * M, 0, flows=[Flow("D", 100 * M)])
        self.assertEqual(r.r, D("0.03"))
        # SOD: the deposit is present all day, r = 203/200 - 1 = 1.5%
        self.assertEqual(twr_sod_return(100 * M, 203 * M, 100 * M), D("0.015"))

    # T10 -- chain-linking: a period return is the ratio of unit values and equals the product of daily returns
    def test_10_chain_linking_exact(self):
        t = mk()
        t.day("d0", 100 * M, 0, 0)
        t.day("d1", 110 * M, 0, 0, flows=[Flow("D", 100 * M)])           # +10%
        t.day("d2", 100 * M, 110 * M - 20 * M, 0)                        # equity 190m -> 190 (flat)
        t.day("d3", 100 * M, 80 * M, 0)                                  # 180m: -5.263%
        daily = [h.r for h in t.history[1:]]
        prod = D(1)
        for x in daily:
            prod *= (1 + x)
        self.assertEqual(t.period_return(0, 3).quantize(D("1e-30")), (prod - 1).quantize(D("1e-30")))
        # month split linking: (1+r[0..1]) * (1+r[1..3]) = 1 + r[0..3]
        a, b = t.period_return(0, 1), t.period_return(1, 3)
        self.assertEqual(((1 + a) * (1 + b) - 1).quantize(D("1e-30")), t.period_return(0, 3).quantize(D("1e-30")))

    # T11 -- unknown start / missing equity is never zero (A16)
    def test_11_missing_equity_is_not_zero(self):
        t = mk()
        r = t.day("d0", None, None, None)
        self.assertEqual((r.status, r.u, r.dd, r.gate), ("UNAVAILABLE", None, None, "UNKNOWN"))
        r = t.day("d1", 100 * M, 0, 0)                      # first known equity = inception, u = 1
        self.assertEqual((r.status, r.u, r.dd, r.gate), ("INCEPTION", D(1), D(0), "FULL"))
        # equity missing mid-series: no return, no peak change, gate UNKNOWN, next day links the gap
        r = t.day("d2", None, None, None)
        self.assertEqual((r.status, r.gate), ("UNAVAILABLE", "UNKNOWN"))
        r = t.day("d3", 95 * M, 0, 0)
        self.assertEqual(r.r, D("-0.05"))
        self.assertIn("GAP_LINKED_1_SESSIONS", r.flags)

    # T12 -- gap containing a flow breaks the TWR segment (the gap's return is excluded, flagged)
    def test_12_gap_with_flow_breaks_segment(self):
        t = mk()
        t.day("d0", 100 * M, 0, 0)
        t.day("d1", None, None, None, flows=[Flow("D", 50 * M)])
        r = t.day("d2", 120 * M, 30 * M, 0)                 # equity 150m, includes the unlocated 50m deposit
        self.assertIn("GAP_WITH_FLOWS_SEGMENT_BREAK", r.flags)
        self.assertEqual(r.u, D(1))                         # no fabricated 50% gain
        self.assertEqual(t.segment, 1)

    # T13 -- tiny balance after a withdrawal: flagged, headline suppressed, units/ratios still exact
    def test_13_tiny_base_and_full_withdrawal_restart(self):
        t = mk()
        t.day("d0", 0, 1000 * M, 0)
        r = t.day("d1", 0, 1000 * M, 0, flows=[Flow("W", 999_500_000)])   # leaves 0.5m
        self.assertEqual(r.equity_post, 500_000)
        r = t.day("d2", 550_000, 0, 0)                      # +10% on a 0.5m base
        self.assertEqual(r.r, D("0.1"))
        self.assertIn("TINY_BASE", r.flags)
        # full withdrawal then re-deposit: unit value carried, no division by zero
        t.day("d3", 0, 550_000, 0, flows=[Flow("W", 550_000)])
        self.assertEqual(t.history[-1].equity_post, 0)
        r = t.day("d4", 0, 0, 0, flows=[Flow("D", 200 * M)])
        self.assertIn("ZERO_BASE_RESTART", r.flags)
        self.assertEqual(r.u, D("1.1"))                     # carried
        r = t.day("d5", 0, 210 * M, 0)
        self.assertEqual(r.r, D("0.05"))

    # T14 -- DELISTED_UNRESOLVED headline mark (50% of last print) is a RETURN, not a flow
    def test_14_delisted_mark_is_return(self):
        t = mk()
        t.day("d0", 100 * M, 900 * M, 0)
        r = t.day("d1", 50 * M, 900 * M, 0)                 # 100m position marked to 50%
        self.assertEqual(r.r, D("-0.05"))
        self.assertEqual((r.dd, r.gate), (D("0.05"), "HALF"))
        self.assertEqual(r.withdrawn_executed, 0)

    # T15 -- dividend between ex-date and payout: receivable avoids a spurious equity dip
    def test_15_dividend_receivable(self):
        # 100m position, 3% cash dividend; raw price drops 3% on the ex-date
        t = mk()
        t.day("d0", 100 * M, 900 * M, 0)
        r_wrong = t.day("ex", 97 * M, 900 * M, 0)           # dividend ignored until payout
        self.assertEqual(r_wrong.r, D("-0.003"))            # spurious -0.3% (a real, false drawdown)
        t2 = mk()
        t2.day("d0", 100 * M, 900 * M, 0)
        r_ok = t2.day("ex", 97 * M, 900 * M, 3 * M)         # entitlement booked as receivable at ex-date
        self.assertEqual(r_ok.r, D(0))
        r_pay = t2.day("pay", 97 * M, 903 * M, 0)           # payout: receivable -> cash, no return
        self.assertEqual(r_pay.r, D(0))

    # T16 -- Modified Dietz vs TWR vs IRR on a large deposit just before a fall
    def test_16_dietz_vs_twr(self):
        # path: day 10 equity 110m, +100m deposit, day 20 equity 189m
        t = mk()
        t.day("d0", 100 * M, 0, 0)
        t.day("d10", 110 * M, 0, 0, flows=[Flow("D", 100 * M)])
        r = t.day("d20", 189 * M, 0, 0)
        self.assertEqual(t.period_return(0, 2).quantize(D("1e-12")), D("-0.01"))   # 1.1 * 0.9 - 1
        md = modified_dietz(100 * M, 189 * M, [(10, 100 * M)], 20)
        self.assertEqual(md.quantize(D("1e-6")), D("-0.073333"))                  # -11 / 150
        irr = irr_period(100 * M, 189 * M, [(10, 100 * M)], 20)
        self.assertTrue(-0.075 < irr < -0.05, irr)          # money-weighted is near MD, far from TWR


if __name__ == "__main__":
    unittest.main(verbosity=2)
