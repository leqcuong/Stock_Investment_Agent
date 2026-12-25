"""Tests for S9: the market scan inside `run` (spec v2 F3), the Ứng viên / Gần đạt groups and the sector view (F4).

Acceptance A-F3-a..c and A-F4-a, b. Synthetic data only (the crawl cache of tests/test_snapshot.py), no network.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_scan -v
"""
import datetime as dt
import json
import re
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_snapshot import NOW, SESSION, T, make_crawl, weekdays  # noqa: E402

from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.analysis import snapshot as sn  # noqa: E402
from ai_stock_scanner.config import Settings  # noqa: E402
from ai_stock_scanner.ingest.sessions import VN_TZ  # noqa: E402
from ai_stock_scanner.plans import entry as en  # noqa: E402
from ai_stock_scanner.storage.db import connect  # noqa: E402
from ai_stock_scanner.ui import app as ui  # noqa: E402

HOST = {"host": "127.0.0.1:8765"}


def upx(path):
    """UPX (UPCoM): two +15% days 19 sessions ago, then a slow fade. Top RS20, close below SMA20: misses only C1."""
    c = sqlite3.connect(path)
    c.execute("INSERT INTO symbols(symbol,exchange,organ_name,icb_code_lv2) VALUES('UPX','UPCOM','Cty UPX','8600')")
    closes = [10.0] * 40 + [11.5, 13.2] + [13.2 - 0.06 * k for k in range(1, 19)]
    prev = closes[0]
    for d, x in zip(weekdays(dt.date.fromisoformat(SESSION), len(closes)), closes):
        c.execute("INSERT INTO daily_bars VALUES('UPX',?,'b1',?,?,?,?,3000000,'t','x')", (d, prev, max(prev, x), min(prev, x), x))
        prev = x
    c.commit()
    c.close()


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.s = Settings(data_dir=Path(self.tmp.name))
        make_crawl(self.s.crawl_db)

    def crawl(self, *sql):
        c = sqlite3.connect(self.s.crawl_db)
        for q in sql:
            c.execute(q)
        c.commit()
        c.close()

    def snap(self, session=SESSION):
        c = connect(self.s.crawl_db, readonly=True)
        self.addCleanup(c.close)
        return sn.build(c, session=session, t=T)

    def q(self, sql):
        c = connect(self.s.scanner_db, readonly=True)
        try:
            return c.execute(sql).fetchall()
        finally:
            c.close()


class Groups(Case):
    def test_candidates_and_near(self):
        upx(self.s.crawl_db)
        self.crawl("UPDATE symbols SET exchange='UPCOM' WHERE symbol='S34'")
        snap = self.snap()
        rows = {r["symbol"]: r for r in snap.rows}
        group = {g: sorted(s for s, r in rows.items() if g in r["groups"]) for g in ("candidate", "near")}
        self.assertEqual(group["candidate"], ["S32", "S33", "S34"])            # UPX on top pushes S31 under 90
        self.assertEqual(group["near"], ["S29", "S30", "S31", "UPX"])          # 80-90 above SMA20; UPX: top RS20, below SMA20
        self.assertGreaterEqual(rows["UPX"]["metrics"]["rs20_pct"], 90)
        self.assertEqual(rows["S28"]["groups"], [])                             # percentile 79.7, above SMA20: neither
        sc = snap.market["scan"]
        self.assertEqual((sc["status"], sc["candidates"], sc["near"]), ("OK", 3, 4))
        self.assertEqual((sc["liquid"], sc["covered"]), (39, 38))                # STL stopped trading: liquid, not priced
        self.assertIn("P03", [x["code"] for x in rows["S34"]["comments"]])      # UPCoM candidate: outside the fill simulation
        self.assertNotIn("P03", [x["code"] for x in rows["UPX"]["comments"]])  # near: no plan, no note

    def test_snapshot_rows_feed_the_plan_builder_like_the_scan_file(self):
        snap = self.snap()
        cands = {c.symbol: c for c in en.from_snapshot(snap.rows)}
        self.assertEqual(len(cands), 36)                                        # every ranked name, nothing else
        m = next(r["metrics"] for r in snap.rows if r["symbol"] == "S34")
        c = cands["S34"]
        self.assertEqual((c.close_vnd, c.sma20_vnd, c.natr14, c.percentile, c.trend_ok),
                         (round(m["close"] * 1000), round(m["sma_20"] * 1000), m["atr14_pct"], m["rs20_pct"], True))
        self.assertEqual([x.symbol for x in en.pick(list(cands.values()), self.s.sizing)], ["S34", "S33", "S32", "S31"])


