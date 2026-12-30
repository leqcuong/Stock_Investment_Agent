"""Tests for the backtest engine and its statistics (spec v6 S24): no look-ahead, pessimistic fills, and the two checks that
matter most: nothing is found in noise, and a planted signal is found.

Acceptance A-F19-a, c, d, e, and the synthetic half of A-F19-b. No network, no real data.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_backtest -v
"""
import contextlib
import datetime as dt
import io
import json
import random
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_factors import statements  # noqa: E402
from test_snapshot import SESSION, clean_env, make_crawl  # noqa: E402

from ai_stock_scanner import cli  # noqa: E402
from ai_stock_scanner.analysis import fundamentals as fu  # noqa: E402
from ai_stock_scanner.analysis import snapshot as sn  # noqa: E402
from ai_stock_scanner.analysis.features import Day  # noqa: E402
from ai_stock_scanner.analysis import factors  # noqa: E402
from ai_stock_scanner.backtest import engine as bt  # noqa: E402
from ai_stock_scanner.backtest import monitor as mo  # noqa: E402
from ai_stock_scanner.backtest import report as rp  # noqa: E402
from ai_stock_scanner.backtest import stats as st  # noqa: E402
from ai_stock_scanner.config import Settings, Sizing  # noqa: E402
from ai_stock_scanner.plans.results import evaluate  # noqa: E402

FREE = SimpleNamespace(fee_buy_rate=0.0, fee_sell_rate=0.0, tax_rate=0.0)
ALL = bt.MAIN | bt.ABLATION


def sessions(n, end=dt.date(2026, 12, 11)):
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= dt.timedelta(days=1)
    return out[::-1]


def bars(dates, closes, vol=2_000_000):
    prev, out = closes[0], []
    for d, c in zip(dates, closes):
        out.append(Day(d, prev, max(prev, c) * 1.002, min(prev, c) * 0.998, c, vol))      # opens at yesterday's close
        prev = c
    return out


def market(n_names=60, n=430, drift=0.0, seed=7, fin=False):
    """Random walks of 1.2% a day; `drift`: the spread of constant daily drifts, a momentum signal when it is not 0."""
    rnd, dates = random.Random(seed), sessions(n)

    def walk(mu, sigma):
        x, out = 20.0, []
        for _ in range(n):
            x *= 1 + max(-0.06, min(0.06, rnd.gauss(mu, sigma)))
            out.append(x)
        return out
    stocks = {f"R{k:02d}": bt.Series(bars(dates, walk(drift * (k / (n_names - 1) - 0.5), 0.012)), "HOSE", f"{k % 6}000")
              for k in range(n_names)}
    stmts = {s: statements(profit=50.0 + 5 * k) for k, s in enumerate(stocks)} if fin else {}
    return bt.Data(dates, bars(dates, walk(0, 0.008)), stocks, stmts)


def cut(data, i):
    """The same world as it was at the close of dates[i]: later bars and statements do not exist yet."""
    asof = data.dates[i]
    stmts = {s: fu.Statements(s, {k: {p: v for p, v in vals.items() if k[0] == "RATIO_Y" and p < asof[:4]
                                      or k[0] != "RATIO_Y" and fu.known_on(p) <= asof} for k, vals in fs.lines.items()}, {}, fs.company_type)
             for s, fs in data.statements.items()}
    return bt.Data(data.dates[:i + 1], data.index[:i + 1],
                   {k: bt.Series([b for b in s.raw if b.d <= asof], s.exchange, s.icb) for k, s in data.stocks.items()}, stmts, data.closed)


