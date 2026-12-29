"""Tests for S5b: the local screens. The App is driven through `handle()` (no socket) plus one real loopback request.

Covers request security (host, token, origin, headers, escaping), every page in empty and populated states, and every action
going through the single-writer commands. Synthetic data only.
Run with:  & ".venv\\Scripts\\python.exe" -B -m unittest tests.test_ui -v
"""
import http.client
import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_plans import PlanCase, at  # noqa: E402

from ai_stock_scanner import cli, scheduling  # noqa: E402
from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.analysis import factors  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database  # noqa: E402
from ai_stock_scanner.storage.schema import SCANNER_MIGRATIONS  # noqa: E402
from ai_stock_scanner.backup import service as bk  # noqa: E402
from ai_stock_scanner.ui import app as ui  # noqa: E402
from ai_stock_scanner.ui import views as v  # noqa: E402

PORT = 8765
HOST = {"host": f"127.0.0.1:{PORT}"}


class UiCase(PlanCase):
    def setUp(self):
        super().setUp()
        self.ui = ui.App(self.s, now_fn=lambda: self.NOW, port=PORT, token="tok")

    def get(self, path, **kw):
        return self.ui.handle("GET", path, {**HOST, **kw})

    def post(self, action, form=None, nxt="/holdings", token="tok", headers=None):
        body = urlencode({"_token": token, "_next": nxt, **(form or {})}).encode()
        return self.ui.handle("POST", f"/act/{action}", {**HOST, **(headers or {})}, body)

    def follow(self, resp):
        self.assertEqual(resp.status, 303, resp.text[:200])
        return self.get(resp.headers["Location"])

    def flash(self, resp):
        q = parse_qs(urlsplit(resp.headers["Location"]).query)
        return q["lvl"][0], q["msg"][0]

    def rows(self, sql):
        c = connect(self.s.app_state_db, readonly=True)
        try:
            return c.execute(sql).fetchall()
        finally:
            c.close()

    def alarm(self):
        """AAA bought at 130,000 with a stop above the 125,000 close: INVALIDATED on the latest bar."""
        hc.add_trade(self.app, ticker="AAA", side="buy", trade_date="2026-11-02", quantity=100, price_vnd=130_000, fee_vnd=0, now=self.NOW)
        hc.set_plan(self.app, ticker="AAA", stop_vnd=126_000, now=self.NOW)


