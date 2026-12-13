"""Tests for the S0 foundation: settings, storage guards, migrator, demo (no network, no real data).

Run with the app environment (not the vnstock one):
  & ".venv\\Scripts\\python.exe" -m unittest discover -s tests -v
"""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_stock_scanner.config import ConfigError, Settings, load_settings  # noqa: E402
from ai_stock_scanner.demo import run_demo  # noqa: E402
from ai_stock_scanner.storage.db import (MigrationError, connect, init_database, migrate,  # noqa: E402
                                         sqlite_wal_reset_safe, utc_z)
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, SCANNER_MIGRATIONS  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
NOW = "2026-01-02T08:30:00Z"


class TestSettings(unittest.TestCase):
    def write(self, text):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        p = Path(d.name) / "c.yaml"
        p.write_text(text, encoding="utf-8")
        return p

    def test_example_config_loads_with_unknowns_left_unknown(self):
        s = load_settings(REPO / "configs" / "example.yaml")
        self.assertEqual(s.mode, "paper")
        self.assertIsNone(s.account.equity_vnd)       # null stays unknown, never guessed
        self.assertEqual(s.alerts.channel, "inbox")

    def test_defaults_without_a_file(self):
        self.assertIsNone(load_settings().account.equity_vnd)

    def test_secret_like_keys_are_refused(self):
        for key in ("api_key", "telegram_token", "smtp_password", "client_secret"):
            with self.assertRaises(ConfigError, msg=key):
                load_settings(self.write(f"alerts:\n  {key}: abc\n"))

    def test_unknown_key_and_external_channel_are_refused(self):
        with self.assertRaises(ConfigError):
            load_settings(self.write("surprise: 1\n"))
        with self.assertRaises(ConfigError):
            load_settings(self.write("alerts:\n  channel: telegram\n"))   # none is configured yet

    def test_negative_equity_refused_and_order_mode_refused(self):
        with self.assertRaises(ConfigError):
            load_settings(self.write("account:\n  equity_vnd: -1\n"))
        with self.assertRaises(ConfigError):
            load_settings(self.write("mode: live\n"))

    def test_environment_overrides_file(self):
        import os
        p = self.write("account:\n  equity_vnd: 100\n")
        os.environ["AIS_ACCOUNT__EQUITY_VND"] = "200"
        self.addCleanup(os.environ.pop, "AIS_ACCOUNT__EQUITY_VND", None)
        self.assertEqual(load_settings(p).account.equity_vnd, 200)

    def test_paths_are_split_by_writer(self):
        s = Settings()
        self.assertEqual({s.crawl_db.name, s.scanner_db.name, s.app_state_db.name},
                         {"market_daily.sqlite", "scanner.sqlite", "app_state.sqlite"})


