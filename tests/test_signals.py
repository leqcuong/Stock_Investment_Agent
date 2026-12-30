"""Tests for the price signals (spec v7 F23, S31): the definitions on real prices, no look-ahead, and what the board, the chart
and the phone message show of them. DXG, BID and KLB prices of 2026 are copied here; no database of the user is read.

Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_signals -v
"""
import json
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_board import NOW, SESSION, BoardCase  # noqa: E402

from ai_stock_scanner.alerts import message as mg  # noqa: E402
from ai_stock_scanner.analysis import chart as ch  # noqa: E402
from ai_stock_scanner.analysis import signals as sg  # noqa: E402
from ai_stock_scanner.analysis import snapshot as sn  # noqa: E402
from ai_stock_scanner.analysis.features import Day, ema_series  # noqa: E402

# "yymmdd open high low close volume(thousand)", thousand VND
DXG = (
    "260820 10.95 11.05 10.85 10.85 2905|260821 10.85 11.55 10.8 11.55 13139|260824 11.6 12 11.45 11.8 23483|260825 11.8 11.9 "
    "11.65 11.8 6015|260826 11.8 12.1 11.75 12.05 15763|260827 12 12.15 11.9 12.1 7491|260828 12 12.15 11.9 12.1 6620|260903 11.85 "
    "11.95 11.65 11.8 11453|260904 11.8 11.8 11.3 11.8 23867|260907 11.65 11.7 11.45 11.5 9468|260908 11.45 11.6 11.15 11.5 "
    "14242|260909 11.35 11.45 11.1 11.3 10703|260910 11.2 11.35 11.1 11.25 7339|260911 11.1 11.15 10.7 10.75 15177|260914 10.65 "
    "10.9 10.5 10.75 7583|260915 10.75 10.85 10.6 10.75 5332|260916 10.6 10.7 10.3 10.55 10689|260917 10.3 11.2 10.3 10.8 "
    "14399|260918 10.9 10.9 10.6 10.6 10509|260921 10.8 10.8 10.5 10.55 5454|260922 10.55 10.7 10.45 10.6 5315|260923 10.6 10.7 "
    "10.35 10.6 5687|260924 10.45 10.55 10.1 10.15 13581|260925 10.15 10.25 10.05 10.1 7013|260928 10.1 10.25 9.82 10.2 "
    "15049|260929 10.15 10.35 10 10.15 7320|260930 10.2 10.25 10.1 10.15 6864|261001 10.15 10.25 10 10.2 4662|261002 10.1 10.2 "
    "9.98 9.99 5063|261005 9.96 10.05 9.75 9.98 11810|261006 9.91 9.98 9.3 9.91 16707|261007 9.91 9.95 9.75 9.78 4574|261008 9.73 "
    "9.78 9.6 9.61 6193|261009 9.48 10.15 9.37 9.75 12419|261012 9.8 10.05 9.8 9.9 6323|261013 9.88 10.1 9.88 10 7909|261014 10 "
    "10.05 9.89 10 2568|261015 9.98 10.35 9.96 10.25 13619|261016 10.25 10.35 10 10.15 9690|261019 10.35 10.5 10.2 10.25 "
    "14842|261020 10.3 10.35 10.05 10.25 6309|261021 10.3 10.75 10.3 10.55 24573|261022 10.6 10.65 10.4 10.6 7944|261023 10.5 "
    "10.65 10.45 10.45 6278|261026 10.55 10.6 10.1 10.1 10314|261027 10.1 10.2 10 10 10341|261028 10.1 10.1 9.82 9.99 10360|261029 "
    "9.99 10 9.86 9.88 6841|261030 10 10.3 9.98 10.1 13497|261102 10.1 10.15 9.75 9.86 6991|261103 10 10.05 9.86 9.9 3726|261104 "
    "9.89 10.55 9.88 10.55 38609|261105 10.65 10.8 10.45 10.75 14155|261106 10.55 11.05 10.45 11 31642|261109 11.05 11.05 10.7 "
    "10.95 10909|261110 11.1 11.45 11 11.4 18907|261111 11.35 11.35 11.1 11.3 7694|261112 11.35 11.35 11 11.1 14306|261113 11.05 "
    "11.15 10.9 11.1 10809|261116 11.05 11.15 10.9 10.95 10209|261117 10.85 11.15 10.8 11.15 9097|261118 11.05 11.35 11 11.15 "
    "9616|261119 11.15 11.2 10.95 11.1 7503|261120 10.95 11.05 10.65 10.95 10307|261123 10.9 11 10.75 10.85 4502|261125 10.9 11 "
    "10.5 10.5 7046|261126 10.4 10.5 10.15 10.15 13706|261127 10.25 10.4 10.1 10.4 7597|261130 10.5 10.5 10.3 10.4 3613|261201 "
    "10.4 10.45 10.3 10.3 2817|261202 10.35 10.35 10.15 10.15 4480|261203 10.1 10.25 10.05 10.15 4336|261204 10.15 10.35 10 10.3 "
    "5575|261207 10.2 10.3 10.15 10.25 1728|261208 10.1 10.25 9.99 10.05 5526|261209 10 10.25 9.92 10.2 6387|261210 10.2 10.25 "
    "10.1 10.2 2956|261211 10.05 10.2 9.94 9.94 4876|261214 9.96 10.05 9.94 9.99 4358|261215 9.98 10.05 9.85 10.05 7165|261216 "
    "9.99 10.15 9.8 10.1 4275|261217 10.1 10.3 10 10.05 4699|261218 10.1 10.2 9.6 9.61 11890|261221 9.75 9.8 9.16 9.21 "
    "11695|261222 9.12 9.5 9 9.48 8118|261223 9.54 10.05 9.47 9.66 13587|261224 9.49 9.49 8.99 8.99 7643|261225 8.88 9.59 8.87 9.2 "
    "7729|261228 9.13 9.35 8.56 8.56 14283|261229 8.3 9.15 8.28 9.1 12904")
