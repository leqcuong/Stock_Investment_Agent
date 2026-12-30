"""Tests for S7: the decision board /board, its JSON (/api/board, /api/stock, /api/bars) and /static files.

Acceptance A-F1-a..g of spec v2. Synthetic data only (the crawl cache of tests/test_snapshot.py), no network.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_board -v
"""
import datetime as dt
import hashlib
import json
import re
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_snapshot import NOW, SESSION, make_crawl, weekdays  # noqa: E402

from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.analysis import commentary as cm  # noqa: E402
from ai_stock_scanner.config import Settings  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.ingest.sessions import VN_TZ  # noqa: E402
from ai_stock_scanner.plans import store as plan_store  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database  # noqa: E402
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, SCANNER_MIGRATIONS  # noqa: E402
from ai_stock_scanner.ui import app as ui  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PORT = 8765
HOST = {"host": f"127.0.0.1:{PORT}"}
PLAN = {"ticker": "S30", "signal_session": SESSION, "baseline": "R06-RS20-SMA20-v1", "exchange": "HOSE", "signal_close_vnd": 103_400,
        "entry_session": "2026-12-14", "entry_cap_vnd": 105_400, "floor_vnd": 96_200, "ceiling_vnd": 110_600, "stop_vnd": 98_300,
        "time_exit_session": "2026-12-28", "time_exit_sessions": 10, "sizing": {"personal": {"status": "NOT_ASSESSED"}, "hypothetical": []},
        "evidence": {}, "data_cutoff": SESSION}


class BoardCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.s = Settings(data_dir=Path(self.tmp.name))
        make_crawl(self.s.crawl_db)
        app = init_database(self.s.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")
        hc.add_trade(app, ticker="S05", side="buy", trade_date="2026-12-01", quantity=100, price_vnd=12_000, fee_vnd=0, now=NOW)
        hc.set_plan(app, ticker="S05", stop_vnd=11_000, avg_cost_vnd=12_000, now=NOW)      # close ~10,524: INVALIDATED
        app.close()
        sc = init_database(self.s.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
        self.plan_key, _ = plan_store.save_plan(sc, PLAN, NOW)
        sc.close()
        rn.run_scan(self.s, now=NOW)
        self.ui = ui.App(self.s, now_fn=lambda: NOW, port=PORT, token="tok")

    def get(self, path, **q):
        return self.ui.handle("GET", path + ("?" + urlencode(q) if q else ""), HOST)

    def board(self, **q):
        r = self.get("/board", **q)
        self.assertEqual(r.status, 200, r.text[:300])
        return r

    def api(self, name, **q):
        r = self.get(f"/api/{name}", **q)
        return r.status, json.loads(r.text)


class TestBoardPage(BoardCase):
    def test_review_group_is_first_and_selected_by_default(self):                 # A-F1-c
        t = self.board().text
        groups = re.findall(r'<a href="/board\?g=([a-z_]+)"', t)
        self.assertEqual(groups[0], "holding_review")
        self.assertRegex(t, r'<a href="/board\?g=holding_review" class="on warn"><span>Vị thế cần xem</span><span>1</span>')
        self.assertIn(">S05<", t)
        self.assertIn("Ảnh chụp phiên 11/12/2026", t)

    def test_no_external_resource_and_scripts_only_from_this_origin(self):        # A-F1-d
        r = self.board(g="holding", t="S05")
        csp = r.headers["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertIn("connect-src 'self'", csp)
        self.assertIn("default-src 'none'", csp)
        self.assertNotRegex(r.text, r"(?i)https?://|<iframe|<img|<link|@import|url\(")
        self.assertEqual(re.findall(r'src="([^"]+)"', r.text), list(ui.BOARD_SCRIPTS))
        self.assertNotRegex(r.text, r"<script>(?!</script>)")                    # no inline script
        self.assertEqual(re.findall(r'src="([^"]+)"', self.board(g="watch_wait").text), ["/static/board.js"])      # no chart: only the keys
        self.assertNotIn("script-src", self.get("/holdings").headers["Content-Security-Policy"])

    def test_static_files_are_a_fixed_list(self):
        r = self.get("/static/board.js")
        self.assertEqual((r.status, r.headers["Content-Type"]), (200, "text/javascript; charset=utf-8"))
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(self.get("/static/lightweight-charts.standalone.production.js").status, 200)
        for bad in ("/static/../app.py", "/static/app.py", "/static/", "/static/%2e%2e/app.py", "/static/BOARD.JS"):
            self.assertEqual(self.get(bad).status, 404, bad)
        self.assertNotRegex(self.get("/static/board.js").text, r"https?://")       # the board's script calls this origin only

    def test_vendored_chart_library_matches_its_recorded_hash(self):
        lib = (ROOT / "src/ai_stock_scanner/ui/static/lightweight-charts.standalone.production.js").read_bytes()
        self.assertIn(hashlib.sha256(lib).hexdigest(), (ROOT / "docs/THIRD_PARTY.md").read_text(encoding="utf-8"))
        self.assertIn(b"Licensed under Apache License 2.0", lib[:400])

    def test_no_advice_words_outside_the_disclaimer(self):                         # A-F1-e
        for q in ({}, {"g": "all"}, {"g": "all", "t": "S30", "tab": "cm"}, {"g": "holding", "t": "S05"}, {"g": "setup", "t": "S30"}, {"g": "all", "t": "NEW"}):
            text = self.board(**q).text.replace(cm.DISCLAIMER, "").lower()
            self.assertFalse([w for w in cm.FORBIDDEN if w in text], q)

    def test_stale_prices_raise_the_red_banner(self):                              # A-F1-a
        later = ui.App(self.s, now_fn=lambda: dt.datetime(2026, 12, 16, 16, 0, tzinfo=VN_TZ), port=PORT, token="tok")
        t = later.handle("GET", "/board?g=all&t=S20", HOST).text
        self.assertIn("Giá chưa cập nhật.", t)
        self.assertIn("chậm 3 phiên so với phiên 16/12/2026", t)
        self.assertIn("CŨ", t)
        self.assertNotIn("Giá chưa cập nhật.", self.board().text)

    def test_detail_shows_comments_by_block_checklist_and_actions(self):
        t = self.board(g="setup", t="S30", tab="cm").text
        self.assertIn('id="chart" data-t="S30"', t)
        self.assertIn("Bảng 7 tiêu chí", t)
        self.assertIn("<h3>Kế hoạch / Vị thế</h3>", t)
        self.assertIn(f'href="/plan?{urlencode({"key": self.plan_key})}"', t)
        self.assertIn("+ Theo dõi", t)
        self.assertLess(t.index("<h3>Rủi ro</h3>") if "<h3>Rủi ro</h3>" in t else 0, t.index("<h3>Xu hướng</h3>"))

    def test_short_history_says_why_sma200_is_missing(self):                       # A-F1-g
        self.assertIn("Chưa đủ 200 phiên để tính SMA200 (có 30 phiên).", self.board(g="all", t="NEW", tab="cm").text)
        _, bars = self.api("bars", t="NEW")
        self.assertTrue(all(v is None for v in bars["sma"]["200"]))
        self.assertTrue(any(v is not None for v in bars["sma"]["20"]))
        self.assertIn("SMA200: chưa đủ 200 phiên (có 30 phiên), không vẽ.", bars["notes"])

    def test_sorting_filtering_and_unsortable_columns(self):
        t = self.get("/signals", g="all", s="r", d="desc").text
        self.assertLess(t.index(">S34<"), t.index(">S33<"))
        self.assertNotIn("s=k", t)                                                   # x/7 has no sort link
        self.assertNotIn("s=m", t)
        hnx = self.board(g="all", x="HNX").text
        self.assertIn(">LOW<", hnx)
        self.assertNotIn(">S10<", hnx)
        self.assertEqual(self.board(g="nope").status, 200)

    def test_url_keeps_group_and_ticker_and_bad_tickers_are_dropped(self):         # F1.6
        t = self.board(g="all", t="s10").text
        self.assertIn('<tr class="sel"><td><a href="/board?g=all&amp;t=S10', t)
        t = self.board(t="<script>alert(1)</script>").text
        self.assertNotIn("alert(1)", t)
        self.assertIn("không có trong ảnh chụp", self.board(t="XYZ").text)

    def test_watch_from_the_board_comes_back_to_the_board(self):
        body = urlencode({"_token": "tok", "_next": "/board?g=all&t=S10", "ticker": "S10"}).encode()
        r = self.ui.handle("POST", "/act/watch_add", HOST, body)
        self.assertTrue(r.headers["Location"].startswith("/board?g=all&t=S10&"), r.headers["Location"])
        self.assertIn("Bỏ theo dõi", self.board(g="all", t="S10").text)

    def test_without_a_snapshot(self):
        empty = ui.App(Settings(data_dir=Path(self.tmp.name) / "none"), now_fn=lambda: NOW, port=PORT, token="tok")
        r = empty.handle("GET", "/board", HOST)
        self.assertEqual(r.status, 200)
        self.assertIn("Chưa có ảnh chụp thị trường", r.text)
        self.assertEqual(empty.handle("GET", "/api/bars?t=S10", HOST).status, 404)
        self.assertEqual(empty.handle("GET", "/api/board", HOST).status, 404)


class TestDesk(BoardCase):                                                            # spec v7 F22
    def test_three_panes_and_the_first_name_is_open(self):                            # A-F22-a
        t = self.board(g="all", s="r", d="desc").text
        left, mid, right = (t.index(f'class="pane {x}"') for x in ("left", "mid", "right"))
        self.assertTrue(left < mid < right)
        first = re.search(r'<tr class="sel"><td><a [^>]*><b>(\w+)</b>', t).group(1)
        self.assertIn(f'id="chart" data-t="{first}"', t)
        self.assertEqual(re.findall(r'class="names"><table><tr class="sel"', t), ['class="names"><table><tr class="sel"'])

    def test_market_light_has_a_word_and_red_warnings_are_never_folded(self):          # A-F22-b, F22.3
        t = self.board().text
        self.assertRegex(t, r"● <b>(Thị trường (yếu|lẫn lộn|mạnh)|Chưa rõ thị trường)</b>")
        later = ui.App(self.s, now_fn=lambda: dt.datetime(2026, 12, 16, 16, 0, tzinfo=VN_TZ), port=PORT, token="tok",
                       session_fn=lambda s, n: {"source": "tcbs", "state": "EXPIRED"}, key_fn=lambda s: {"source": "fhsc", "state": "SOON", "days_left": 3, "due_on": "2026-12-19"})
        for path in ("/board", "/signals"):
            t = later.handle("GET", path + "?g=all", HOST).text
            top, folded = t.split("lưu ý khác", 1)
            self.assertIn("Phiên TCBS đã hết hạn.", top)
            self.assertIn("Giá chưa cập nhật.", top)
            self.assertLess(t.index("Giá chưa cập nhật."), t.index('class="sizes"'))
            self.assertIn("Khóa API FHSC", folded)

    def test_old_links_still_open_the_same_group_and_stock(self):                      # A-F22-c
        t = self.board(g="setup", t="S30").text
        self.assertIn('id="chart" data-t="S30"', t)
        self.assertRegex(t, r'g=setup" class="on"')

    def test_the_four_sizes_add_up_to_the_group(self):                                 # A-F22-e
        counts = {}
        for path in ("/board", "/signals"):
            t = self.get(path, g="all").text
            four = [int(x) for x in re.findall(r'title="(\d+) mã"', t)]
            total = int(re.search(r"<summary>[^<]*<span>(\d+)</span></summary><nav>", t).group(1))
            self.assertEqual((sum(four), len(four)), (total, 4))
            counts[path] = four
        self.assertEqual(counts["/board"], counts["/signals"])
        thin = self.board(g="all", z="K").text
        self.assertNotIn("<b>S10</b>", thin)
        self.assertIn("z=all", self.board(g="all", z="K").text.split('class="sizes"')[1].split("</div>")[0])     # a second click shows all
        self.assertIn("z=K", re.search(r'<tr class="sel"><td><a href="([^"]+)"', thin).group(1))      # the list keeps the size

    def test_navigation_and_search_work_without_script(self):                          # A-F22-d
        t = self.get("/market").text
        for path in ("/board", "/signals", "/market", "/holdings", "/plans", "/backtest", "/inbox", "/journal", "/system"):
            self.assertIn(f'<a href="{path}"', t)
            self.assertEqual(self.get(path).status, 200, path)
        self.assertIn('<form method="get" action="/board" role="search"><input name="t"', t)
        self.assertIn('data-t="S20"', self.board(t="s20").text)
        self.assertIn('<summary class=on>Sổ của tôi: Vị thế</summary>', self.get("/holdings").text)

    def test_drawing_buttons_need_no_server(self):                                     # F27: kept in the browser
        t = self.board(g="all", t="S30").text
        self.assertEqual(re.findall(r'data-draw="(\w+)"', t), ["c", "t", "r", "h", "v", "x", "all"])
        self.assertNotIn("data-draw", self.get("/signals?g=all").text)


class TestApi(BoardCase):
    def test_chart_lines_are_the_stored_values(self):                               # A-F1-f
        _, held = self.api("bars", t="S05")
        lines = {x["label"]: x["price"] for x in held["lines"]}
        self.assertEqual(lines["Giá vốn"], 12_000)
        self.assertEqual(lines["Cắt lỗ"], 11_000)
        self.assertEqual(held["fills"], [{"d": "2026-12-01", "side": "BUY", "price": 12_000, "qty": 100}])
        _, setup = self.api("bars", t="S30")
        lines = {x["label"]: x["price"] for x in setup["lines"]}
        self.assertEqual((lines["Giá vào tối đa"], lines["Cắt lỗ (kế hoạch mua)"]), (105_400, 98_300))
        _, stock = self.api("stock", t="S30")
        self.assertEqual((lines["Trần phiên tới"], lines["Sàn phiên tới"]),
                         (stock["row"]["metrics"]["ceiling_vnd"], stock["row"]["metrics"]["floor_vnd"]))

    def test_chart_series_end_on_the_snapshot_values(self):
        _, bars = self.api("bars", t="S20")
        _, stock = self.api("stock", t="S20")
        m = stock["row"]["metrics"]
        self.assertEqual(len(bars["bars"]), 230)
        self.assertEqual(bars["bars"][-1]["c"], round(m["close"] * 1000, 1))
        self.assertAlmostEqual(bars["sma"]["20"][-1], m["sma_20"] * 1000, delta=0.1)
        self.assertAlmostEqual(bars["rsi14"][-1], m["rsi14"], places=2)
        self.assertAlmostEqual(bars["macd"]["hist"][-1], m["macd_hist"] * 1000, delta=0.1)
        _, last60 = self.api("bars", t="S20", n=60)
        self.assertEqual(len(last60["bars"]), 60)
        self.assertEqual(last60["sma"]["200"][-1], bars["sma"]["200"][-1])               # indicators use the whole history

    def test_board_and_stock_json(self):
        status, b = self.api("board", g="holding_review")
        self.assertEqual((status, [r["symbol"] for r in b["rows"]]), (200, ["S05"]))
        self.assertEqual(b["context"]["session"], SESSION)
        self.assertEqual(self.api("stock", t="ZZZ")[0], 404)
        self.assertEqual(self.api("board", g="nope")[0], 404)
        self.assertEqual(self.api("bars", t="")[0], 404)


class TestSpeed(unittest.TestCase):                                                  # A-F1-b
    def test_board_with_1500_names_and_a_long_chart(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        s = Settings(data_dir=Path(tmp.name))
        make_crawl(s.crawl_db)
        c = sqlite3.connect(s.crawl_db)
        days = weekdays(dt.date(2026, 12, 11), 1741)
        c.executemany("INSERT INTO daily_bars VALUES('LNG',?,'b1',10,10.2,9.8,10,1000,'t','x')", [(d,) for d in days])
        c.commit()
        c.close()
        rn.run_scan(s, now=NOW)
        sc = connect(s.scanner_db)
        row = sc.execute("SELECT * FROM stock_snapshot WHERE symbol='S20'").fetchone()
        sc.executemany("INSERT INTO stock_snapshot VALUES(?,?,?,?,?,?,?,?)",
                       [(row[0], row[1], f"X{i:04d}", *row[3:]) for i in range(1500)])
        sc.close()
        app = ui.App(s, now_fn=lambda: NOW, port=PORT, token="tok")
        app.handle("GET", "/board?g=all", HOST)                                       # warm the file cache
        t0 = time.perf_counter()
        r = app.handle("GET", "/board?g=all&t=S20", HOST)
        t1 = time.perf_counter()
        bars = app.handle("GET", "/api/bars?t=LNG", HOST)
        t2 = time.perf_counter()
        self.assertEqual((r.status, bars.status), (200, 200))
        self.assertEqual(len(json.loads(bars.text)["bars"]), 1741)
        self.assertLess(t1 - t0, 1.0)
        self.assertLess(t2 - t1, 0.3)


if __name__ == "__main__":
    unittest.main()