class TestStorage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "scanner.sqlite"
        self.db = init_database(self.path, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="fixture")
        self.addCleanup(lambda: self.db.close())   # self.db may be reopened by a test

    def run_row(self, status="completed", session="2026-01-02", **extra):
        cols = {"kind": "scan", "session_date": session, "trigger": "manual", "status": status,
                "started_at": NOW, "data_cutoff": session}
        cols.update(extra)
        self.db.execute(f"INSERT INTO analysis_run({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                        tuple(cols.values()))
        return self.db.execute("SELECT max(run_id) FROM analysis_run").fetchone()[0]

    def event(self, run_id, key="k1", synthetic=0):
        self.db.execute(
            "INSERT INTO alert_event(event_key,run_id,event_type,context,session_date,vintage_seq,severity,synthetic,"
            "payload_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (key, run_id, "TRANSITION", "holding", "2026-01-02", 0, "HIGH", synthetic, "{}", NOW))

    def test_migration_is_idempotent_and_detects_edits(self):
        self.assertEqual(migrate(self.db, SCANNER_MIGRATIONS), [])
        with self.assertRaises(MigrationError):
            migrate(self.db, [(1, SCANNER_MIGRATIONS[0][1] + "\n-- edited")])

    def test_failed_migration_rolls_back_completely(self):
        c = connect(Path(self.tmp.name) / "x.sqlite")
        self.addCleanup(c.close)
        with self.assertRaises(sqlite3.DatabaseError):
            migrate(c, [(1, "CREATE TABLE a(x);\nCREATE TABLE a(x);")])
        self.assertEqual(c.execute("SELECT count(*) FROM sqlite_master WHERE name='a'").fetchone()[0], 0)
        self.assertEqual(c.execute("SELECT count(*) FROM schema_migration").fetchone()[0], 0)

    def test_data_mode_is_pinned_and_immutable(self):
        self.db.close()
        with self.assertRaises(MigrationError):
            init_database(self.path, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
        self.db = init_database(self.path, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="fixture")
        for sql in ("UPDATE meta SET value='real' WHERE key='data_mode'", "DELETE FROM meta",
                    "INSERT OR REPLACE INTO meta VALUES('data_mode','real')"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.db.execute(sql)
        self.assertEqual(self.db.execute("SELECT value FROM meta WHERE key='data_mode'").fetchone()[0], "fixture")

    def test_alert_event_is_insert_only_even_through_replace(self):
        self.event(self.run_row())
        for sql in ("UPDATE alert_event SET severity='INFO'", "DELETE FROM alert_event"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.db.execute(sql)
        with self.assertRaises(sqlite3.DatabaseError):      # same key again, plain and REPLACE
            self.event(1)
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("INSERT OR REPLACE INTO alert_event(event_key,run_id,event_type,context,session_date,"
                            "vintage_seq,severity,payload_json,created_at) VALUES('k1',1,'DIGEST','system',"
                            "'2026-01-02',0,'INFO','{}',?)", (NOW,))
        self.assertEqual(self.db.execute("SELECT severity FROM alert_event").fetchone()[0], "HIGH")

    def test_delivery_is_append_only_and_view_derives_state(self):
        self.event(self.run_row())
        ins = "INSERT INTO alert_delivery(event_key,channel,attempt,status,at) VALUES('k1','inbox',?,?,?)"
        self.db.execute(ins, (1, "started", NOW))
        self.db.execute(ins, (1, "failed", NOW))
        self.db.execute(ins, (2, "started", NOW))
        self.db.execute(ins, (2, "sent", NOW))
        self.assertEqual(self.db.execute("SELECT attempt,status FROM alert_delivery_state").fetchall(), [(2, "sent")])
        for sql in ("UPDATE alert_delivery SET status='failed'", "DELETE FROM alert_delivery"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.db.execute(sql)

    def test_synthetic_event_cannot_go_external_but_real_one_can(self):
        run = self.run_row()
        self.event(run, "syn", synthetic=1)
        self.event(run, "real", synthetic=0)
        ins = "INSERT INTO alert_delivery(event_key,channel,attempt,status,at) VALUES(?,?,1,'started',?)"
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute(ins, ("syn", "email", NOW))
        self.db.execute(ins, ("syn", "inbox", NOW))
        self.db.execute(ins, ("real", "email", NOW))

    def test_delivery_requires_an_existing_event(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO alert_delivery(event_key,channel,attempt,status,at) "
                            "VALUES('nope','inbox',1,'started',?)", (NOW,))

    def test_instants_must_be_utc_z(self):
        for bad in ("2026-01-02T15:30:00+07:00", "2026-01-02 08:30:00", "2026-01-02T08:30:00"):
            with self.assertRaises(sqlite3.IntegrityError, msg=bad):
                self.run_row(started_at=bad)
        self.assertEqual(utc_z(__import__("datetime").datetime(2026, 1, 2, 15, 30,
                         tzinfo=__import__("datetime").timezone(__import__("datetime").timedelta(hours=7)))), NOW)
        with self.assertRaises(ValueError):
            utc_z(__import__("datetime").datetime(2026, 1, 2))      # naive time refused

    def test_one_running_run_and_terminal_runs_are_frozen(self):
        self.run_row("running", data_cutoff=None)
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_row("running", data_cutoff=None)
        done = self.run_row("completed", session="2026-01-05")
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("UPDATE analysis_run SET status='failed' WHERE run_id=?", (done,))
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("DELETE FROM analysis_run WHERE run_id=?", (done,))

    def test_completed_requires_cutoff_equal_session_and_is_unique(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_row("completed", data_cutoff="2026-01-01")
        self.run_row("completed", session="2026-01-06")
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_row("completed", session="2026-01-06")

    def test_readonly_connection_cannot_write(self):
        ro = connect(self.path, readonly=True)
        self.addCleanup(ro.close)
        with self.assertRaises(sqlite3.OperationalError):
            ro.execute("INSERT INTO meta VALUES('x','y')")

    def test_app_state_schema_builds(self):
        c = init_database(Path(self.tmp.name) / "app.sqlite", APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="fixture")
        self.addCleanup(c.close)
        c.execute("INSERT INTO watchlist VALUES('AAA',NULL,NULL,?)", (NOW,))

    def test_wal_reset_fix_detection(self):
        for v, ok in (((3, 45, 3), False), ((3, 44, 5), False), ((3, 44, 6), True), ((3, 50, 6), False),
                      ((3, 50, 7), True), ((3, 51, 2), False), ((3, 51, 3), True), ((3, 52, 0), True)):
            self.assertEqual(sqlite_wal_reset_safe(v), ok, v)


class TestDemo(unittest.TestCase):
    def test_demo_is_labelled_repeatable_and_inbox_only(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            r1 = run_demo(Path(d))
            r2 = run_demo(Path(d))              # a second run rebuilds, no "exists" failure
            self.assertEqual(r1["inbox"], r2["inbox"])
            self.assertIn("SYNTHETIC", r1["banner"])
            self.assertEqual(r1["data_mode"], "fixture")
            self.assertTrue(r1["external_blocked"])
            self.assertEqual(r1["inbox"][0][0], "HIGH")
            c = connect(Path(d) / "scanner.sqlite", readonly=True)
            try:
                self.assertEqual(c.execute("SELECT count(*) FROM alert_event WHERE synthetic=0").fetchone()[0], 0)
                payload = c.execute("SELECT payload_json FROM alert_event").fetchone()[0]
                self.assertEqual(json.loads(payload)["ticker"], "DEMO")
            finally:
                c.close()      # Windows cannot delete an open database file

    def test_demo_refuses_to_overwrite_a_real_database(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            init_database(Path(d) / "scanner.sqlite", SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real").close()
            with self.assertRaises(MigrationError):
                run_demo(Path(d))
            self.assertTrue((Path(d) / "scanner.sqlite").exists())


if __name__ == "__main__":
    unittest.main()
