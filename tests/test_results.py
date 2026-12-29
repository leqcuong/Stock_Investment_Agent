"""Tests for S10: buy-plan results at the time exit (spec v2 F9), long tasks on System and the data-source session (F7).

Acceptance A-F9-a, b. Synthetic data only (the crawl cache of tests/test_snapshot.py); the vnstock session probe is faked,
no network, no vnstock, no key.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_results -v
"""
import contextlib
import datetime as dt
import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_snapshot import NOW, clean_env, make_crawl  # noqa: E402

from ai_stock_scanner import cli  # noqa: E402
from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.analysis.features import Day  # noqa: E402
from ai_stock_scanner.config import Settings, Sizing  # noqa: E402
from ai_stock_scanner.ingest import progress  # noqa: E402
from ai_stock_scanner.ingest import refresh as rf  # noqa: E402
from ai_stock_scanner.ingest.sessions import VN_TZ  # noqa: E402
from ai_stock_scanner.plans import results as pr  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database, utc_z  # noqa: E402
from ai_stock_scanner.storage.schema import SCANNER_MIGRATIONS  # noqa: E402
from ai_stock_scanner.ui import app as ui  # noqa: E402

HOST = {"host": "127.0.0.1:8765"}
FEES = Sizing()
PLAN = {"plan_key": "AAA|2026-12-11|r0", "ticker": "AAA", "signal_session": "2026-12-11", "entry_session": "2026-12-14",
        "time_exit_session": "2026-12-28", "entry_cap_vnd": 10_200, "stop_vnd": 9_500}
AFTER = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23",
         "2026-12-24", "2026-12-25", "2026-12-28"]                       # t+1 .. t+11


def bars(opens=None, closes=None, dates=AFTER):
    opens = opens or [10.0] * len(dates)
    closes = closes or [10.0] * len(dates)
    return [Day(d, o, max(o, c), min(o, c), c, 1000) for d, o, c in zip(dates, opens, closes)]


class Evaluate(unittest.TestCase):
    def ev(self, b, asof="2026-12-28", rebased_on=None, plan=PLAN):
        return pr.evaluate(plan, b, asof=asof, rebased_on=rebased_on, fees=FEES)

    def test_before_the_time_exit_it_is_not_matured(self):                    # A-F9-a
        self.assertEqual(self.ev(bars(dates=AFTER[:6]), asof="2026-12-21")["status"], "NOT_MATURED")
        self.assertEqual(self.ev(bars(dates=AFTER[:10]), asof="2026-12-28")["status"], "NOT_MATURED")   # no exit bar yet

    def test_a_replaced_history_is_unresolved(self):                          # A-F9-b
        r = self.ev(bars(), rebased_on="2026-12-17")
        self.assertEqual((r["status"], r["ret_net"], r["open_entry_vnd"]), ("CA_UNRESOLVED", None, None))
        self.assertEqual(self.ev(bars(dates=AFTER[:3]), asof="2026-12-16", rebased_on="2026-12-11")["status"], "CA_UNRESOLVED")
        self.assertEqual(self.ev(bars(), rebased_on="2026-12-01")["status"], "FILLED")   # before t: same basis as the plan

    def test_filled_return_after_costs(self):
        r = self.ev(bars(opens=[10.0] + [10.5] * 9 + [11.0]))
        self.assertEqual((r["status"], r["open_entry_vnd"], r["open_exit_vnd"], r["exit_session"]),
                         ("FILLED", 10_000, 11_000, "2026-12-28"))
        want = 11_000 * (1 - FEES.fee_sell_rate - FEES.tax_rate) / (10_000 * (1 + FEES.fee_buy_rate)) - 1
        self.assertAlmostEqual(r["ret_net"], round(want, 6))
        self.assertEqual((r["stop_hit"], r["stop_hit_session"]), (0, None))

    def test_open_above_the_cap_is_skipped_but_measured(self):
        r = self.ev(bars(opens=[10.5] + [10.0] * 10))
        self.assertEqual((r["status"], r["open_entry_vnd"]), ("NOT_FILLED", 10_500))
        self.assertLess(r["ret_net"], 0)

    def test_no_bar_on_the_entry_session(self):
        r = self.ev(bars(dates=AFTER[1:]))
        self.assertEqual((r["status"], r["ret_net"]), ("ENTRY_UNOBSERVED", None))

    def test_suspended_on_the_exit_session_uses_the_next_open(self):
        r = self.ev(bars(dates=AFTER[:10] + ["2026-12-29"]), asof="2026-12-29")
        self.assertEqual((r["status"], r["exit_session"]), ("FILLED", "2026-12-29"))

    def test_stop_hit_by_close(self):
        closes = [10.0, 9.8, 9.4, 9.9] + [10.0] * 7                           # 9,400 <= stop 9,500 on the third session
        r = self.ev(bars(closes=closes))
        self.assertEqual((r["stop_hit"], r["stop_hit_session"]), (1, "2026-12-16"))
        self.assertIsNone(self.ev(bars(), plan={**PLAN, "stop_vnd": None})["stop_hit"])