class NoLookAhead(unittest.TestCase):
    def test_twenty_random_sessions_are_the_same_without_the_future(self):                          # A-F19-a
        data = market(fin=True)
        data.stocks["R59"].exchange = "DELISTED"
        kw = dict(breadth_min=0.5, min_ranked=30)
        for i in random.Random(1).sample(range(130, len(data.dates) - 1), 20):
            full, then = bt.session(data, i, **kw), bt.session(cut(data, i), i, **kw)
            self.assertEqual(full, then, data.dates[i])
            self.assertTrue(full.groups)
            for v in ALL.values():
                self.assertEqual(bt.pick(full, v, 5), bt.pick(then, v, 5))

    def test_a_delisted_name_changes_venue_only_after_its_moves_show_it(self):
        dates = sessions(60)
        closes = [10.0] * 30 + [11.4, 10.0, 11.4, 10.0] + [10.0] * 26                                # +14%, -12.3%, +14%, -12.3%
        s = bt.Series(bars(dates, closes), "DELISTED")
        self.assertEqual((s.venue(dates[31]), s.venue(dates[32]), s.venue(dates[-1])), ("HOSE", "UPCOM", "UPCOM"))


class SameAsTheDailyRun(unittest.TestCase):
    def test_eligible_names_and_the_baseline_match_the_snapshot(self):                              # A-F19-b, on synthetic bars
        clean_env(self)
        s = Settings(data_dir=Path(tempfile.mkdtemp()))
        make_crawl(s.crawl_db)
        snap = sn.build_snapshot(s, session=SESSION)
        data = bt.load(s, [r["symbol"] for r in snap.rows])
        ses = bt.session(data, data.dates.index(SESSION), breadth_min=0.5, min_ranked=30)
        ranked = {r["symbol"]: r["metrics"] for r in snap.rows if r["metrics"]["rs_reason"] is None}
        self.assertEqual(set(ses.eligible), set(ranked))
        for sym, m in ses.eligible.items():
            self.assertEqual(m, {k: ranked[sym][k] for k in m}, sym)
        self.assertEqual(ses.state, snap.market["state"])
        self.assertEqual(set(bt.pick(ses, replace(factors.LIVE, gate=False), 99)),
                             {r["symbol"] for r in snap.rows if "candidate" in r["groups"]})


