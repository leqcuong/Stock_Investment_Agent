"""Tests for S11a (spec v3): the statement source's key countdown and the warning for held names whose price history was
replaced after they were bought (acceptance A-F6-a).

Synthetic data only (the crawl cache of tests/test_snapshot.py); the vnstock probe is faked: no network, no vnstock, no key.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_rebase_key -v
"""
import datetime as dt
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

from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.config import Settings, load_settings  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.holdings.monitor import rebase_notices  # noqa: E402
from ai_stock_scanner.ingest import refresh as rf  # noqa: E402
from ai_stock_scanner.storage.db import init_database  # noqa: E402
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS  # noqa: E402
from ai_stock_scanner.ui import app as ui  # noqa: E402

HOST = {"host": "127.0.0.1:8765"}
ROOT = Path(__file__).resolve().parents[1]


def buy(app, ticker, day, qty=100, side="buy"):
    hc.add_trade(app, ticker=ticker, side=side, trade_date=day, quantity=qty, price_vnd=20_000, allow_unknown_ticker=True,
                 now=dt.datetime(2026, 12, 11, 9, 0, tzinfo=dt.timezone.utc))


class Notices(unittest.TestCase):
    def setUp(self):
        self.s = Settings(data_dir=Path(tempfile.mkdtemp()))
        make_crawl(self.s.crawl_db, rebased=("S03", "S04", "S05", "S06"))         # all replaced on 2026-12-11
        c = sqlite3.connect(self.s.crawl_db)
        c.execute("UPDATE crawl_job SET requested_at='2026-11-20T14:00:00+07:00' WHERE symbol='S05'")
        c.commit()
        c.close()
        self.app = init_database(self.s.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")
        buy(self.app, "S03", "2026-12-01")              # bought before the rebase: warned
        buy(self.app, "S04", "2026-12-11")              # bought the day of the rebase: warned (cost may be pre-adjustment)
        buy(self.app, "S05", "2026-12-01")              # replaced before the purchase: the cost is already on the new basis
        buy(self.app, "S06", "2026-12-01")
        buy(self.app, "S06", "2026-12-02", side="sell")  # sold out: nothing to warn about
        buy(self.app, "S07", "2026-12-01")              # never replaced

    def tearDown(self):
        self.app.close()

    def test_only_held_names_replaced_on_or_after_the_oldest_open_lot(self):              # A-F6-a
        got = rebase_notices(self.s)
        self.assertEqual(got, [{"ticker": "S03", "rebase_date": "2026-12-11", "opened_on": "2026-12-01"},
                               {"ticker": "S04", "rebase_date": "2026-12-11", "opened_on": "2026-12-11"}])

    def test_seen_hides_it_until_the_next_replacement(self):
        self.assertTrue(hc.rebase_ack(self.app, ticker="s03", rebase_date="2026-12-11"))
        self.assertFalse(hc.rebase_ack(self.app, ticker="S03", rebase_date="2026-12-11"))
        self.assertEqual([n["ticker"] for n in rebase_notices(self.s)], ["S04"])
        c = sqlite3.connect(self.s.crawl_db)
        c.execute("INSERT INTO crawl_job(kind,symbol,status,requested_at) VALUES('rebase','S03','done','2026-12-14T14:00:00+07:00')")
        c.commit()
        c.close()
        self.assertEqual([(n["ticker"], n["rebase_date"]) for n in rebase_notices(self.s)], [("S03", "2026-12-14"), ("S04", "2026-12-11")])

    def test_acknowledgements_are_append_only(self):
        hc.rebase_ack(self.app, ticker="S03", rebase_date="2026-12-11")
        with self.assertRaises(sqlite3.DatabaseError):
            self.app.execute("UPDATE rebase_ack SET rebase_date='2026-12-12'")
        with self.assertRaises(sqlite3.DatabaseError):
            self.app.execute("DELETE FROM rebase_ack")
        with self.assertRaises(hc.CommandError):
            hc.rebase_ack(self.app, ticker="S03", rebase_date="11/12/2026")

    def test_holdings_board_and_digest_show_it_and_seen_clears_it(self):
        rn.run_scan(self.s, now=NOW)
        u = ui.App(self.s, now_fn=lambda: NOW, port=8765, token="tok")
        t = u.handle("GET", "/holdings", HOST).text
        self.assertIn("lịch sử giá được điều chỉnh ngày 11/12/2026", t)
        self.assertIn("giá vốn của bạn từ 01/12/2026 không tự điều chỉnh", t)
        self.assertIn('action="/act/rebase_ack"', t)
        b = u.handle("GET", "/board?" + urlencode({"g": "all", "t": "S03"}), HOST).text
        self.assertIn("<b>S03</b>: lịch sử giá được điều chỉnh ngày 11/12/2026", b)
        self.assertIn("giá vốn của bạn từ 01/12/2026 không tự điều chỉnh", b)
        self.assertIn("Đã xem", b)
        body = urlencode({"_token": "tok", "_next": "/board?g=all&t=S03", "ticker": "S03", "date": "2026-12-11"}).encode()
        r = u.handle("POST", "/act/rebase_ack", HOST, body)
        self.assertTrue(r.headers["Location"].startswith("/board?g=all&t=S03&"), r.headers["Location"])
        self.assertNotIn("<b>S03</b>: lịch sử giá", u.handle("GET", "/board?" + urlencode({"g": "all", "t": "S03"}), HOST).text)
        self.assertNotIn("S03</b>: lịch sử giá", u.handle("GET", "/holdings", HOST).text)
        self.assertEqual(u.handle("POST", "/act/rebase_ack", HOST, urlencode({"ticker": "S04", "date": "2026-12-11"}).encode()).status, 403)

    def test_the_digest_names_it(self):
        r = rn.run_scan(self.s, now=NOW)
        self.assertIn("S03: price history adjusted on 2026-12-11; your cost from 2026-12-01 is not adjusted", r.digest_text)
        self.assertNotIn("S05: price history", r.digest_text)


class Key(unittest.TestCase):
    def setUp(self):
        clean_env(self)
        self.s = Settings(data_dir=Path(tempfile.mkdtemp()), fundamentals={"source": "fhsc", "key_warn_days": 5})

    def probe(self, stdout, exc=None):
        done = subprocess.CompletedProcess([], 0, stdout, "")
        with mock.patch.object(rf, "_run", side_effect=exc, return_value=done) as run:
            return rf.key_status(self.s), run

    def test_states(self):
        out, run = self.probe('{"days_left": 30, "due_on": "2027-01-24"}\n')
        self.assertEqual(out, {"source": "fhsc", "state": "OK", "days_left": 30, "due_on": "2027-01-24"})
        self.assertEqual(run.call_args.args[0][-1], "fhsc")
        self.assertEqual(self.probe('{"days_left": 5, "due_on": "2027-01-24"}')[0]["state"], "SOON")
        self.assertEqual(self.probe('{"days_left": 0, "due_on": "2027-01-24"}')[0]["state"], "DUE")
        self.assertIsNone(self.probe('{"days_left": null, "due_on": null}')[0])          # the key does not expire, or none
        self.assertEqual(self.probe("Traceback")[0], {"source": "fhsc", "state": "UNKNOWN"})
        self.assertEqual(self.probe("", exc=subprocess.TimeoutExpired("x", 60))[0]["state"], "UNKNOWN")
        with mock.patch.object(rf, "_run") as run:
            self.assertIsNone(rf.key_status(Settings(data_dir=Path(tempfile.mkdtemp()))))
            run.assert_not_called()                                                       # no source: no subprocess

    def test_the_probe_reads_two_date_fields_and_never_the_key(self):
        self.assertIn("key_rotation(sys.argv[1])", rf.KEY_PROBE)
        self.assertIn("('days_left','due_on')", rf.KEY_PROBE)
        for word in ("keyring", "api_key", "secret", "keys"):
            self.assertNotIn(word, rf.KEY_PROBE)

    def test_board_and_system_show_the_countdown(self):
        make_crawl(self.s.crawl_db)
        rn.run_scan(self.s.model_copy(update={"fundamentals": Settings().fundamentals}), now=NOW)
        calls = []

        def key(settings):
            calls.append(1)
            return {"source": "fhsc", "state": "SOON", "days_left": 3, "due_on": "2027-01-24"}
        u = ui.App(self.s, now_fn=lambda: NOW, port=8765, token="t", key_fn=key)
        b = u.handle("GET", "/board?g=all", HOST).text
        self.assertIn("Khóa API FHSC còn 3 ngày (hết hạn 24/01/2027)", b)
        self.assertIn("<code>vnstock keys set fhsc</code>", b)
        t = u.handle("GET", "/system", HOST).text
        self.assertIn("khóa FHSC còn hạn tới 24/01/2027 (còn 3 ngày).", t)
        self.assertEqual(len(calls), 1)                                                   # cached with the session

    def test_the_digest_reminds_only_when_soon(self):
        make_crawl(self.s.crawl_db)
        with mock.patch.object(rn, "key_status", return_value={"source": "fhsc", "state": "DUE", "days_left": 0, "due_on": "2027-01-24"}):
            r = rn.run_scan(self.s, now=NOW)
        self.assertIn("fhsc key EXPIRED (2027-01-24): store a new one with `vnstock keys set fhsc`", r.digest_text)

    def test_example_config_loads(self):
        s = load_settings(ROOT / "configs" / "example.yaml")
        self.assertEqual((s.fundamentals.max_symbols, s.fundamentals.refetch_days, s.fundamentals.key_warn_days), (100, 7, 5))


if __name__ == "__main__":
    unittest.main()