class InRun(Case):
    def test_two_runs_in_one_session_make_no_duplicate_plan(self):              # A-F3-b
        r = rn.run_scan(self.s, now=NOW)
        self.assertIn("Plans from the scan: 4 created.", r.digest_text)
        self.assertRegex(r.digest_text, r"S34 +buy only at or below")
        self.assertEqual(rn.run_scan(self.s, now=NOW).status, "replay")
        self.crawl("UPDATE daily_bars SET volume=20 WHERE symbol='LOW' AND d=(SELECT max(d) FROM daily_bars)")
        r2 = rn.run_scan(self.s, now=NOW)                                       # new data, same ranking: a new vintage
        self.assertEqual(r2.vintage, 1)
        self.assertIn("Plans from the scan: 4 unchanged.", r2.digest_text)
        self.assertEqual(self.q("SELECT COUNT(*), COUNT(DISTINCT ticker) FROM entry_plan"), [(4, 4)])
        groups = dict(self.q("SELECT symbol, groups_json FROM stock_snapshot WHERE vintage_seq=1 AND symbol IN ('S34','S30')"))
        self.assertEqual(json.loads(groups["S34"]), ["setup", "candidate"])     # the new plan shows in the same run
        self.assertEqual(json.loads(groups["S30"]), ["near"])
        cov = json.loads(self.q("SELECT coverage_json FROM analysis_run WHERE kind='scan' ORDER BY run_id DESC LIMIT 1")[0][0])
        self.assertEqual((cov["scan"]["status"], cov["scan"]["plans"]["S31"]), ("OK", "unchanged"))

    def test_only_the_index_is_fresh(self):                                    # A-F3-a
        nxt = "2026-12-14"
        self.crawl(f"INSERT INTO daily_bars SELECT symbol,'{nxt}',batch,close,close,close,close,volume,source,retrieved_at "
                   f"FROM daily_bars WHERE symbol='VNINDEX' AND d='{SESSION}'")
        r = rn.run_scan(self.s, now=dt.datetime(2026, 12, 14, 16, 0, tzinfo=VN_TZ))
        self.assertEqual(r.session, nxt)
        self.assertIn(f"PARTIAL_RANKING: 0 of 38 liquid names have a price for {nxt} (0%; 80% needed). "
                      "No plan is made from a partial ranking.", r.digest_text)
        self.assertEqual(self.q("SELECT COUNT(*) FROM entry_plan"), [(0,)])

    def test_coverage_below_the_minimum(self):                                  # A-F3-c
        names = ",".join(f"'S{i:02d}'" for i in range(8))                     # 8 more liquid names without the last bar
        self.crawl(f"DELETE FROM daily_bars WHERE symbol IN ({names}) AND d='{SESSION}'")
        sc = self.snap().market["scan"]
        self.assertEqual((sc["status"], sc["covered"], sc["liquid"], sc["coverage"]), ("PARTIAL_RANKING", 29, 38, 0.7632))
        r = rn.run_scan(self.s, now=NOW)
        self.assertIn(f"PARTIAL_RANKING: 29 of 38 liquid names have a price for {SESSION} (76%; 80% needed).", r.digest_text)
        self.assertEqual(self.q("SELECT COUNT(*) FROM entry_plan"), [(0,)])

    def test_no_candidates_is_a_valid_result(self):
        last = "(SELECT max(d) FROM daily_bars)"
        self.crawl(f"UPDATE daily_bars SET close=close*0.915, low=min(low, close*0.915) WHERE symbol LIKE 'S__' "
                   f"AND d=(SELECT max(d) FROM daily_bars WHERE d<{last})",
                   f"UPDATE daily_bars SET close=close*0.837, low=min(low, close*0.837) WHERE symbol LIKE 'S__' AND d={last}")
        # two -8% sessions inside the HOSE band: every name now closes below its SMA20
        sc = self.snap().market["scan"]
        self.assertEqual((sc["status"], sc["candidates"]), ("NO_CANDIDATES", 0))
        r = rn.run_scan(self.s, now=NOW)
        self.assertIn("NO_CANDIDATES: no name meets the baseline today. This is a valid result, not a market call.", r.digest_text)