# ------------------------------------------------------------------------------------------------ request security
class TestSecurity(UiCase):
    def test_wrong_host_is_refused_and_localhost_is_allowed(self):
        self.assertEqual(self.ui.handle("GET", "/", {"host": "evil.example"}).status, 421)
        self.assertEqual(self.ui.handle("GET", "/", {"host": f"127.0.0.1:{PORT + 1}"}).status, 421)
        self.assertEqual(self.ui.handle("GET", "/", {"host": f"localhost:{PORT}"}).status, 200)
        self.assertEqual(self.ui.handle("GET", "/", {}).status, 421)

    def test_every_action_needs_the_token(self):
        names = [n[3:] for n in dir(ui.App) if n.startswith("_a_")]
        self.assertGreaterEqual(len(names), 12)
        for n in names:
            self.assertEqual(self.post(n, token="").status, 403, n)
            self.assertEqual(self.post(n, token="wrong").status, 403, n)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM trade"), [(0,)])

    def test_cross_origin_posts_are_refused_even_with_the_token(self):
        self.assertEqual(self.post("note_add", headers={"origin": "http://evil.example"}).status, 403)
        self.assertEqual(self.post("note_add", headers={"origin": "null"}).status, 403)
        ok = self.post("note_add", {"session": "2026-11-06", "body": "x"}, headers={"origin": f"http://127.0.0.1:{PORT}"})
        self.assertEqual(ok.status, 303)

    def test_headers_forbid_framing_caching_and_any_external_load(self):
        r = self.get("/")
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertIn("default-src 'none'", r.headers["Content-Security-Policy"])
        self.assertNotIn("Set-Cookie", r.headers)

    def test_no_page_loads_anything_from_the_network_or_runs_script(self):
        self.build()
        self.alarm()
        for p in ("/", "/holdings", "/plans", "/inbox", "/journal", "/system"):
            t = self.get(p).text
            self.assertNotRegex(t, r"(?i)<script|<iframe|<img|<link|https?://|src=|@import|url\(", p)

    def test_oversized_posts_and_unknown_routes(self):
        self.assertEqual(self.ui.handle("POST", "/act/note_add", HOST, b"x" * (ui.MAX_BODY + 1)).status, 413)
        self.assertEqual(self.get("/nope").status, 404)
        self.assertEqual(self.ui.handle("POST", "/", HOST, b"").status, 405)
        self.assertEqual(self.get("/act/note_add").status, 404)
        self.assertEqual(self.post("does_not_exist").status, 404)

    def test_user_text_is_escaped_everywhere_it_is_shown(self):
        evil = "<script>alert(1)</script>"
        self.post("note_add", {"session": "2026-11-06", "body": evil}, nxt="/journal")
        self.post("watch_add", {"ticker": "ZZZ", "note": evil}, nxt="/journal")
        t = self.get("/journal").text
        self.assertNotIn("<script>", t)
        self.assertIn("&lt;script&gt;", t)
        self.assertNotIn("<b>x</b>", self.get("/?msg=%3Cb%3Ex%3C%2Fb%3E").text)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", self.get("/?msg=%3Cb%3Ex%3C%2Fb%3E").text)

    def test_escaping_covers_quotes_so_a_value_cannot_break_out_of_an_attribute(self):
        self.assertEqual(v.esc("<a href=\"x\">&'"), "&lt;a href=&quot;x&quot;&gt;&amp;&#x27;")
        self.assertNotIn('"><script>', v.field("n", "L", value='"><script>alert(1)</script>'))
        self.assertEqual(v.esc(None), "")

    def test_next_cannot_redirect_off_site(self):
        for bad in ("http://evil.example/", "//evil.example", "/plan?key=a", "javascript:alert(1)"):
            loc = self.post("note_add", {"session": "2026-11-06", "body": "x"}, nxt=bad).headers["Location"]
            self.assertTrue(loc.startswith("/"), loc)
            self.assertFalse(loc.startswith("//"), loc)
        self.assertTrue(self.post("note_add", {"session": "2026-11-06", "body": "x"}, nxt="/journal").headers["Location"].startswith("/journal?"))

    def test_unexpected_errors_show_nothing_internal(self):
        with mock.patch.object(ui.App, "_p_holdings", side_effect=RuntimeError(r"secret C:\Users\admin\key")):
            r = self.get("/holdings")
        self.assertEqual(r.status, 500)
        self.assertNotIn("secret", r.text)
        self.assertNotIn("Users", r.text)

    def test_long_flash_messages_are_truncated(self):
        r = self.get("/?msg=" + "a" * 1000)
        self.assertNotIn("a" * 301, r.text)

    def test_a_real_loopback_server_serves_pages_and_rejects_a_foreign_host(self):
        server, app = ui.make_server(self.s, 0, now_fn=lambda: self.NOW)
        self.addCleanup(server.server_close)
        self.assertEqual(server.server_address[0], "127.0.0.1")
        t = threading.Thread(target=lambda: [server.handle_request() for _ in range(2)], daemon=True)
        t.start()
        c = http.client.HTTPConnection("127.0.0.1", app.port, timeout=10)
        c.request("GET", "/system")
        r = c.getresponse()
        self.assertEqual(r.status, 200)
        self.assertIn(b"Backup", r.read())
        c.close()
        c = http.client.HTTPConnection("127.0.0.1", app.port, timeout=10)
        c.request("GET", "/", headers={"Host": "evil.example"})
        self.assertEqual(c.getresponse().status, 421)
        c.close()
        t.join(5)


