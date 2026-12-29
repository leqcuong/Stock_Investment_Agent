"""Tests for spec v4 (S14-S17): phone messages through Telegram and Zalo bots.

Synthetic data and a fake bot server on 127.0.0.1 only: nothing here can reach Telegram, Zalo, vnstock or the real keyring.
Run:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_phone_alerts -v
"""
import contextlib
import datetime as dt
import http.server
import io
import json
import sqlite3
import sys
import threading
import traceback
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_alerts as base  # noqa: E402
from test_alerts import at, status  # noqa: E402

from ai_stock_scanner import cli, scheduling  # noqa: E402
from ai_stock_scanner.alerts import channels as ch  # noqa: E402
from ai_stock_scanner.alerts import dispatch as ds  # noqa: E402
from ai_stock_scanner.alerts import message as mg  # noqa: E402
from ai_stock_scanner.alerts import outbox as ob  # noqa: E402
from ai_stock_scanner.alerts.inbox import list_inbox  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.ingest import refresh as rf  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database, utc_z  # noqa: E402
from ai_stock_scanner.storage.schema import SCANNER_MIGRATIONS  # noqa: E402

TOKEN = "123456:CANARY-secret_token_value"
MIN = dt.timedelta(minutes=1)


class FakeApi:
    def __init__(self, *errors):
        self.errors, self.texts = list(errors), []

    def send(self, text):
        err = self.errors.pop(0) if self.errors else None
        if err:
            raise err
        self.texts.append(text)
        return f"m{len(self.texts)}"


def brief(**kw):
    b = mg.build_brief(session="2026-12-28", vintage=0, statuses=[], setups=[], watch=[], late=False, run_at="15:41 28/12",
                       needs_session=False, key=None,
                       freshness={"latest_bar": "2026-12-28", "status": "FRESH", "sessions_behind": 0})
    return b | kw


EVENING = at(2026, 12, 28)
FULL = dict(alarms=[{"t": "FPT", "state": "INVALIDATED", "close": 94000, "stop": 95000}],
            holds=[{"t": "VCB", "state": "HOLD", "close": 61500, "stop": None}],
            setups=[{"t": "MWG", "cap": 52300, "stop": 49000, "entry": "2026-12-29"}],
            watch=[{"t": "HPG", "state": "WEAKENING", "prev": "ENTRY_SETUP", "changed": True, "close": 27100}])


