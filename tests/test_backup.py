"""Tests for S5a: verified backups, the restore drill and live restore, restore epoch, the scheduler task, the digest line,
and the scheduled `run --auto` chain.

Synthetic data only. Run with the app environment:  & ".venv\\Scripts\\python.exe" -B -m unittest tests.test_backup -v
"""
import datetime as dt
import io
import json
import sqlite3
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_alerts import DbCase, RunCase, tr  # noqa: E402

from ai_stock_scanner import cli, scheduling  # noqa: E402
from ai_stock_scanner.alerts import outbox as ob  # noqa: E402
from ai_stock_scanner.backup import service as bk  # noqa: E402
from ai_stock_scanner.config import Backup, Settings  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.ingest.sessions import VN_TZ  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database  # noqa: E402
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, SCANNER_MIGRATIONS  # noqa: E402

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 14, 9, 0, 0, tzinfo=UTC)


def later(**kw):
    return T0 + dt.timedelta(**kw)


class BackupCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.s = self.settings()
        self.app = init_database(self.s.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")
        self.sc = init_database(self.s.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
        self.addCleanup(lambda: (self.app.close(), self.sc.close()))
        self.trade("AAA", "2026-12-01")

    def settings(self, **kw):
        return Settings(data_dir=self.root / "data", backup=Backup(dir=self.root / "bk", **kw))

    def trade(self, ticker, date, qty=100):
        return hc.add_trade(self.app, ticker=ticker, side="buy", trade_date=date, quantity=qty, price_vnd=50_000, fee_vnd=0, now=T0)

    def trades(self, path):
        c = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
        try:
            return c.execute("SELECT COUNT(*) FROM trade").fetchone()[0]
        finally:
            c.close()


class TestBackupNow(BackupCase):
    def test_makes_a_verified_self_contained_copy_with_a_manifest(self):
        r = bk.backup_now(self.s, T0)
        self.assertEqual(r.status, "ok", r.message)
        self.assertEqual(sorted(p.name for p in r.folder.iterdir()), ["app_state.sqlite", "manifest.json", "scanner.sqlite"])
        m = json.loads((r.folder / "manifest.json").read_text())
        files = {f["name"]: f for f in m["files"]}
        self.assertEqual(files["app_state.sqlite"]["rows"]["trade"], 1)
        self.assertEqual(self.trades(r.folder / "app_state.sqlite"), 1)
        self.assertEqual(bk.verify_backup(r.folder), [])
        self.assertEqual(bk.check_file(r.folder / "app_state.sqlite"), [])

    def test_the_copy_includes_writes_still_in_the_wal(self):
        self.trade("BBB", "2026-12-02")                           # committed, not checkpointed (connection stays open)
        r = bk.backup_now(self.s, T0)
        self.assertEqual(self.trades(r.folder / "app_state.sqlite"), 2)
        self.assertFalse(any(p.suffix in (".wal", "-wal") or p.name.endswith("-wal") for p in r.folder.iterdir()))

    def test_repeated_runs_inside_the_interval_do_not_copy_again_unless_forced(self):
        first = bk.backup_now(self.s, T0)
        again = bk.backup_now(self.s, later(minutes=10))
        self.assertEqual((again.status, again.folder), ("skipped", first.folder))
        self.assertEqual(bk.backup_now(self.s, later(minutes=10), force=True).status, "ok")
        self.assertEqual(bk.backup_now(self.s, later(minutes=75)).status, "ok")          # 65 min after the forced copy
        self.assertEqual(len(bk.list_backups(self.s)), 3)

    def test_nothing_to_back_up_is_a_skip_not_an_error(self):
        s = Settings(data_dir=self.root / "empty", backup=Backup(dir=self.root / "bk2"))
        self.assertEqual(bk.backup_now(s, T0).status, "skipped")

    def test_a_broken_source_fails_cleanly_and_leaves_no_partial_folder(self):
        self.app.close()
        self.s.app_state_db.write_bytes(b"this is not a database" * 100)
        for ext in ("-wal", "-shm"):
            Path(str(self.s.app_state_db) + ext).unlink(missing_ok=True)
        r = bk.backup_now(self.s, T0)
        self.assertEqual(r.status, "failed")
        self.assertEqual(list((self.root / "bk").glob("*")), [])
        self.assertNotIn(str(self.root), r.message)               # a short class and message, not a path dump

    def test_retention_keeps_the_newest_complete_copies_and_removes_partials(self):
        s = self.settings(keep=2, min_interval_minutes=0)
        (self.root / "bk" / "20200101T000000Z.partial").mkdir(parents=True)
        for i in range(4):
            bk.backup_now(s, later(hours=i))
        names = sorted(b["folder"].name for b in bk.list_backups(s))
        self.assertEqual(names, ["20261214T110000Z", "20261214T120000Z"])
        self.assertEqual([p.name for p in (self.root / "bk").glob("*.partial")], [])

    def test_a_folder_without_a_manifest_is_never_trusted(self):
        r = bk.backup_now(self.s, T0)
        (r.folder / "manifest.json").unlink()
        self.assertEqual(bk.list_backups(self.s), [])
        self.assertIn("no manifest", bk.verify_backup(r.folder)[0])


class TestVerifyAndStatus(BackupCase):
    def test_tampering_and_loss_are_detected(self):
        r = bk.backup_now(self.s, T0)
        f = r.folder / "app_state.sqlite"
        raw = bytearray(f.read_bytes())
        raw[-10] ^= 0xFF
        f.write_bytes(bytes(raw))
        self.assertIn("hash differs", " ".join(bk.verify_backup(r.folder)))
        f.unlink()
        self.assertIn("missing", " ".join(bk.verify_backup(r.folder)))

    def test_a_manifest_that_disagrees_with_the_files_is_caught(self):
        r = bk.backup_now(self.s, T0)
        m = json.loads((r.folder / "manifest.json").read_text())
        m["files"][0]["rows"]["trade"] += 5
        (r.folder / "manifest.json").write_text(json.dumps(m))
        self.assertIn("row counts differ", " ".join(bk.verify_backup(r.folder)))

    def test_check_file_reports_integrity_and_foreign_key_problems(self):
        good = self.root / "good.sqlite"
        c = sqlite3.connect(good)
        c.executescript("CREATE TABLE p(id INTEGER PRIMARY KEY); CREATE TABLE t(a INTEGER CHECK(a > 0), pid INTEGER REFERENCES p(id));"
                        "INSERT INTO p VALUES(1); INSERT INTO t VALUES(1, 1);")
        c.commit()
        c.close()
        self.assertEqual(bk.check_file(good), [])
        bad = self.root / "bad.sqlite"
        c = sqlite3.connect(bad)
        c.execute("PRAGMA journal_mode=DELETE")
        c.executescript("CREATE TABLE t(a INTEGER); CREATE INDEX ix ON t(a);")
        c.executemany("INSERT INTO t VALUES(?)", [(i,) for i in range(300)])
        c.commit()
        c.close()
        raw = bytearray(bad.read_bytes())
        raw[3 * 4096 - 1] ^= 0x55                                   # damage one index entry, keep the file readable
        bad.write_bytes(bytes(raw))
        self.assertIn("integrity_check: row 1 missing from index", " ".join(bk.check_file(bad)))
        orphan = self.root / "orphan.sqlite"
        c = sqlite3.connect(orphan)
        c.executescript("CREATE TABLE p(id INTEGER PRIMARY KEY); CREATE TABLE t(pid INTEGER REFERENCES p(id)); INSERT INTO t VALUES(99);")
        c.commit()
        c.close()
        self.assertIn("foreign_key_check: 1 violation", " ".join(bk.check_file(orphan)))
        self.assertTrue(bk.check_file(self.root / "missing.sqlite"))

    def test_a_copy_that_fails_its_check_is_rejected_and_not_kept(self):
        with mock.patch.object(bk, "check_file", return_value=["integrity_check: broken"]):
            r = bk.backup_now(self.s, T0)
        self.assertEqual(r.status, "failed")
        self.assertIn("failed its check", r.message)
        self.assertEqual(bk.list_backups(self.s), [])
        self.assertEqual(list((self.root / "bk").glob("*")), [])

    def test_a_partial_folder_is_never_listed_even_if_it_holds_a_manifest(self):
        r = bk.backup_now(self.s, T0)
        import shutil
        shutil.copytree(r.folder, self.root / "bk" / "20990101T000000Z.partial")
        self.assertEqual([b["folder"].name for b in bk.list_backups(self.s)], [r.folder.name])

    def test_status_none_ok_stale_and_the_footer_text(self):
        self.assertEqual(bk.backup_status(self.s, T0)["state"], "none")
        self.assertIn("NONE yet", bk.footer_line(bk.backup_status(self.s, T0)))
        bk.backup_now(self.s, T0)
        ok = bk.backup_status(self.s, later(hours=2))
        self.assertEqual(ok["state"], "ok")
        line = bk.footer_line(ok)
        self.assertIn("last verified copy", line)
        self.assertIn("same drive", line)                           # the data and the copy share a drive in this fixture
        self.assertIn("restore drill has not been run", line)
        stale = bk.backup_status(self.s, later(hours=40))
        self.assertEqual(stale["state"], "stale")
        self.assertIn("STALE", bk.footer_line(stale))

    def test_a_copy_on_another_drive_is_not_described_as_same_drive(self):
        bk.backup_now(self.s, T0)
        with mock.patch.object(bk, "same_drive", return_value=False):
            st = bk.backup_status(self.s, later(hours=1))
        st["same_drive"] = False
        self.assertNotIn("same drive", bk.footer_line(st))


class TestRestore(BackupCase):
    def test_drill_passes_records_itself_and_changes_the_footer(self):
        bk.backup_now(self.s, T0)
        res = bk.restore_drill(self.s, later(hours=1))
        self.assertTrue(res["passed"], res["problems"])
        self.assertNotIn("restore drill has not been run", bk.footer_line(bk.backup_status(self.s, later(hours=2))))

    def test_drill_fails_on_a_damaged_backup_and_says_so(self):
        r = bk.backup_now(self.s, T0)
        f = r.folder / "scanner.sqlite"
        f.write_bytes(f.read_bytes()[:-4096] + b"\0" * 4096)
        res = bk.restore_drill(self.s, later(hours=1))
        self.assertFalse(res["passed"])
        self.assertTrue(res["problems"])
        self.assertFalse(bk.backup_status(self.s, later(hours=2))["drill"]["passed"])
        self.assertIn("restore drill has not been run", bk.footer_line(bk.backup_status(self.s, later(hours=2))))

    def test_drill_with_no_backup_fails(self):
        self.assertEqual(bk.restore_drill(self.s, T0)["problems"], ["no backup exists to restore"])

    def test_live_restore_replaces_the_data_keeps_the_old_files_and_sets_an_epoch(self):
        r = bk.backup_now(self.s, T0)
        self.trade("BBB", "2026-12-02")
        self.trade("CCC", "2026-12-03")
        self.app.close()
        self.sc.close()
        out = bk.restore_live(self.s, r.folder, later(hours=1))
        self.assertEqual(sorted(out["restored"]), ["app_state.sqlite", "scanner.sqlite"])
        self.assertEqual(self.trades(self.s.app_state_db), 1)                         # back to the backup's state
        aside = Path(out["moved_aside"])
        self.assertEqual(self.trades(aside / "app_state.sqlite"), 3)                  # nothing was destroyed
        c = connect(self.s.scanner_db, readonly=True)
        try:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM restore_epoch").fetchone()[0], 1)
        finally:
            c.close()
        self.app = init_database(self.s.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")
        self.sc = init_database(self.s.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")

    def test_a_failing_backup_is_refused_and_live_data_is_untouched(self):
        r = bk.backup_now(self.s, T0)
        (r.folder / "app_state.sqlite").write_bytes(b"junk")
        before = self.trades(self.s.app_state_db)
        with self.assertRaisesRegex(bk.BackupError, "failed verification"):
            bk.restore_live(self.s, r.folder, later(hours=1))
        self.assertEqual(self.trades(self.s.app_state_db), before)
        self.assertFalse(list((self.root / "data").glob("pre-restore-*")))

    def test_restore_is_refused_while_a_run_is_active(self):
        r = bk.backup_now(self.s, T0)
        self.sc.execute("INSERT INTO analysis_run(kind,session_date,trigger,status,started_at) VALUES('scan','2026-12-11','manual','running','2026-12-14T09:00:00Z')")
        with self.assertRaisesRegex(bk.BackupError, "a run is active"):
            bk.restore_live(self.s, r.folder, later(hours=1))


class TestRestoreEpoch(DbCase):
    def test_events_before_a_restore_are_not_offered_to_an_external_channel_but_the_inbox_still_gets_them(self):
        self.record([tr("AAA", None, "INVALIDATED")])
        now = dt.datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
        self.assertEqual(len(ob.due(self.db, "telegram", now)), 2)                   # the alert and the digest, before any restore
        self.db.execute("INSERT INTO restore_epoch(restored_at, source_folder) VALUES('2030-01-01T00:00:00Z','x')")
        self.assertEqual(ob.due(self.db, "telegram", now), [])
        self.assertEqual(len(ob.due(self.db, "inbox", now)), 2)

    def test_the_epoch_row_cannot_be_edited(self):
        self.db.execute("INSERT INTO restore_epoch(restored_at, source_folder) VALUES('2026-12-14T00:00:00Z','x')")
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("UPDATE restore_epoch SET restored_at='2020-01-01T00:00:00Z'")


class TestDigestBackupLine(RunCase):
    def test_digest_says_whether_a_backup_exists(self):
        self.assertIn("Backup: NONE yet", self.run_scan().digest_text)
        bk.backup_now(Settings(data_dir=self.s.data_dir, backup=Backup(dir=Path(self.tmp.name) / "bk")), dt.datetime.now(UTC))
        self.s = Settings(data_dir=self.s.data_dir, backup=Backup(dir=Path(self.tmp.name) / "bk"))
        self.app.execute("INSERT INTO watchlist(ticker, created_at) VALUES('ZZZ','2026-11-06T09:00:00Z')")   # new input: new vintage
        self.buy("BBB", "2026-11-03")
        text = self.run_scan().digest_text
        self.assertIn("last verified copy", text)


# ------------------------------------------------------------------------------------------------ scheduler
NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


class TestSchedule(unittest.TestCase):
    def xml(self, **kw):
        return scheduling.task_xml(Path(r"C:\Tools & Co\ai-scanner.exe"), Path(r"D:\AI\VN_Stock_Scanner"), first_day=dt.date(2026, 12, 14), **kw)

    def test_the_task_is_well_formed_with_three_triggers_and_a_non_elevated_interactive_principal(self):
        root = ET.fromstring(self.xml().split("?>", 1)[1])
        trig = root.find("t:Triggers", NS)
        self.assertEqual([c.tag.split("}")[1] for c in trig], ["CalendarTrigger", "LogonTrigger", "EventTrigger"])
        self.assertEqual(trig.find("t:CalendarTrigger/t:StartBoundary", NS).text, "2026-12-14T15:40:00")
        self.assertEqual(root.find("t:Principals/t:Principal/t:LogonType", NS).text, "InteractiveToken")
        self.assertEqual(root.find("t:Principals/t:Principal/t:RunLevel", NS).text, "LeastPrivilege")
        st = root.find("t:Settings", NS)
        self.assertEqual(st.find("t:StartWhenAvailable", NS).text, "true")
        self.assertEqual(st.find("t:MultipleInstancesPolicy", NS).text, "IgnoreNew")
        self.assertIn("Power-Troubleshooter", trig.find("t:EventTrigger/t:Subscription", NS).text)

    def test_command_paths_are_escaped_and_arguments_are_the_idempotent_run(self):
        root = ET.fromstring(self.xml(config=Path(r"D:\cfg\my.yaml")).split("?>", 1)[1])
        ex = root.find("t:Actions/t:Exec", NS)
        self.assertEqual(ex.find("t:Command", NS).text, r"C:\Tools & Co\ai-scanner.exe")
        self.assertEqual(ex.find("t:Arguments", NS).text, 'run --auto --quiet --config "D:\\cfg\\my.yaml"')
        self.assertEqual(ex.find("t:WorkingDirectory", NS).text, r"D:\AI\VN_Stock_Scanner")

    def test_nothing_in_the_task_stores_a_password(self):
        x = self.xml().lower()
        for word in ("password", "highest", "s4u"):
            self.assertNotIn(word, x)

    def test_task_file_is_utf16_with_a_bom(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            p = Path(d) / "t.xml"
            scheduling.write_task_file(self.xml(), p)
            raw = p.read_bytes()
            self.assertEqual(raw[:2], b"\xff\xfe")
            self.assertIn("<Task", raw[2:].decode("utf-16-le"))

    def test_clock_warning_only_when_the_machine_is_not_on_vietnam_time(self):
        self.assertIsNone(scheduling.clock_warning(dt.datetime(2026, 12, 14, 12, tzinfo=VN_TZ)))
        self.assertIn("UTC+0", scheduling.clock_warning(dt.datetime(2026, 12, 14, 12, tzinfo=UTC)))

    def test_status_reads_the_scheduler_without_registering_anything(self):
        calls = []

        def fake(cmd, **kw):
            calls.append(cmd)
            return SimpleNamespace(returncode=1)
        self.assertEqual(scheduling.task_status(fake), (False, "not registered"))
        self.assertEqual(calls[0][:2], ["schtasks", "/Query"])


# ------------------------------------------------------------------------------------------------ command line
class TestCli(RunCase):
    def cfg(self):
        p = Path(self.tmp.name) / "cfg.yaml"
        p.write_text(f"data_dir: {json.dumps(str(Path(self.tmp.name)))}\nbackup:\n  dir: {json.dumps(str(Path(self.tmp.name) / 'bk'))}\n", encoding="utf-8")
        return str(p)

    def call(self, *argv, now=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), mock.patch.object(cli, "_now", return_value=now or self.NOW):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_backup_now_status_verify_drill_and_restore_preview(self):
        self.app.close()
        c = self.cfg()
        code, out, _ = self.call("backup", "--config", c, "now")
        self.assertEqual(code, 0)
        self.assertIn("backup: ok", out)
        code, out, _ = self.call("backup", "--config", c, "status")
        self.assertIn("last verified copy", out)
        self.assertIn("never run", out)
        self.assertIn("OK - hashes", self.call("backup", "--config", c, "verify")[1])
        self.assertIn("PASSED", self.call("backup", "--config", c, "drill")[1])
        code, out, _ = self.call("backup", "--config", c, "restore")
        self.assertEqual(code, 0)
        self.assertIn("Nothing was changed", out)
        self.assertIn("passed", self.call("backup", "--config", c, "status")[1])

    def test_restore_apply_and_a_missing_backup_are_plain_messages(self):
        self.app.close()
        c = self.cfg()
        code, _, err = self.call("backup", "--config", c, "restore", "--apply")
        self.assertEqual((code, "no backup exists" in err), (2, True))
        self.call("backup", "--config", c, "now")
        code, out, _ = self.call("backup", "--config", c, "restore", "--apply")
        self.assertEqual(code, 0)
        self.assertIn("restored", out)

    def test_schedule_xml_prints_and_writes_a_task_file(self):
        code, out, _ = self.call("schedule", "xml")
        self.assertEqual(code, 0)
        self.assertIn("<Task", out)
        f = Path(self.tmp.name) / "task.xml"
        code, out, _ = self.call("schedule", "xml", "--out", str(f))
        self.assertTrue(f.exists())
        self.assertIn("schtasks /Create", out)
        self.assertIn("not administrator", out)

    def test_scheduled_run_tops_up_prices_when_behind_then_analyses_then_backs_up(self):
        monday = dt.datetime(2026, 11, 9, 16, 0, tzinfo=VN_TZ)             # bars end Friday: the data is behind
        fake = mock.Mock(return_value=SimpleNamespace(status="blocked", error_code="VNSTOCK_AUTH_REQUIRED"))
        with mock.patch.object(cli, "refresh", fake):
            code, out, _ = self.call("run", "--auto", "--quiet", "--config", self.cfg(), now=monday)
        self.assertEqual(code, 0)
        fake.assert_called_once()
        self.assertEqual(fake.call_args.kwargs["trigger"], "scheduled")
        self.assertIn("refresh: blocked (VNSTOCK_AUTH_REQUIRED)", out)
        self.assertIn("run: partial", out)                                  # still analysed, honestly partial
        self.assertIn("backup: ok", out)
        self.assertLess(out.index("refresh:"), out.index("run:"))
        self.assertLess(out.index("run:"), out.index("backup:"))

    def test_a_fresh_day_does_not_refresh_and_a_crashing_refresh_does_not_stop_the_run(self):
        fake = mock.Mock()
        with mock.patch.object(cli, "refresh", fake):
            code, out, _ = self.call("run", "--auto", "--quiet", "--config", self.cfg(), "--no-backup")
        fake.assert_not_called()
        self.assertNotIn("backup:", out)
        fake = mock.Mock(return_value=SimpleNamespace(status="partial", error_code=None))
        with mock.patch.object(cli, "refresh", fake), mock.patch.object(cli, "liquid_coverage", return_value=0.06):
            self.call("run", "--auto", "--quiet", "--config", self.cfg(), "--no-backup")
        fake.assert_called_once()                                           # only the index is fresh: the read is resumed
        monday = dt.datetime(2026, 11, 9, 16, 0, tzinfo=VN_TZ)
        with mock.patch.object(cli, "refresh", mock.Mock(side_effect=RuntimeError("boom"))):
            code, out, _ = self.call("run", "--auto", "--quiet", "--config", self.cfg(), "--no-backup", now=monday)
        self.assertEqual(code, 0)
        self.assertIn("refresh: skipped (RuntimeError)", out)
        self.assertNotIn("boom", out)


if __name__ == "__main__":
    unittest.main()
