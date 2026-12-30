"""Tests for the statement score of the "Hồ sơ" tab (spec v7 S33).

Acceptance A-F25-a, A-F25-b. No network, no real data.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_scorecard -v
"""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_board import BoardCase  # noqa: E402
from test_factors import QS, statements  # noqa: E402
from test_fundamentals import company, make_fund  # noqa: E402

from ai_stock_scanner.analysis import commentary as cm  # noqa: E402
from ai_stock_scanner.analysis import fundamentals as fu  # noqa: E402
from ai_stock_scanner.analysis import scorecard as sc  # noqa: E402

TODAY = dt.date(2026, 11, 20)
PARENT = fu.PARENT_PROFIT


def rising(first, step):
    return [first + step * k for k in range(len(QS))]


def good(**kw):
    """A company that answers yes to nine questions; P/E needs a sector median."""
    return statements(**{PARENT: rising(100.0, 5), "IS_NET_PROFIT_AFTER_TAX": rising(100.0, 5), "IS_NET_REVENUE": rising(1000.0, 10),
                         "IS_GROSS_PROFIT": rising(300.0, 10), "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES": 400.0, "BS_TOTAL_LIABILITIES": 800.0,
                         "BS_SHORT_TERM_ASSETS": rising(800.0, 5), "IS_BASIC_EARNINGS_PER_SHARE": 1000.0} | kw)


def bank(**kw):
    return statements("bank", **{PARENT: rising(100.0, 5), "IS_TOTAL_OPERATING_INCOME": rising(500.0, 10), "IS_NET_INTEREST_INCOME": rising(400.0, 5),
                                 "IS_OPERATING_EXPENSES": -200.0, "IS_OPERATING_PROFIT_BEFORE_PROVISION_FOR_CREDIT_LOSSES": rising(300.0, 10),
                                 "IS_PROVISION_FOR_CREDIT_LOSSES": -80.0, "BS_TOTAL_LIABILITIES": 4000.0, "BS_CUSTOMER_DEPOSITS": rising(3000.0, 100),
                                 "BS_LOANS_TO_CUSTOMERS": rising(3000.0, 50)} | kw)


def card(fs, close=20.0, **kw):
    return sc.card(fs, fu.metrics(fs, close_kvnd=close), TODAY, **kw)


def points(c):
    return {x["n"]: x["points"] for x in c["items"]}


class Score(unittest.TestCase):
    def test_a_good_company_and_a_good_bank(self):
        c = card(good(), sector=10.0)                                                # P/E 20,000 / 4,000 = 5
        self.assertEqual((c["score"], c["word"], c["counted"]), (10.0, "Khá", 10), c["items"])
        b = card(bank(), pb=1.0, sector=1.2)
        self.assertEqual((b["score"], b["counted"]), (10.0, 10), b["items"])
        self.assertIn(sc.NO_NPL, b["checks"])

    def test_a_missing_figure_leaves_the_scale_and_is_not_a_zero(self):                # A-F25-a
        fs = good()
        for line in ("BS_SHORT_TERM_ASSETS",):
            del fs.lines[("BS", line)]
        c = card(fs)                                                                 # no sector median either
        self.assertEqual((points(c)[9], points(c)[10], c["counted"], c["score"]), (None, None, 8, 10.0))
        for key in (("CF", "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES"),):
            del fs.lines[key]
        c = card(fs)
        self.assertEqual((c["counted"], c["score"], c["word"]), (6, None, "Chưa đủ số liệu"))

    def test_half_points_and_words(self):
        self.assertEqual([sc.word(x) for x in (6.0, 5.9, 4.0, 3.9)], ["Khá", "Trung bình", "Trung bình", "Yếu"])
        self.assertEqual(points(card(good(BS_TOTAL_LIABILITIES=1500.0)))[8], 0.5)
        self.assertEqual(points(card(good(BS_TOTAL_LIABILITIES=2500.0)))[8], 0.0)
        self.assertEqual([sc._steps(x, 0.15, 0.10, high=True) for x in (0.15, 0.12, 0.05)], [1.0, 0.5, 0.0])

    def test_a_loss_is_not_flattered_by_its_cash_flow_or_its_price(self):
        c = card(good(**{PARENT: -50.0, "IS_NET_PROFIT_AFTER_TAX": -50.0, "IS_BASIC_EARNINGS_PER_SHARE": -500.0}), sector=10.0)
        self.assertEqual({n: points(c)[n] for n in (1, 2, 6, 10)}, {1: 0.0, 2: 0.0, 6: None, 10: 0.0})
        self.assertIn("EPS 4 quý tới Q3/2026 không dương", " ".join(x["text"] for x in c["items"]))

    def test_negative_equity_scores_zero_for_debt(self):
        c = card(good(BS_EQUITY=-10.0))
        self.assertEqual(points(c)[8], 0.0)
        self.assertIn("Vốn chủ sở hữu âm cuối Q3/2026", c["weak"])

    def test_securities_and_insurance_use_six_items(self):
        fs = statements("securities", **{PARENT: rising(100.0, 5), "IS_REVENUE": rising(500.0, 5), "BS_TOTAL_LIABILITIES": 800.0, "IS_BASIC_EARNINGS_PER_SHARE": 1000.0})
        c = card(fs, sector=10.0)
        self.assertEqual(tuple(points(c)), (1, 2, 3, 4, 8, 10))
        self.assertEqual((c["counted"], c["score"]), (6, 10.0))
        self.assertIsNotNone(next(m for m in fu.metrics(fs, close_kvnd=20.0) if m["id"] == "M01")["value"])      # their own revenue line


