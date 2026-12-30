"""Tests for spec v8: the market page (F28: heat map, breadth, index charts) and the pages of "Sổ của tôi" (F29).

Synthetic data only (the crawl cache of tests/test_snapshot.py).
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_market_page -v
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_board import BoardCase  # noqa: E402
from test_ui_theme import contrast  # noqa: E402

from ai_stock_scanner.analysis import snapshot as sn  # noqa: E402
from ai_stock_scanner.analysis.features import Day  # noqa: E402
from ai_stock_scanner.storage.db import connect  # noqa: E402
from ai_stock_scanner.ui import book, draw  # noqa: E402
from ai_stock_scanner.ui import market as mk  # noqa: E402
from ai_stock_scanner.ui import views as v  # noqa: E402

BOOK = [p for p, _ in v.MINE]


class Drawing(unittest.TestCase):
    def test_treemap_areas_are_proportional_and_fill_the_box(self):                       # A-F28-a
        for w, h in ((780, 660), (100, 400)):
            weights = [40, 25, 10, 10, 6, 5, 3, 0.5, 0.5]
            boxes = draw.squarify(weights, 5, 7, w, h)
            self.assertEqual(len(boxes), len(weights))
            for v_, (x, y, bw, bh) in zip(weights, boxes):
                self.assertAlmostEqual(bw * bh / (w * h), v_ / sum(weights))
                self.assertTrue(x >= 5 - 1e-6 and y >= 7 - 1e-6 and x + bw <= 5 + w + 1e-6 and y + bh <= 7 + h + 1e-6)
            for i, a in enumerate(boxes):
                for b in boxes[i + 1:]:
                    wide, tall = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]), min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
                    self.assertTrue(wide < 1e-6 or tall < 1e-6)
        self.assertEqual(draw.squarify([], 0, 0, 10, 10), [])

    def test_white_text_is_readable_on_every_tile(self):                                  # A-F28-b
        for name, (colour, _) in mk.TILES.items():
            self.assertGreaterEqual(contrast("#FFFFFF", colour), 4.5, name)

    def test_figures_accept_equal_negative_and_zero_values(self):
        for fig in (draw.area([5, 5], ["a", "b"], ("x", "y"), [(5, "5")], "l", "ref"), draw.spark([0, 0]), draw.shares([(0, 0, 0)], ("dn", "ref", "up"), ["t"], ("x", "y"), "l"),
                    draw.columns([-3, 0, 2], ["<a>", "b", "c"], ("x", "y"), "l", classes=["dn", "ref", "up"]), draw.columns([0], ["a"], ("x", "y"), "l")):
            self.assertNotIn("nan", fig)
            self.assertNotIn("<a>", fig)
            self.assertNotIn('height="-', fig)


class MarketPage(BoardCase):
    def context(self, change=None):
        sc = connect(self.s.scanner_db, readonly=True)
        try:
            c = sn.latest_context(sc)
            return c, sn.priced_rows(sc, c)
        finally:
            sc.close()

    def test_every_priced_name_is_a_tile_and_the_five_classes_add_up(self):               # A-F28-a, b
        c, rows = self.context()
        t = self.get("/market").text
        by_value = t.split('<div class="map">')[1]
        self.assertEqual(sorted(re.findall(r"<b>(\w+)</b><i>", by_value)), sorted(r["symbol"] for r in rows if r["metrics"].get("value_vnd")))
        five = re.search(r'<div class="five">(.*?)</div>', t).group(1)
        self.assertEqual(sum(int(n) for n in re.findall(r"<b>(\d+)</b>", five)), c["market"]["day"]["priced"])

    def test_history_counts_the_same_names_and_nothing_after_the_snapshot(self):          # A-F28-c
        c, rows = self.context()
        crawl = connect(self.s.crawl_db)
        try:
            crawl.execute("INSERT INTO daily_bars SELECT symbol,'2026-12-14',batch,open,high,low,close*2,volume,source,retrieved_at FROM daily_bars WHERE d=?", (c["asof"],))
            crawl.commit()
            h = sn.market_history(crawl, c["asof"], [r["symbol"] for r in rows], 60, 30)
        finally:
            crawl.close()
        self.assertEqual((len(h["index"]["VNINDEX"]), h["index"]["VNINDEX"][-1].d), (60, c["asof"]))
        self.assertEqual((len(h["breadth"]), h["breadth"][-1][0]), (30, c["asof"]))
        day = c["market"]["day"]
        self.assertEqual(h["breadth"][-1][1:], (day["up"], day["flat"], day["down"]))

    def test_without_the_price_database_the_figures_remain(self):                         # A-F28-d
        self.s.crawl_db.unlink()
        t = self.get("/market").text
        for x in ("Chỉ số", "Độ rộng thị trường", "Bản đồ nhiệt", "Góc nhìn cổ phiếu", "Theo ngành ("):
            self.assertIn(x, t)
        self.assertNotIn("Thanh khoản VN-Index", t)

    def test_an_old_index_figure_says_its_date(self):                                     # A-F28-e
        days = [Day("2026-12-24", 1, 1, 1, 246.0, 10), Day("2026-12-25", 1, 1, 1, 245.72, 0)]
        t = mk._index({"symbol": "HNXINDEX", "d": "2026-12-25", "close": 245.72, "chg_1d": -0.0011}, days, "2026-12-29")
        self.assertIn("đây là số của phiên 25/12/2026", t)
        self.assertNotIn("đây là số của phiên", mk._index({"symbol": "VN30", "d": "2026-12-25", "close": 1.0, "chg_1d": None}, [], "2026-12-25"))


class BookPages(BoardCase):
    def test_each_page_names_all_six_and_runs_no_script(self):                            # A-F29-a
        for path in BOOK:
            t = self.get(path).text
            nav = re.search(r'<nav class="pages".*?</nav>', t).group(0)
            self.assertEqual(re.findall(r'href="([^"]+)"', nav), BOOK)
            self.assertIn(f'href="{path}" class=on', nav)
            self.assertNotIn("<script", t)
            self.assertIn("VN-Index", t)

    def test_the_desk_and_market_have_no_second_menu(self):
        for path in ("/board", "/signals", "/market"):
            self.assertNotIn('class="pages"', self.get(path).text)

    def test_plans_say_what_waits_and_the_way_to_the_stop(self):                          # A-F29-b
        t = self.get("/plans").text
        for x in ("Phiên vào gần nhất", "Đang chờ phiên đó", "Từ giá vào tới cắt lỗ"):
            self.assertIn(x, t)

    def test_inbox_speaks_vietnamese_and_keeps_the_record(self):                          # A-F29-c
        t = self.get("/inbox").text
        self.assertIn("S05: đóng cửa dưới mức cắt lỗ (giá ", t)
        self.assertIn("Bản ghi gốc", t)
        self.assertIn("Quan trọng", t)

    def test_backtest_ranges_are_drawn_and_written(self):                                 # A-F29-d
        def run(mean, lo, hi):
            return {"excess": {"mean": mean, "lo": lo, "hi": hi, "n": 90}, "net": {"mean": 0.001}, "win_rate": 0.5, "max_drawdown": -0.2, "total_return": 0.1,
                    "status": {}, "plans": 1200}
        d = {"variants": {"rs20": run(0.01, 0.002, 0.018), "all": run(-0.004, -0.01, 0.002), "none": run(None, None, None)}}
        t = book._methods(d)
        self.assertIn("var(--up)", t)                                                     # the whole range is above zero
        self.assertIn("var(--ref)", t)                                                    # zero inside: not proven
        self.assertIn("+0,20% đến +1,80%", t)
        self.assertIn("0/1.200", t)


if __name__ == "__main__":
    unittest.main()