class Fills(unittest.TestCase):
    def one(self, change=None, n=60, drop_after=None, exchange="HOSE", halted=()):
        """A flat stock at 20,000; `change`: {session offset from the signal: (open, close)}; signal at index 20. `halted`:
        offsets where the source repeats the last price with volume 0."""
        dates = sessions(n)
        b = {d: Day(d, 20.0, 20.2, 19.8, 20.0, 0 if k - 20 in halted else 1e6) for k, d in enumerate(dates)}
        for k, (o, c) in (change or {}).items():
            b[dates[20 + k]] = Day(dates[20 + k], o, max(o, c), min(o, c), c, 1e6)
        rows = [b[d] for k, d in enumerate(dates) if drop_after is None or k <= 20 + drop_after]
        data = bt.Data(dates, rows, {"AAA": bt.Series(rows, exchange)})
        return bt.trade(data, "AAA", 20), dates

    def test_an_open_at_the_ceiling_is_not_a_fill_and_above_the_cap_is_skipped(self):               # A-F19-c
        self.assertEqual(self.one({1: (21.4, 21.4)})[0]["status"], "AT_CEILING")
        self.assertEqual(self.one({1: (20.6, 20.6)})[0]["status"], "NOT_FILLED")
        self.assertEqual(self.one({1: (20.4, 20.4)})[0]["status"], "FILLED")                        # exactly the cap

    def test_it_sells_at_the_open_of_t_11_or_later_when_the_floor_is_locked(self):
        t, dates = self.one({11: (22.0, 22.0)})
        self.assertEqual((t["status"], t["entry"], t["exit"], len(t["path"])), ("FILLED", dates[21], dates[31], 10))
        self.assertAlmostEqual(t["gross"], 0.1)
        t, dates = self.one({11: (18.6, 18.6), 12: (18.0, 18.0)})
        self.assertEqual((t["exit"], len(t["path"])), (dates[32], 11))
        self.assertAlmostEqual(t["gross"], -0.1)

    def test_a_stock_that_stops_trading_is_sold_at_half_and_the_end_of_the_data_is_not_a_result(self):
        t, _ = self.one(drop_after=5)
        self.assertEqual((t["status"], round(t["gross"], 6)), ("DELISTED", -0.5))
        self.assertEqual(self.one(drop_after=0)[0]["status"], "ENTRY_UNOBSERVED")
        self.assertEqual(self.one(n=31)[0]["status"], "NOT_MATURED")
        self.assertEqual(self.one(n=32)[0]["status"], "FILLED")
        self.assertEqual(self.one(n=40, drop_after=5)[0]["status"], "NOT_MATURED")                  # halted, not yet proven gone

    def test_a_halted_stock_cannot_be_bought_or_sold(self):
        self.assertEqual(self.one(halted=(1,))[0]["status"], "ENTRY_UNOBSERVED")
        t, dates = self.one({25: (12.0, 12.0)}, halted=range(5, 25))                                 # comes back 40% lower
        self.assertEqual((t["status"], t["exit"], round(t["gross"], 6)), ("FILLED", dates[46], 0.0))  # floor-locked at 12, sold a day later
        t, dates = self.one({k: (12.0, 12.0) for k in range(25, 40)}, halted=range(5, 25))
        self.assertEqual((t["exit"], round(t["gross"], 6)), (dates[46], -0.4))
        t, _ = self.one(halted=range(5, 40))                                                         # halted for good
        self.assertEqual((t["status"], round(t["gross"], 6)), ("DELISTED", -0.5))

    def test_a_stock_locked_at_the_floor_until_it_disappears_is_a_loss(self):
        fall = {10 + k: (round(20 * 0.93 ** k, 2),) * 2 for k in range(1, 6)}
        t, _ = self.one(fall, drop_after=15)
        self.assertEqual(t["status"], "DELISTED")
        self.assertAlmostEqual(t["gross"], 0.5 * round(20 * 0.93 ** 5, 2) / 20 - 1, places=5)

    def test_the_return_is_the_one_of_the_stored_plan_results(self):
        t, dates = self.one({11: (22.0, 22.0)})
        plan = {"plan_key": "k", "ticker": "AAA", "signal_session": dates[20], "entry_session": dates[21], "time_exit_session": dates[31],
                "entry_cap_vnd": 20_400}
        b = [Day(d, 22.0 if d == dates[31] else 20.0, 22.0, 19.0, 20.0, 1e6) for d in dates]
        live = evaluate(plan, b, asof=dates[-1], rebased_on=None, fees=Sizing())
        self.assertAlmostEqual(live["ret_net"], st.net_return(t["open_entry"], t["open_exit"], Sizing()), places=6)


class Findings(unittest.TestCase):
    def replay(self, data):
        return bt.run(data, {"rs20": ALL["rs20"], "mf-no-gate": ALL["mf-no-gate"]}, first=data.dates[150], last=data.dates[-1])

    def test_noise_shows_no_excess(self):                                                            # A-F19-d
        res = self.replay(market(seed=11))
        for v in res.picks:
            e = st.newey_west([r["excess"] for r in st.daily(res, v, "HOSE", FREE, 0.0)])
            self.assertGreater(e["n"], 200)
            self.assertLess(abs(e["t"]), 2.0, (v, e))

    def test_a_planted_signal_is_found_and_costs_reduce_it(self):                                    # A-F19-e
        res = self.replay(market(drift=0.006, seed=11))
        for v in res.picks:
            free = st.summarize(res, v, "HOSE", FREE, 5, res.dates, 0.0)
            paid = st.summarize(res, v, "HOSE", Sizing(), 5, res.dates)
            self.assertGreater(free["excess"]["t"], 4.0, v)
            self.assertLess(paid["excess"]["mean"], free["excess"]["mean"] - 0.008)                  # 0.4% fees and tax, 0.5% slippage
            self.assertEqual(sum(free["status"].values()), free["plans"])
            self.assertEqual(free["status"]["NOT_MATURED"], sum(len(res.picks[v][d]) for d in res.dates[-11:]))


