"""Tests for the world figures (spec v7 S34): the source's date habits, one bad item, and a refresh that never fails for them.

Acceptance A-F26-a. No network, no vnstock.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_context_fetch -v
"""
import datetime as dt
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_board import BoardCase  # noqa: E402
from test_snapshot import NOW  # noqa: E402

from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.config import Settings  # noqa: E402
from ai_stock_scanner.ingest import refresh as rf  # noqa: E402
from ai_stock_scanner.ui import market as mk  # noqa: E402

spec = importlib.util.spec_from_file_location("context_fetch", ROOT / "scripts" / "context" / "fetch.py")
cf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cf)
AT = dt.datetime(2026, 12, 29, 9, 20, tzinfo=dt.timezone.utc)                    # Tuesday 16:20 in Vietnam


class Frame:
    def __init__(self, rows):
        self.rows = rows

    def to_dict(self, _):
        return self.rows


def closes(**kw):
    return Frame([{"time": f"2026-12-{d[1:]} 00:00:00+00:00", "close": c} for d, c in kw.items()])


class Market:
    """The source as it was seen on 2026-12-29."""
    spx = closes(d15=6974.08, d16=7196.60, d17=7301.33, d20=7349.16, d21=7318.07, d22=7378.44, d23=7430.93, d27=7418.97)
    brent = closes(d17=87.71, d18=90.02, d20=88.34, d21=90.61, d28=87.99, d29=88.10)

    def index(self, code, scope=None):
        if code == "VNINDEX":
            return SimpleNamespace(foreign_flow=lambda start: Frame([
                {"time": f"2026-12-{d} 07:00", "foreign_net_value": n, "foreign_buy_value": 2.3e12, "foreign_sell_value": 2.3e12 - n} for d, n in ((29, 5.59e11), (28, -1e11))]))
        if code == "DXY":
            raise RuntimeError("secret detail")
        return SimpleNamespace(history=lambda start: self.spx)

    def commodity(self, code):
        return SimpleNamespace(ohlcv=lambda start: self.brent)


class Fetch(unittest.TestCase):
    def test_dates_are_the_real_sessions_and_a_bad_item_is_left_out(self):
        got = cf.collect(Market(), AT)
        self.assertEqual(got["foreign"], {"d": "2026-12-29", "net_vnd": 559000000000, "buy_vnd": 2300000000000, "sell_vnd": 1741000000000,
                                          "history": [["2026-12-28", -100000000000], ["2026-12-29", 559000000000]]})
        at = {x["code"]: x for x in got["items"]}
        self.assertEqual(set(at), {c for c, _ in cf.WORLD} - {"DXY"})
        spx, brent = at["SPX"], at["BZ"]
        self.assertEqual((spx["spark"][-1], len(spx["spark"])), (7418.97, 8))
        self.assertEqual((spx["d"], spx["close"]), ("2026-12-28", 7418.97))              # stamped Sunday the 27th by the source
        self.assertEqual((brent["d"], brent["chg"]), ("2026-12-28", round(87.99 / 90.61 - 1, 6)))      # not today's moving bar
        self.assertEqual(got["errors"], {"DXY": "RuntimeError"})
        self.assertNotIn("secret", json.dumps(got))

    def test_an_asian_bar_of_today_counts_only_after_the_close(self):
        rows = [{"time": f"2026-12-{d}", "close": c} for d, c in ((25, 1.0), (28, 2.0), (29, 3.0))]                       # real dates
        for hour, day in ((8, "2026-12-28"), (9, "2026-12-29")):                         # 15:00 and 16:00 in Vietnam
            now = dt.datetime(2026, 12, 29, hour, tzinfo=dt.timezone.utc)
            self.assertEqual(cf.world_item("HSI", "asia", Frame(rows), now)["d"], day)
            self.assertEqual(cf.world_item("SPX", "index", Frame(rows), now)["d"], "2026-12-28")

    def test_dates_that_are_already_right_are_kept_and_strange_ones_refused(self):
        day = dt.date(2026, 12, 21)                                                    # a Monday
        week = [(day + dt.timedelta(days=k), 1.0) for k in range(5)]
        self.assertEqual(cf.true_days(week, "index"), week)
        with self.assertRaises(ValueError):
            cf.true_days([(day + dt.timedelta(days=k), 1.0) for k in range(7)], "index")


class OnTheScreens(BoardCase):
    def test_figures_are_shown_with_their_date_and_a_missing_one_is_a_dash(self):       # A-F26-a
        self.s.world_file.write_text(json.dumps({"fetched_at": "x", "foreign": {"d": "2026-12-11", "net_vnd": -2.42e11}, "errors": {},
                                                 "items": [{"code": "SPX", "d": "2026-12-10", "close": 7418.97, "chg": -0.0016},
                                                           {"code": "BZ", "d": "2026-11-01", "close": 80.0, "chg": 0.1}]}), encoding="utf-8")
        rn.run_scan(self.s, now=NOW + dt.timedelta(minutes=5))
        desk, market = self.board().text, self.get("/market").text
        for t, words in ((desk, ("bán ròng 242 tỷ", "7.418,97 -0,16%")), (market, ("Khối ngoại phiên 11/12", "Bán ròng", "242 tỷ", "7.418,97", "-0,16%"))):
            for x in ("Khối ngoại", "10/12", "Dầu Brent", *words):
                self.assertIn(x, t)
            self.assertNotIn("80,00", t)                                               # six weeks old
        self.assertNotIn("Nikkei", market)                                             # a file made before spec v8 has no such item

    def test_without_the_file_nothing_is_shown(self):
        self.assertNotIn("Khối ngoại", self.board().text)
        self.assertEqual(mk.world({"market": {}}), [])


class InTheRefresh(unittest.TestCase):
    S = SimpleNamespace(vnstock=SimpleNamespace(resolved_python=lambda: "python"), fundamentals=SimpleNamespace(source="fhsc"), world_file=Path("w.json"))

    def test_it_follows_the_prices_only_when_the_source_is_set(self):
        for source, status, calls in (("fhsc", "completed", 1), (None, "completed", 0), ("fhsc", "blocked", 0)):
            s = Settings(data_dir=Path(tempfile.mkdtemp()))
            s = s.model_copy(update={"fundamentals": s.fundamentals.model_copy(update={"source": source})})
            world = mock.Mock()
            with mock.patch.object(rf, "_execute", return_value=rf.RefreshResult(status, 1, None, None, "")):
                rf.refresh(s, now=AT, world=world)
            self.assertEqual(world.call_count, calls)

    def test_no_failure_reaches_the_refresh(self):                                      # A-F26-a
        for effect in (subprocess.TimeoutExpired("x", 1), OSError()):
            with mock.patch.object(rf, "_run", side_effect=effect):
                self.assertIsNone(rf.fetch_world(self.S))
        with mock.patch.object(rf, "_run", return_value=SimpleNamespace(returncode=1, stdout="", stderr="")):
            self.assertIsNone(rf.fetch_world(self.S))


if __name__ == "__main__":
    unittest.main()
