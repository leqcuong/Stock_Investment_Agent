-- fundamentals.sqlite (spec v3 S11b). Written only by scripts/fundamentals/fetch.py; append-only.
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fin_run(
  run_id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL CHECK(status IN ('running','completed','partial','blocked','abandoned')),
  planned INTEGER NOT NULL,
  error_code TEXT);
CREATE TABLE IF NOT EXISTS fin_fetch(
  fetch_id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL REFERENCES fin_run(run_id),
  symbol TEXT NOT NULL,
  statement TEXT NOT NULL CHECK(statement IN ('IS','BS','CF','RATIO_Y')),
  source TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('done','failed','blocked')),
  error_code TEXT,
  company_type TEXT,
  latest_period TEXT,
  n_periods INTEGER,
  n_changed INTEGER,
  envelope_sha256 TEXT,
  retrieved_at TEXT,
  fetched_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_fin_fetch ON fin_fetch(symbol, statement, fetch_id);
CREATE TABLE IF NOT EXISTS fin_line(
  symbol TEXT NOT NULL,
  statement TEXT NOT NULL,
  period TEXT NOT NULL,
  line_id TEXT NOT NULL,
  name TEXT,
  level INTEGER,
  ord INTEGER,
  unit TEXT,
  value REAL,
  fetch_id INTEGER NOT NULL REFERENCES fin_fetch(fetch_id),
  first_seen_at TEXT NOT NULL,
  PRIMARY KEY(symbol, statement, period, line_id, fetch_id)) WITHOUT ROWID;
CREATE TRIGGER IF NOT EXISTS fl_no_update BEFORE UPDATE ON fin_line BEGIN SELECT RAISE(ABORT,'fin_line immutable'); END;
CREATE TRIGGER IF NOT EXISTS fl_no_delete BEFORE DELETE ON fin_line BEGIN SELECT RAISE(ABORT,'fin_line immutable'); END;
CREATE TRIGGER IF NOT EXISTS ff_no_update BEFORE UPDATE ON fin_fetch BEGIN SELECT RAISE(ABORT,'fin_fetch immutable'); END;
CREATE TRIGGER IF NOT EXISTS ff_no_delete BEFORE DELETE ON fin_fetch BEGIN SELECT RAISE(ABORT,'fin_fetch immutable'); END;
CREATE TRIGGER IF NOT EXISTS fr_terminal BEFORE UPDATE ON fin_run WHEN OLD.status<>'running'
  BEGIN SELECT RAISE(ABORT,'fin_run finished'); END;
CREATE TRIGGER IF NOT EXISTS fr_no_delete BEFORE DELETE ON fin_run BEGIN SELECT RAISE(ABORT,'fin_run immutable'); END;
INSERT OR IGNORE INTO meta VALUES('schema','fundamentals/1');