class Message(unittest.TestCase):
    def test_level_0_has_counts_and_no_ticker_or_price(self):
        t = mg.render(brief(**FULL), level=0, now=EVENING, missed=[{"t": "SSI", "state": "INVALIDATED", "session": "2026-12-25"}])
        for word in ("FPT", "VCB", "MWG", "HPG", "SSI", "94", "95", "52", "%"):
            self.assertNotIn(word, t)
        self.assertIn("1 vị thế cần xem xét", t)

    def test_level_1_adds_names_and_level_2_adds_prices(self):
        one, two = (mg.render(brief(**FULL), level=n, now=EVENING) for n in (1, 2))
        self.assertIn("FPT", one)
        self.assertNotIn("94.000", one)
        self.assertIn("• FPT: đóng cửa dưới mức cắt lỗ; giá 94.000, cắt lỗ 95.000", two)
        self.assertIn("tối đa 52.300, cắt lỗ 49.000", two)
        self.assertIn("• VCB: giá 61.500, cắt lỗ chưa có", two)

    def test_no_level_carries_quantity_cost_or_profit_or_advice(self):
        s = status("FPT", "INVALIDATED", quantity=7777, avg_cost_vnd=123456.0, unrealised_pnl_vnd=-600123, unrealised_pct=-6.54)
        b = mg.build_brief(session="2026-12-28", vintage=0, statuses=[s], setups=[], watch=[], freshness={"status": "FRESH"},
                           late=False, run_at="x", needs_session=False, key=None)
        for level in (0, 1, 2):
            t = mg.render(b, level=level, now=EVENING).lower()
            for word in ("7777", "7.777", "123", "600", "6.54", "6,54", "nên mua", "nên bán"):
                self.assertNotIn(word, t)
            self.assertIn("không phải khuyến nghị", t)

    def test_the_cautions_stand_above_the_setups(self):                        # ADR-013
        b = brief(**FULL, cautions=["WEAK_MARKET", "FILTER_DECAY"])
        for level in (1, 2):
            t = mg.render(b, level=level, now=EVENING)
            self.assertLess(t.index("Thận trọng: thị trường yếu"), t.index("MWG"))
            self.assertIn("SUY GIẢM", t)
        self.assertNotIn("Thận trọng", mg.render(brief(cautions=["WEAK_MARKET"]), level=2, now=EVENING))      # nothing to buy
        old = brief(**FULL)
        del old["cautions"]
        self.assertNotIn("Thận trọng", mg.render(old, level=2, now=EVENING))

    def test_first_line_and_stale_data_never_reads_as_all_clear(self):
        self.assertTrue(mg.render(brief(), level=2, now=EVENING).startswith("[KHÔNG CÓ VIỆC] Phiên 28/12"))
        self.assertTrue(mg.render(brief(**FULL), level=2, now=EVENING).startswith("[CẦN XEM]"))
        for bad in ({"stale": True, "behind": 1, "asof": "2026-12-25"}, {"needs_session": True}):
            t = mg.render(brief(**bad), level=2, now=EVENING)
            self.assertTrue(t.startswith("[CẦN BẠN XỬ LÝ]"))
            self.assertNotIn("không có thay đổi", t)
        self.assertIn("KHÔNG dùng được", mg.render(brief(stale=True, asof="2026-12-25"), level=0, now=EVENING))

    def test_after_the_open_a_setup_loses_its_entry_price_and_late_is_said(self):
        t = mg.render(brief(**FULL, late=True, run_at="09:30 29/12"), level=2, now=at(2026, 12, 29, 9, 30))
        self.assertIn("MÃ MẠNH NHẤT (1), chỉ để theo dõi: phiên 29/12 đã mở cửa, không còn giá vào.\n• MWG\n", t)
        for price in ("52.300", "49.000", "tối đa"):
            self.assertNotIn(price, t)
        self.assertIn("FPT", t)
        self.assertIn("TRỄ: phân tích lúc 09:30 29/12", t)

    def test_a_quiet_day_still_says_how_things_stand(self):
        def row(sym, close, chg, ret, sma, score):
            return {"symbol": sym, "metrics": {"close": close, "chg_1d": chg, "ret_20": ret, "dist_sma_20": sma, "score_pct": score}}
        market = {"state": "WEAKER", "vnindex_close": 1556.94, "vnindex_above_sma50": False, "breadth": 0.125,
                  "strip": [{"symbol": "VNINDEX", "chg_1d": -0.0103}]}
        b = brief(watch=[{"t": t, "state": "WAIT", "prev": "WAIT", "changed": False, "close": None} for t in ("YEG", "HPG", "SSI", "NEW")],
                  setups=FULL["setups"], cautions=["FILTER_DECAY"])
        b |= mg.context(market, [row("HPG", 17.8, -0.03, -0.112, -0.091, 33.75), row("SSI", 16.15, 0.0, 0.05, 0.02, 60.0),
                                 row("YEG", 5.32, None, None, -0.1, None), row("MWG", 51.3, 0.01, 0.2, 0.05, 97.0), row("OTH", 1.0, 0, 0, 0, 1.0)],
                        {"state": "DECAY", "excess": {"mean": -0.0201}}, {"HPG", "SSI", "YEG", "MWG", "NEW"})
        self.assertNotIn("OTH", b["names"])
        t = mg.render(b, level=2, now=at(2026, 12, 29, 9, 30))
        self.assertIn("THỊ TRƯỜNG YẾU: VN-Index 1.556,94 (-1,0%), dưới trung bình 50 phiên; 12% số mã trên trung bình 20 phiên (TB20).", t)
        self.assertIn("SUY GIẢM (gần đây mỗi lệnh kém mức trung bình 2,0%).", t)
        self.assertIn("• MWG 51.300 (+1,0%): 20 phiên +20,0%, trên TB20 5,0%\n", t)
        self.assertIn("THEO DÕI (4): chưa mã nào đạt điều kiện (giá trên TB20 và mạnh hơn 90% số mã)", t)
        self.assertIn("• HPG 17.800 (-3,0%): dưới TB20 9,1%, mạnh hơn 33% số mã", t)
        self.assertIn("• YEG 5.320: dưới TB20 10,0%, không được xếp hạng", t)
        self.assertIn("• NEW: chờ", t)
        self.assertLess(t.index("SSI"), t.index("HPG"))                          # the strongest watched name first
        self.assertIn("MWG phiên 29/12: tối đa 52.300", mg.render(b, level=2, now=EVENING))
        one = mg.render(b, level=1, now=EVENING)
        self.assertIn("THỊ TRƯỜNG YẾU\n", one)
        for number in ("%", "1.556", "17.800", "52.300"):
            self.assertNotIn(number, one)
        self.assertNotIn("THỊ TRƯỜNG", mg.render(b | {"stale": True}, level=2, now=EVENING))     # old prices describe nothing

    def test_long_messages_drop_the_least_urgent_lines_and_say_so(self):
        many = [{"t": f"H{i:03}", "state": "HOLD", "close": 10000, "stop": 9000} for i in range(200)]
        t = mg.render(brief(alarms=FULL["alarms"], holds=many), level=2, now=EVENING)
        self.assertLessEqual(len(t), ch.MAX_TEXT)
        self.assertIn("FPT", t)
        self.assertRegex(t, r"và \d+ dòng nữa")
        self.assertTrue(t.endswith(mg.FOOTER))


