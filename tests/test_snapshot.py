"""Tests for analysis/snapshot.py, schema v5 and the snapshot inside `run` and `ai-scanner analyze` (S6).

Synthetic data only: no network, no vnstock, no real data.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_snapshot -v
"""
import contextlib
import datetime as dt
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_stock_scanner import cli  # noqa: E402
from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.analysis import snapshot as sn  # noqa: E402
from ai_stock_scanner.config import Settings  # noqa: E402
from ai_stock_scanner.ingest.sessions import VN_TZ  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database, utc_z  # noqa: E402
from ai_stock_scanner.storage.schema import SCANNER_MIGRATIONS  # noqa: E402

END = dt.date(2026, 12, 11)                       # a Friday
SESSION = END.isoformat()
NOW = dt.datetime(2026, 12, 11, 16, 0, tzinfo=VN_TZ)
T = {"near_stop_pct": 0.03, "atr_lo": 0.03, "atr_hi": 0.12, "min_turnover_vnd": 10e9, "min_ranked": 30, "pct_min": 90.0,
     "breadth_min": 0.5, "sector_min_names": 5, "coverage_min": 0.8, "near_pct_band": 10, "max_candidates": 5}


def clean_env(case):
    """Settings of this test come from its own arguments: an AIS_* variable set on this machine would win over them."""
    p = mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if not k.upper().startswith("AIS_")}, clear=True)
    p.start()
    case.addCleanup(p.stop)


def weekdays(end, n):
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= dt.timedelta(days=1)
    return out[::-1]


def icb(i):
    return "8300" if i < 20 else "2700" if i < 27 else "3500" if i < 30 else "8600"


