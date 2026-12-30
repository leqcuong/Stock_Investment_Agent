"""Tests for S8: watchlist states in the daily run (spec v2 F2, A-F2-a..c), the board's watch groups and `ai-scanner watch`.

Synthetic data only (the crawl cache of tests/test_snapshot.py). Run with the app environment:
  & ".venv\\Scripts\\python.exe" -m unittest tests.test_watchlist -v
"""
import contextlib
import datetime as dt
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_snapshot import NOW, make_crawl  # noqa: E402

from ai_stock_scanner import cli  # noqa: E402
from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.alerts.inbox import list_inbox, render_item  # noqa: E402
from ai_stock_scanner.analysis import features as f  # noqa: E402
from ai_stock_scanner.analysis import watchlist as wl  # noqa: E402
from ai_stock_scanner.config import Settings  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.ingest.sessions import VN_TZ  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database  # noqa: E402
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS  # noqa: E402
from ai_stock_scanner.ui import app as ui  # noqa: E402

EXP = "2026-12-11"
MON = dt.datetime(2026, 12, 14, 16, 0, tzinfo=VN_TZ)


def row(c1, c2, *, d=EXP, close=10.0, rs_reason=None, crossed=False):
    return {"metrics": {"close": close, "d": d, "rs_reason": rs_reason, "crossed_below_sma20": crossed},
            "criteria": [{"id": "C1", "ok": c1}, {"id": "C2", "ok": c2}]}


class Rules(unittest.TestCase):
    def state(self, r, prev=None, held=False):
        return wl.assess(r, prev_session_state=prev, held=held, expected=EXP)

    def test_states(self):
        self.assertEqual(self.state(row(True, True), held=True)["state"], "HELD")
        self.assertEqual(self.state(None), {"state": "INSUFFICIENT_DATA", "reasons": ["NO_BARS"]})
        self.assertEqual(self.state(row(True, True, d="2026-12-10"))["reasons"], ["STALE_DATA"])
        self.assertEqual(self.state(row(None, True))["reasons"], ["NO_SMA20"])
        self.assertEqual(self.state(row(True, None, rs_reason="MISSING_SESSIONS"))["reasons"], ["NOT_RANKED"])
        self.assertEqual(self.state(row(True, True))["state"], "ENTRY_SETUP")
        self.assertEqual(self.state(row(True, False), prev="ENTRY_SETUP"), {"state": "WEAKENING", "reasons": ["WAS_SETUP"]})
        self.assertEqual(self.state(row(False, False, crossed=True)), {"state": "WEAKENING", "reasons": ["CROSSED_BELOW_SMA20"]})
        self.assertEqual(self.state(row(False, False), prev="WEAKENING"), {"state": "WAIT", "reasons": ["MISSING_C1", "MISSING_C2"]})
        self.assertEqual(self.state(row(True, None, rs_reason="BELOW_LIQUIDITY_GATE")),
                         {"state": "WAIT", "reasons": ["BELOW_LIQUIDITY_GATE"]})       # can never be a setup: waiting, not unknown

    def test_close_crossing_below_sma20(self):
        days = [f.Day(f"2026-11-{i + 1:02d}", 10, 10, 10, 10.0, 1) for i in range(21)]
        m, _ = f.stock_features(days[:-1] + [f.Day("2026-11-21", 10, 10, 9, 9.5, 1)], "HOSE")
        self.assertTrue(m["crossed_below_sma20"])
        m, _ = f.stock_features(days, "HOSE")
        self.assertFalse(m["crossed_below_sma20"])
        self.assertIsNone(f.stock_features(days[:20], "HOSE")[0]["crossed_below_sma20"])