# ------------------------------------------------------------------------------------------------ pages
class TestPages(UiCase):
    def test_every_page_renders_with_nothing_recorded(self):
        for p in ("/", "/holdings", "/plans", "/inbox", "/journal", "/system"):
            r = self.get(p)
            self.assertEqual(r.status, 200, p)
            self.assertIn("Analysis only", r.text)
        self.assertIn("No open positions recorded", self.get("/holdings").text)
        self.assertIn("No buy plans saved", self.get("/plans").text)

    def test_every_page_renders_when_the_databases_are_missing(self):
        (self.dir / "market_daily.sqlite").unlink()
        self.app.close()
        for f in self.dir.glob("app_state.sqlite*"):
            f.unlink()
        for p in ("/", "/holdings", "/plans", "/inbox", "/journal", "/system"):
            self.assertEqual(self.get(p).status, 200, p)
        self.assertIn("EMPTY", self.get("/").text.upper())

    def test_overview_is_loud_about_stale_prices_and_missing_backup(self):
        (self.dir / "market_daily.sqlite").unlink()
        self.make_crawl(last=self.NOW.date().replace(day=3))
        t = self.get("/").text
        self.assertIn("Prices are stale", t)
        self.assertIn("Backup: NONE yet", t)
        self.assertIn("banner bad", t)

    def test_a_backup_on_another_drive_with_a_passed_drill_is_shown_as_good_news_otherwise_as_a_warning(self):
        with mock.patch.object(bk, "same_drive", return_value=False):
            bk.backup_now(self.s, self.NOW, force=True)
        self.assertNotIn('banner good">Backup', self.get("/").text)         # no drill yet
        bk.restore_drill(self.s, self.NOW)
        self.assertIn('banner good">Backup', self.get("/").text)
        import shutil
        shutil.rmtree(bk.backup_root(self.s))
        self.assertIn('banner bad">Backup: NONE', self.get("/").text)

    def test_overview_says_prices_are_current_when_they_are(self):
        self.assertIn("Prices are current to the close of 2026-11-06", self.get("/").text)

    def test_a_breached_stop_is_the_first_thing_on_the_overview(self):
        self.alarm()
        t = self.get("/").text
        self.assertIn("Holdings needing review", t)
        self.assertIn("INVALIDATED", t)
        self.assertLess(t.index("Holdings needing review"), t.index("Conditional buy setups"))
        self.assertIn("Sellable at the next open", t)

    def test_holdings_table_and_details(self):
        self.alarm()
        t = self.get("/holdings").text
        for needle in ("<b>AAA</b>", "INVALIDATED", "130,000", "125,000", "Details", "end-of-day estimates".lower()):
            self.assertIn(needle, t.lower() if needle.islower() else t, needle)
        self.assertIn("Record a trade", t)
        self.assertIn("What your broker app shows", t)

    def test_plans_list_and_detail_with_the_plan_actions(self):
        self.build()
        t = self.get("/plans").text
        self.assertIn("ENTRY_SETUP", t)
        key = "AAA|2026-11-06|r0"
        d = self.get("/plan?key=" + key.replace("|", "%7C")).text
        for needle in ("Reasons not to act", "Not an order and not advice", "Record the fill", "Not buying", "CANNOT BE ASSESSED"):
            self.assertIn(needle, d)
        self.assertEqual(self.get("/plan?key=nope").status, 404)

    def test_inbox_lists_alerts_and_ack_hides_them(self):
        self.alarm()
        rn.run_scan(self.s, now=self.NOW)
        t = self.get("/inbox").text
        self.assertIn("INVALIDATED", t)
        self.assertIn("Acknowledge all unread", t)
        self.assertIn("1 unread alert", self.get("/").text)
        self.follow(self.post("inbox_ack", {"key": "all"}, nxt="/inbox"))
        self.assertIn("Nothing here", self.get("/inbox").text)
        shown = self.get("/inbox?all=1").text
        self.assertIn("INVALIDATED", shown)
        self.assertNotIn(">Acknowledge</button>", shown)                   # a read item has no button
        self.assertIn("0 unread alert", self.get("/").text)

    def test_system_page_states_data_backup_scheduler_and_settings(self):
        t = self.get("/system").text
        for needle in ("Data", "Backup", "Scheduler", "Settings in effect", "Equity is not set", "placeholders", "Not checked in this session"):
            self.assertIn(needle, t)
        self.assertIn("command line only", t)                       # live restore is not offered on screen
        self.assertNotIn('action="/act/backup_restore"', t)