BID = (
    "30.349 30.151 30.151 30.072 30.984 31.341 31.024 31.143 30.825 30.349 30.432 30.517 30.263 30.39 31.28 31.28 31.111 31.28 "
    "31.323 31.238 30.899 30.941 30.517 30.687 30.856 30.814 30.178 30.305 31.195 30.814 31.111 30.305 30.687 30.687 30.814 30.432 "
    "30.305 30.305 30.432 30.475 30.051 29.5 29.33 29.33 29.246 28.737 28.737 28.695 28.271 28.059 28.144 28.779 28.525 28.525 "
    "28.907 28.652 29.034 28.61 28.525 28.525 28.695 28.313 27.126 26.872 27.508 27.338 27.084 27.169 27.296 27.508 27.211 26.999 "
    "26.83 26.279 25.77 25.897 25.473 25.516 25.261 24.668 24.88 25.601 25.601 25.346 25.092 25.346 24.88 24.5 25.1 24.75 24.5 "
    "24.3 24.8 24.55 24.4 24.85 24.1 23.65 23.15 23.05 23 22.1 23.05")
KLB = (
    "11.5 12.05 12.75 12.85 13.1 12.9 12.7 12.55 12.5 12.2 12.3 12.3 12.35 12.4 12.55 12.4 12.2 12.3 12.2 12.2 12.3 12.3 11.9 12 "
    "12.15 12.35 12.05 11.85 12.05 12.1 12.1 12.8 12.55 12.55 12.75 12.55 12.4 12.05 11.95 11.7 11.75 11.65 11.45 11.2 11.2 11.1 "
    "10.95 10.95 11 10.95 10.95 11 11.15 11 11.35 11.15 11.35 11.3 11.05 10.95 10.9 10.55 10.25 10.3 10.4 10.45 10.3 10.2 10.3 "
    "10.3 10.3 10.35 10.4 10.35 10.25 10.25 10.2 10.2 10.9 11.45 12.25 13 13.35 13.55 14.45 15.45 16.5 17.65 18.85 18.9 19 20.3 "
    "21.7 22 22.3 22.9 24.5 25.9 26.4 26.4 26.75 27.45 28.25")


def dxg() -> list[Day]:
    out = []
    for x in DXG.split("|"):
        d, *v = x.split()
        out.append(Day(f"20{d[:2]}-{d[2:4]}-{d[4:]}", *map(float, v[:4]), int(v[4]) * 1000))
    return out