class Figures(unittest.TestCase):
    def test_newey_west_by_hand(self):
        xs = [1.0, 2.0, 3.0, 2.0]                                                                    # deviations -1, 0, 1, 0
        self.assertEqual({k: st.newey_west(xs, 0)[k] for k in ("n", "mean")}, {"n": 4, "mean": 2.0})
        self.assertAlmostEqual(st.newey_west(xs, 0)["t"], 2 / (0.5 / 4) ** 0.5)
        self.assertAlmostEqual(st.newey_west(xs, 1)["t"], 2 / (0.5 / 4) ** 0.5)                      # lag-1 products sum to 0
        self.assertAlmostEqual(st.newey_west(xs, 2)["t"], 2 / ((0.5 - 2 * (1 / 3) * 0.25) / 4) ** 0.5)
        self.assertIsNone(st.newey_west([1.0, 1.0, 1.0])["t"])
        self.assertIsNone(st.newey_west([])["mean"])

    def test_zones_and_drawdown(self):
        self.assertEqual([st.zone(d) for d in ("2025-10-30", "2025-10-31", "2026-11-05", "2026-11-06")],
                         ["development", "seen", "seen", "fresh"])
        self.assertAlmostEqual(st.max_drawdown([1.1, 0.99, 1.2, 0.9]), -0.25)
        self.assertEqual(st.max_drawdown([1.0, 1.1]), 0.0)
        segs = st.segments(sessions(900, dt.date(2025, 12, 31)))
        self.assertEqual(([len(s) for s in segs], segs[-1][-1]), ([126] * 6, "2025-10-30"))

    def test_equity_of_one_plan(self):
        dates = sessions(14)
        t = {"signal": dates[0], "venue": "HOSE", "status": "FILLED", "open_entry": 100.0, "open_exit": 110.0, "gross": 0.1,
             "path": [1.0] * 9 + [1.05], "symbol": "A", "icb": None}
        skip = t | {"symbol": "B", "status": "NOT_FILLED"}
        res = bt.Result(dates, {d: "MIXED" for d in dates}, {}, {d: {"HOSE": 0.02} for d in dates},
                        {"v": {d: (["A", "B"] if d == dates[0] else []) for d in dates}}, {(dates[0], "A"): t, (dates[0], "B"): skip})
        nav = st.equity(res, "v", "HOSE", FREE, 0.0, 5, dates)
        self.assertEqual((nav[0], nav[9]), (1.0, 1.0))
        self.assertAlmostEqual(nav[-1], (1 + 0.05 / 50) ** 2)                                        # one of 50 slots gains 5% twice
        got = st.summarize(res, "v", "HOSE", FREE, 5, dates, 0.0)
        self.assertAlmostEqual(got["excess"]["mean"], 0.08)
        self.assertEqual((got["status"], got["win_rate"]), ({"FILLED": 1, "NOT_FILLED": 1}, 1.0))

    def test_the_criteria_need_all_four(self):
        data = market(drift=0.006, seed=11, n=300)
        res = bt.run(data, bt.MAIN, first=data.dates[150], last=data.dates[-1])
        v = st.verdict(res, Sizing(), 5)
        self.assertFalse(v["passed"])                                                                # no development sessions at all
        self.assertFalse(v["by"]["mf-v1"]["checks"]["positive_segments"])

    def test_the_gate_alone_cannot_make_the_method_pass(self):
        ok = {"passed": True, "span": None}
        with mock.patch.object(st, "criteria", lambda res, fees, n, m, b: ok | {"passed": m == "mf-v1"}):
            self.assertFalse(st.verdict(None, FREE, 5)["passed"])
        with mock.patch.object(st, "criteria", lambda res, fees, n, m, b: ok):
            self.assertTrue(st.verdict(None, FREE, 5)["passed"])


