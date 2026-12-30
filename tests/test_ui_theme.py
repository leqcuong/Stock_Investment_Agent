"""Tests for spec v3 S12: the dark token theme, the board's header, tabs, index cards, breadth, movers and sector bars,
and weekly bars (acceptance A-UI-a, b, c, e, f; A-UI-d is the 1,500-name budget in tests/test_board.py).

Synthetic data only (the crawl cache of tests/test_snapshot.py).
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_ui_theme -v
"""
import json
import sys
import unittest
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_board import HOST, BoardCase  # noqa: E402

from ai_stock_scanner.analysis import chart as ch  # noqa: E402
from ai_stock_scanner.analysis import snapshot as sn  # noqa: E402
from ai_stock_scanner.analysis.features import MIN_TURNOVER_VND, Day  # noqa: E402
from ai_stock_scanner.storage.db import connect  # noqa: E402
from ai_stock_scanner.ui import app as ui  # noqa: E402
from ai_stock_scanner.ui import views as v  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def luminance(hex_colour: str) -> float:
    def ch_(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch_(r) + 0.7152 * ch_(g) + 0.0722 * ch_(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class Tokens(unittest.TestCase):
    def test_text_colours_reach_4_5_to_1(self):                                           # A-UI-b
        for name in v.TEXT_TOKENS:
            for bg in v.BACKGROUNDS:
                self.assertGreaterEqual(contrast(v.TOKENS[name], v.TOKENS[bg]), 4.5, f"{name} on {bg}")
        self.assertGreaterEqual(contrast(v.TOKENS["on-brand"], v.TOKENS["brand"]), 4.5, "button text")

    def test_every_page_uses_the_token_layer(self):
        self.assertIn("--surface:" + v.TOKENS["surface"], v.CSS)
        from ai_stock_scanner.ui import board as bd
        for css in (v.CSS, bd.CSS):                                                       # no light surface is left
            self.assertNotRegex(css, r"background:#f|#f6f7f9|#eef0f5|#e8eefc")

    def test_no_vendor_name_in_the_source(self):                                         # A-UI-e
        for p in (ROOT / "src").rglob("*"):
            if p.suffix in (".py", ".js", ".css", ".html") and "lightweight-charts" not in p.name:
                self.assertNotRegex(p.read_text(encoding="utf-8").lower(), r"fireant|ats[ _-]?v2", str(p))


class Pages(BoardCase):
    def test_no_external_url_and_csp_unchanged(self):                                    # A-UI-a
        for path in ("/holdings", "/plans", "/inbox", "/journal", "/system", "/board?" + urlencode({"g": "all", "t": "S10"}),
                     "/board?" + urlencode({"g": "all", "t": "S10", "tab": "ov"}), "/signals?g=all", "/market"):
            r = self.ui.handle("GET", path, HOST)
            self.assertEqual(r.status, 200, path)
            self.assertNotRegex(r.text, r"https?://|=\"//|url\(", path)
            csp = r.headers["Content-Security-Policy"]
            self.assertEqual(csp, ui.BOARD_CSP if path.startswith(("/board", "/signals", "/market")) else ui.SECURITY["Content-Security-Policy"], path)

    def test_market_page_has_cards_movers_and_sectors(self):                             # A-UI-c
        t = self.get("/market").text
        for text in ("Góc nhìn cổ phiếu", "Phiên 11/12/2026", "Tăng mạnh", "Giảm mạnh", "Giá trị giao dịch", "Ngành: RS20 trung vị",
                     '<polyline points="', "Tăng: ", "Đứng: ", "Giảm: ", "Bản đồ nhiệt", "Theo ngành ("):
            self.assertIn(text, t)

    def test_board_without_script_has_header_and_tabs(self):                             # A-UI-c
        t = self.board(g="all", t="S30", tab="ov").text
        for text in ("Tham chiếu", "Trần phiên tới", "Sàn phiên tới", "Cao 52 tuần", "Khối lượng", "Giá trị",
                     "Nhận xét", "Kỹ thuật", "Tài chính"):
            self.assertIn(text, t)
        self.assertIn('data-tf="W"', t)
        self.assertIn('data-ma="sma200"', t)
        self.assertIn('<div id="legend"', t)

    def test_tabs_are_addressed_by_the_url(self):
        cm_ = self.board(g="all", t="S30", tab="cm").text
        self.assertIn("Bảng 7 tiêu chí", cm_)
        self.assertRegex(cm_, r'href="/board\?g=all&amp;t=S30[^"]*&amp;tab=ov"')
        ov = self.board(g="all", t="S30", tab="ov").text
        self.assertNotIn("Bảng 7 tiêu chí", ov)
        self.assertIn("Vị trí trong biên 52 tuần", ov)
        self.assertRegex(ov, r'href="/board\?g=all&amp;t=S31[^"]*&amp;tab=ov"')               # the list keeps the tab
        self.assertIn("Chưa có báo cáo tài chính", self.board(g="all", t="S30", tab="fin").text)
        self.assertIn("Gió ngành", self.board(g="all", t="S30", tab="nope").text)           # an unknown tab is the first one

    def test_breadth_adds_up_and_movers_are_liquid_only(self):                           # A-UI-f
        sc = connect(self.s.scanner_db, readonly=True)
        try:
            ctx = sn.latest_context(sc)
            rows = sn.group_rows(sc, ctx, "all")
        finally:
            sc.close()
        day, mv = ctx["market"]["day"], ctx["market"]["movers"]
        self.assertEqual(day["up"] + day["flat"] + day["down"], day["priced"])
        priced = [r for r in rows if r["metrics"].get("d") == ctx["asof"] and r["metrics"].get("chg_1d") is not None]
        self.assertEqual(day["priced"], len(priced))
        liquid = {r["symbol"] for r in rows if (r["metrics"].get("turnover20_vnd") or 0) >= MIN_TURNOVER_VND}
        listed = {x["symbol"] for k in ("up", "down", "value") for x in mv[k]}
        self.assertTrue(listed)
        self.assertLessEqual(listed, liquid)
        self.assertNotIn("LOW", listed)                                                   # thin: never a mover
        self.assertTrue(all(x["chg_1d"] > 0 for x in mv["up"]) and all(x["chg_1d"] < 0 for x in mv["down"]))
        self.assertLessEqual(len(mv["up"]), 10)

    def test_quote_metrics(self):
        s30 = self.api("stock", t="S30")[1]["row"]["metrics"]
        for k in ("open", "high", "low", "value_vnd", "hi_52w", "lo_52w"):
            self.assertIsNotNone(s30[k], k)
        self.assertAlmostEqual(s30["value_vnd"] / (s30["close"] * s30["volume"] * 1000), 1, places=5)   # close is stored rounded
        self.assertGreaterEqual(s30["hi_52w"], s30["high"])

    def test_weekly_bars(self):
        status, d = self.api("bars", t="S30", w="1")
        self.assertEqual(status, 200)
        self.assertTrue(d["weekly"])
        _, daily = self.api("bars", t="S30")
        self.assertLess(len(d["bars"]), len(daily["bars"]) / 4)
        self.assertEqual(d["bars"][-1]["c"], daily["bars"][-1]["c"])                       # the week closes on the last session


class Weekly(unittest.TestCase):
    def test_iso_weeks(self):
        days = [Day("2026-12-07", 10, 11, 9, 10.5, 100), Day("2026-12-08", 10.5, 12, 10, 11, 200),
                Day("2026-12-11", 11, 11.5, 8, 9, 50), Day("2026-12-14", 9, 9.5, 8.5, 9.2, 10)]
        w = ch.weekly(days)
        self.assertEqual(w, [Day("2026-12-07", 10, 12, 8, 9, 350), Day("2026-12-14", 9, 9.5, 8.5, 9.2, 10)])
        p = ch.payload(days, weekly_bars=True)
        self.assertIn("SMA20: chưa đủ 20 tuần (có 2 tuần), không vẽ.", p["notes"])
        self.assertEqual(json.loads(json.dumps(p))["bars"][0]["h"], 12000.0)


if __name__ == "__main__":
    unittest.main()