def extend(path, sessions, *, s34_gap=1.05, symbols=("VNINDEX", "S31", "S32", "S33", "S34")):
    """Add bars after the fixture's last session for a few symbols (the others stay behind: no new ranking)."""
    c = sqlite3.connect(path)
    for sym in symbols:
        prev = c.execute("SELECT close FROM daily_bars WHERE symbol=? ORDER BY d DESC LIMIT 1", (sym,)).fetchone()[0]
        for k, d in enumerate(sessions):
            o = prev * (s34_gap if sym == "S34" and k == 0 else 1.0)
            x = o * 1.002
            c.execute("INSERT INTO daily_bars VALUES(?,?,'b1',?,?,?,?,3000000,'t','x')", (sym, d, o, x * 1.001, o * 0.999, x))
            prev = x
    c.commit()
    c.close()


class InRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.s = Settings(data_dir=Path(self.tmp.name))
        make_crawl(self.s.crawl_db)
        r = rn.run_scan(self.s, now=NOW)                                       # saves 4 plans: S31..S34, exit 2026-12-28
        self.assertIn("Plans from the scan: 4 created.", r.digest_text)

    def q(self, sql):
        c = connect(self.s.scanner_db, readonly=True)
        try:
            return c.execute(sql).fetchall()
        finally:
            c.close()

    def test_results_are_stored_once_at_the_time_exit(self):
        extend(self.s.crawl_db, AFTER[:5])
        rn.run_scan(self.s, now=dt.datetime(2026, 12, 18, 16, 0, tzinfo=VN_TZ))
        self.assertEqual(self.q("SELECT COUNT(*) FROM plan_result"), [(0,)])  # not matured: nothing stored
        extend(self.s.crawl_db, AFTER[5:])
        c = sqlite3.connect(self.s.crawl_db)
        c.execute("INSERT INTO crawl_job(kind,symbol,status,requested_at) VALUES('rebase','S33','done','2026-12-22T14:00:00+07:00')")
        c.commit()
        c.close()
        r = rn.run_scan(self.s, now=dt.datetime(2026, 12, 28, 16, 0, tzinfo=VN_TZ))
        got = dict(self.q("SELECT ticker, status FROM plan_result"))
        self.assertEqual(got, {"S31": "FILLED", "S32": "FILLED", "S33": "CA_UNRESOLVED", "S34": "NOT_FILLED"})
        self.assertIn("Plan results stored at the time exit: 4 (", r.digest_text)
        self.assertIn("S33 CA_UNRESOLVED", r.digest_text)
        self.assertIn("Small sample, not evidence", r.digest_text)
        ret = self.q("SELECT ret_net, open_entry_vnd FROM plan_result WHERE ticker='S31'")[0]
        self.assertGreater(ret[0], 0)                                         # +0.2% a day for 10 sessions, after costs
        c = sqlite3.connect(self.s.crawl_db)
        c.execute("UPDATE daily_bars SET volume=volume+1 WHERE symbol='VNINDEX' AND d='2026-12-28'")
        c.commit()
        c.close()
        rn.run_scan(self.s, now=dt.datetime(2026, 12, 28, 16, 30, tzinfo=VN_TZ))   # a new vintage: nothing stored twice
        self.assertEqual(self.q("SELECT COUNT(*) FROM plan_result"), [(4,)])
        w = init_database(self.s.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
        self.addCleanup(w.close)
        with self.assertRaises(sqlite3.DatabaseError):
            w.execute("UPDATE plan_result SET ret_net=0.5 WHERE ticker='S31'")

        out = io.StringIO()
        cfg = Path(self.tmp.name) / "c.yaml"
        cfg.write_text(f"data_dir: {json.dumps(str(self.tmp.name))}\n", encoding="utf-8")
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["buy", "--config", str(cfg), "results"]), 0)
        text = out.getvalue()
        self.assertIn("SMALL SAMPLE", text)
        self.assertIn(pr.SMALL_SAMPLE, text)
        self.assertRegex(text, r"2026-W51\s+4\s+2\s+1\s+1")                  # 4 plans: 2 filled, 1 skipped, 1 unmeasured

        board = ui.App(self.s, now_fn=lambda: dt.datetime(2026, 12, 28, 17, 0, tzinfo=VN_TZ), port=8765, token="t")
        t = board.handle("GET", "/board?g=results", HOST).text
        self.assertIn("Mẫu nhỏ, không đủ kết luận.", t)
        self.assertRegex(t, r'<a href="/board\?g=results" class="on"><span>Kết quả kế hoạch</span><span>4</span>')
        self.assertIn("Bỏ qua: mở cửa vượt giá vào", t)

    def test_pending_plans_show_as_not_matured(self):
        c = connect(self.s.scanner_db, readonly=True)
        self.addCleanup(c.close)
        rep = pr.report(c)
        self.assertEqual(([r["status"] for r in rep["pending"]], rep["rows"]), (["NOT_MATURED"] * 4, []))
        self.assertIn("(exit 2026-12-28)", pr.render_report(rep))