# ------------------------------------------------------------------------------------------------ actions
class TestActions(UiCase):
    def test_record_a_trade_then_see_it_on_holdings_and_in_the_journal(self):
        r = self.post("trade_add", {"ticker": "aaa", "side": "buy", "date": "2026-11-02", "qty": "100", "price": "120000", "fee": "0", "tax": "", "note": "n"})
        lvl, msg = self.flash(r)
        self.assertEqual((lvl, msg), ("ok", "Recorded trade 1."))
        self.assertEqual(self.rows("SELECT ticker, side, quantity, price_vnd, fee_vnd, source FROM trade"), [("AAA", "BUY", 100, 120_000, 0, "manual")])
        self.assertIn("Recorded trade 1.", self.follow(r).text)
        self.assertIn("<b>AAA</b>", self.get("/holdings").text)
        self.assertIn("120,000", self.get("/journal").text)

    def test_bad_input_shows_a_plain_error_and_writes_nothing(self):
        for form, text in (({"ticker": "AAA", "side": "buy", "date": "2026-11-02", "qty": "0", "price": "1000"}, "at least 1"),
                           ({"ticker": "AAA", "side": "buy", "date": "2026-11-02", "qty": "10.5", "price": "1000"}, "whole number"),
                           ({"ticker": "AAA", "side": "sell", "date": "2026-11-02", "qty": "10", "price": "1000"}, "sell"),
                           ({"ticker": "AAA", "side": "buy", "date": "2027-01-01", "qty": "10", "price": "1000"}, "future"),
                           ({"ticker": "AAA", "side": "buy", "date": "2026-11-01", "qty": "10", "price": "1000"}, "not a trading session"),
                           ({"ticker": "A B", "side": "buy", "date": "2026-11-02", "qty": "10", "price": "1000"}, "invalid ticker")):
            lvl, msg = self.flash(self.post("trade_add", form))
            self.assertEqual(lvl, "err", form)
            self.assertIn(text, msg, form)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM trade"), [(0,)])
        page = self.follow(self.post("trade_add", {"ticker": "AAA", "side": "buy", "date": "2026-11-02", "qty": "0", "price": "1000"}))
        self.assertIn("banner bad", page.text)

    def test_unknown_ticker_is_refused_unless_the_box_is_ticked(self):
        form = {"ticker": "QQQ", "side": "buy", "date": "2026-11-02", "qty": "100", "price": "10000"}
        self.assertEqual(self.flash(self.post("trade_add", form))[0], "err")
        self.assertEqual(self.flash(self.post("trade_add", {**form, "allow_unknown": "1"}))[0], "ok")

    def test_void_a_trade_needs_a_reason_and_keeps_the_record(self):
        self.post("trade_add", {"ticker": "AAA", "side": "buy", "date": "2026-11-02", "qty": "100", "price": "120000"})
        self.assertEqual(self.flash(self.post("trade_void", {"trade_id": "1", "reason": ""}, nxt="/journal"))[0], "err")
        self.assertEqual(self.flash(self.post("trade_void", {"trade_id": "1", "reason": "typo"}, nxt="/journal")), ("ok", "Voided trade 1."))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM trade"), [(1,)])
        self.assertIn("VOIDED", self.get("/journal").text)
        self.assertEqual(self.flash(self.post("trade_void", {"trade_id": "x", "reason": "r"}))[0], "err")

    def test_save_a_plan_refuses_a_stop_at_or_above_cost(self):
        self.post("trade_add", {"ticker": "AAA", "side": "buy", "date": "2026-11-02", "qty": "100", "price": "120000"})
        self.assertEqual(self.flash(self.post("plan_set", {"ticker": "AAA", "stop": "125000"}))[0], "err")
        self.assertEqual(self.flash(self.post("plan_set", {"ticker": "AAA", "stop": "110000", "target": "140000", "time_exit": "8"}))[0], "ok")
        self.assertEqual(self.rows("SELECT stop_vnd, target_vnd, time_exit_sessions FROM holding_plan"), [(110_000, 140_000, 8)])

    def test_broker_figures(self):
        self.assertEqual(self.flash(self.post("broker_set", {"ticker": "AAA", "as_of": "2026-11-06", "qty": "100", "sellable": "200"}))[0], "err")
        self.assertEqual(self.flash(self.post("broker_set", {"ticker": "AAA", "as_of": "2026-11-06", "qty": "100", "sellable": "40"}))[0], "ok")
        self.assertEqual(self.rows("SELECT ticker, quantity, sellable_quantity FROM broker_position"), [("AAA", 100, 40)])

    def test_fill_against_a_plan_records_deviations_seeds_the_stop_and_closes_the_plan_form(self):
        self.build()
        key = "AAA|2026-11-06|r0"
        self.ui.now = lambda: at(2026, 11, 9, 16)                       # the entry session: the fill is dated today
        form = {"plan": key, "ticker": "AAA", "side": "buy", "date": "2026-11-09", "qty": "100", "price": "127000", "fee": "0"}
        lvl, msg = self.flash(self.post("trade_add", form, nxt="/plan?key=" + key.replace("|", "%7C")))
        self.assertEqual(lvl, "ok", msg)
        self.assertIn("against the plan", msg)
        self.assertIn("SIZE_NOT_ASSESSED", msg)
        self.assertIn("Stop and time exit saved", msg)
        self.assertEqual(len(self.rows("SELECT * FROM holding_plan")), 1)
        d = self.get("/plan?key=" + key.replace("|", "%7C")).text
        self.assertIn("Status: <b>FILLED</b>", d)
        self.assertNotIn("Record the fill", d)
        self.assertEqual(self.flash(self.post("plan_outcome", {"key": key, "action": "cancel"}))[0], "err")

    def test_skip_and_cancel_a_plan(self):
        self.build()
        self.assertEqual(self.flash(self.post("plan_outcome", {"key": "AAA|2026-11-06|r0", "action": "skip_gap", "reason": "gapped"}))[1],
                         "AAA: recorded SKIPPED_GAP_UP.")
        self.assertEqual(self.flash(self.post("plan_outcome", {"key": "BBB|2026-11-06|r0", "action": "bogus"}))[0], "err")
        self.assertEqual(self.flash(self.post("plan_outcome", {"key": "ZZZ|x|r0", "action": "cancel"}))[0], "err")
        self.assertIn("SKIPPED_GAP_UP", self.get("/plans").text)
        d = self.get("/plan?key=AAA%7C2026-11-06%7Cr0").text
        self.assertNotIn("Record the fill", d)
        self.assertNotIn("Not buying", d)                              # already decided: no second decision form

    def test_journal_notes_and_watchlist(self):
        self.assertEqual(self.flash(self.post("note_add", {"session": "2026-11-06", "body": "  "}, nxt="/journal"))[0], "err")
        self.assertEqual(self.flash(self.post("note_add", {"session": "2026-11-06", "body": "x" * 4001}, nxt="/journal"))[0], "err")
        self.assertEqual(self.flash(self.post("note_add", {"session": "2026-11-06", "body": "waited for the open"}, nxt="/journal"))[1], "Note saved.")
        self.assertIn("waited for the open", self.get("/journal").text)
        self.assertEqual(self.flash(self.post("watch_add", {"ticker": "fpt"}, nxt="/journal"))[1], "Added to the watchlist.")
        self.assertEqual(self.flash(self.post("watch_add", {"ticker": "FPT"}, nxt="/journal"))[1], "Already on the watchlist.")
        self.assertIn("<b>FPT</b>", self.get("/journal").text)
        self.assertEqual(self.flash(self.post("watch_remove", {"ticker": "FPT"}, nxt="/journal"))[1], "Removed.")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM watchlist"), [(0,)])

    def test_backup_drill_and_scheduler_buttons(self):
        self.assertEqual(self.flash(self.post("backup_drill", nxt="/system"))[0], "err")           # nothing to restore yet
        lvl, msg = self.flash(self.post("backup_now", nxt="/system"))
        self.assertEqual(lvl, "ok", msg)
        self.assertEqual(self.flash(self.post("backup_drill", nxt="/system"))[0], "ok")
        t = self.get("/system").text
        self.assertIn("last verified copy", t)
        self.assertIn("passed", t)
        with mock.patch.object(scheduling, "task_status", return_value=(False, "not registered")):
            self.assertEqual(self.flash(self.post("sched_check", nxt="/system"))[0], "ok")
        self.assertIn("not registered", self.get("/system").text)

    def test_the_screens_write_through_the_same_validation_as_the_command_line(self):
        """A trade the CLI would refuse is refused by the screen: there is one rule set."""
        self.post("trade_add", {"ticker": "AAA", "side": "buy", "date": "2026-11-02", "qty": "100", "price": "120000"})
        lvl, msg = self.flash(self.post("trade_add", {"ticker": "AAA", "side": "sell", "date": "2026-11-03", "qty": "500", "price": "120000"}))
        self.assertEqual(lvl, "err")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM trade"), [(1,)])


