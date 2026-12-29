"""DDL for scanner.sqlite (batch process) and app_state.sqlite (UI process).

Source: R05 Appendix A (tested 27/27) plus the R11 outbox columns (ADR-011). Immutable tables get BEFORE UPDATE,
DELETE and INSERT guards (the INSERT guard closes the `INSERT OR REPLACE` bypass; connections set
recursive_triggers=ON). Instants are fixed-width UTC `...Z`; session dates are ICT dates.

Not here yet (later slices, each a new migration): plans and plan lifecycle (S4), lots and transactions (S2),
account snapshot and sizing decisions (S4), corporate actions and trading snapshot (S1). `alert_event.plan_id`
has no foreign key until the plan table exists.
"""
_TS = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z"
_DATE = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"


def _fmt(sql: str) -> str:
    return sql.replace("@TS", _TS).replace("@DATE", _DATE)


def _immutable(prefix: str, table: str, what: str, key_cols: tuple[str, ...], composite: bool = False) -> str:
    """UPDATE, DELETE and INSERT-over-existing-key guards for an append-only table. `key_cols` are separate unique keys,
    or with composite=True the columns of one key."""
    exists = (" AND " if composite else " OR ").join(f"{c}=NEW.{c}" for c in key_cols)
    return (f"CREATE TRIGGER {prefix}_no_update BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT,'{what} immutable'); END;\n"
            f"CREATE TRIGGER {prefix}_no_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT,'{what} immutable'); END;\n"
            f"CREATE TRIGGER {prefix}_no_replace BEFORE INSERT ON {table} WHEN EXISTS(SELECT 1 FROM {table} WHERE {exists})\n"
            f"  BEGIN SELECT RAISE(ABORT,'{what} exists'); END;\n")


_META = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
""" + _immutable("meta", "meta", "meta", ("key",))

SCANNER_V1 = _fmt(_META + """
CREATE TABLE fin_obs(
  obs_id INTEGER PRIMARY KEY AUTOINCREMENT,
  security_id INTEGER NOT NULL,
  statement TEXT NOT NULL, period_end TEXT NOT NULL, period_type TEXT NOT NULL, basis TEXT NOT NULL,
  metric TEXT NOT NULL, source TEXT NOT NULL,
  value REAL, unit TEXT NOT NULL,
  published_at TEXT CHECK(published_at IS NULL OR published_at GLOB '@TS'),
  first_observed_at TEXT NOT NULL CHECK(first_observed_at GLOB '@TS'),
  known_from TEXT NOT NULL CHECK(known_from GLOB '@TS'),
  known_from_basis TEXT NOT NULL CHECK(known_from_basis IN ('published','first_observed','assumed_lag')),
  fetch_id INTEGER NOT NULL,
  content_hash TEXT NOT NULL);
CREATE INDEX ix_fin_key ON fin_obs(security_id,statement,period_end,period_type,basis,metric,source,obs_id);
CREATE INDEX ix_fin_asof ON fin_obs(security_id,metric,period_end,known_from);
CREATE TRIGGER fin_no_update BEFORE UPDATE ON fin_obs BEGIN SELECT RAISE(ABORT,'fin_obs is append-only'); END;
CREATE TRIGGER fin_no_delete BEFORE DELETE ON fin_obs BEGIN SELECT RAISE(ABORT,'fin_obs is append-only'); END;
CREATE TRIGGER fin_no_replace BEFORE INSERT ON fin_obs WHEN NEW.obs_id IS NOT NULL AND EXISTS(SELECT 1 FROM fin_obs WHERE obs_id=NEW.obs_id)
  BEGIN SELECT RAISE(ABORT,'fin_obs id exists'); END;
CREATE VIEW fin_obs_pit AS
  SELECT *, (known_from_basis IN ('published','first_observed')) AS pit_safe FROM fin_obs;