class Running(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.s = Settings(data_dir=Path(self.tmp.name))
        make_crawl(self.s.crawl_db, rebased=())
        self.now = dt.datetime(2026, 12, 25, 9, 0, tzinfo=dt.timezone.utc)       # 16:00 in Vietnam
        start = self.now - dt.timedelta(minutes=50)
        sc = init_database(self.s.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
        sc.execute("INSERT INTO analysis_run(kind,session_date,trigger,status,started_at,code_version,coverage_json) "
                   "VALUES('ingest','2026-12-25','manual','running',?,'t',?)", (utc_z(start), json.dumps({"planned": 10})))
        sc.close()
        c = sqlite3.connect(self.s.crawl_db)
        vn = lambda m: (start + dt.timedelta(minutes=m)).astimezone(VN_TZ).isoformat(timespec="seconds")  # noqa: E731
        jobs = [("daily", "S01", "done", vn(5)), ("daily", "S02", "done", vn(15)), ("daily", "S03", "failed", vn(25)),
                ("rebase", "S04", "done", vn(30)), ("daily", "S04", "done", vn(30)), ("rebase", "S05", "refused", vn(40)),
                ("daily", "S09", "done", (start - dt.timedelta(hours=3)).isoformat())]      # an earlier run: not counted
        c.executemany("INSERT INTO crawl_job(kind,symbol,status,requested_at) VALUES(?,?,?,?)", jobs)
        c.commit()
        c.close()

    def test_progress_of_a_running_refresh(self):
        (t,) = progress.running_tasks(self.s, self.now)
        self.assertEqual((t["kind"], t["planned"], t["done"], t["failed"], t["rebased"], t["refused"]), ("ingest", 10, 4, 1, 1, 1))
        self.assertEqual((t["elapsed_s"], t["eta_s"]), (3000, 4500))         # 4 symbols in 50 min: 6 more take 75 min

    def test_system_page_shows_it_and_reloads(self):
        app = ui.App(self.s, now_fn=lambda: self.now, port=8765, token="t")
        t = app.handle("GET", "/system", HOST).text
        self.assertIn("Refresh for session 2026-12-25: 4 of 10 symbols fetched, 1 failed, 1 histories replaced, "
                      "1 replacements refused (see the crawl log). About 1 h 15 min left at this pace.", t)
        self.assertIn('<meta http-equiv="refresh" content="30">', t)
        w = sqlite3.connect(self.s.scanner_db)
        w.execute("UPDATE analysis_run SET status='completed', finished_at=?", (utc_z(self.now),))
        w.commit()
        w.close()
        t = app.handle("GET", "/system", HOST).text
        self.assertIn("Nothing is running.", t)
        self.assertNotIn("http-equiv", t)


class Session(unittest.TestCase):
    def setUp(self):
        clean_env(self)
        self.s = Settings(data_dir=Path(tempfile.mkdtemp()), vnstock={"source": "tcbs"})
        self.now = dt.datetime(2026, 12, 25, 9, 0, tzinfo=dt.timezone.utc)

    def probe(self, stdout, exc=None):
        done = subprocess.CompletedProcess([], 0, stdout, "")
        with mock.patch.object(rf, "_run", side_effect=exc, return_value=done) as run:
            out = rf.session_status(self.s, self.now)
        return out, run

    def test_states(self):
        out, run = self.probe('{"auth": "otp_token", "session": "còn hạn", "expires_in_s": 36000}\n')
        self.assertEqual(out, {"source": "tcbs", "state": "OK", "expires_at": "2026-12-26T02:00+07:00", "hours_left": 10.0})
        self.assertEqual(run.call_args.args[0][-1], "tcbs")
        self.assertEqual(self.probe('{"auth": "otp_token", "session": "còn hạn", "expires_in_s": 3600}')[0]["state"], "SOON")
        self.assertEqual(self.probe('{"auth": "otp_token", "session": "hết hạn", "expires_in_s": null}')[0]["state"], "EXPIRED")
        self.assertEqual(self.probe('{"auth": "signed", "session": null, "expires_in_s": null}')[0]["state"], "NONE")
        self.assertEqual(self.probe("Traceback: something")[0]["state"], "UNKNOWN")
        self.assertEqual(self.probe("", exc=subprocess.TimeoutExpired("x", 60))[0]["state"], "UNKNOWN")
        self.assertEqual(rf.session_status(Settings(data_dir=Path(tempfile.mkdtemp())), self.now), {"source": None, "state": "NONE"})

    def test_the_probe_prints_three_fields_and_never_the_key(self):
        self.assertIn("('auth','session','expires_in_s')", rf.SESSION_PROBE)
        self.assertNotIn("keys", rf.SESSION_PROBE)

    def test_board_banner_and_cache(self):
        d = Path(tempfile.mkdtemp())
        s = Settings(data_dir=d, vnstock={"source": "tcbs"})
        make_crawl(s.crawl_db)
        rn.run_scan(s, now=NOW)
        calls = []

        def fake(settings, now):
            calls.append(now)
            return {"source": "tcbs", "state": "EXPIRED"}
        app = ui.App(s, now_fn=lambda: NOW, port=8765, token="t", session_fn=fake)
        t = app.handle("GET", "/board?" + urlencode({"g": "all"}), HOST).text
        self.assertIn("Phiên TCBS đã hết hạn.", t)
        self.assertIn("<code>vnstock auth tcbs</code>", t)
        app.handle("GET", "/board", HOST)
        app.handle("GET", "/system", HOST)
        self.assertEqual(len(calls), 1)                                         # read once per 5 minutes
        app.session_fn = lambda settings, now: {"source": "tcbs", "state": "SOON", "expires_at": "2026-12-11T17:30+07:00",
                                                "hours_left": 1.5}
        app._session = None
        t = app.handle("GET", "/board", HOST).text
        self.assertIn('Phiên TCBS: tới 17:30 11/12 <span class="no">(còn 1,5 giờ)</span>', t)
        self.assertIn("Phiên TCBS còn dưới 2 giờ.", t)


if __name__ == "__main__":
    unittest.main()