class Report(unittest.TestCase):
    def test_the_report_keeps_the_zones_apart_and_names_the_verdict(self):
        data = market(n_names=40, n=1100, drift=0.006, seed=5)
        first = [d for d in data.dates if d <= st.DEV_END][-756:][0]
        i = data.dates.index(first)
        # a cheap replay: every session of the span exists, but only one in nine makes plans
        res = bt.run(data, ALL, first=first, last=data.dates[i])
        for k in range(i, len(data.dates)):
            day = data.dates[k]
            one = bt.run(data, ALL, first=day, last=day) if k % 9 == 0 else None
            if k > i:
                res.dates.append(day)
            res.states[day] = one.states[day] if one else "MIXED"
            res.names[day] = one.names[day] if one else []
            res.index[day] = one.index[day] if one else None
            res.benchmark[day] = one.benchmark[day] if one else {}
            for v in ALL:
                res.picks[v][day] = one.picks[v][day] if one else []
            res.trades.update(one.trades if one else {})
        s = rp.build(res, data, Sizing(), 5)
        self.assertEqual(set(s["zones"]), {"development", "seen", "fresh"})
        self.assertEqual((s["zones"]["development"]["sessions"], s["zones"]["seen"]["from"]), (756, "2025-10-31"))
        self.assertEqual(set(s["verdict"]["by"]), {"mf-v1", "mf-no-gate"})
        for c in s["verdict"]["by"].values():
            self.assertTrue(c["checks"]["excess_above_zero"])                                        # the planted signal
            self.assertEqual(len(c["segments"]), 6)
        slip = list(s["zones"]["development"]["slippage"]["mf-v1"].values())
        self.assertEqual(slip, sorted(slip, reverse=True))
        self.assertEqual(set(s["gate"]), {"mf-v1", "rs20-guarded"})
        json.dumps(s)
        text = rp.render(s, n_tried=9, backtest_id=1)
        for part in ("KẾT LUẬN THEO TIÊU CHÍ ĐÃ CHỐT", "ĐÃ XEM (không phải bằng chứng mới)", "Số cấu hình đã thử", "Giới hạn:", "0/40 mã"):
            self.assertIn(part, text)

    def test_the_gate_stays_only_when_neither_return_nor_drawdown_is_worse(self):
        def fake(res, v, *a):
            net, dd = {"g": (0.01, -0.1), "f": (0.005, -0.2), "h": (0.02, -0.3)}[v]
            return {"net": {"mean": net}, "max_drawdown": dd}
        res = SimpleNamespace(dates=[])
        with mock.patch.object(st, "summarize", fake):
            self.assertTrue(st.gate_verdict(res, FREE, 5, "g", "f")["keep"])
            self.assertFalse(st.gate_verdict(res, FREE, 5, "f", "g")["keep"])
            self.assertFalse(st.gate_verdict(res, FREE, 5, "h", "g")["keep"])                         # more return, deeper fall

    def test_the_command_without_data_says_what_to_do(self):
        clean_env(self)
        cfg = Path(tempfile.mkdtemp()) / "c.yaml"
        cfg.write_text(f"data_dir: {json.dumps(str(cfg.parent))}\n", encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(["backtest", "report", "--config", str(cfg)]), 1)
            self.assertNotEqual(cli.main(["backtest", "run", "--config", str(cfg)]), 0)
        self.assertIn("backtest run", out.getvalue())
        self.assertIn("refresh --all", err.getvalue())