class InRun(unittest.TestCase):
    """S31 is a setup on Friday (percentile 90.3) and drops 8% on Monday, below its SMA20; S05 is held and watched; LOW is thin."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.s = Settings(data_dir=Path(self.tmp.name))
        make_crawl(self.s.crawl_db)
        self.app = init_database(self.s.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")
        self.addCleanup(lambda: self.app.close())
        hc.add_trade(self.app, ticker="S05", side="buy", trade_date="2026-12-01", quantity=100, price_vnd=10_000, fee_vnd=0, now=NOW)
        for t in ("S31", "S10", "LOW", "ZZZ", "S05"):
            hc.watchlist_add(self.app, ticker=t, now=NOW)

    def q(self, sql, args=()):
        c = connect(self.s.scanner_db, readonly=True)
        try:
            return c.execute(sql, args).fetchall()
        finally:
            c.close()

    def latest(self):
        return dict(self.q("SELECT ticker, state FROM watchlist_state_latest"))

    def monday(self, s31=0.92):
        """Next session: every name keeps its trend, S31 drops by (1 - s31)."""
        c = sqlite3.connect(self.s.crawl_db)
        for sym, close in c.execute("SELECT symbol, close FROM daily_bars WHERE d=? AND batch='b1'", (EXP,)).fetchall():
            i = int(sym[1:]) if sym[0] == "S" and sym[1:].isdigit() else None
            new = close * (s31 if sym == "S31" else 1.001 if sym == "VNINDEX" else (1 + 0.0004 * (i - 12)) if i is not None else 1)
            c.execute("INSERT INTO daily_bars VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (sym, "2026-12-14", "b1", close, max(close, new) * 1.004, min(close, new) * 0.996, new, 3_000_000, "t", "x"))
        c.commit()
        c.close()

    def test_states_events_and_digest(self):
        r = rn.run_scan(self.s, now=NOW)
        self.assertEqual(self.latest(), {"S31": "ENTRY_SETUP", "S10": "WAIT", "LOW": "WAIT", "ZZZ": "INSUFFICIENT_DATA", "S05": "HELD"})
        ev = self.q("SELECT ticker, from_state, to_state, severity FROM alert_event WHERE context='watchlist'")
        self.assertEqual(ev, [("S31", None, "ENTRY_SETUP", "MEDIUM")])
        self.assertIn("3. WATCHLIST", r.digest_text)
        self.assertIn("S31    ENTRY_SETUP", r.digest_text)
        self.assertIn("S05    HELD               also an open position: see holdings", r.digest_text)
        self.assertIn("4. CHANGES SINCE LAST DIGEST", r.digest_text)

    def test_a_second_run_in_the_same_session_creates_nothing(self):          # A-F2-a
        rn.run_scan(self.s, now=NOW)
        self.monday()
        first = rn.run_scan(self.s, now=MON)
        self.assertEqual(self.latest()["S31"], "WEAKENING")
        n = self.q("SELECT COUNT(*) FROM alert_event WHERE context='watchlist'")[0][0]
        self.assertEqual(rn.run_scan(self.s, now=MON).status, "replay")
        hc.add_trade(self.app, ticker="S20", side="buy", trade_date="2026-12-14", quantity=100, price_vnd=40_000, fee_vnd=0, now=MON)
        again = rn.run_scan(self.s, now=MON)                                     # new inputs: a new vintage, same watch states
        self.assertEqual((first.vintage, again.vintage), (0, 1))
        self.assertEqual(self.latest()["S31"], "WEAKENING")                      # still judged against Friday, not the last run
        self.assertEqual(self.q("SELECT COUNT(*) FROM alert_event WHERE context='watchlist'")[0][0], n)

    def test_weakening_says_so_and_carries_no_quantity(self):                 # A-F2-b
        rn.run_scan(self.s, now=NOW)
        self.monday()
        rn.run_scan(self.s, now=MON)
        payload, sev = self.q("SELECT payload_json, severity FROM alert_event WHERE context='watchlist' AND to_state='WEAKENING'")[0]
        p = json.loads(payload)
        self.assertEqual(sev, "MEDIUM")
        self.assertIn("setup conditions weakened", p["reasons"][0])
        self.assertFalse({"quantity", "sellable_next_open", "ledger_sellable"} & set(p))
        item = next(i for i in list_inbox(self.s) if i["to"] == "WEAKENING")
        self.assertIn("S31  ENTRY_SETUP -> WEAKENING", render_item(item))
        board = ui.App(self.s, now_fn=lambda: MON, port=8765, token="tok")
        t = board.handle("GET", "/board?g=watch_weak&t=S31&tab=cm", {"host": "127.0.0.1:8765"}).text
        self.assertIn("Theo dõi: điều kiện thiết lập yếu đi (phiên trước đạt thiết lập).", t)
        self.assertNotRegex(t, r"(?i)sellable|có thể bán")

    def test_held_and_watched_is_handled_as_a_position(self):                 # A-F2-c
        rn.run_scan(self.s, now=NOW)
        self.assertEqual(self.latest()["S05"], "HELD")
        board = ui.App(self.s, now_fn=lambda: NOW, port=8765, token="tok")
        t = board.handle("GET", "/board?g=watch_held&t=S05&tab=cm", {"host": "127.0.0.1:8765"}).text
        self.assertIn("Theo dõi · Đang nắm giữ<span>1</span>", t)
        self.assertIn("Theo dõi: đang nắm giữ, xử lý theo vị thế.", t)
        self.assertEqual(self.q("SELECT COUNT(*) FROM alert_event WHERE context='watchlist' AND ticker='S05'")[0][0], 0)

    def test_board_groups_and_removal(self):
        rn.run_scan(self.s, now=NOW)
        board = ui.App(self.s, now_fn=lambda: NOW, port=8765, token="tok")
        t = board.handle("GET", "/board", {"host": "127.0.0.1:8765"}).text
        self.assertIn('<div class="hd">Theo dõi</div>', t)
        self.assertRegex(t, r"<span>Chờ</span><span>2</span>")
        self.assertRegex(t, r"<span>Thiếu dữ liệu</span><span>1</span>")
        hc.watchlist_remove(self.app, ticker="S10")
        rn.run_scan(self.s, now=NOW)
        self.assertEqual(self.latest()["S10"], "REMOVED")
        hc.watchlist_add(self.app, ticker="S10", now=NOW)
        rn.run_scan(self.s, now=NOW)
        self.assertEqual(self.q("SELECT state FROM watchlist_state_log WHERE ticker='S10' ORDER BY log_id"),
                         [("WAIT",), ("REMOVED",), ("WAIT",)])

    def test_watch_command(self):
        cfg = Path(self.tmp.name) / "c.yaml"
        cfg.write_text(f"data_dir: {json.dumps(str(self.tmp.name))}\n", encoding="utf-8")

        def run(*a):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = cli.main(["watch", *a, "--config", str(cfg)])
            return rc, out.getvalue() + err.getvalue()
        self.assertEqual(run("add", "s20"), (0, "S20: added\n"))
        self.assertEqual(run("add", "S20"), (0, "S20: already on the watchlist\n"))
        rc, text = run("add", "QQQ")
        self.assertEqual(rc, 2)
        self.assertIn("not in the symbol list", text)
        self.assertEqual(run("add", "QQQ", "--allow-unknown")[0], 0)
        self.assertEqual(run("remove", "QQQ"), (0, "QQQ: removed\n"))
        self.assertIn("not evaluated yet", run("list")[1])
        rn.run_scan(self.s, now=NOW)
        self.assertRegex(run("list")[1], r"S31\s+ENTRY_SETUP\s+\(session 2026-12-11\)")


if __name__ == "__main__":
    unittest.main()