def make_crawl(path, n=230, rebased=("S03",)):
    """VNINDEX rising; S00..S34 trend from -0.48%/day to +0.88%/day (S12 flat); LOW thin, GAP jumps, STL stopped 3
    sessions ago, NEW listed 30 sessions ago (flat), E1VFVN30 is a fund code. Sectors: 20 / 7 / 3 / 5 and one
    unclassified. Daily ranges are wide enough that no trend is "extended" (exclusion X5)."""
    c = sqlite3.connect(path)
    c.executescript(
        "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT); INSERT INTO meta VALUES('daily_batch','b1');"
        "CREATE TABLE symbols(symbol TEXT PRIMARY KEY, exchange TEXT, organ_name TEXT, icb_code_lv2 TEXT, in_vn100 INTEGER,"
        " tier INTEGER, snapshot_at TEXT);"
        "CREATE TABLE daily_bars(symbol TEXT, d TEXT, batch TEXT, open REAL, high REAL, low REAL, close REAL, volume INTEGER,"
        " source TEXT, retrieved_at TEXT, PRIMARY KEY(symbol,d,batch)) WITHOUT ROWID;"
        "CREATE TABLE crawl_job(kind TEXT, symbol TEXT, win_start TEXT, win_end TEXT, status TEXT, rows INTEGER, attempts INTEGER,"
        " error_code TEXT, error_msg TEXT, requested_at TEXT, latency_ms INTEGER, meta TEXT);")
    dates = weekdays(END, n)

    def put(sym, exch, closes, ds=dates, vol=3_000_000, code=None, batch="b1"):
        c.execute("INSERT OR REPLACE INTO symbols(symbol,exchange,organ_name,icb_code_lv2) VALUES(?,?,?,?)", (sym, exch, f"Cty {sym}", code))
        prev = closes[0]
        for d, x in zip(ds[-len(closes):], closes):
            c.execute("INSERT INTO daily_bars VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (sym, d, batch, prev, max(prev, x) * 1.012, min(prev, x) * 0.988, x, vol, "t", "x"))
            prev = x
    put("VNINDEX", "INDEX", [1000 * 1.001 ** k for k in range(n)])
    for i in range(35):
        put(f"S{i:02d}", "HOSE", [20 * (1 + 0.0004 * (i - 12)) ** k for k in range(n)], code=icb(i))
    put("LOW", "HNX", [30.0] * n, vol=10)
    put("GAP", "HOSE", [40.0] * (n - 5) + [48.0] * 5)
    put("STL", "UPCOM", [25.0] * (n - 3), ds=dates[:-3])
    put("NEW", "HOSE", [50.0] * 30)
    put("E1VFVN30", "HOSE", [25.0] * n)
    put("S00", "HOSE", [99.0] * 3, ds=["2020-01-02", "2020-01-03", "2020-01-06"], batch="old", code=icb(0))      # another batch: ignored
    for s in rebased:
        c.execute("INSERT INTO crawl_job(kind,symbol,status,requested_at) VALUES('rebase',?,'done',?)", (s, f"{SESSION}T14:00:00+07:00"))
    c.commit()
    c.close()
    return dates


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "market_daily.sqlite"
        make_crawl(self.path)

    def build(self, **kw):
        c = connect(self.path, readonly=True)
        self.addCleanup(c.close)
        snap = sn.build(c, session=kw.pop("session", SESSION), t=T, **kw)
        return snap, {r["symbol"]: r for r in snap.rows}

    def test_universe_eligibility_and_ranking(self):
        snap, rows = self.build()
        self.assertEqual((snap.status, snap.asof), ("OK", SESSION))
        self.assertEqual(set(rows), {f"S{i:02d}" for i in range(35)} | {"LOW", "GAP", "STL", "NEW"})     # no fund code
        m = {s: r["metrics"] for s, r in rows.items()}
        self.assertEqual((m["LOW"]["rs_reason"], m["GAP"]["rs_reason"], m["STL"]["rs_reason"]),
                         ("BELOW_LIQUIDITY_GATE", "JUMP_BEYOND_BAND", "MISSING_SESSIONS"))
        self.assertEqual((snap.counts["eligible"], snap.counts["ranked"]), (36, 36))
        self.assertEqual(m["S34"]["rs20_pct"], round(100 * 35.5 / 36, 2))                   # the strongest
        self.assertEqual(m["S12"]["rs20_pct"], m["NEW"]["rs20_pct"])                         # equal r20: tied midrank
        pcts = [m[f"S{i:02d}"]["rs20_pct"] for i in range(35)]
        self.assertEqual(pcts, sorted(pcts))
        self.assertEqual(m["S00"]["sessions"], 230)                                          # the other batch is not read
        self.assertIsNone(m["NEW"]["sma_200"])
        self.assertIn("D04", [x["code"] for x in rows["NEW"]["comments"]])

    def test_market_state_and_sectors(self):
        snap, _ = self.build()
        self.assertEqual(snap.market["state"], "STRONGER")                    # VNINDEX up, 22 of 36 above SMA20
        self.assertEqual(snap.market["breadth"], round(22 / 36, 4))
        sec = {r["icb"]: r for r in snap.market["sectors"]}
        self.assertEqual({k: (v["names"], v["status"]) for k, v in sec.items()},
                         {"8300": (20, "OK"), "2700": (7, "OK"), "3500": (3, "TOO_FEW_NAMES"), "8600": (5, "OK"),
                          "UNCLASSIFIED": (1, "UNCLASSIFIED")})
        self.assertEqual(sum(r["names"] for r in snap.market["sectors"]), snap.counts["eligible"])      # A-F4-b
        self.assertEqual(snap.market["strip"][0]["symbol"], "VNINDEX")

    def test_groups_from_holdings_plans_and_data(self):
        statuses = [{"ticker": "S05", "state": "INVALIDATED", "flags": [], "quantity": 100, "stop_vnd": 30_000},
                    {"ticker": "S20", "state": "HOLD", "flags": [], "quantity": 100, "stop_vnd": 1_000},
                    {"ticker": "E1VFVN30", "state": "HOLD", "flags": [], "quantity": 10},
                    {"ticker": "ZZZ", "state": "INSUFFICIENT_DATA", "flags": ["NO_BARS"], "quantity": 10}]
        setups = [{"ticker": "S30", "entry_session": "2026-12-14", "entry_cap_vnd": 30_000, "stop_vnd": 28_000, "plan_key": "S30-k"}]
        _, rows = self.build(statuses=statuses, setups=setups)
        g = {s: [x for x in r["groups"] if x != "signal"] for s, r in rows.items()}   # signals: tests/test_signals.py
        self.assertEqual(g["S05"], ["holding_review", "holding"])
        self.assertEqual(g["S20"], ["holding"])
        self.assertEqual(g["S30"], ["setup", "near"])                       # percentile 80-90 above SMA20 (S9)
        self.assertEqual(g["S03"], ["data"])                                  # re-adjusted history
        self.assertEqual((g["STL"], g["GAP"], g["S10"]), (["data"], ["data"], []))
        self.assertEqual(rows["E1VFVN30"]["metrics"]["rs_reason"], "NOT_IN_UNIVERSE")    # held: analysed, never ranked
        self.assertEqual(g["ZZZ"], ["holding", "data"])
        self.assertIn("D07", [x["code"] for x in rows["ZZZ"]["comments"]])
        self.assertIn("D01", [x["code"] for x in rows["S03"]["comments"]])
        self.assertIn("P02", [x["code"] for x in rows["S30"]["comments"]])
        self.assertEqual(rows["S05"]["comments"][0]["code"], "R02")

    def test_data_behind_the_expected_session(self):
        snap, rows = self.build(session="2026-12-14")                           # the Monday: VNINDEX still ends on Friday
        self.assertEqual(snap.asof, SESSION)
        self.assertTrue(all(x["text"].endswith("(dữ liệu ngày 11/12/2026)") for x in rows["S20"]["comments"]))
        self.assertIs(next(x for x in rows["S20"]["criteria"] if x["id"] == "C6")["ok"], False)

    def test_only_the_index_is_fresh(self):                                   # A-F3-a: stocks stay, behind and unranked
        later = [d for d in weekdays(END + dt.timedelta(days=40), 30) if d > SESSION]
        c = sqlite3.connect(self.path)
        c.executemany("INSERT INTO daily_bars VALUES('VNINDEX',?,'b1',1300,1300,1300,1300,1,'t','x')", [(d,) for d in later])
        c.commit()
        c.close()
        snap, rows = self.build(session=later[-1])
        self.assertEqual(len(rows), 39)
        self.assertEqual((snap.counts["eligible"], snap.counts["behind_asof"]), (0, 39))
        self.assertTrue(all("data" in r["groups"] for r in rows.values()))
        self.assertEqual(snap.market["state"], "UNKNOWN")                    # no eligible name: no breadth

    def test_too_few_index_sessions_ranks_nobody(self):
        snap, rows = self.build(session=weekdays(END, 230)[10])
        self.assertEqual((snap.counts["eligible"], snap.counts["ranked"]), (0, 0))
        self.assertEqual(rows["S20"]["metrics"]["rs_reason"], "MISSING_SESSIONS")

    def test_no_index_and_no_cache(self):
        snap, _ = self.build(session="2019-01-01")
        self.assertEqual((snap.status, snap.rows), ("NO_INDEX", []))
        empty = sn.build_snapshot(Settings(data_dir=Path(self.tmp.name) / "none"), session=SESSION)
        self.assertEqual(empty.status, "EMPTY")
        self.assertIsNone(empty.signature)

    def test_signature_follows_the_data(self):
        a, _ = self.build()
        b, _ = self.build()
        self.assertEqual(a.signature, b.signature)
        c = sqlite3.connect(self.path)
        c.execute("UPDATE daily_bars SET close=close*0.97 WHERE symbol='S10' AND batch='b1'")    # a re-adjusted history
        c.commit()
        c.close()
        self.assertNotEqual(self.build()[0].signature, a.signature)


class Storage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        make_crawl(Path(self.tmp.name) / "market_daily.sqlite")
        c = connect(Path(self.tmp.name) / "market_daily.sqlite", readonly=True)
        self.snap = sn.build(c, session=SESSION, t=T)
        c.close()
        self.db = init_database(Path(self.tmp.name) / "scanner.sqlite", SCANNER_MIGRATIONS, db_kind="scanner", data_mode="fixture")
        self.addCleanup(self.db.close)

    def run_row(self, vintage):
        self.db.execute("INSERT INTO analysis_run(kind,session_date,trigger,status,started_at,vintage_seq) "
                        "VALUES('scan',?,'manual','running',?,?)", (SESSION, utc_z(NOW), vintage))
        rid = self.db.execute("SELECT max(run_id) FROM analysis_run").fetchone()[0]
        self.db.execute("UPDATE analysis_run SET status='failed' WHERE run_id=?", (rid,))
        return rid

    def test_write_read_and_append_only(self):
        sn.write_snapshot(self.db, self.snap, run_id=self.run_row(0), vintage=0, now=NOW)
        ctx = sn.latest_context(self.db)
        self.assertEqual((ctx["session"], ctx["vintage"], ctx["state"], ctx["counts"]["eligible"]), (SESSION, 0, "STRONGER", 36))
        row = sn.stock_row(self.db, "s34", ctx)
        self.assertEqual(row["metrics"]["rs20_pct"], round(100 * 35.5 / 36, 2))
        self.assertIsNone(sn.stock_row(self.db, "E1VFVN30", ctx))
        for sql in ("UPDATE stock_snapshot SET groups_json='[]'", "DELETE FROM stock_snapshot",
                    "UPDATE market_context SET state='WEAKER'",
                    f"INSERT OR REPLACE INTO market_context(session_date,vintage_seq,run_id,status,state,payload_json,created_at) "
                    f"VALUES('{SESSION}',0,1,'OK','WEAKER','{{}}','{utc_z(NOW)}')"):
            with self.subTest(sql=sql[:30]), self.assertRaises(sqlite3.DatabaseError):
                self.db.execute(sql)
        sn.write_snapshot(self.db, self.snap, run_id=self.run_row(1), vintage=1, now=NOW)        # a new vintage is new rows
        self.assertEqual(sn.latest_context(self.db)["vintage"], 1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM stock_snapshot").fetchone()[0], 2 * len(self.snap.rows))

    def test_an_old_database_has_no_snapshot(self):
        old = init_database(Path(self.tmp.name) / "old.sqlite", SCANNER_MIGRATIONS[:4], db_kind="scanner", data_mode="fixture")
        self.addCleanup(old.close)
        self.assertIsNone(sn.latest_context(old))


class InRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.s = Settings(data_dir=Path(self.tmp.name))
        make_crawl(self.s.crawl_db)
        self.cfg = Path(self.tmp.name) / "c.yaml"
        self.cfg.write_text(f"data_dir: {json.dumps(str(self.tmp.name))}\n", encoding="utf-8")

    def q(self, sql):
        c = connect(self.s.scanner_db, readonly=True)
        try:
            return c.execute(sql).fetchall()
        finally:
            c.close()

    def analyze(self, ticker):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = cli.main(["analyze", ticker, "--config", str(self.cfg)])
        return rc, out.getvalue()

    def test_run_stores_the_snapshot_and_a_replay_stores_nothing(self):
        self.assertEqual(self.analyze("S34")[0], 1)                            # nothing yet
        r = rn.run_scan(self.s, now=NOW)
        self.assertIn(r.status, ("completed", "partial"))
        self.assertIn("Market context (observational, EXPERIMENTAL): STRONGER", r.digest_text)
        self.assertEqual(self.q("SELECT session_date, vintage_seq, state FROM market_context"), [(SESSION, 0, "STRONGER")])
        self.assertEqual(self.q("SELECT COUNT(*) FROM stock_snapshot")[0][0], 39)
        cov = json.loads(self.q("SELECT coverage_json FROM analysis_run WHERE kind='scan'")[0][0])
        self.assertEqual((cov["snapshot"]["status"], cov["snapshot"]["eligible"]), ("OK", 36))
        self.assertEqual(rn.run_scan(self.s, now=NOW).status, "replay")
        self.assertEqual(self.q("SELECT COUNT(*) FROM market_context")[0][0], 1)
        rc, text = self.analyze("s34")
        self.assertEqual(rc, 0)
        self.assertIn("S34  HOSE  Cty S34", text)
        self.assertIn("BẢNG 7 TIÊU CHÍ", text)
        rc, text = self.analyze("XYZ")
        self.assertEqual(rc, 1)
        self.assertIn("not in the snapshot", text)

    def test_new_prices_make_a_new_vintage(self):
        rn.run_scan(self.s, now=NOW)
        c = sqlite3.connect(self.s.crawl_db)
        c.execute("UPDATE daily_bars SET close=close*0.97 WHERE symbol='S10'")
        c.commit()
        c.close()
        r = rn.run_scan(self.s, now=NOW)
        self.assertEqual(r.vintage, 1)
        self.assertEqual(self.q("SELECT vintage_seq FROM market_context ORDER BY vintage_seq"), [(0,), (1,)])

    def test_a_failing_snapshot_never_stops_the_run(self):
        with mock.patch.object(rn, "build_snapshot", side_effect=ValueError("boom")):
            r = rn.run_scan(self.s, now=NOW)
        self.assertIn(r.status, ("completed", "partial"))
        self.assertEqual(self.q("SELECT COUNT(*) FROM market_context")[0][0], 0)
        self.assertIn("SNAPSHOT_FAILED", json.loads(self.q("SELECT warnings_json FROM analysis_run WHERE kind='scan'")[0][0]))
        self.assertNotIn("Market context", r.digest_text)


if __name__ == "__main__":
    unittest.main()