class MethodStatus(unittest.TestCase):
    def status(self, now, dev_dd=-0.10, n=100):
        """`now`: (mean, lo, hi, drawdown) of the last 126 matured sessions."""
        dates = sessions(1000)
        res = SimpleNamespace(dates=dates)

        def fake(res, v, venue, fees, k, days):
            recent = len(days) == mo.WINDOW
            mean, lo, hi, dd = now if recent else (0.01, 0.0, 0.02, dev_dd)
            self.assertTrue(not recent or days[-1] == dates[-12])                                    # the last signal already sold
            return {"excess": {"n": n, "mean": mean, "lo": lo, "hi": hi, "t": None}, "max_drawdown": dd}
        with mock.patch.object(st, "summarize", fake):
            return mo.method_status(res, FREE, 5, "rs20")["state"]

    def test_the_three_answers(self):                                                                # F21.2
        self.assertEqual(self.status((0.01, 0.002, 0.02, -0.05)), "PASS")
        self.assertEqual(self.status((0.01, -0.002, 0.02, -0.05)), "UNPROVEN")
        self.assertEqual(self.status((-0.01, -0.02, -0.001, -0.05)), "DECAY")
        self.assertEqual(self.status((0.01, 0.002, 0.02, -0.16)), "DECAY")                           # 1.5 x 10% is the limit
        self.assertEqual(self.status((0.01, 0.002, 0.02, -0.14)), "PASS")
        self.assertEqual(self.status((-0.01, -0.02, -0.001, -0.05), n=39), "UNPROVEN")               # too few sessions to say

    def test_real_plans_are_compared_with_the_simulation(self):                                      # F21.4
        dates = sessions(60)
        rows = [Day(d, 20.0, 20.2, 19.8, 20.0, 1e6) for d in dates]
        data = bt.Data(dates, rows, {"AAA": bt.Series(rows, "HOSE")})
        net = st.net_return(20_000, 20_000, FREE)

        def compare(*results):
            c = sqlite3.connect(":memory:")
            self.addCleanup(c.close)
            c.execute("CREATE TABLE plan_result(ticker, signal_session, status, ret_net)")
            c.executemany("INSERT INTO plan_result VALUES(?,?,?,?)", results)
            return mo.compare_plans(c, data, FREE)
        self.assertEqual(compare(("AAA", dates[20], "FILLED", net)), {"plans": 1, "same_status": 1, "mean_gap": 0.0, "ok": True})
        self.assertFalse(compare(("AAA", dates[20], "NOT_FILLED", net))["ok"])
        self.assertFalse(compare(("AAA", dates[20], "FILLED", net + 0.03))["ok"])
        self.assertEqual(compare(("ZZZ", dates[20], "FILLED", 0.5), ("AAA", dates[-3], "FILLED", 0.5))["plans"], 0)   # unknown, not sold yet
        self.assertEqual(mo.compare_plans(sqlite3.connect(":memory:"), data, FREE)["plans"], 0)


class Stored(unittest.TestCase):
    def test_a_run_is_appended_and_the_settings_tried_are_counted(self):
        clean_env(self)
        s = Settings(data_dir=Path(tempfile.mkdtemp()))
        data = market(n_names=35, n=60)
        res = bt.run(data, bt.MAIN, first=data.dates[40], last=data.dates[-1])
        now = dt.datetime(2026, 12, 28, 9, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(bt.save(s, res, {"a": 1}, bt.MAIN, data_to=data.dates[-1], now=now), 1)
        self.assertEqual(bt.save(s, res, {"a": 1}, ALL, data_to=data.dates[-1], now=now), 2)
        s2 = s.model_copy(update={"sizing": s.sizing.model_copy(update={"fee_buy_rate": 0.002})})
        self.assertEqual(bt.save(s2, res, {}, bt.MAIN, data_to=data.dates[-1], now=now), 3)
        c = sqlite3.connect(s.scanner_db)
        self.addCleanup(c.close)
        self.assertEqual([r[0] for r in c.execute("SELECT n_tried FROM backtest_run ORDER BY backtest_id")], [3, 9, 12])
        with self.assertRaises(sqlite3.DatabaseError):
            c.execute("UPDATE backtest_run SET summary_json='{}'")
        with self.assertRaises(sqlite3.DatabaseError):
            c.execute("DELETE FROM backtest_run")
        saved = json.loads((Path(s.resolved_data_dir()) / "backtests" / "2.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["backtest_id"], set(saved["picks"])), (2, set(bt.MAIN)))


if __name__ == "__main__":
    unittest.main()
