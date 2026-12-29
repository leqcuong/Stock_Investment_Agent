"""Tests for analysis/commentary.py: each template appears only when its condition holds; neutral wording; checklist.

Synthetic data only. Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_commentary -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_stock_scanner.analysis import commentary as cm  # noqa: E402
from ai_stock_scanner.analysis import factors  # noqa: E402

EXP = "2026-12-24"
T = {"near_stop_pct": 0.03, "atr_lo": 0.03, "atr_hi": 0.12, "min_turnover_vnd": 10e9, "min_ranked": 30, "pct_min": 90.0}
SCORED = dict(score=88.0, score_pct=95.0, risks=[], flags=[])
# A stock about which no template has anything to say: every value sits on a boundary or is unknown.
BASE = dict(d=EXP, sessions=250, close=10.0, prev_close=10.0, chg_1d=0.0, sma_20=10.0, sma_50=10.0, sma_200=10.0,
            dist_sma_20=0.0, dist_sma_50=0.0, dist_sma_200=0.0, ret_5=0.0, ret_20=0.0, ret_60=None, rsi14=50.0,
            macd=0.0, macd_signal=0.0, macd_hist=0.0, atr14_pct=None, vol_ratio=1.0, turnover20_vnd=None,
            at_ceiling=False, at_floor=False, rs_reason=None, rs20=None, rs20_pct=None, exchange="HOSE")
HOLD = dict(ticker="AAA", state="HOLD", flags=[], quantity=1000, avg_cost_vnd=9000.0, unrealised_pct=11.1, stop_vnd=8000)
PLAN = dict(ticker="AAA", entry_session="2026-12-25", entry_cap_vnd=10_200, stop_vnd=9_400, plan_key="AAA-20261224-r0")


def ctx(m=None, h=None, p=None, mk=None, rebased=None, expected=EXP, w=None):
    return cm.Ctx({**BASE, **(m or {})}, h, p, mk or {"state": "UNKNOWN"}, rebased, expected, T, w)


# code -> the context that must produce it
CASES = {
    "R02": ctx({"close": 7.9}, h={**HOLD, "state": "INVALIDATED"}),
    "R03": ctx(h={**HOLD, "state": "EXIT_REVIEW"}),
    "R04": ctx(h={**HOLD, "state": "TAKE_PROFIT_REVIEW"}),
    "R01": ctx({"close": 8.2}, h=HOLD),
    "R05": ctx(h={**HOLD, "flags": ["NO_PLAN"], "stop_vnd": None}),
    "R06": ctx({"at_floor": True}),
    "R07": ctx({"at_ceiling": True}),
    "R08": ctx({"ret_5": -0.12}),
    "R09": ctx(mk={"state": "WEAKER", "breadth": 0.3, "vnindex_above_sma50": False}),
    "R10": ctx({"risks": ["X1_LOSS", "X3_VOLATILE", "X4_CEILING"], "flags": []}),
    "D05": ctx({"risks": [], "flags": ["FIN_UNKNOWN"]}),
    "T01": ctx({"close": 11.0, "sma_20": 10.5, "dist_sma_20": 0.048}),
    "T03": ctx({"close": 11.0, "dist_sma_20": 0.1}),
    "T08": ctx({"close": 11.0, "sma_50": None, "dist_sma_20": 0.1}),
    "T02": ctx({"close": 9.0, "sma_50": 8.0, "dist_sma_20": -0.1}),
    "T04": ctx({"sma_200": 9.0, "dist_sma_200": 0.111}),
    "T05": ctx({"sma_200": 11.0, "dist_sma_200": -0.09}),
    "T06": ctx({"macd": 0.3, "macd_signal": 0.2, "macd_hist": 0.1}),
    "T07": ctx({"macd": 0.1, "macd_signal": 0.2, "macd_hist": -0.1}),
    "S01": ctx({"rs20": 0.1, "rs20_pct": 95.0}),
    "S02": ctx({"rs20": 0.01, "rs20_pct": 60.0}),
    "S03": ctx({"rs20": -0.05, "rs20_pct": 20.0}),
    "S07": ctx({"rs20": 0.02}),
    "S10": ctx({"rs_reason": "BELOW_LIQUIDITY_GATE"}),
    "S04": ctx({"ret_20": 0.05, "ret_60": 0.1}),
    "S05": ctx({"rsi14": 75.0}),
    "S06": ctx({"rsi14": 25.0}),
    "S08": ctx(mk={"state": "STRONGER", "breadth": 0.7, "vnindex_above_sma50": True}),
    "S09": ctx(mk={"state": "MIXED", "breadth": 0.4, "vnindex_above_sma50": True}),
    "V01": ctx({"atr14_pct": 0.15}),
    "V02": ctx({"atr14_pct": 0.02}),
    "V03": ctx({"atr14_pct": 0.05}),
    "V04": ctx({"vol_ratio": 2.5}),
    "V05": ctx({"vol_ratio": 0.4}),
    "L01": ctx({"turnover20_vnd": 3e9}),
    "L02": ctx({"turnover20_vnd": 120e9}),
    "P01": ctx(h=HOLD),
    "P02": ctx(p=PLAN),
    "P03": ctx({"exchange": "UPCOM", "close": 11.0, **SCORED}),
    "W01": ctx(w={"state": "ENTRY_SETUP", "reasons": ["SETUP"]}),
    "W02": ctx(w={"state": "WEAKENING", "reasons": ["WAS_SETUP"]}),
    "W03": ctx(w={"state": "WAIT", "reasons": ["MISSING_C2"]}),
    "W04": ctx(w={"state": "INSUFFICIENT_DATA", "reasons": ["STALE_DATA"]}),
    "W05": ctx(w={"state": "HELD", "reasons": ["HELD"]}),
    "D07": ctx({"close": None, "d": None, "sessions": 0}),
    "D01": ctx(rebased="2026-12-20"),
    "D02": ctx({"d": "2026-12-22"}),
    "D03": ctx({"sessions": 12}),
    "D04": ctx({"sessions": 120, "sma_200": None, "dist_sma_200": None}),
}


def codes(c):
    return [x["code"] for x in cm.comments(c)]


class Templates(unittest.TestCase):
    def test_every_template_has_a_case(self):
        self.assertEqual(sorted(CASES), sorted(cm.CODES))
        self.assertEqual(len(set(cm.CODES)), len(cm.CODES))

    def test_the_neutral_stock_gets_no_sentence(self):
        self.assertEqual(cm.comments(ctx()), [])

    def test_each_template_appears_only_when_its_condition_holds(self):
        for code, c in CASES.items():
            with self.subTest(code=code):
                self.assertIn(code, codes(c))
                self.assertNotIn(code, codes(ctx()))

    def test_mutually_exclusive_templates(self):
        for c in CASES.values():
            got = set(codes(c))
            for group in (("T01", "T02", "T03", "T08"), ("T04", "T05"), ("S01", "S02", "S03", "S07", "S10"),
                          ("V01", "V02", "V03"), ("L01", "L02"), ("R09", "S08", "S09"), ("D03", "D04"),
                          ("W01", "W02", "W03", "W04", "W05")):
                self.assertLessEqual(len(got & set(group)), 1, (group, got))

    def test_watch_texts(self):                                                 # A-F2-b
        self.assertEqual(cm.comments(CASES["W02"])[0]["text"], "Theo dõi: điều kiện thiết lập yếu đi (phiên trước đạt thiết lập).")
        self.assertEqual(cm.comments(CASES["W03"])[0]["text"], "Theo dõi: chờ, chưa đạt C2.")

    def test_numbers_come_from_the_snapshot(self):
        text = cm.comments(CASES["R01"])[0]["text"]
        self.assertEqual(text, "Giá 8.200 cách điểm cắt lỗ 8.000 chỉ 2,5%.")
        self.assertIn("RS20 phân vị 95", cm.comments(CASES["S01"])[0]["text"])
        self.assertIn("120 tỷ", cm.comments(CASES["L02"])[0]["text"])

    def test_no_advice_words(self):                                            # A-F1-e
        for code, c in CASES.items():
            for x in cm.comments(c):
                self.assertFalse(any(w in x["text"].lower() for w in cm.FORBIDDEN), (code, x["text"]))
        for x in cm.checklist(ctx()):
            self.assertFalse(any(w in x["label"].lower() for w in cm.FORBIDDEN))
        self.assertTrue(any(w in cm.DISCLAIMER.lower() for w in cm.FORBIDDEN))   # the only place such words appear

    def test_risk_comes_first(self):
        out = cm.comments(ctx({"close": 9.0, "sma_50": 8.0, "dist_sma_20": -0.1, "ret_5": -0.15, "turnover20_vnd": 50e9}))
        self.assertEqual(out[0]["code"], "R08")
        self.assertEqual([x["block"] for x in out], sorted((x["block"] for x in out), key=cm.BLOCK_ORDER.get))

    def test_stale_data_marks_every_sentence(self):                            # A-F1-a
        c = ctx({"d": "2026-12-22", "close": 9.0, "dist_sma_20": -0.1, "sma_50": 8.0})
        out = cm.comments(c)
        self.assertTrue(out)
        self.assertTrue(all(x["text"].endswith("(dữ liệu ngày 22/12/2026)") for x in out))
        self.assertIs(next(x for x in cm.checklist(c) if x["id"] == "C6")["ok"], False)


class Checklist(unittest.TestCase):
    def test_unknown_is_never_counted_as_met(self):
        crit = cm.checklist(ctx())
        ok = {x["id"]: x["ok"] for x in crit}
        self.assertEqual(ok, {"C1": False, "C2": None, "C3": None, "C4": None, "C5": True, "C6": True, "C7": None})
        self.assertEqual(cm.met(crit), "2/7")

    def test_all_met(self):
        c = ctx({"close": 11.0, "turnover20_vnd": 20e9, "atr14_pct": 0.04, **SCORED},
                mk={"state": "MIXED"})
        self.assertEqual(cm.met(cm.checklist(c)), "7/7")
        self.assertIs(cm.checklist(ctx(mk={"state": "WEAKER"}))[6]["ok"], False)

    def test_a_broken_risk_rule_is_a_note_only(self):                          # ADR-014
        text = cm.comments(CASES["R10"])[0]["text"]
        self.assertEqual(text, "Rủi ro cần xem (không dùng để loại mã): lợi nhuận cổ đông mẹ 4 quý gần nhất không dương; "
                               "ATR14 vượt 12% mỗi phiên.")
        self.assertEqual(set(cm.RISK_TEXT) | {"X4_CEILING"}, set(factors.EXCLUSIONS))


class Formats(unittest.TestCase):
    def test_vietnamese_number_formats(self):
        self.assertEqual(cm.vnd(49660), "49.660")
        self.assertEqual(cm.pct(0.021), "+2,1%")
        self.assertEqual(cm.pct(-0.5, 0, False), "-50%")
        self.assertEqual(cm.num(1234.5), "1.234,5")
        self.assertEqual(cm.bn(3.25e9), "3,2 tỷ")
        self.assertEqual(cm.vn_date("2026-12-24"), "24/12/2026")

    def test_render_text(self):
        c = CASES["S01"]
        row = {"symbol": "AAA", "session": EXP, "vintage": 0, "metrics": {**c.m, "ceiling_vnd": 10_700, "floor_vnd": 9_300},
               "criteria": cm.checklist(c), "comments": cm.comments(c), "groups": []}
        text = cm.render_text(row, {"state": "MIXED"})
        self.assertIn("SỨC MẠNH TƯƠNG ĐỐI", text)
        self.assertIn("BẢNG 7 TIÊU CHÍ", text)
        self.assertIn("trần 10.700 / sàn 9.300", text)
        self.assertTrue(text.endswith(cm.DISCLAIMER))


if __name__ == "__main__":
    unittest.main()