class Sentences(unittest.TestCase):
    def test_every_sentence_has_the_figure_of_the_metrics_tab_and_a_period(self):      # A-F25-b
        fs = good(BS_TOTAL_LIABILITIES=2500.0)
        mets = {m["id"]: m for m in fu.metrics(fs, close_kvnd=20.0)}
        c = card(fs, sector=4.0)
        text = {x["n"]: x["text"] for x in c["items"]}
        for n, want in ((2, cm.pct(mets["M02"]["value"], 1, False)), (3, cm.pct(mets["M01"]["value"], 1, False)), (4, fu.fmt(mets["M06"])),
                        (8, cm.num(mets["M10"]["value"], 2)), (9, cm.num(mets["M08"]["value"], 2)), (10, cm.num(mets["M15"]["value"], 2))):
            self.assertIn(want, text[n])
        self.assertEqual((len(c["strong"]), len(c["weak"])), (3, 2))
        for x in c["strong"] + c["weak"]:
            self.assertRegex(x, r"\d")
            self.assertTrue("Q3/2026" in x or x.startswith("P/E"), x)

    def test_checks_name_what_the_figures_cannot_settle(self):
        out = card(good(BS_TOTAL_LIABILITIES=2500.0, CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES=-10.0))["checks"]
        self.assertTrue(any("gấp 2,50 lần vốn chủ" in x for x in out) and any("dòng tiền kinh doanh âm" in x for x in out), out)
        words = " ".join(out + [x["label"] for x in card(good())["items"]] + [x["label"] for x in card(bank())["items"]]).lower()
        self.assertFalse([w for w in cm.FORBIDDEN if w in words])

    def test_medians_need_five_peers_and_never_mix_banks_with_others(self):
        rows = [{"symbol": f"A{k}", "icb": "8700", "type": "regular", "pe": 10.0 + k, "pb": None} for k in range(5)]
        rows += [{"symbol": "EVF", "icb": "8700", "type": "bank", "pe": None, "pb": 0.8}, {"symbol": "BID", "icb": "8300", "type": "bank", "pe": None, "pb": 1.0},
                 {"symbol": "LOS", "icb": "8700", "type": "regular", "pe": None, "pb": None}]
        v = sc.valuations(rows)
        self.assertEqual(v, {"pe": {"8700": 12.0}, "pb": {}, "bank_pb": {"EVF": 0.8, "BID": 1.0}})
        self.assertEqual(sc.peers(v, "EVF", "8700", "bank"), {"pb": 0.8, "sector": None})
        self.assertEqual(sc.peers({}, "A1", "8700", "regular"), {"pb": None, "sector": None})

    def test_wind(self):
        s = [{"icb": "1", "median_rs20": 0.021}, {"icb": "2", "median_rs20": -0.03}, {"icb": "3", "median_rs20": 0.0}, {"icb": "4", "median_rs20": None}]
        self.assertEqual([sc.wind(s, k)[0] for k in ("1", "2", "3", "4", "9")], ["Thuận", "Ngược", "Trung tính", "chưa đủ mã", "chưa đủ mã"])


class ProfileTab(BoardCase):
    def test_it_is_the_first_tab_and_says_what_is_missing(self):
        f, ln = company("S30")
        make_fund(self.s.fundamentals_db, fetches=f, lines=ln)
        t = self.board(g="all", t="S30").text
        for x in ("Hồ sơ", "Điểm báo cáo tài chính", "kỳ Q3/2026", "Gió ngành", "So VN-Index", "Hạng RS20", "Từng mục", "không vào bộ lọc hay kế hoạch mua"):
            self.assertIn(x, t)
        self.assertIn("Chưa có báo cáo tài chính cho mã này", self.board(g="all", t="S31").text)


if __name__ == "__main__":
    unittest.main()