CREATE TABLE model_registry(
  model_id TEXT PRIMARY KEY, sha256 TEXT NOT NULL UNIQUE, card_json TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
CREATE TRIGGER mr_no_update BEFORE UPDATE ON model_registry BEGIN SELECT RAISE(ABORT,'model_registry immutable'); END;
CREATE TRIGGER mr_no_delete BEFORE DELETE ON model_registry BEGIN SELECT RAISE(ABORT,'model_registry immutable'); END;
CREATE TRIGGER mr_no_replace BEFORE INSERT ON model_registry WHEN EXISTS(SELECT 1 FROM model_registry WHERE model_id=NEW.model_id OR sha256=NEW.sha256)
  BEGIN SELECT RAISE(ABORT,'model id or sha exists'); END;

CREATE TABLE analysis_run(
  run_id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL CHECK(kind IN ('ingest','scan','train','export')),
  session_date TEXT NOT NULL CHECK(session_date GLOB '@DATE'),
  trigger TEXT NOT NULL CHECK(trigger IN ('scheduled','catch-up','manual')),
  status TEXT NOT NULL CHECK(status IN ('running','completed','partial','waiting_data','failed','blocked','abandoned')),
  attempt INTEGER NOT NULL DEFAULT 1,
  supersedes_run_id INTEGER REFERENCES analysis_run(run_id),
  scheduled_for TEXT, started_at TEXT NOT NULL CHECK(started_at GLOB '@TS'), heartbeat_at TEXT, finished_at TEXT,
  lease_pid INTEGER, lease_pid_started TEXT, boot_id TEXT,
  on_time INTEGER CHECK(on_time IN (0,1)), late_by_s INTEGER,
  data_cutoff TEXT, vintage_seq INTEGER NOT NULL DEFAULT 0, max_obs_id INTEGER,
  config_hash TEXT, universe_version TEXT, code_version TEXT, calendar_version TEXT, vnstock_version TEXT,
  model_id TEXT REFERENCES model_registry(model_id),
  coverage_json TEXT, is_partial INTEGER, warnings_json TEXT, error_code TEXT, error_detail TEXT,
  CHECK(status<>'completed' OR data_cutoff=session_date));
CREATE UNIQUE INDEX ux_running ON analysis_run((1)) WHERE status='running';
CREATE UNIQUE INDEX ux_completed ON analysis_run(kind,session_date,ifnull(config_hash,''),ifnull(universe_version,''),ifnull(model_id,''),vintage_seq) WHERE status='completed';
CREATE TRIGGER run_terminal_immutable BEFORE UPDATE ON analysis_run WHEN OLD.status<>'running'
  BEGIN SELECT RAISE(ABORT,'terminal analysis_run is immutable'); END;
CREATE TRIGGER run_frozen BEFORE UPDATE ON analysis_run WHEN OLD.max_obs_id IS NOT NULL AND NEW.max_obs_id IS NOT OLD.max_obs_id
  BEGIN SELECT RAISE(ABORT,'watermark is frozen'); END;
CREATE TRIGGER run_no_delete BEFORE DELETE ON analysis_run BEGIN SELECT RAISE(ABORT,'analysis_run is append-only'); END;

CREATE TABLE forecast(
  forecast_id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL REFERENCES analysis_run(run_id),
  model_id TEXT NOT NULL REFERENCES model_registry(model_id),
  security_id INTEGER NOT NULL,
  session_date TEXT NOT NULL CHECK(session_date GLOB '@DATE'),
  horizon_sessions INTEGER NOT NULL, target TEXT NOT NULL, prediction REAL NOT NULL,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'),
  UNIQUE(model_id,security_id,session_date,horizon_sessions,target));
CREATE TRIGGER fc_no_update BEFORE UPDATE ON forecast BEGIN SELECT RAISE(ABORT,'forecast immutable'); END;
CREATE TRIGGER fc_no_delete BEFORE DELETE ON forecast BEGIN SELECT RAISE(ABORT,'forecast immutable'); END;
CREATE TRIGGER fc_no_replace BEFORE INSERT ON forecast WHEN EXISTS(
  SELECT 1 FROM forecast WHERE (model_id=NEW.model_id AND security_id=NEW.security_id AND session_date=NEW.session_date
    AND horizon_sessions=NEW.horizon_sessions AND target=NEW.target) OR forecast_id=NEW.forecast_id)
  BEGIN SELECT RAISE(ABORT,'forecast exists'); END;

CREATE TABLE exchange_session(
  exchange TEXT NOT NULL, session_date TEXT NOT NULL CHECK(session_date GLOB '@DATE'),
  state TEXT NOT NULL CHECK(state IN ('open','closed','half_day','unconfirmed')),
  source TEXT NOT NULL CHECK(source IN ('rule_weekend','official_notice','observed_bars','observed_no_bars','manual')),
  note TEXT, PRIMARY KEY(exchange,session_date)) WITHOUT ROWID;
CREATE TABLE calendar_coverage(
  exchange TEXT PRIMARY KEY, coverage_to TEXT NOT NULL, source TEXT NOT NULL, verified_at TEXT NOT NULL);

CREATE TABLE alert_event(
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_key TEXT NOT NULL UNIQUE,
  run_id INTEGER NOT NULL REFERENCES analysis_run(run_id),
  event_type TEXT NOT NULL CHECK(event_type IN ('TRANSITION','DIGEST','OPERATIONAL')),
  security_id INTEGER,
  context TEXT NOT NULL CHECK(context IN ('holding','watchlist','discovery','system')),
  from_state TEXT, to_state TEXT,
  session_date TEXT NOT NULL CHECK(session_date GLOB '@DATE'),
  vintage_seq INTEGER NOT NULL,
  severity TEXT NOT NULL CHECK(severity IN ('HIGH','MEDIUM','INFO')),
  late INTEGER NOT NULL DEFAULT 0 CHECK(late IN (0,1)),
  synthetic INTEGER NOT NULL DEFAULT 0 CHECK(synthetic IN (0,1)),
  deliver_by TEXT,
  plan_id INTEGER,
  payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
""" + _immutable("ae", "alert_event", "alert_event", ("event_key", "event_id")) + """
CREATE TABLE alert_delivery(
  event_key TEXT NOT NULL REFERENCES alert_event(event_key),
  channel TEXT NOT NULL,
  attempt INTEGER NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('started','sent','failed','abandoned')),
  at TEXT NOT NULL CHECK(at GLOB '@TS'),
  failure_code TEXT, retry_after TEXT, transport_msg_id TEXT,
  PRIMARY KEY(event_key, channel, attempt, status)) WITHOUT ROWID;
CREATE TRIGGER ad_no_update BEFORE UPDATE ON alert_delivery BEGIN SELECT RAISE(ABORT,'alert_delivery append-only'); END;
CREATE TRIGGER ad_no_delete BEFORE DELETE ON alert_delivery BEGIN SELECT RAISE(ABORT,'alert_delivery append-only'); END;
CREATE TRIGGER ad_no_synthetic_external BEFORE INSERT ON alert_delivery
  WHEN NEW.channel <> 'inbox' AND (SELECT synthetic FROM alert_event WHERE event_key = NEW.event_key) = 1
  BEGIN SELECT RAISE(ABORT,'synthetic event cannot use an external channel'); END;
CREATE VIEW alert_delivery_state AS
SELECT event_key, channel, attempt, status, retry_after, at
FROM (SELECT d.*, ROW_NUMBER() OVER (PARTITION BY event_key, channel
        ORDER BY attempt DESC, CASE status WHEN 'sent' THEN 4 WHEN 'abandoned' THEN 3
                                           WHEN 'failed' THEN 2 ELSE 1 END DESC) rn
      FROM alert_delivery d) WHERE rn = 1;
""")

APP_STATE_V1 = _fmt(_META + """
CREATE TABLE alert_ack(event_key TEXT PRIMARY KEY, acked_at TEXT NOT NULL CHECK(acked_at GLOB '@TS'));
CREATE TABLE journal_draft(page TEXT PRIMARY KEY, body TEXT NOT NULL, updated_at TEXT NOT NULL CHECK(updated_at GLOB '@TS'));
CREATE TABLE journal_note(note_id INTEGER PRIMARY KEY, session_date TEXT NOT NULL CHECK(session_date GLOB '@DATE'),
  body TEXT NOT NULL, created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
CREATE TABLE watchlist(ticker TEXT PRIMARY KEY, tags TEXT, note TEXT, created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
""")

SCANNER_MIGRATIONS = [(1, SCANNER_V1)]
APP_STATE_MIGRATIONS = [(1, APP_STATE_V1)]


# ---------------------------------------------------------------------------------------------- app_state v2 (S2)
# The owner's own records: what was actually traded, the plan attached to a position, and what the broker showed.
# All append-only: a mistake is voided or superseded, never edited, so the journal can be audited.
APP_STATE_V2 = _fmt("""
CREATE TABLE trade(
  trade_id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticker TEXT NOT NULL CHECK(ticker GLOB '[A-Z0-9]*' AND length(ticker) BETWEEN 2 AND 12),
  side TEXT NOT NULL CHECK(side IN ('BUY','SELL')),
  trade_date TEXT NOT NULL CHECK(trade_date GLOB '@DATE'),
  quantity INTEGER NOT NULL CHECK(quantity > 0),
  price_vnd INTEGER NOT NULL CHECK(price_vnd > 0),
  fee_vnd INTEGER CHECK(fee_vnd IS NULL OR fee_vnd >= 0),
  tax_vnd INTEGER CHECK(tax_vnd IS NULL OR tax_vnd >= 0),
  source TEXT NOT NULL CHECK(source IN ('manual','csv')),
  note TEXT,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
CREATE INDEX ix_trade_ticker ON trade(ticker, trade_date, trade_id);
""" + _immutable("tr", "trade", "trade", ("trade_id",)) + """
CREATE TABLE trade_void(
  trade_id INTEGER PRIMARY KEY REFERENCES trade(trade_id),
  reason TEXT NOT NULL CHECK(length(reason) > 0),
  voided_at TEXT NOT NULL CHECK(voided_at GLOB '@TS'));
""" + _immutable("tv", "trade_void", "trade_void", ("trade_id",)) + """
CREATE TABLE holding_plan(
  plan_id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticker TEXT NOT NULL CHECK(ticker GLOB '[A-Z0-9]*' AND length(ticker) BETWEEN 2 AND 12),
  stop_vnd INTEGER NOT NULL CHECK(stop_vnd > 0),
  target_vnd INTEGER CHECK(target_vnd IS NULL OR target_vnd > 0),
  time_exit_sessions INTEGER CHECK(time_exit_sessions IS NULL OR time_exit_sessions >= 2),
  note TEXT,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
CREATE INDEX ix_plan_ticker ON holding_plan(ticker, plan_id);
""" + _immutable("hp", "holding_plan", "holding_plan", ("plan_id",)) + """
CREATE TABLE broker_position(
  snap_id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticker TEXT NOT NULL CHECK(ticker GLOB '[A-Z0-9]*' AND length(ticker) BETWEEN 2 AND 12),
  as_of TEXT NOT NULL CHECK(as_of GLOB '@DATE'),
  quantity INTEGER NOT NULL CHECK(quantity >= 0),
  sellable_quantity INTEGER NOT NULL CHECK(sellable_quantity >= 0 AND sellable_quantity <= quantity),
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
CREATE INDEX ix_broker_ticker ON broker_position(ticker, as_of, snap_id);
""" + _immutable("bp", "broker_position", "broker_position", ("snap_id",)))

APP_STATE_MIGRATIONS = [(1, APP_STATE_V1), (2, APP_STATE_V2)]


# ---------------------------------------------------------------------------------------------- scanner v2 (S3)
# Holdings are keyed by ticker (there is no security table yet), so events carry a `ticker` column. The state log
# is append-only; "latest state per ticker" is a view. CLOSED marks a position that no longer exists, so a re-buy
# later is compared with "none", not with a stale alarm.
SCANNER_V2 = _fmt("""
ALTER TABLE alert_event ADD COLUMN ticker TEXT;
CREATE TABLE holding_state_log(
  log_id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL REFERENCES analysis_run(run_id),
  ticker TEXT NOT NULL,
  session_date TEXT NOT NULL CHECK(session_date GLOB '@DATE'),
  vintage_seq INTEGER NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('HOLD','INSUFFICIENT_DATA','INVALIDATED','EXIT_REVIEW','TAKE_PROFIT_REVIEW','CLOSED')),
  status_json TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
CREATE INDEX ix_hsl_ticker ON holding_state_log(ticker, log_id);
""" + _immutable("hsl", "holding_state_log", "holding_state_log", ("log_id",)) + """
CREATE VIEW holding_state_latest AS
SELECT l.ticker, l.state, l.session_date, l.vintage_seq, l.run_id, l.log_id
FROM holding_state_log l JOIN (SELECT ticker, MAX(log_id) AS m FROM holding_state_log GROUP BY ticker) x ON x.m = l.log_id;
""")

SCANNER_MIGRATIONS = [(1, SCANNER_V1), (2, SCANNER_V2)]


# ---------------------------------------------------------------------------------------------- scanner v3 (S4)
# A buy plan is a conditional setup for review, not an order. It is immutable: a changed input creates a new revision
# (rev) instead of editing the old row, and the plan that was shown stays reproducible from its stored inputs.
# Whether the owner filled, skipped or cancelled it lives in app_state (the owner's records); "expired" is derived.
SCANNER_V3 = _fmt("""
CREATE TABLE entry_plan(
  plan_id INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_key TEXT NOT NULL UNIQUE,
  ticker TEXT NOT NULL CHECK(ticker GLOB '[A-Z0-9]*' AND length(ticker) BETWEEN 2 AND 12),
  signal_session TEXT NOT NULL CHECK(signal_session GLOB '@DATE'),
  rev INTEGER NOT NULL CHECK(rev >= 0),
  content_hash TEXT NOT NULL,
  baseline TEXT NOT NULL,
  exchange TEXT,
  signal_close_vnd INTEGER NOT NULL CHECK(signal_close_vnd > 0),
  entry_session TEXT NOT NULL CHECK(entry_session GLOB '@DATE'),
  entry_cap_vnd INTEGER NOT NULL CHECK(entry_cap_vnd > 0),
  floor_vnd INTEGER NOT NULL, ceiling_vnd INTEGER NOT NULL,
  stop_vnd INTEGER CHECK(stop_vnd IS NULL OR stop_vnd > 0),
  time_exit_session TEXT CHECK(time_exit_session IS NULL OR time_exit_session GLOB '@DATE'),
  time_exit_sessions INTEGER,
  sizing_json TEXT NOT NULL,
  evidence_json TEXT NOT NULL,
  data_cutoff TEXT,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'),
  UNIQUE(ticker, signal_session, rev));
CREATE INDEX ix_entry_plan_session ON entry_plan(entry_session, ticker, rev);
""" + _immutable("ep", "entry_plan", "entry_plan", ("plan_id",)))

SCANNER_MIGRATIONS = [(1, SCANNER_V1), (2, SCANNER_V2), (3, SCANNER_V3)]


# ---------------------------------------------------------------------------------------------- app_state v3 (S4)
# What the owner did with a plan. plan_key names a row of scanner.sqlite:entry_plan (no cross-file foreign key).
# A fill is a normal trade plus a link row that stores how the fill deviated from the plan.
APP_STATE_V3 = _fmt("""
CREATE TABLE plan_outcome(
  outcome_id INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_key TEXT NOT NULL,
  outcome TEXT NOT NULL CHECK(outcome IN ('CANCELLED','SKIPPED_GAP_UP','SKIPPED_OTHER')),
  reason TEXT,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
CREATE INDEX ix_plan_outcome ON plan_outcome(plan_key, outcome_id);
""" + _immutable("po", "plan_outcome", "plan_outcome", ("outcome_id",)) + """
CREATE TABLE trade_plan_link(
  trade_id INTEGER PRIMARY KEY REFERENCES trade(trade_id),
  plan_key TEXT NOT NULL,
  deviations_json TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
CREATE INDEX ix_tpl_plan ON trade_plan_link(plan_key);
""" + _immutable("tpl", "trade_plan_link", "trade_plan_link", ("trade_id",)))

# S11a: the owner has seen that a held name's price history was replaced (refresh --rebase). Append-only: one row per
# (ticker, rebase date); a later rebase of the same name shows the warning again.
APP_STATE_V4 = _fmt("""
CREATE TABLE rebase_ack(
  ack_id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticker TEXT NOT NULL,
  rebase_date TEXT NOT NULL CHECK(rebase_date GLOB '@DATE'),
  acked_at TEXT NOT NULL CHECK(acked_at GLOB '@TS'),
  UNIQUE(ticker, rebase_date));
""" + _immutable("ra", "rebase_ack", "rebase_ack", ("ack_id",)))

APP_STATE_MIGRATIONS = [(1, APP_STATE_V1), (2, APP_STATE_V2), (3, APP_STATE_V3), (4, APP_STATE_V4)]


# ---------------------------------------------------------------------------------------------- scanner v4 (S5)
# A restore writes one row here. Alert events created before the latest restore are never offered to an external channel
# again (the delivery log they depend on may have been rolled back); the local inbox is idempotent and unaffected.
SCANNER_V4 = _fmt("""
CREATE TABLE restore_epoch(
  epoch_id INTEGER PRIMARY KEY AUTOINCREMENT,
  restored_at TEXT NOT NULL CHECK(restored_at GLOB '@TS'),
  source_folder TEXT NOT NULL);
""" + _immutable("re", "restore_epoch", "restore_epoch", ("epoch_id",)))

SCANNER_MIGRATIONS = [(1, SCANNER_V1), (2, SCANNER_V2), (3, SCANNER_V3), (4, SCANNER_V4)]


# ---------------------------------------------------------------------------------------------- scanner v5 (S6)
# The daily snapshot written by `run` in its own transaction: one market_context row and one stock_snapshot row per
# stock for each (session, vintage). Append-only; screens read the newest and never recompute (spec v2 6.3).
SCANNER_V5 = _fmt("""
CREATE TABLE market_context(
  session_date TEXT NOT NULL CHECK(session_date GLOB '@DATE'),
  vintage_seq INTEGER NOT NULL,
  run_id INTEGER NOT NULL REFERENCES analysis_run(run_id),
  asof TEXT CHECK(asof IS NULL OR asof GLOB '@DATE'),
  status TEXT NOT NULL CHECK(status IN ('OK','NO_INDEX','EMPTY')),
  state TEXT NOT NULL CHECK(state IN ('STRONGER','WEAKER','MIXED','UNKNOWN')),
  payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'),
  PRIMARY KEY(session_date, vintage_seq));
""" + _immutable("mc", "market_context", "market_context", ("session_date", "vintage_seq"), composite=True) + """
CREATE TABLE stock_snapshot(
  session_date TEXT NOT NULL,
  vintage_seq INTEGER NOT NULL,
  symbol TEXT NOT NULL,
  run_id INTEGER NOT NULL REFERENCES analysis_run(run_id),
  metrics_json TEXT NOT NULL,
  criteria_json TEXT NOT NULL,
  groups_json TEXT NOT NULL,
  comment_codes_json TEXT NOT NULL,
  PRIMARY KEY(session_date, vintage_seq, symbol),
  FOREIGN KEY(session_date, vintage_seq) REFERENCES market_context(session_date, vintage_seq)) WITHOUT ROWID;
CREATE INDEX ix_snapshot_symbol ON stock_snapshot(symbol, session_date, vintage_seq);
""" + _immutable("ss", "stock_snapshot", "stock_snapshot", ("session_date", "vintage_seq", "symbol"), composite=True))

SCANNER_MIGRATIONS = [(1, SCANNER_V1), (2, SCANNER_V2), (3, SCANNER_V3), (4, SCANNER_V4), (5, SCANNER_V5)]


# ---------------------------------------------------------------------------------------------- scanner v6 (S8)
# Watchlist states, one row per watched ticker per run (like holding_state_log). REMOVED marks a ticker taken off the
# watchlist, so adding it again later starts from "none". "Latest" is a view; the previous session's state is a query.
SCANNER_V6 = _fmt("""
CREATE TABLE watchlist_state_log(
  log_id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL REFERENCES analysis_run(run_id),
  ticker TEXT NOT NULL,
  session_date TEXT NOT NULL CHECK(session_date GLOB '@DATE'),
  vintage_seq INTEGER NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('ENTRY_SETUP','WAIT','WEAKENING','INSUFFICIENT_DATA','HELD','REMOVED')),
  status_json TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'));
CREATE INDEX ix_wsl_ticker ON watchlist_state_log(ticker, log_id);
""" + _immutable("wsl", "watchlist_state_log", "watchlist_state_log", ("log_id",)) + """
CREATE VIEW watchlist_state_latest AS
SELECT l.ticker, l.state, l.session_date, l.vintage_seq, l.run_id, l.log_id
FROM watchlist_state_log l JOIN (SELECT ticker, MAX(log_id) AS m FROM watchlist_state_log GROUP BY ticker) x ON x.m = l.log_id;
""")

# S10 (spec v2 F9): what happened to each buy plan by its time exit (t+11). Written once, by `run`, when the plan has
# matured or can never be measured; NOT_MATURED is never stored. Prices are the vendor's adjusted opens in VND.
SCANNER_V7 = _fmt("""
CREATE TABLE plan_result(
  plan_key TEXT PRIMARY KEY,
  ticker TEXT NOT NULL,
  signal_session TEXT NOT NULL CHECK(signal_session GLOB '@DATE'),
  entry_session TEXT NOT NULL CHECK(entry_session GLOB '@DATE'),
  exit_session TEXT CHECK(exit_session IS NULL OR exit_session GLOB '@DATE'),
  status TEXT NOT NULL CHECK(status IN ('FILLED','NOT_FILLED','ENTRY_UNOBSERVED','CA_UNRESOLVED')),
  open_entry_vnd INTEGER,
  open_exit_vnd INTEGER,
  ret_net REAL,
  stop_hit INTEGER CHECK(stop_hit IS NULL OR stop_hit IN (0,1)),
  stop_hit_session TEXT,
  detail_json TEXT NOT NULL,
  run_id INTEGER NOT NULL REFERENCES analysis_run(run_id),
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS')) WITHOUT ROWID;
""" + _immutable("pr", "plan_result", "plan_result", ("plan_key",)))

SCANNER_MIGRATIONS = [(1, SCANNER_V1), (2, SCANNER_V2), (3, SCANNER_V3), (4, SCANNER_V4), (5, SCANNER_V5), (6, SCANNER_V6),
                      (7, SCANNER_V7)]

# S14 (spec v4): external channels. channel_log is replayed to know whether a channel is on, since when, and how much detail
# its messages carry; `blocked` = three authentication failures in a row. No token or chat id is ever stored here.
SCANNER_V8 = _fmt("""
CREATE TABLE channel_log(
  log_id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel TEXT NOT NULL CHECK(channel IN ('telegram','zalo')),
  action TEXT NOT NULL CHECK(action IN ('on','off','level','blocked')),
  level INTEGER CHECK(level BETWEEN 0 AND 2),
  at TEXT NOT NULL CHECK(at GLOB '@TS'),
  CHECK(action NOT IN ('on','level') OR level IS NOT NULL));
""" + _immutable("cl", "channel_log", "channel_log", ("log_id",)) + """
CREATE TABLE reminder_log(
  day TEXT NOT NULL CHECK(day GLOB '@DATE'),
  channel TEXT NOT NULL,
  at TEXT NOT NULL CHECK(at GLOB '@TS'),
  PRIMARY KEY(day, channel)) WITHOUT ROWID;
""" + _immutable("rl", "reminder_log", "reminder_log", ("day", "channel"), composite=True))

# S24 (spec v6 F19.8): one row per backtest, never edited, so the number of settings ever tried on the same past stays visible.
SCANNER_V9 = _fmt("""
CREATE TABLE backtest_run(
  backtest_id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL CHECK(created_at GLOB '@TS'),
  method TEXT NOT NULL,
  variants_json TEXT NOT NULL,
  params_json TEXT NOT NULL,
  params_sha256 TEXT NOT NULL,
  data_to TEXT NOT NULL CHECK(data_to GLOB '@DATE'),
  first_session TEXT NOT NULL CHECK(first_session GLOB '@DATE'),
  last_session TEXT NOT NULL CHECK(last_session GLOB '@DATE'),
  n_tried INTEGER NOT NULL,
  summary_json TEXT NOT NULL,
  detail_file TEXT NOT NULL,
  code_version TEXT NOT NULL);
""" + _immutable("bt", "backtest_run", "backtest_run", ("backtest_id",)))

SCANNER_MIGRATIONS = [*SCANNER_MIGRATIONS, (8, SCANNER_V8), (9, SCANNER_V9)]
