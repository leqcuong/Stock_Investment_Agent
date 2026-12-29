"""Tests for the MF-v1 filter (analysis/factors.py) and the statement facts it uses (spec v6 S23).

Acceptance A-F17-b, A-F18-a, A-F18-b. Synthetic data only: no network, no database.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_factors -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_stock_scanner.analysis import factors as fx  # noqa: E402
from ai_stock_scanner.analysis import features as f  # noqa: E402
from ai_stock_scanner.analysis import fundamentals as fu  # noqa: E402

QS = [f"{y}-Q{q}" for y in range(2023, 2027) for q in (1, 2, 3, 4)][:15]           # 2023-Q1 .. 2026-Q3


def statements(kind="regular", profit=100.0, equity=1000.0, first_seen=None, **lines):
    """Flat quarters; `lines` overrides one line with a list aligned with QS or a constant."""
    base = {"IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY": profit, "IS_NET_PROFIT_AFTER_TAX": profit, "IS_NET_REVENUE": 1000.0,
            "IS_GROSS_PROFIT": 300.0, "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES": 120.0, "BS_TOTAL_ASSETS": 5000.0,
            "BS_EQUITY": equity, "BS_SHORT_TERM_ASSETS": 800.0, "BS_SHORT_TERM_LIABILITIES": 400.0} | lines
    out = {(k[:2], k): dict(zip(QS, v if isinstance(v, list) else [v] * len(QS))) for k, v in base.items()}
    out[("RATIO_Y", "market_cap")] = {"2024": 3000.0, "2025": 4000.0}
    return fu.Statements("X", out, {}, kind, {}, first_seen or {})


def metric(**kw):
    return dict(close=20.0, sma_20=19.0, atr14=0.5, atr14_pct=0.025, at_ceiling=False, hi_52w=21.0, sessions_52w=250, ret_120_20=0.1,
                ret_60=0.05, icb="8300") | kw


def universe(n=40):
    """N00..N39: every price factor rises with the number; sectors of ten names."""
    return {f"N{i:02d}": metric(ret_120_20=i / 100, hi_52w=20 + (n - i) / 10, ret_60=i / 200, icb=f"{i // 10}000") for i in range(n)}


def fact(**kw):
    return dict(type="regular", np_ttm=400.0, equity=1000.0, roe=0.4, f_pass=5, f_n=7, mcap=4000.0, mcap_year=2025, ref_close=20.0) | kw


class PublicOnTheDay(unittest.TestCase):
    def test_a_quarter_is_public_sixty_days_after_its_end_and_the_year_after_105(self):            # A-F17-b
        self.assertEqual(fu.known_on("2025-Q3"), "2025-11-29")
        self.assertEqual(fu.known_on("2025-Q4"), "2026-04-15")
        fs = statements()
        self.assertEqual(fu.known_quarter(fs, "2025-11-15"), "2025-Q2")
        self.assertEqual(fu.known_quarter(fs, "2025-11-30"), "2025-Q3")
        self.assertEqual(fu.known_quarter(fs, "2026-04-14"), "2025-Q3")

    def test_a_quarter_collected_live_is_not_known_before_it_was_seen(self):
        self.assertEqual(fu.known_on("2026-Q4", "2027-05-02T08:00:00.0Z"), "2027-05-02")
        self.assertEqual(fu.known_on("2026-Q4", "2027-01-30T08:00:00.0Z"), "2027-04-15")   # early reports: same rule as the past
        self.assertEqual(fu.known_on("2025-Q3", "2026-12-25T08:00:00.0Z"), "2025-11-29")   # history read later keeps the assumed lag

    def test_too_old_or_absent_statements_are_unknown(self):
        fs = statements()
        self.assertIsNone(fu.known_quarter(fs, "2023-03-01"))
        self.assertEqual(fu.known_quarter(fs, "2027-06-30"), "2026-Q3")
        self.assertIsNone(fu.known_quarter(fs, "2027-08-30"))


class Facts(unittest.TestCase):
    def test_seven_signals_by_hand(self):
        up = [100.0 + 5 * k for k in range(15)]
        fs = statements(IS_NET_PROFIT_AFTER_TAX=up, BS_SHORT_TERM_ASSETS=[800.0 - k for k in range(15)])
        got = fu.facts(fs, "2026-Q3", 2026)
        self.assertEqual(got["signals"], {"roa_positive": True, "cfo_positive": True, "roa_up": True, "cfo_above_profit": False,
                                          "current_ratio_up": False, "gross_margin_up": False, "asset_turnover_up": False})
        self.assertEqual((got["f_pass"], got["f_n"], got["np_ttm"], got["equity"], got["roe"]), (3, 7, 400.0, 1000.0, 0.4))
        self.assertEqual((got["mcap"], got["mcap_year"]), (4000.0, 2025))
        self.assertEqual(fu.facts(fs, "2025-Q3", 2025)["mcap_year"], 2024)                    # never the running year's value

    def test_missing_quarters_leave_signals_out_and_are_not_zero(self):
        got = fu.facts(statements(), "2023-Q4", 2024)
        self.assertEqual(got["np_ttm"], 400.0)
        self.assertEqual([k for k, v in got["signals"].items() if v is not None], ["roa_positive", "cfo_positive", "cfo_above_profit"])
        self.assertIsNone(got["mcap"])
        self.assertIsNone(fu.facts(statements(), "2023-Q3", 2023)["np_ttm"])                  # three quarters are not a year

    def test_momentum_skips_the_last_twenty_sessions(self):
        bars = [f.Day(f"{k:04d}", c, c, c, c, 1e6) for k, c in enumerate([10.0] + [11.0] * 100 + [30.0] * 20)]
        m, _ = f.stock_features(bars, "HOSE")
        self.assertAlmostEqual(m["ret_120_20"], 0.1)
        self.assertEqual(f.stock_features(bars[1:], "HOSE")[1]["ret_120_20"], "INSUFFICIENT_HISTORY")


class Score(unittest.TestCase):
    def test_the_best_name_leads_and_a_loss_removes_it(self):                                     # A-F18-a
        u, fin = universe(), {s: fact() for s in universe()}
        gs = fx.group_scores(u, fin)
        ranked = fx.combine(gs)
        self.assertEqual(fx.select(u, gs, ranked)[0], "N39")
        self.assertEqual(len(fx.select(u, gs, ranked)), 4)                                         # the top tenth of 40
        fin["N39"] = fact(np_ttm=-1.0)
        gs = fx.group_scores(u, fin)
        self.assertEqual(gs["N39"]["excluded"], ["X1_LOSS"])
        self.assertNotIn("N39", fx.select(u, gs, fx.combine(gs)))
        self.assertIn("N39", fx.select(u, gs, fx.combine(gs, ("tech", "sector")), exclude=()))     # the ablation can switch it off

    def test_a_name_without_statements_is_scored_neutral_and_flagged(self):                        # A-F18-b
        u = universe()
        gs = fx.group_scores(u, {})
        self.assertEqual((gs["N39"]["fin"], gs["N39"]["excluded"]), (None, []))
        self.assertIn("FIN_UNKNOWN", gs["N39"]["flags"])
        self.assertAlmostEqual(fx.combine(gs)["N39"][0], (gs["N39"]["tech"] + gs["N39"]["sector"] + 50) / 3, places=3)

    def test_each_exclusion(self):
        for code, m, fin in (("X2_NEG_EQUITY", {}, fact(equity=0.0)), ("X3_VOLATILE", {"atr14_pct": 0.121}, None),
                             ("X4_CEILING", {"at_ceiling": True}, None), ("X5_EXTENDED", {"close": 21.01}, None)):
            self.assertEqual(fx.exclusions(metric(**m), fin), [code])
        self.assertEqual(fx.exclusions(metric(close=21.0), fact()), [])                             # exactly 4 ATR is allowed
        self.assertEqual(fx.exclusions(metric(atr14=None, atr14_pct=None, sma_20=None), None), [])  # unknown breaks nothing

    def test_earnings_yield_moves_the_year_end_value_with_the_price(self):
        self.assertAlmostEqual(fx.earnings_yield(metric(close=25.0), fact()), 400 / 5000)
        self.assertIsNone(fx.earnings_yield(metric(), fact(ref_close=None)))
        u = universe()
        gs = fx.group_scores(u, {s: fact(np_ttm=-5.0 if s == "N00" else 100.0 + int(s[1:]), f_n=0) for s in u})
        self.assertEqual(gs["N00"]["fin"], 0.0)                                                     # a loss scores 0, not a low rank

    def test_a_small_sector_is_neutral_and_a_sector_has_one_value(self):
        u = universe()
        u["N00"]["icb"] = "9999"
        u["N01"]["icb"] = None
        gs = fx.group_scores(u, {})
        for s in ("N00", "N01"):
            self.assertIsNone(gs[s]["sector"])
            self.assertIn("SECTOR_SMALL", gs[s]["flags"])
        self.assertEqual(set(fx._sector({f"A{k}": metric(ret_60=float(k)) for k in range(5)}).values()), {2.0})

    def test_financial_firms_are_ranked_by_roe_among_themselves(self):
        u = universe()
        fin = {s: fact(type="bank", roe=int(s[1:]) / 100, f_n=2, mcap=None) for s in list(u)[:5]}
        gs = fx.group_scores(u, fin)
        self.assertEqual([gs[f"N{k:02d}"]["fin"] for k in range(5)], [10.0, 30.0, 50.0, 70.0, 90.0])
        del fin["N00"]
        self.assertIsNone(fx.group_scores(u, fin)["N04"]["fin"])                                    # four banks: too few to rank

    def test_an_unknown_market_makes_no_new_plan(self):
        self.assertEqual((fx.MAX_PLANS["WEAKER"], fx.MAX_PLANS["UNKNOWN"]), (0, 0))
        self.assertEqual(set(fx.parameters()) >= {"method", "pct_min", "max_plans"}, True)


if __name__ == "__main__":
    unittest.main()