def flat(n=30, price=10.0, volume=100) -> list[Day]:
    return [Day(f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}", price, price, price, price, volume) for i in range(n)]


def then(days, *bars) -> list[Day]:
    return days + [Day(f"2027-01-{i + 1:02d}", *b) for i, b in enumerate(bars)]


class Definitions(unittest.TestCase):
    def test_dxg_crosses_on_the_known_days(self):                                    # A-F23-a
        got = {(m["d"], m["code"]) for m in sg.marks(dxg())}
        for d in ("2026-10-15", "2026-10-19", "2026-11-04"):
            self.assertIn((d, "S_UP"), got)
        for d in ("2026-10-16", "2026-10-26", "2026-11-25"):
            self.assertIn((d, "S_DOWN"), got)
        self.assertEqual(len([1 for d, c in got if c in ("S_UP", "S_DOWN") and d >= "2026-10-01"]), 6)

    def test_ema20_of_three_names(self):                                             # A-F23-b
        for closes, want in ((BID, 24.10), ([x.close for x in dxg()], 9.66), (KLB, 22.12)):
            xs = [float(x) for x in closes.split()] if isinstance(closes, str) else closes
            self.assertEqual(round(ema_series(xs, 20)[-1], 2), want)

    def test_a_cut_history_gives_the_same_signal(self):                              # A-F23-c
        rnd, days = random.Random(5), dxg()
        full = {m["d"]: m for m in sg.marks(days)}
        for i in rnd.sample(range(25, len(days)), 20):
            cut = {m["d"]: m for m in sg.marks(days[:i + 1])}
            self.assertEqual(cut.get(days[i].d), full.get(days[i].d), days[i].d)

    def codes(self, days):
        return [m["code"] for m in sg.marks(days)]

    def test_each_rule_on_a_small_case(self):
        base = flat()
        self.assertEqual(self.codes(base), [])
        self.assertEqual(self.codes(then(base, (10, 10.5, 10, 10.4, 100))), ["S_UP"])                    # wins over S_BREAK
        self.assertEqual(self.codes(then(base, (10, 10, 9.5, 9.6, 100))), ["S_DOWN"])
        up = then(base, (10, 10.5, 10, 10.4, 100), (10.4, 10.9, 10.4, 10.8, 100))
        self.assertEqual(self.codes(up), ["S_UP", "S_BREAK"])
        self.assertEqual(self.codes(then(base, (10, 12, 10, 12, 100))), ["S_UP"])
        low = then(base, (10, 10, 9.5, 9.6, 100), (9.5, 9.7, 9.3, 9.68, 100))
        self.assertEqual(self.codes(low), ["S_DOWN", "S_LOW"])
        fail = then(base, (10, 10, 9.5, 9.6, 100), (9.5, 9.7, 9.3, 9.68, 100), (9.6, 9.6, 9.1, 9.2, 100), (9.2, 9.2, 8.9, 9.0, 100))
        self.assertEqual(self.codes(fail), ["S_DOWN", "S_LOW", "S_LOWFAIL"])                             # it fails once

    def test_a_day_without_trades_has_no_signal(self):
        self.assertEqual(self.codes(then(flat(), (10, 10.5, 10, 10.4, 0))), [])

    def test_levels_filter_rising_signals_by_volume_and_trend(self):                 # F23.2
        def levels(volume):
            return sg.marks(then(flat(), (10, 10.5, 10, 10.4, volume)))[0]["levels"]
        self.assertEqual((levels(149), levels(150)), ("L", "LVC"))
        self.assertEqual(sg.marks(then(flat(), (10, 10, 9.5, 9.6, 1)))[0]["levels"], "LVC")               # a falling one is always shown
        self.assertEqual({m["d"]: m["levels"] for m in sg.marks(dxg())}["2026-11-04"], "LV")            # volume, but EMA10 below EMA20

    def test_reference_levels(self):                                                 # F23.3
        days = dxg()
        refs = {r["kind"]: r["price"] for r in sg.references(days, sg.marks(days))}
        self.assertEqual((round(refs["back"], 2), refs["wrong"]), (9.66, 8.28))
        above = then(flat(), (10, 10.5, 10, 10.4, 100))
        self.assertEqual([r["kind"] for r in sg.references(above, sg.marks(above))], ["wrong"])

    def test_chart_names_every_signal(self):
        days = then(flat(), *((10 + i, 11 + i, 10 + i, 11 + i, 100) for i in range(5)))
        marks = [m for m in ch.payload(days)["signals"] if m["code"] == "S_BREAK"]
        self.assertGreater(len(marks), 2)
        self.assertEqual({m["name"] for m in marks}, {sg.SIGNALS["S_BREAK"].name})
        self.assertEqual(ch.payload(days, weekly_bars=True)["signals"], [])


class OnTheBoard(BoardCase):
    def bend(self):
        """S20 falls below its EMA20 on the newest session, S21 the session before (its last bar is missing)."""
        import sqlite3
        c = sqlite3.connect(self.s.crawl_db)
        prev = c.execute("SELECT MAX(d) FROM daily_bars WHERE symbol='S21' AND d<?", (SESSION,)).fetchone()[0]
        c.execute("UPDATE daily_bars SET open=close*0.95, high=close*0.95, low=close*0.94, close=close*0.945 WHERE symbol='S20' AND d=?", (SESSION,))
        c.execute("UPDATE daily_bars SET open=close*0.95, high=close*0.95, low=close*0.94, close=close*0.945 WHERE symbol='S21' AND d=?", (prev,))
        c.execute("DELETE FROM daily_bars WHERE symbol='S21' AND d=?", (SESSION,))
        c.commit()
        c.close()

    def test_board_and_chart_agree_and_old_prices_have_no_signal_today(self):         # A-F23-d, A-F23-e
        from ai_stock_scanner.alerts import run as rn
        self.bend()
        rn.run_scan(self.s, now=NOW)
        _, b = self.api("board", g="signal")
        got = {r["symbol"]: r["metrics"]["signals"][-1] for r in b["rows"]}
        self.assertEqual(got["S20"]["code"], "S_DOWN")
        self.assertNotIn("S21", got)
        for t, m in got.items():
            last = self.api("bars", t=t)[1]["signals"][-1]
            self.assertEqual((last["d"], last["code"]), (m["d"], m["code"]))
        t = self.board(g="signal", t="S20", tab="sg").text
        self.assertIn("đã chốt 11/12", t)
        self.assertIn('<span class="sig dn">Mất EMA20</span>', t)
        self.assertIn('data-lv="V"', t)
        self.assertIn("Mất EMA20", self.get("/signals", g="signal").text)

    def test_no_reference_level_beside_a_plan(self):                                 # F23.3
        kinds = {x["kind"] for x in self.api("bars", t="S30")[1]["lines"]}
        self.assertTrue({"entry", "stop"} <= kinds and not {"back", "wrong"} & kinds)
        self.assertTrue({"back", "wrong"} & {x["kind"] for x in self.api("bars", t="S20")[1]["lines"]})

    def test_signals_change_no_group_no_ranking_and_no_plan(self):                    # A-F23-f
        def rows():
            return {r["symbol"]: ([g for g in r["groups"] if g != "signal"], r["criteria"], r["comments"],
                                  {k: x for k, x in r["metrics"].items() if k != "signals"}) for r in sn.build_snapshot(self.s, session=SESSION).rows}
        self.bend()
        with_signals = rows()
        with mock.patch.object(sg, "marks", return_value=[]):
            self.assertEqual(json.dumps(rows(), sort_keys=True), json.dumps(with_signals, sort_keys=True))

    def test_a_snapshot_without_signals_still_renders(self):
        with mock.patch("ai_stock_scanner.ui.board.today_signal", wraps=lambda m: None):
            self.assertEqual(self.board(g="all", t="S20").status, 200)
        from ai_stock_scanner.ui import board as bd
        from ai_stock_scanner.ui import panel as pn
        self.assertIsNone(bd.today_signal({"d": SESSION}))
        self.assertIn("Chưa có tín hiệu", pn._signals({"metrics": {}}, {}))


class OnThePhone(unittest.TestCase):
    def rows(self):
        def row(t, code, value, mean=30e9):
            return {"symbol": t, "groups": ["signal"], "metrics": {"signals": [{"d": SESSION, "code": code, "levels": "L", "vol": 1}],
                                                                   "value_vnd": value, "turnover20_mean_vnd": mean}}
        return [row(f"A{i:02d}", "S_UP", i * 1e9) for i in range(9)] + [row("BID", "S_LOW", 9e9), row("TNY", "S_DOWN", 1e8, 6e8),
                                                                     {"symbol": "OLD", "groups": ["data"], "metrics": {}}]

    def test_signals_are_reported_without_becoming_plans(self):                       # owner decision H2
        s = mg.signals_today(self.rows(), {"BID"}, {})
        self.assertEqual(s, {"mine": [{"t": "BID", "code": "S_LOW"}], "by": [{"code": "S_UP", "n": 9, "t": ["A08", "A07", "A06", "A05", "A04", "A03"], "past": None}]})
        text = "\n".join(mg._signals({"stale": False, "signals": s}))
        for want in ("TÍN HIỆU GIÁ (10), chỉ để quan sát, không phải kế hoạch mua", "• Mã của bạn: BID bật từ đáy", "• Vượt EMA20 (9): A08, A07"):
            self.assertIn(want, text)
        self.assertNotIn("TNY", text)                                                  # too thin to report
        self.assertEqual(mg._signals({"stale": True, "signals": s}), [])
        self.assertEqual(mg._signals({"stale": False}), [])                             # a brief stored by an older version


if __name__ == "__main__":
    unittest.main()