class Case(base.RunCase):
    """RunCase: AAA is held and closed below its stop on Friday 2026-11-06."""
    def setUp(self):
        super().setUp()
        init_database(self.s.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real").close()

    def on(self, *names, when=None, level=2):
        for n in names or ("telegram",):
            ds.switch(self.s, n, "on", when or self.NOW - MIN, level)

    def go(self, api, now=None):
        load = (lambda c: api[c]) if isinstance(api, dict) else (lambda c: api)
        return ds.dispatch(self.s, now or self.NOW, load=load, sleep=lambda s: None)

    def deliveries(self, channel="telegram"):
        return self.q("SELECT status, failure_code, transport_msg_id FROM alert_delivery WHERE channel=? ORDER BY at, attempt", (channel,))


class Dispatch(Case):
    def test_one_message_for_all_events_and_none_on_replay(self):
        self.on()
        self.run_scan()
        api = FakeApi()
        self.assertEqual([o.status for o in self.go(api)], ["sent"])
        self.assertEqual(len(api.texts), 1)
        self.assertIn("• AAA: đóng cửa dưới mức cắt lỗ; giá 94.000, cắt lỗ 95.000", api.texts[0])
        sent = [d for d in self.deliveries() if d[0] == "sent"]
        self.assertEqual({d[2] for d in sent}, {"m1"})
        self.assertEqual(len(sent), self.q("SELECT COUNT(*) FROM alert_event")[0][0])
        self.assertEqual(self.run_scan(now=self.NOW + 5 * MIN).status, "replay")
        self.assertEqual([o.status for o in self.go(api, self.NOW + 6 * MIN)], ["nothing"])
        self.assertEqual(len(api.texts), 1)

    def test_switching_on_never_sends_history(self):
        self.run_scan()
        self.on(when=self.NOW + MIN)
        api = FakeApi()
        self.assertEqual([o.status for o in self.go(api, self.NOW + 2 * MIN)], ["nothing"])
        ds.switch(self.s, "telegram", "off", self.NOW + 3 * MIN)
        self.assertEqual(self.go(api, self.NOW + 4 * MIN), [])

    def test_a_new_vintage_is_sent_only_when_something_changed(self):
        self.on()
        self.run_scan()
        api = FakeApi()
        self.go(api)
        hc.set_plan(self.app, ticker="AAA", stop_vnd=96_000)                       # new inputs, same state
        self.assertEqual(self.run_scan(now=self.NOW + 5 * MIN).vintage, 1)
        self.assertEqual([o.status for o in self.go(api, self.NOW + 6 * MIN)], ["nothing"])
        hc.set_plan(self.app, ticker="AAA", stop_vnd=90_000)                       # back to HOLD
        self.run_scan(now=self.NOW + 7 * MIN)
        self.go(api, self.NOW + 8 * MIN)
        self.assertEqual(len(api.texts), 2)
        self.assertIn("(cập nhật)", api.texts[1])

    def test_network_down_then_resend_sends_exactly_once(self):
        self.on()
        self.assertEqual(self.run_scan().status, "completed")
        down = FakeApi(*[ch.SendError("TRANSIENT", "NETWORK")] * 3)
        self.assertEqual([o.status for o in self.go(down)], ["failed"])            # one try and two quick retries
        self.assertEqual([o.status for o in self.go(down, self.NOW + MIN)], ["nothing"])      # not before the retry time
        self.go(down, self.NOW + 30 * MIN)
        self.go(down, self.NOW + 60 * MIN)
        self.assertEqual(len(down.texts), 1)
        self.assertNotIn("có thể trùng", down.texts[0])

    def test_an_unknown_outcome_is_resent_once_and_labelled(self):
        self.on()
        self.run_scan()
        api = FakeApi(KeyboardInterrupt())                                          # killed between the send and the record
        with self.assertRaises(KeyboardInterrupt):
            self.go(api)
        self.assertEqual([o.status for o in self.go(api, self.NOW + MIN)], ["nothing"])       # maybe another process is sending
        self.go(api, self.NOW + 6 * MIN)
        self.go(api, self.NOW + 60 * MIN)
        self.assertEqual(len(api.texts), 1)
        self.assertIn("có thể trùng", api.texts[0])

    def test_a_timeout_is_not_retried_at_once_and_is_labelled_later(self):
        self.on()
        self.run_scan()
        api = FakeApi(ch.SendError("TIMEOUT"))
        self.go(api)
        self.assertEqual(api.texts, [])
        self.go(api, self.NOW + 6 * MIN)
        self.assertIn("có thể trùng", api.texts[0])

    def test_three_auth_failures_stop_the_channel_until_it_is_set_up_again(self):
        self.on()
        self.run_scan()
        api, now, seen = FakeApi(*[ch.SendError("AUTH", 401)] * 3), self.NOW, []
        for _ in range(3):
            seen.append(self.go(api, now)[0].status)
            now += dt.timedelta(hours=3)
        self.assertEqual(seen, ["failed", "failed", "blocked"])
        never = mock.Mock(side_effect=AssertionError("no network call"))
        self.assertEqual(ds.dispatch(self.s, now, load=never)[0].status, "blocked")
        self.assertTrue(ds.overview(self.s)[0]["blocked"])
        self.on(when=now)
        self.assertFalse(ds.overview(self.s)[0]["blocked"])

    def test_monthly_quota_waits_for_the_next_month(self):
        self.on("zalo")
        self.run_scan()
        self.go(FakeApi(ch.SendError("QUOTA", 429)))
        self.assertEqual({r[0] for r in self.q("SELECT retry_after FROM alert_delivery WHERE status='failed'")}, {"2026-11-30T17:05:00Z"})

    def test_one_broken_channel_does_not_stop_the_other(self):
        self.on("telegram", "zalo")
        self.run_scan()
        good = FakeApi()
        out = self.go({"telegram": FakeApi(ch.SendError("AUTH", 401)), "zalo": good})
        self.assertEqual([(o.channel, o.status) for o in out], [("telegram", "failed"), ("zalo", "sent")])
        self.assertEqual(len(good.texts), 1)

    def test_an_alarm_that_persists_is_still_counted_the_next_session(self):
        self.on(level=0)
        self.run_scan()
        api = FakeApi()
        self.go(api)
        crawl = sqlite3.connect(self.s.crawl_db)
        for sym, px in (("AAA", 93.0), ("BBB", 101.0), ("VNINDEX", 101.0)):
            crawl.execute("INSERT INTO daily_bars VALUES(?,?,?,?,?,?,?,?,?,?)", (sym, "2026-11-09", "b", px, px, px, px, 1000, "t", "x"))
        crawl.commit()
        crawl.close()
        monday = at(2026, 11, 9)
        self.assertEqual(self.run_scan(now=monday).events, 0)                        # same state: no new event
        self.go(api, monday)
        self.assertIn("1 vị thế cần xem xét", api.texts[1])

    def test_an_unsent_high_alert_of_an_earlier_session_still_gets_out(self):
        self.on()
        self.run_scan()
        hc.set_plan(self.app, ticker="AAA", stop_vnd=90_000)
        self.run_scan(now=at(2026, 11, 9))
        api = FakeApi()
        self.go(api, at(2026, 11, 9))
        self.assertIn("• AAA phiên 06/11: đóng cửa dưới mức cắt lỗ", api.texts[0])

    def test_a_stale_setup_is_dropped_outside_but_kept_in_the_inbox(self):
        self.on()
        self.run_scan()
        c = connect(self.s.scanner_db)
        late = at(2026, 11, 9, 9, 30)
        run_id = c.execute("SELECT MAX(run_id) FROM analysis_run").fetchone()[0]
        t = ob.Transition("BBB", "WAIT", "ENTRY_SETUP", True, "MEDIUM", {"ticker": "BBB"})
        ob.record_watchlist(c, run_id=run_id, session="2026-11-06", vintage=0, transitions=[t], now=self.NOW,
                            setup_deliver_by=utc_z(at(2026, 11, 9, 9)))
        ob.deliver(c, "inbox", ob.InboxTransport(), late)
        c.close()
        self.assertIn("BBB", {i["ticker"] for i in list_inbox(self.s)})
        self.go(FakeApi(), late)
        self.assertIn(("abandoned", "EXPIRED_BEFORE_DELIVERY", None), self.deliveries())

    def test_synthetic_events_never_leave(self):
        self.on()
        c = connect(self.s.scanner_db)
        c.execute("INSERT INTO analysis_run(kind,session_date,trigger,status,started_at) VALUES('scan','2026-11-06','manual','completed',?)",
                  (utc_z(self.NOW),))
        ob.record_scan(c, run_id=1, session="2026-11-06", vintage=0, transitions=[], digest={"text": "x", "brief": brief()},
                       synthetic=True, now=self.NOW)
        c.close()
        api = FakeApi()
        self.go(api)
        self.assertEqual(api.texts, [])


class SourceSession(Case):
    def test_an_ended_session_is_its_own_error_and_alerts_once_per_session(self):
        self.s.vnstock.source = "tcbs"
        for state, code in (("OK", "CRAWL_STOPPED"), ("EXPIRED", "VNSTOCK_SOURCE_OTP")):
            r = rf.refresh(self.s, now=self.NOW, health=lambda s: rf.Health(True), crawl=lambda s, y: 2,
                           session=lambda s, n: {"state": state})
            self.assertEqual((r.status, r.error_code), ("blocked", code))
        self.run_scan()
        hc.set_plan(self.app, ticker="AAA", stop_vnd=90_000)
        self.assertEqual(self.run_scan(now=self.NOW + MIN).vintage, 1)
        self.assertEqual(self.q("SELECT COUNT(*) FROM alert_event WHERE event_type='OPERATIONAL'")[0][0], 1)

    def test_reminder_only_when_the_session_is_over_or_about_to_end(self):
        now = at(2026, 12, 28, 15)                                                   # a Monday

        def ends(h, m=0):
            return {"source": "tcbs", "state": "OK", "expires_at": at(2026, 12, 28, h, m).isoformat()}
        gone = {"source": "tcbs", "state": "EXPIRED"}
        self.assertTrue(ds.needs_reminder(gone, now))
        self.assertTrue(ds.needs_reminder(ends(15, 45), now))
        self.assertFalse(ds.needs_reminder(ends(20), now))
        self.assertFalse(ds.needs_reminder({"source": "tcbs", "state": "UNKNOWN"}, now))
        self.assertFalse(ds.needs_reminder(gone, at(2026, 12, 27, 15)))              # Sunday
        self.assertFalse(ds.needs_reminder(gone, now, {dt.date(2026, 12, 28)}))      # holiday
        self.on(when=now - MIN)
        api = FakeApi()
        for _ in range(2):
            ds.remind(self.s, now, session=lambda s, n: gone, load=lambda c: api)
        self.assertEqual(len(api.texts), 1)
        self.assertIn("trước 15:40", api.texts[0])


class Handler(http.server.BaseHTTPRequestHandler):
    answers, seen = [], []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Handler.seen.append((self.path, body))
        code, data = Handler.answers.pop(0)
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        if code == 302:
            self.send_header("Location", "http://127.0.0.1:1/elsewhere")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def api(self, channel, *answers):
        Handler.answers, Handler.seen = list(answers), []
        return ch.BotApi(channel, TOKEN, "42", base=self.base)

    def test_send(self):
        for c in ch.CHANNELS:
            self.assertEqual(self.api(c, (200, {"ok": True, "result": {"message_id": 7}})).send("xin chào"), "7")
            path, body = Handler.seen[0]
            self.assertEqual((path, body["chat_id"], body["text"]), (f"/bot{TOKEN}/sendMessage", "42", "xin chào"))

    def test_errors_are_classified_and_never_carry_the_token(self):
        cases = [("telegram", 401, "AUTH"), ("telegram", 403, "AUTH"), ("telegram", 400, "REJECTED"), ("telegram", 502, "TRANSIENT"),
                 ("telegram", 302, "TRANSIENT"), ("zalo", 401, "AUTH"), ("zalo", 429, "QUOTA"), ("zalo", 403, "TRANSIENT"),
                 ("zalo", 423, "REJECTED")]
        for c, code, kind in cases:
            for http_code in {code} if code == 302 else {code, 200}:                  # an API may answer HTTP 200 with ok=false
                with self.assertRaises(ch.SendError) as e:
                    self.api(c, (http_code, {"ok": False, "error_code": code, "description": TOKEN})).send("x")
                self.assertEqual(e.exception.kind, kind, (c, code))
                self.assertNotIn("CANARY", "".join(traceback.format_exception(e.exception)))
        with self.assertRaises(ch.SendError) as e:
            self.api("telegram", (429, {"ok": False, "error_code": 429, "parameters": {"retry_after": 17}})).send("x")
        self.assertEqual((e.exception.kind, e.exception.retry_after), ("TRANSIENT", 17))
        with self.assertRaises(ch.SendError) as e:
            self.api("telegram", (200, b"<html>")).send("x")
        self.assertEqual(e.exception.kind, "TIMEOUT")
        with self.assertRaises(ch.SendError) as e:
            ch.BotApi("telegram", TOKEN, "1", base="http://127.0.0.1:1").send("x")
        self.assertEqual(e.exception.kind, "TRANSIENT")
        self.assertNotIn("CANARY", "".join(traceback.format_exception(e.exception)) + repr(self.api("zalo")))
        with self.assertRaises(ch.SendError):
            ch.BotApi("telegram", "12:abc/../../x", "1")

    def test_pairing_reads_private_chats_only(self):
        upd = [{"update_id": 5, "message": {"chat": {"id": -9, "type": "group"}, "text": "abc"}},
               {"update_id": 6, "message": {"chat": {"id": 8, "type": "private"}, "text": "abc"}}]
        self.assertEqual(self.api("telegram", (200, {"ok": True, "result": upd})).messages(), ([{"chat_id": "8", "text": "abc"}], 7))
        one = {"message": {"chat": {"id": "z1", "chat_type": "PRIVATE"}, "text": "abc"}, "event_name": "message.text.received"}
        self.assertEqual(self.api("zalo", (200, {"ok": True, "result": one})).messages()[0], [{"chat_id": "z1", "text": "abc"}])
        self.assertEqual(self.api("zalo", (408, {"ok": False, "error_code": 408})).messages(), ([], None))


class Ring:
    def __init__(self):
        self.d = {}

    def set_password(self, s, u, p):
        self.d[(s, u)] = p

    def get_password(self, s, u):
        return self.d.get((s, u))

    def delete_password(self, s, u):
        del self.d[(s, u)]


class Commands(Case):
    def setUp(self):
        super().setUp()
        self.ring = Ring()
        for p in (mock.patch.object(ch, "_ring", lambda: self.ring), mock.patch.object(cli, "load_settings", lambda c: self.s),
                  mock.patch.object(cli, "_now", lambda: self.NOW)):
            p.start()
            self.addCleanup(p.stop)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(list(args))
        return rc, out.getvalue() + err.getvalue()

    def test_setup_pairs_with_the_right_code_only_and_leaks_no_token(self):
        polls = []

        class Bot(FakeApi):
            def name(self):
                return "my_bot"

            def messages(self, offset=None, wait_s=20):
                polls.append(offset)
                return [{"chat_id": "666", "text": "deadbeef"} if len(polls) == 1 else {"chat_id": "42", "text": "0a1b2c3d"}], 1
        with mock.patch("getpass.getpass", return_value=TOKEN), mock.patch("secrets.token_hex", return_value="0a1b2c3d"), \
                mock.patch("time.sleep"), mock.patch.object(ch, "BotApi", lambda *a, **k: Bot()):
            rc, out = self.cli("alerts", "setup", "telegram")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ring.d[(ch.SERVICE, "telegram/chat_id")], "42")
        status_text = self.cli("alerts", "status")[1]
        self.assertIn("mức chi tiết 2", status_text)
        for blob in [out, status_text] + [p.read_bytes().decode("latin1") for p in Path(self.tmp.name).rglob("*") if p.is_file()]:
            self.assertNotIn("CANARY", blob)
        self.cli("alerts", "level", "telegram", "--level", "0")
        self.assertIn("mức chi tiết 0", self.cli("alerts", "status")[1])
        self.cli("alerts", "off", "telegram")
        self.assertEqual(self.ring.d, {})

    def test_a_failing_channel_does_not_fail_the_run_or_the_backup(self):
        with mock.patch("ai_stock_scanner.alerts.dispatch.dispatch", side_effect=RuntimeError(TOKEN)):
            rc, out = self.cli("run", "--quiet")
        self.assertEqual(rc, 0)
        self.assertIn("backup: ok", out)
        self.assertIn("alerts: not sent (RuntimeError)", out)
        self.assertNotIn("CANARY", out)

    def test_tasks_and_screens(self):
        exe = Path("C:/x/ai-scanner.exe")
        daily = scheduling.task_xml(exe, Path("C:/x"), user="PC\\me")                 # for any user it would need administrator rights
        self.assertIn("<LogonTrigger><Enabled>true</Enabled><UserId>PC\\me</UserId></LogonTrigger>", daily)
        self.assertIn("T15:00:00", scheduling.remind_task_xml(exe, Path("C:/x")))
        send = scheduling.send_task_xml(exe, Path("C:/x"))
        self.assertTrue(all(x in send for x in ("T16:30:00", "T20:00:00", "<Arguments>alerts send</Arguments>")))
        import xml.dom.minidom
        xml.dom.minidom.parseString(send.replace('encoding="UTF-16"', ""))
        from ai_stock_scanner.ui.app import App
        self.run_scan()
        self.on()
        ds.switch(self.s, "telegram", "blocked", self.NOW)
        app = App(self.s, now_fn=lambda: self.NOW, session_fn=lambda s, n: {"state": "NONE"}, key_fn=lambda s: None)
        host = {"host": "127.0.0.1:8765"}
        self.assertIn("Telegram: STOPPED", app.handle("GET", "/system", host).text)
        self.assertIn("Kênh Telegram đã bị ngắt", app.handle("GET", "/board", host).text)


if __name__ == "__main__":
    unittest.main()