class TestUiCommand(unittest.TestCase):
    def test_ui_command_prints_the_loopback_address_and_stops_cleanly(self):
        import io
        from contextlib import redirect_stdout
        server = SimpleNamespace(serve_forever=mock.Mock(side_effect=KeyboardInterrupt), server_close=mock.Mock())
        with mock.patch("ai_stock_scanner.ui.app.make_server", return_value=(server, SimpleNamespace(port=8765))), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["ui"]), 0)
        self.assertIn("http://127.0.0.1:8765/", out.getvalue())
        server.server_close.assert_called_once()

    def test_a_busy_port_is_a_plain_error(self):
        import io
        from contextlib import redirect_stderr
        err = io.StringIO()
        with mock.patch("ai_stock_scanner.ui.app.make_server", side_effect=OSError(10048, "address in use")), redirect_stderr(err):
            self.assertEqual(cli.main(["ui", "--port", "8765"]), 2)
        self.assertIn("cannot listen on 127.0.0.1:8765", err.getvalue())


class TestMethodStatus(UiCase):
    """Spec v6 F21: the filter's health is shown, and nothing else changes (A-F21-a)."""
    def record(self, state, method=None):
        e = {"n": 80, "mean": -0.01, "t": -2.5, "lo": -0.02, "hi": -0.002}
        summary = {"first": "2022-10-20", "last": "2026-11-10", "slippage": 0.0025, "zones": {}, "verdict": None, "gate": {}, "real_plans": None,
                   "coverage": {"names": 40, "with_statements": 40, "plans": 5, "plans_with_statements": 5, "without_statements": []},
                   "status": {"state": state, "variant": "rs20", "from": "2026-05-04", "to": "2026-10-26", "excess": e, "max_drawdown": -0.2, "drawdown_limit": -0.15}}
        c = init_database(self.s.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
        try:
            c.execute("INSERT INTO backtest_run(created_at,method,variants_json,params_json,params_sha256,data_to,first_session,last_session,n_tried,"
                      "summary_json,detail_file,code_version) VALUES('2026-11-14T04:00:00Z',?,'[]','{}','x','2026-11-10','2022-10-20','2026-11-10',3,?,'f','0')",
                      (method or factors.METHOD, json.dumps(summary)))
            c.commit()
        finally:
            c.close()

    def test_no_backtest_yet_says_how_to_run_one(self):
        self.assertIn("ai-scanner backtest run", self.get("/backtest").text)
        self.assertNotIn("SUY GIẢM", self.get("/board").text)

    def test_a_weakening_method_shows_on_the_board_and_in_the_digest(self):
        before = rn._config_hash(self.s)
        self.record("DECAY")
        page = self.get("/backtest").text
        self.assertIn("SUY GIẢM", page)
        self.assertIn("Các lần kiểm nghiệm", page)
        rn.run_scan(self.s, now=self.NOW)
        c = connect(self.s.scanner_db, readonly=True)
        self.addCleanup(c.close)
        self.assertIn("FILTER WEAKENING", rn.latest_digest(c)["text"])
        self.assertTrue("Phương pháp lọc: SUY GIẢM" in self.get("/board").text)
        self.assertEqual(rn._config_hash(self.s), before)
        self.record("PASS")
        self.assertNotIn("SUY GIẢM", self.get("/board").text)

    def test_the_status_of_another_method_is_not_shown_as_this_one(self):
        self.record("DECAY", method="OLD")
        self.assertNotIn("SUY GIẢM", self.get("/board").text)
        self.assertIn("chưa được kiểm nghiệm", self.get("/backtest").text)


if __name__ == "__main__":
    unittest.main()