def listed(page: str) -> list[str]:
    """Tickers of the selected group's list (not the movers column)."""
    return re.findall(r"<td><a [^>]*><b>(\w+)</b>", page.split('<div class="list">', 1)[1].split("</table>", 1)[0])


class Board(Case):
    def setUp(self):
        super().setUp()
        rn.run_scan(self.s, now=NOW)
        self.ui = ui.App(self.s, now_fn=lambda: NOW, port=8765, token="tok")

    def board(self, **q):
        r = self.ui.handle("GET", "/board?" + urlencode(q), HOST)
        self.assertEqual(r.status, 200, r.text[:300])
        return r.text

    def test_scan_groups(self):
        t = self.board(g="candidate")
        self.assertIn('<div class="hd">Quét thị trường</div>', t)
        self.assertRegex(t, r'<a href="/board\?g=candidate" class="on sub"><span>Ứng viên</span><span>4</span>')
        self.assertRegex(t, r'<a href="/board\?g=near" class="sub"><span>Gần đạt</span><span>3</span>')
        self.assertIn("Kế hoạch mua chỉ lập cho 5 mã", t)
        self.assertIn("Quét: <b>Có ứng viên</b>", t)
        self.assertEqual(listed(t), ["S31", "S32", "S33", "S34"])

    def test_sectors(self):                                                     # A-F4-a, A-F4-b
        t = self.board(g="sector")
        self.assertRegex(t, r'<a href="/board\?g=sector" class="on sub"><span>Theo ngành</span><span>4</span>')
        self.assertIn("tổng 36 mã", t)                                         # = eligible names
        names = [int(n) for n in re.findall(r'<td class="n">(\d+)</td>', t)]
        self.assertEqual(sum(names), 36)
        self.assertRegex(t, r"Thực phẩm và đồ uống</a></td><td>3500</td><td class=\"n\">3</td><td class=\"n\">—</td>"
                            r"<td class=\"mut\">không đủ mã \(cần 5\)</td>")
        t = self.board(g="sector", i="2700")
        self.assertIn("Quét thị trường · Theo ngành · Hàng và dịch vụ công nghiệp (7)", t)
        self.assertEqual(listed(t), [f"S{i}" for i in range(20, 27)])
        t = self.board(g="sector", i="UNCLASSIFIED")
        self.assertIn("Chưa phân ngành (6)", t)
        self.assertIn("tổng 36 mã", self.board(g="sector", i="9999"))         # unknown code: the sector table again
        r = self.ui.handle("GET", "/api/board?g=sector", HOST)
        self.assertEqual(sum(x["names"] for x in json.loads(r.text)["sectors"]), 36)

    def test_partial_ranking_banner(self):
        names = ",".join(f"'S{i:02d}'" for i in range(8))
        self.crawl(f"DELETE FROM daily_bars WHERE symbol IN ({names}) AND d='{SESSION}'")
        rn.run_scan(self.s, now=NOW)
        t = self.board(g="candidate")
        self.assertIn("Xếp hạng một phần (PARTIAL_RANKING).</b> Chỉ 29/38 mã thanh khoản có giá phiên 11/12/2026 (76%, cần 80%)", t)


if __name__ == "__main__":
    unittest.main()
