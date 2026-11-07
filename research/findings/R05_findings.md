# R05 Findings — Local Stack: Point-in-Time Storage, UI, Scheduler, Config and Secrets

**Researcher:** Claude (moderator) with four specialist sub-agents (storage, packaging/config/secrets, UI, scheduler/ops) and a red-team reviewer · **Date:** 2026-11-07 · **Effort spent:** about 3 h wall-clock, three rounds (positions, cross-examination, red team) · **Spec:** [specs/R05_local_stack_storage.md](../specs/R05_local_stack_storage.md)

Labels: **Documented** (a source says so), **Observed** (run or read on this machine, 2026-11-07), **Inferred**, **Unknown**. **V** = the moderator re-ran or re-checked it after an agent reported it. Experiments used the venv interpreter with `-I` and only its stdlib, or libraries installed with `--target` into scratch folders; nothing was installed into `~/.venv`, no scheduled task or power setting was changed, and the repo was not touched. All timings are single runs, CPU model and disk type not captured.

## 1. Recommendation (read this first)

- **Recommend:** keep the handoff's shape (Python, SQLite, pandas, Streamlit) with these concrete choices:
  1. **Storage:** three SQLite files in WAL mode, **each written by exactly one process** (crawl cache by the crawler; `scanner.sqlite` by the batch; `app_state.sqlite` by the UI); plain SQL through stdlib `sqlite3`; a tiny custom migrator; no ORM, no Alembic. Append-only observation log with a knowledge axis and a `pit_safe` flag, insert-only runs, forecasts and alerts guarded against `UPDATE`, `DELETE` **and** `INSERT OR REPLACE`. Parquet is an immutable hashed export for training only.
  2. **Time:** every stored instant is fixed-width UTC `YYYY-MM-DDTHH:MM:SSZ`; every session date is the ICT calendar date; both enforced by `CHECK`.
  3. **Scheduler:** Windows Task Scheduler is only a **nudge** (daily 15:40 ICT, at logon, on resume), run as the logged-on user with no stored password; all correctness lives in one idempotent `ai-scanner run --auto` that decides from the exchange calendar and a durable run table. Runner-up and always-available fallback: the same command on app launch and a manual `run --now`.
  4. **Packaging:** `uv` with a committed `uv.lock`, Python 3.13 **64-bit** pinned through `.python-version`, `exclude-newer` of about 14 days; the vnstock crawler stays in its own interpreter and is called as a subprocess; SQLite files are the contract.
  5. **Config and secrets:** pydantic-settings (env over YAML), `null` means unknown; secrets in the Windows Credential Manager through `keyring` (chunked for long tokens) with a DPAPI-file fallback; never in YAML, SQLite, logs or `session_state`.
  6. **UI:** **Streamlit pinned to 1.66.1** (not 1.67.0, released two days before this review), read-only database access, all writes through one commands module into `app_state.sqlite`, scans never inside a page script.
- **Runner-up per area:** per-run input snapshots instead of the knowledge-axis log (storage); pip-tools (packaging); NiceGUI **3.18.0** (UI; 4.0.0 is a new major); run only on app launch (scheduler).
- **Confidence:** **Medium-High** for storage and config (tested, 27/27 schema tests, red-team defects fixed); **Medium** for scheduling and UI (browser-level behaviour and Task Scheduler on Modern Standby untested).
- **Would flip the decision:** storage, if `assumed_lag` embargoes prove indefensible (move inputs to per-run snapshots with forward-only history); UI, if a P0 Playwright spike shows `st.data_editor` cannot support the editing screens; scheduler, if Task Scheduler does not fire after resume on this laptop (then rely on the launch trigger and the logon trigger only).
- **Needs user decision / gate:** **None of G1–G3.** Owner decisions needed before P6: (a) where the nightly backup goes (second drive or a cloud-synced folder; free options exist); (b) accept that nothing runs while logged off (a stored Windows password is refused); (c) the owner registers the scheduled task from XML the app prints, the app never registers it; (d) approve forward capture of financial statements (below).

## 2. Answers to the spec's research questions

| # | Question (short) | Answer | Status | Evidence |
| --- | --- | --- | --- | --- |
| Q1 | Point-in-time pattern | **Hybrid by entity.** Observations: append-only log with natural valid-time key plus `known_from` and `known_from_basis`; supersession derived at query time; insert only when the content differs from the **latest** row for the key. Reference data: full bitemporal. Forecasts, runs, alerts: insert-only with guard triggers. Event-sourcing only for plan and alert lifecycles. | Observed (27/27 schema tests, V) | §4.2, App. A |
| Q2 | SQLite at this scale | Not near any limit; the pressure is training reads, not storage. Measured: as-of for one security 3-10 ms, whole universe 1-6 s; WAL reader p99 2.3 ms while a writer commits 1M rows. **Parquet threshold: a training load over about 10 s**, already crossed for a 2.6M x 40 matrix (33 s vs 0.4 s). DuckDB not needed (pandas over Parquet was fastest; DuckDB cannot ATTACH the existing WITHOUT ROWID table). | Observed | §4.9 |
| Q3 | Migrations, ORM | Custom migrator (`schema_migration(version, sha256, applied_at)` plus numbered `.sql`, one transaction each, online backup first); no ORM. Alembic only if SQLAlchemy models are ever added. | Inferred + Documented | §4.1 |
| Q4 | Packaging | uv + `uv.lock` + `.python-version` with `cpython-3.13-windows-x86_64` (**uv defaulted to the 32-bit 3.13 and LightGBM has only a 64-bit wheel**); `exclude-newer` ~14 days; vnstock out of the app lock. | Observed | §4.5 |
| Q5 | Config and secrets | pydantic-settings with a custom source order (env > YAML), `Optional` unknowns, one door for sizing (`require_sizing_inputs`), secret-like YAML keys rejected; keyring/Credential Manager with chunking (limit between 1,000 and 1,300 characters) and DPAPI fallback; error states AUTH_REQUIRED, AUTH_EXPIRED, SECRET_STORE_UNREACHABLE. | Observed (tests pass) | §4.6 |
| Q6 | UI | **Streamlit 1.66.1**, with persistence discipline (state in SQLite, writes in callbacks, drafts saved by `on_change`, no scans in scripts). A half-typed note is **lost** when the user navigates away unless persisted. | Observed (AppTest) | §4.7 |
| Q7 | Scheduling | Task Scheduler as nudge with three triggers, InteractiveToken, plus the idempotent run command; catch-up derived from calendar and run table; this laptop cannot be relied on to wake itself. | Observed (powercfg, 17/17 synthetic tests) + Documented | §4.4 |
| Q8 | Run audit | One `analysis_run` table (lifecycle, lease, watermark, coverage counters, versions, errors); JSON-lines logging with an allow-list and exact-secret redaction. | Observed | §4.4, §4.6 |

## 3. Options compared (stack table)

| Area | Choice (pin) | Free-first | Reason | Runner-up | Key risk |
| --- | --- | --- | --- | --- | --- |
| Store | SQLite 3 WAL, stdlib `sqlite3` | Yes | at 1-8M rows per table, single user | per-run snapshots | **WAL-reset bug** in the bundled 3.45.3 (below) |
| Migrations | custom, about 40 lines | Yes | SQLite has almost no `ALTER`; Alembic needs SQLAlchemy and Mako | Alembic 1.20 | maintainer must write SQL |
| Training reads | Parquet export (pyarrow, transitive of Streamlit) | Yes | 0.4 s vs 33 s | DuckDB 2.0 (optional) | extra artefact to hash |
| Python | 3.13 x64, `requires-python >=3.12,<3.14` | Yes | all compiled deps ship cp313 win_amd64 wheels | 3.12 | 32-bit interpreter trap |
| Locker | uv 0.13 + `uv.lock` | Yes | universal lock with hashes, `exclude-newer` | pip-tools 7.6 | uv not installed yet |
| Config | pydantic 2.14 + pydantic-settings 2.16 + PyYAML | Yes | typed validation, `extra=forbid` | dataclasses | env/YAML precedence needs `settings_customise_sources` |
| Secrets | keyring 25.7 (Credential Manager) | Yes | not on disk in plaintext, not in git | DPAPI file via ctypes | blob limit; headless access untested |
| UI | Streamlit 1.66.1 | Yes | fastest path, AppTest in-process | NiceGUI 3.18.0 | telemetry on and address unset by default |
| Scheduler | Task Scheduler nudge + `run --auto` | Yes | no password, survives sleep through catch-up | run on launch | `StartWhenAvailable` and resume trigger unverified |
| Logging | stdlib `logging`, allow-listed JSON, redaction filter | Yes | no dependency | structlog | patterns miss some secret shapes |

## 4. Details and evidence

### 4.1 Files, writers and access rules

| File | Single writer | Readers | Content |
| --- | --- | --- | --- |
| `market_daily.sqlite`, `intraday_1m.sqlite` (existing crawl cache) | the crawler, in the vnstock interpreter | the batch, by read-only ATTACH or ETL | raw crawl results, `crawl_job` |
| `scanner.sqlite` | the batch process (`run`) | UI (`mode=ro`), exporters | observations, runs, forecasts, plans, alerts, calendar |
| `app_state.sqlite` | the UI process, through one `commands.py` | the batch (read-only) | `alert_ack`, drafts, notes, watchlist, holding lots |

Rules (all Observed in tests unless marked): `journal_mode=WAL` set once at creation; every connection sets `foreign_keys=ON`, `recursive_triggers=ON` and `busy_timeout`; the batch uses `BEGIN IMMEDIATE`, commits in chunks of at most 10k rows and **never holds a write lock across a whole scan**; nobody sets `locking_mode=EXCLUSIVE` or changes `journal_mode` at runtime; `immutable=1` is **forbidden on a live database** (a reader then sees a stale view or "no such table"); UI reads open with `mode=ro`, fetch everything and close inside one function (a leaked reader blocks the writer's lock upgrade and a long reader makes `wal_checkpoint(TRUNCATE)` return busy). **`mode=ro` still needs write permission on the data directory** (it recreates `-shm`/`-wal`; with a directory that denies file creation it fails with "unable to open database file"), so the UI wraps reads in a function that returns `(None, error)` and shows "status unavailable" rather than crashing. The batch owns checkpoint and backup (below). Databases live on a local NTFS volume outside OneDrive or network shares (WAL needs shared memory on the same host; Documented, sqlite.org/wal.html).

**Known SQLite risk (V).** Both Pythons on this machine (the venv and `C:\Python313`, 64-bit) bundle **SQLite 3.45.3**. sqlite.org (page last updated 2026-08-25) states the WAL-reset corruption bug is present in 3.7.0 through 3.51.2, fixed in 3.51.3 (2026-03-13), with backports only for the 3.44.6 and 3.50.7 lines, so 3.45.3 is affected. It needs two connections writing or checkpointing the same database at the same instant and the page rates it as very unlikely. Mitigation: one writer process per file (this design), nightly backup with `integrity_check`, a startup log and `doctor` warning when `sqlite_version_info` is older than 3.51.3 outside the backport lines, and a P0 task to find a Python build or SQLite wheel with 3.51.3 or newer (latest release on 2026-11-07: 3.54.1). Whether such a wheel exists for this setup is **Unknown**.

**Migrations.** `schema_migration(version, sha256, applied_at)` plus numbered `.sql` files; each file runs in one transaction after an online-backup call; the hash of an applied file must still match.

### 4.2 Temporal pattern and its rules

Tested schema: Appendix A (27 of 27 tests pass, V).

1. **Observations (`fin_obs`, bars) are an append-only log.** No `valid_to`; supersession is derived at query time. A new row is inserted **only when its content differs from the latest row for the same key** (not from any earlier row), so an A to B to A revision is kept and a replayed fetch adds nothing (tested: inserted 1, 0, 1, 0, 1, 0). A `UNIQUE` on a content hash is **rejected**: it silently drops a revert (red-team defect 2).
2. **Every row says how its `known_from` was obtained:** `published`, `first_observed` or `assumed_lag`. View `fin_obs_pit` exposes `pit_safe` (true only for the first two). The vnstock backfill gives the latest vintage and no publication date, so it is stored as `assumed_lag` and is **not point-in-time safe**: a restated value would be shown to a decision made before the restatement (red-team defect 3). Consequences: (a) training exports default to `pit_safe=1` rows and financial features stay out of training in Phase 1 (consistent with R07); (b) any model that uses `assumed_lag` statement features must carry "not point-in-time" in its model card; (c) lags are configured per period type with `null` meaning unknown (quarterly 30 days, reviewed half-year 60, audited annual and Q4 at 90, per R07), never one uniform lag; (d) **start forward capture of statements now**: each fetched figure stored with its `first_observed_at`, the only way to build a real point-in-time history. A full pass is large (about 1,700 symbols x 3 statements at 10 s spacing is roughly 14 hours), so rotate subsets and prioritise the liquid universe.
3. **Bars:** known-from is derived from the exchange close plus a lag read from config, **never from the retrieval time** (all 2.48M existing rows were retrieved on 2026-11-06, so a retrieval-time rule would return nothing for any historical date; Observed). The price basis and vintage are explicit; a revised adjusted value appends a new vintage rather than overwriting. From now on, record the first-observed time of each new daily bar so the lag can be calibrated.
4. **Reference data** (ticker history, sector mapping, universe membership): full bitemporal (`valid_from`, `valid_to`, `recorded_at`).
5. **Immutability is enforced three ways:** `BEFORE UPDATE` and `BEFORE DELETE` triggers, a `BEFORE INSERT` guard that aborts when the key already exists, and `recursive_triggers=ON`. **`INSERT OR REPLACE` bypassed the update and delete triggers** (V: it replaced a forecast row without firing anything; `recursive_triggers=ON` or the guard trigger blocks it). Idempotent inserts therefore use `INSERT ... SELECT ... WHERE NOT EXISTS`, not `OR IGNORE`. Tests also try `ON CONFLICT DO UPDATE`.
6. **Forecasts:** one `model_id` maps to exactly one `sha256` (`model_registry` is itself immutable); a retrained model is a **new `model_id`** and writes its own rows beside the old ones (tested: both rows exist, the old value is unchanged). Forecasts reference the run and carry the ICT `session_date`.
7. **Runs freeze their inputs:** `analysis_run.max_obs_id` (watermark) and `vintage_seq` make "known at run time" exactly replayable, independent of any clock (A26).
8. **The existing `market_daily.sqlite`** stays as the raw crawl cache. It cannot be extended in place (text ticker key, no price basis or unit column, no ordered vintage, no trade flag; `ALTER` cannot change a primary key). An ETL into `scanner.sqlite` took 11.5 s for 2.48M rows (379 MB). 805,410 of its rows (32%) have zero volume, so the new bar table carries a `has_trade` flag.

### 4.3 Time conventions (one rule for all roles)

- Stored instants: `YYYY-MM-DDTHH:MM:SSZ`, enforced by `CHECK ... GLOB`; `+07:00`, naive UTC and date-only instants are rejected (tested). Mixed offsets break text comparison (Observed: a `+07:00` value sorts after a `Z` value that is earlier in time). The current crawl cache stores `+07:00`; the ETL normalises it.
- Session dates: ICT calendar date `YYYY-MM-DD`, a separate column. A UTC run at 17:30Z on 2026-05-05 belongs to the 2026-05-05 session (tested; the UTC-date trap).
- The ready time is **per exchange** and lives in configuration: close plus a data-ready lag. HOSE closes 14:45, UPCoM 15:00; 15:30 is a conservative **placeholder** for all, not a measured latency (Unknown).
- The UI journal and every UI timestamp use the same rules (the first UI prototype used naive UTC, wrong between 00:00 and 07:00 ICT).

### 4.4 Scheduling, run table, catch-up and audit

**Task Scheduler (Documented, Microsoft Win32 task-scheduler schema pages, accessed 2026-11-07).** One task, three triggers (daily CalendarTrigger 15:40 ICT, LogonTrigger, EventTrigger on System / Power-Troubleshooter event 1 = resume with a 2-minute delay), all running the same command. Settings: `StartWhenAvailable` true (not relied on), `WakeToRun` false, `DisallowStartIfOnBatteries` false, `StopIfGoingOnBatteries` false (the documentation page contradicts itself on its default), `RunOnlyIfNetworkAvailable` false (the app detects network failure itself), `ExecutionTimeLimit` PT12H, `MultipleInstancesPolicy` IgnoreNew (the run lease is the real guard), no `RestartOnFailure` (the app owns retries), principal **InteractiveToken** (user logged on; no password). "Run whether logged on or not" needs the Windows password (or S4U, which has no network access) and is **refused**. The task runs the **app's own** 64-bit venv with `-X utf8` (piped stdout otherwise dies on Vietnamese text with a `UnicodeEncodeError`; Observed) and `pythonw` or a log file, never the vnstock environment; the working directory is set explicitly. The app prints the task XML (`ai-scanner schedule print-xml`); the owner registers it.

**This machine (Observed, `powercfg`):** Lenovo notebook, Modern Standby (S0 low-power idle; S1/S2/S3 unavailable), sleep after 3,600 s on battery, one observed sleep of about 3.3 days, and the machine is sometimes shut down. It cannot be relied on to wake itself, so sleeping through the run is **normal**, and the logon and resume triggers matter. Whether `StartWhenAvailable` fires for a plain daily trigger and whether the resume trigger fires under Modern Standby are **Unknown** and need a P6 test on the real laptop.

**Run table:** one `analysis_run` (Appendix A), lifecycle fields plus frozen watermark, coverage counters (handoff 7.3), versions and errors. Statuses `running, completed, partial, waiting_data, failed, blocked, abandoned`. "Missed", "superseded" and "incomplete" are **derived** by one shared query (parameter `:now`), not written. Rules:
- A terminal row is immutable; only the live `running` row changes (heartbeat, lease). `finish()` is `UPDATE ... WHERE run_id=? AND status='running' AND lease_pid=?` and **fails loudly when zero rows change** (tested: a process that lost its lease cannot flip an abandoned row to completed).
- One `running` row at a time (unique index); the lease records PID, the process start time and boot id; a dead owner is reclaimed at once, a hung one after a heartbeat timeout. The lease uses wall-clock heartbeats; an awake-time lease across processes is not adopted (a sleeping laptop would otherwise look hung).
- `completed` requires `data_cutoff = session_date` and is unique per kind, session, config hash, universe version, model and **data vintage**, so a re-run on revised data is a new row that supersedes, never an overwrite (A26).
- **Retry budget:** only transient causes count (`waiting_data` with its own budget and a minimum spacing, `failed`); `blocked` states (vnstock expired or disabled, authentication required) do not consume attempts and retry on the next trigger after the credential or build changes. At 17:30 with data ready, four earlier one-minute wake-ups must not leave the budget exhausted (red-team defect 4).
- **Catch-up analyses the latest closed session**; earlier sessions are not analysed intermediately but their bars are still ingested; they appear as `missed` in the derived query. A catch-up run is labelled **LATE** (stored `on_time`, `late_by_s`), alert `created_at` is the real time and `delivered_at` only the transport's acknowledgement, never copied from `scheduled_for`.
- The UI computes "not due / overdue / analysed / running / blocked:CODE / retrying / partial / missed / closure suspected / calendar unknown" from the same query and a clock, because if the machine sleeps for days no process writes any row (the UI role retracted "the UI never infers a missed run").

**Crawler contract.** `run --auto` starts the crawler as a subprocess: the absolute interpreter from `ingest.crawler_python` (default `%USERPROFILE%\.venv\Scripts\python.exe`), scrubbed environment (no `PYTHONPATH`, `PYTHONHOME`, `VIRTUAL_ENV` or secret variables), wall-clock deadline. Before each run it probes `python -I -c "import struct,vnstock"` and refuses a 32-bit or vnstock-less interpreter (`CRAWLER_ENV_INVALID`). Exit codes: 0 done, 10 quota (partial), 20 vnstock expired or disabled (blocked), 30 provider unreachable (waiting_data), anything else `CRAWLER_CRASH` (failed). **Ingestion is its own tiered ledger step** (VN100 first, about 100 calls or 17 minutes; then HOSE, then the rest): at 10 s spacing a full one-call-per-symbol pass over 1,725 symbols takes about 4.8 hours (Inferred), which must not delay the analysis; the scan uses whatever coverage exists and reports it (A05).

**Credentials and expiry.** A scheduled task cannot refresh an iOTP, so expiry is a designed state. `AUTH_REQUIRED` (missing or rejected), `AUTH_EXPIRED` and `SECRET_STORE_UNREACHABLE` are error codes with prefixes `VNSTOCK_` or `TCBS_`: vnstock problems are `blocked` (a human must fix them); an expired TCBS token lets the market analysis **complete with warning `ACCOUNT_STALE`**, skips holdings reconciliation, keeps the last account snapshot marked stale and issues no new sized plans; an unreachable secret store is a transient `failed`. In every case last-success timestamps and cache are kept and no fresh-data claim is made (A04).

**Calendar.** `exchange_session(exchange, session_date, state, source, note)` with state `open`, `closed`, `half_day`, `unconfirmed` and `calendar_coverage(exchange, coverage_to, ...)`. Weekends are closed by rule. An unlisted weekday or a date past `coverage_to` is **unconfirmed, not open and not closed**: after the ready time the run probes the data, and the benchmark index bar present means `open` (source `observed_bars`), absent after the bounded retries means `closed` (source `observed_no_bars`, no alarm). 2026-11-24 stays unconfirmed until one of these exists. A future calendar has no documented source yet (owner: R03); half-day sessions are not documented (Unknown); the reported HNX to HOSE move on 2026-12-28 changes the exchange list and is unconfirmed.

**Alerts.** `alert_event` (insert-only, `event_key` unique), `alert_delivery` (append-only attempts, bounded retries, `delivered` only from the transport acknowledgement) in `scanner.sqlite`; `alert_ack(event_key PRIMARY KEY)` in `app_state.sqlite`. An acknowledge never gates a HIGH holding warning: the banner reads a view of the latest plan state per real holding in `EXIT_REVIEW`, `TAKE_PROFIT_REVIEW`, `INVALIDATED`, ignoring acknowledgement and delivery. A new state change creates a new `event_key` and re-arms the inbox.

### 4.5 Packaging

- `pyproject.toml` with `src/ai_stock_scanner/`, `requires-python = ">=3.12,<3.14"`, extra `ui` (Streamlit; Plotly), a documented command `uv sync --frozen` then `uv run ai-scanner demo` (the CLI does not exist yet; that command is untested).
- `.python-version` containing `cpython-3.13-windows-x86_64`. **Observed:** without it `uv lock` picked `C:\Program Files (x86)\Python313-32`; with it `C:\Python313`. `uv` is not installed on this machine yet.
- `[tool.uv] exclude-newer = "2026-10-24T00:00:00Z"` (about 14 days) with `exclude-newer-package` for justified exceptions; with it the lock resolved Streamlit 1.66.1, pandas 3.1.0, pyarrow 26.0.0, numpy 2.5.4, LightGBM 4.7.0, scikit-learn 1.9.1. A floor of `streamlit>=1.67` failed to resolve. The two-week rule applies to vnstock too (5.2.1 was published 2026-10-27 and needed an exception).
- **vnstock is not in the app lock** and the `vendor` dependency group from the first draft is dropped: builds expire after 365 days and can be disabled remotely (ADR-001), so a pinned vnstock is not a reproducible dependency. Its version is recorded in `analysis_run.vnstock_version` and `crawl_job`.
- `.gitignore` must add `.env`, `.venv/`, `configs/local.yaml`, `.streamlit/secrets.toml`, `*.dpapi` and the export folders (Observed: only `data/`, `logs/`, `*.sqlite*`, `__pycache__/` and `*.pyc` are ignored today).

### 4.6 Config, secrets, logging

- **Config model (Observed, tests pass):** `extra=forbid`, frozen; unknown account fields are `None`, never 0; `reconciled` with any `None` field is rejected; risk limits must be ordered (trade <= position <= joint, name <= sector); channel and destination both set or both null; tickers match `[A-Z0-9]{3,10}`; keys named like `pass|token|secret|api_key|iotp|otp|bearer|credential` anywhere in the YAML refuse start; `broker_order_submission_enabled` is `Literal[False]`. `require_sizing_inputs()` raises `SizingRefused` unless equity, cash, margin debt are known and reconciled (A16). Precedence is **env over YAML** through `settings_customise_sources` (the first draft had the opposite; 8 of 8 precedence tests pass); a `.env` in the working directory is ignored; an `AIS_CONFIG` that points to a missing file **fails** instead of silently loading an empty config (red-team defect 12); the config path and hash are logged on every run.
- **Holdings and watchlist live in the database** (`app_state.sqlite`), not in YAML, because lots are account-identifying; the YAML key is only an import hint (a proposed change to handoff 12.2).
- **Fixture or real data:** `mode` is removed from YAML as a data label. The immutable `meta.data_mode` of each database file (`fixture` or `real`) decides the label; fixtures live in a separate file; the app refuses to open a file whose mode contradicts the request. This replaces a label that depended on whether credentials existed (a machine with 2.48M real rows and no token would have been labelled synthetic).
- **Secrets:** three classes, kept apart. (1) The vnstock key stays in vnstock's own sealed store; the app never reads it. (2) TCBS token and iOTP: entered with `getpass` through `ai-scanner auth login`, stored in keyring service `ai_stock_scanner`; **the iOTP is never stored**. (3) Alert destinations (a chat id identifies an account) also go to keyring. **Observed:** `keyring` 25.7.0 uses the Windows Credential Manager; a fake secret round-tripped and was deleted (verified with `cmdkey`); entries up to 1,000 characters work and 1,300 fail with `CredWrite` error 1783 (Documented: the credential blob limit is 2,560 bytes). Long tokens use 500-character chunks with the count entry written last (a missing chunk reads as absent, never as a short token), or a DPAPI-encrypted file under `%LOCALAPPDATA%`; both depend on the same logged-on user. Keyring credentials default to a persistence level visible to other logon sessions of the same user on the same computer (Documented, Microsoft `CREDENTIALW`), which supports the InteractiveToken design, **but access from a Task Scheduler context has not been run** and is a P6 test. Honest limit: neither keyring nor DPAPI protects against other processes running as the same user.
- **Logging:** stdlib `logging`, JSON lines with an **allow-listed** set of extra fields (`run_id, provider, symbol, rows, status, error_code, latency_ms, event`), a redaction filter on the handler (covers third-party loggers), `run_id` on every record. Redaction layers: exact secret values registered at load time, Bearer and JWT patterns, `key=value` and quoted forms, URL parameters. Red-team gaps accepted: the pattern layer missed a bare 34-character bot token, a 6-digit iOTP, a `Basic` credential, `session=` cookies and passwords with spaces, and a blanket `\d{8,}` rule corrupted `volume=12345678`: **drop the blanket digit rule**, always register exact secrets, **never store raw exception text in the database** (store a code and a redacted message), and run a CI canary that pushes fake secrets through arguments, f-strings, dicts, headers, URLs, tracebacks and then greps logs, fixtures and the databases for them. `backfill.py` uses `print`; migrating it is optional.

### 4.7 UI

- **Streamlit 1.66.1** (released 2026-10-21; 1.67.0 on 2026-11-05). Upgrade to 1.67.0 on or after 2026-11-19 only if the AppTest suite passes. Release notes of 1.65 to 1.67 show no change to server defaults; 1.66 dropped Python 3.10 and changed `AppTest` details. NiceGUI 4.0.0 (2026-11-04) is a new major with silent behaviour changes; if the UI choice ever flips, pin 3.18.0.
- **Local-only is not the default (Observed/Documented):** telemetry (`gatherUsageStats`) defaults to true and the server address is unset. Commit `.streamlit/config.toml` (`server.address="127.0.0.1"`, `browser.gatherUsageStats=false`, `server.headless=true`, XSRF and CORS left at their protective defaults, a smaller upload limit) **and** pass the same flags in the launcher; Streamlit reads the config from the working directory, so a task or launcher must set it. Observed on a real loopback server: it listens only on 127.0.0.1, an upload without the XSRF token gets 403, a foreign `Origin` receives no CORS header. No `st.secrets`; the Settings page shows only "set / not set".
- **Structure:** `ui/app.py` (`st.navigation`), `ui/shell.py` (FIXTURE label from `meta.data_mode`; strip with last run, missed-run flag, unread alerts; **separate badges** for analysis state, model availability, risk status and execution availability), `ui/pages/*` (the eight screens of handoff 12.1), `ui/repo.py` (read-only access, `@st.cache_data(ttl=10-30)` keyed on a change token such as `PRAGMA data_version`), `ui/commands.py` (the only writer into `app_state.sqlite`). The UI imports the shared `decide()`/status query read-only; it never decides what to run and never imports vnstock or secrets.
- **Rerun traps, measured with AppTest:** acknowledging is idempotent (a second acknowledge changes zero rows; the button disappears); **a half-typed note is lost after navigating to another page and back** unless `on_change` persists it to a draft table (then it survives navigation and a fresh session); clearing a box after Save must happen in the `on_click` callback; do not use `st.form` for notes; use `@st.fragment(run_every=...)` only for the status strip (30 to 60 s, not 15 s, if it contends with the batch) and never wrap a typing surface in it; a locked database must show a warning, not an exception page (a page with a bare read raised a red `database is locked`; one wrapped in `try/except` showed "status unavailable" and rendered the rest). `st.data_editor` edits cannot be driven by `AppTest` (server-side validation is tested by injecting `session_state`); real cell editing needs a browser. **P0 spike: one day with Playwright** on editing, uncommitted text, chart interaction speed (a 1,700-bar, 9-trace Plotly figure builds in 113 ms and 0.67 MB of JSON; browser rendering untested) and memory per session.

### 4.8 Backup, restore and failure (P6)

Observed: `D:` and `C:` are two NVMe drives of the same laptop; `data/` is git-ignored, so the system of record has **no copy**. The online backup API copied a 467 MB file in 0.9 s; `VACUUM` took 3.5 s. Policy: after each run the batch runs `wal_checkpoint(TRUNCATE)` then `Connection.backup()` of `scanner.sqlite` and `app_state.sqlite` to a dated file (keep 7) **in a second location** (owner's choice: external drive or a cloud-synced folder), `PRAGMA integrity_check` on the copy weekly, and a **restore drill** before the paper pilot. A restored database older than the last delivery would lose `delivered_at` and re-send alerts, so: transports pass `event_key` as an idempotency token, delivered keys are also appended to a plain-text log outside SQLite, and a `restore_epoch` row suppresses delivery of events created before the restore (they are shown as late). Parquet exports keep their hashes. Monthly `VACUUM` is manual and offline. Remaining single point of failure: loss of the laptop before the first off-device copy.

### 4.9 Measured numbers (Observed, single runs, SQLite 3.45.3, Python 3.13.1, pandas 3.1.1; synthetic unless marked)

| Test | Result |
| --- | --- |
| `fin_obs`, 2.90M rows, about 15% restated | insert 20.1 s; 660 MB; full replay adds 0 rows in 12.1 s |
| Financial as-of: one security / whole universe at one time | 2.8 ms / 3.1 s (NOT EXISTS) or 6.0 s (window function) |
| Bars as-of: one security x 250 sessions / universe x 6 months | 10 ms / 0.86 s |
| WAL: writer commits 1M rows in 100 transactions, reader polling | writer 2.0 s; 285 reads, median 0.57 ms, p99 2.3 ms, 0 errors; second writer with `timeout=0` gets "database is locked" |
| UI acknowledge while the batch held one 8 s write transaction (5 s busy timeout) | failed after 5.5 s with "database is locked" (hence chunked commits and a separate UI file) |
| Real `daily_bars` (read-only), 2.48M rows to pandas | SQLite 4.98 s; zstd Parquet (32.8 MB vs 272 MB) 0.15 s |
| 20-day rolling mean and volume window on real data | SQLite 5.27 s; DuckDB over Parquet 1.00 s; pandas groupby 0.40 s (close only) |
| Synthetic feature matrix 2.6M x 40 float32 | SQLite 1,179 MB and 33 s full read; Parquet 463 MB, 0.41 s (0.04 s for 5 columns) |
| Online backup / `VACUUM` of 467 MB | 0.9 s / 3.5 s |
| ETL of the 2.48M-row crawl cache into the new schema | 11.5 s, 379 MB |
| Scheduler decision logic, synthetic (sleep-through, repeats, partial resume, calendar unknown, killed run, stale lease, crawler crash, vnstock disabled, expired token, unreachable store) | 17/17 pass |
| Final schema (Appendix A) | 27/27 pass |

Row estimates for the next three years (**Inferred**, from today's 1,750 securities): daily bars 2.48M now, about 3.8M plus revision rows; financial observations about 0.5M a year (3-4M cumulative, metric count per R07); live feature rows about 0.44M a year; forecasts about 2.6M a year if every security, three horizons and two targets are stored (about 8M in three years); plans, alerts and runs tens of thousands. None is near a SQLite limit.

## 5. Discussion record (team of 5, three rounds)

**Positions (round 0).** Storage: one WAL file, knowledge-axis log, custom migrator. Packaging: uv, Python 3.13, keyring, two environments. UI: Streamlit 1.67.0, NiceGUI runner-up. Scheduler: Task Scheduler nudge with a ledger.

**Disagreements and how they closed (round 1).**

| # | Disagreement | Resolution |
| --- | --- | --- |
| 1 | One run command vs two environments (the run needs vnstock to ingest) | Crawler is a subprocess in its own interpreter, ingestion is a separate tiered step with exit codes mapped to statuses |
| 2 | Keyring is per-user vs headless task | InteractiveToken, no logged-off operation; expiry is a designed state; headless vault access is a P6 test |
| 3 | `run_ledger` vs `analysis_run` | One table; the scheduler's `completed` uniqueness per session was **wrong** (it would block a legitimate re-run on a new model, config or data vintage, violating A26) and now includes the vintage |
| 4 | One DB file vs several | **Three files, one writer process each** (the first round chose two; the red team forced the UI writes out of the insert-only file) |
| 5 | Where availability lives | Config per exchange; no stored `available_at`; 15:30 is a trigger placeholder, not a data-ready time |
| 6 | Streamlit 1.67.0 vs older | 1.66.1 with an `exclude-newer` policy; both UI and packaging roles reached it independently |
| 7 | Fixture label from config vs DB flag | Immutable per-file `meta.data_mode`; no credential-based label |
| 8 | "The UI never infers a missed run" | **Retracted** by the UI role: a sleeping laptop writes nothing, so the UI evaluates the shared status query with a clock |
| 9 | `mode=ro` is safe | Not file-write-free: it recreates `-shm`/`-wal`; the data directory must be writable; `immutable=1` forbidden |
| 10 | Ack as UPDATE on the alert row | `alert_ack` insert in the UI-owned file; alert rows are immutable |

**Red-team defects (round 2) and dispositions.**

| # | Severity | Defect | Disposition |
| --- | --- | --- | --- |
| 1 | BLOCKER A26 | `INSERT OR REPLACE` rewrites an "immutable" forecast | **Accepted, verified (V).** Guard `BEFORE INSERT` triggers, `recursive_triggers=ON`, explicit tests |
| 2 | BLOCKER A03/A07 | A to B to A revision lost by a content-hash unique key | **Accepted.** Insert-if-different-from-latest (tested) |
| 3 | BLOCKER A07 | Backfill leaks restated values; `known_from_basis` missing from the real DDL | **Accepted, verified (V:** the column was absent). `pit_safe` view, forward capture, Phase 1 financial features out of training |
| 4 | MAJOR A04/A27 | Retry budget burned by non-data failures; `completed` cannot be superseded | **Accepted.** Typed `blocked`, spacing, vintage in the uniqueness, supersede chain |
| 5 | MAJOR A03/A26 | Forecast key collisions on retrain; `+07:00` vs `Z` duplicates | **Accepted.** `model_registry` 1:1 id to sha; ICT `session_date` plus canonical UTC |
| 6 | MAJOR A07 | Text timestamp comparison, four conventions, three ready times | **Accepted.** One canonical format with `CHECK`; per-exchange config |
| 7 | MAJOR A27 | Wall-clock lease, unguarded `finish()`, blindness after a crash | **Accepted** for the guard, PID start time, boot id and the UI stale-lease display; **partly** for a monotonic lease (not adopted across processes) |
| 8 | MAJOR A27 | Calendar defaults: unlisted weekday "open", 2026-11-24 coded closed | **Accepted.** Tri-state with data probing; closure from data only after bounded retries |
| 9 | MAJOR | SQLite 3.45.3 WAL-reset bug | **Verified (V).** Mitigated by one writer per file, backups, version warning, P0 task; residual risk accepted (very low probability per sqlite.org) |
| 10 | MAJOR | Long batch write blocks UI acknowledge | **Accepted.** Chunked commits, separate UI file |
| 11 | MAJOR | Task would run the vnstock interpreter and crash on Vietnamese output | **Accepted.** App venv, `-X utf8`, `pythonw` or log file |
| 12 | MAJOR A01/A04 | Fixture label tied to credentials; a missing `AIS_CONFIG` silently ignored | **Accepted** (§4.6) |
| 13 | MAJOR P6 | No backup, restore drill or restore-safe alerts | **Accepted.** §4.8; owner decision on the destination |
| 14 | MINOR/MAJOR | Redaction gaps and over-greedy digit rule | **Accepted** with the changes in §4.6 |
| 15 | MINOR | `ON_TIME` label not stored; missed rows only on success | **Partly.** Label and lateness stored; "missed" is derived, so a failed catch-up still shows it |
| 16 | MINOR | Evidence version vs lock; `vendor` group contradicts "out of the lock" | **Accepted.** Evidence rerun on 1.66.1 (identical); group dropped |

Attacks that failed (to be fair): the UTC to ICT conversion was correct; the unique-running guard held under eight racing `begin()` calls; update and delete triggers worked (only REPLACE bypassed them); all interpreters used were 64-bit. **No formal dissent was filed.** Unresolved items are in section 8.

**What each role would not accept (hard constraints, kept):** any UPDATE of a forecast, observation, frozen run column or terminal run; instants without a normalised UTC form; availability inferred from retrieval time; vnstock inside the app environment; secrets or account identifiers in SQLite, logs, `session_state` or YAML; a stored Windows password or S4U; the app or scheduler registering tasks itself; UI code deciding what to run or holding correctness; `locking_mode=EXCLUSIVE` or `immutable=1` on a live database; an acknowledge that can suppress a HIGH holding warning; a multi-hour crawl inline in the scheduled run.

## 6. Impact on the handoff

- **Acceptance checks affected (§14):** **A01** (label from per-file provenance; a missing config path fails), **A03** (idempotent inserts with `WHERE NOT EXISTS`; replays add nothing; alert and ack keys), **A04** (error codes map to statuses; cache kept; no fresh-data claim), **A05** (tiered ingestion; partial coverage resumes), **A07** (`pit_safe`; only forward-captured or published rows count; backfilled statements are not point-in-time), **A22** (insert-only event, delivery attempts, ack separate; transport itself untested), **A26** (frozen watermark and vintage; one `model_id` per `sha256`; guards against REPLACE), **A27** (derived missed runs, LATE label, stale-lease display, calendar probing).
- **Proposed handoff changes (proposal only):**
  - §6: keep the stack; add three SQLite files with one writer process each, `uv` and a locked environment, Python 3.13 64-bit pinned by `.python-version`, an `exclude-newer` install policy, Streamlit pinned to a release at least two weeks old.
  - §7.1/7.2: add `known_from_basis` (`published`, `first_observed`, `assumed_lag`) and a `pit_safe` rule to Financial observation; add "every stored instant is UTC `YYYY-MM-DDTHH:MM:SSZ`, session dates are ICT dates, enforced by constraints".
  - §12.2: remove `mode` as a data label (derive it from per-file provenance); move `watchlist` and `holdings` out of YAML into the database with an import validator; add `ingest.crawler_python`, per-exchange `close_time` and `data_ready_lag_minutes`, and per-period-type `assumed_lag_days` (`null` allowed).
  - §15: split step 2 into a tiered ingestion step and the analysis; state that the missed-run status is derived from the calendar and the run table.
  - §13 P0: check the bundled SQLite version and find a build at 3.51.3 or newer; P6: add a Task Scheduler test on the real laptop (sleep through the run, resume, logon), a keyring access test from the task context, a restore drill, and the Playwright UI spike.
  - §14: add tests for REPLACE immutability, A to B to A revision, canonical time format, stale lease, calendar `unconfirmed`, crawler failure and vnstock-disabled states, and the redaction canary.
- **Input for ADRs and other tracks:** a candidate **ADR-003** (storage and run model: three files, knowledge-axis log, run table, time conventions) and **ADR-004** (packaging, secrets and scheduling); R03 owns a documented future exchange calendar and the 2026-11-24 closure; R07 gets forward capture of statements and the per-period lags; R08 and R09 consume `pit_safe` and `analysis_run` watermarks.

## 7. Risks and traps found

- Storing only the latest financial values (the vendor gives nothing else): handled by forward capture, `pit_safe` and an honest label; **a faithful point-in-time history of past statements cannot be rebuilt**.
- **REPLACE bypasses update and delete triggers** in SQLite; every immutability claim needs the guard and a test.
- The WAL-reset bug in the bundled SQLite 3.45.3 (rare, serious).
- A `mode=ro` connection can write files and fail on a locked-down directory; `immutable=1` is a trap on a live database.
- The 32-bit Python 3.13 on this machine; `uv` picks it by default.
- A scheduled task that runs the wrong interpreter or crashes on Vietnamese output when stdout is piped.
- Using the host's UTC date as the exchange date; mixed offsets in text timestamps.
- Streamlit defaults (telemetry on, address unset); session state lost on navigation; a bare read raising on a locked database.
- Task Scheduler silently skipping while the machine sleeps; `StartWhenAvailable` semantics for a daily trigger unverified.
- A restore re-firing alerts; no off-device copy of the system of record today.
- Credential Manager blob limit and headless access.

## 8. Open questions

- **Answerable later by research or P0/P6 spikes:** does `StartWhenAvailable` fire for the daily trigger and does the resume trigger fire under Modern Standby (needs a task registered by the owner); can the keyring be read from a task context; a SQLite build at 3.51.3 or newer for Python 3.13 on Windows; real data-ready time of the daily bars; browser-level Streamlit behaviour (a one-day Playwright spike); a documented future calendar source, half-day sessions and the 2026-11-24 closure (R03); the corporate-action revision rate (how fast the bar vintage table grows); alert transport behaviour (A22) which none of the roles tested.
- **Needs user input or real credentials:** the backup destination; acceptance that nothing runs while logged off; registering the scheduled task; the TCBS token length and whether it needs chunking; approval of the forward capture of statements (about 14 hours of crawling per full pass at 10 s spacing, so rotated).

## 9. Sources

| ID | Title / URL | Type | Version / access date |
| --- | --- | --- | --- |
| S1 | SQLite WAL, section 11 "The WAL-Reset Bug" `https://www.sqlite.org/wal.html` and release log `https://www.sqlite.org/changes.html` | official | page updated 2026-08-25; latest release 3.54.1 (2026-10-16); accessed 2026-11-07 (V, via a fetch agent) |
| S2 | SQLite URI and `immutable` `https://www.sqlite.org/uri.html`; WAL docs (same-host requirement, checkpoint starvation) | official | 2026-11-07 |
| S3 | Alembic batch mode `https://alembic.sqlalchemy.org/en/latest/batch.html`; sqlite-utils `https://sqlite-utils.datasette.io/en/stable/python-api.html` | official | Alembic 1.20.1, sqlite-utils 4.2.1; 2026-11-07 |
| S4 | PyPI JSON for uv 0.13.7, pydantic 2.14.3, pydantic-settings 2.16.2, PyYAML 6.0.3, keyring 25.7.0, streamlit 1.66.1 and 1.67.0, nicegui 3.18.0 and 4.0.0, pyarrow 26.0.1, lightgbm 4.7.0, scikit-learn 1.9.1, duckdb 2.0.0, pytest 9.2.0 | registry | 2026-11-07 |
| S5 | Streamlit docs and release notes (`st.data_editor`, fragments, `AppTest`, release notes 1.64 to 1.67) `https://docs.streamlit.io` | official | 2026-11-07 |
| S6 | NiceGUI deployment docs and v4.0.0 release notes `https://nicegui.io`, `https://github.com/zauberzeug/nicegui` | official | 2026-11-07 |
| S7 | Microsoft Task Scheduler schema, settings and trigger reference `https://learn.microsoft.com/en-us/windows/win32/taskschd/` (settings, EventTrigger, logon types, security contexts) | official | 2026-11-07 |
| S8 | Microsoft `CREDENTIALW` structure (persistence, 2,560-byte blob limit) `https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw`; Modern Standby wake sources `https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/modern-standby-wake-sources` | official | 2026-11-07 |
| S9 | systemd timer `Persistent=` `https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html`; APScheduler user guide | official | 2026-11-07 |
| S10 | Local experiments (scratch, not in the repo): storage benchmarks, mode=ro matrix, config and redaction tests, AppTest runs, scheduler decision tests, red-team scripts, final schema tests (Appendix A) | Observed | 2026-11-07 |

## Appendix A — Final schema sketch (tested, 27 of 27 checks pass)

`scanner.sqlite`, written only by the batch process. Every connection sets `PRAGMA journal_mode=WAL` (once), `foreign_keys=ON`, `recursive_triggers=ON` and a busy timeout. This is a research sketch, not application code.

```sql
-- R05 final schema sketch (moderator, 2026-11-07). scanner.sqlite: written ONLY by the batch process.
-- Every connection: PRAGMA journal_mode=WAL (once); foreign_keys=ON; recursive_triggers=ON; busy_timeout set.
-- Instants: fixed-width UTC 'YYYY-MM-DDTHH:MM:SSZ'. Session dates: ICT calendar date 'YYYY-MM-DD'.

CREATE TABLE schema_migration(
  version INTEGER PRIMARY KEY, sha256 TEXT NOT NULL,
  applied_at TEXT NOT NULL CHECK(applied_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z'));

CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);   -- data_mode = 'fixture' | 'real', immutable
CREATE TRIGGER meta_no_update BEFORE UPDATE ON meta BEGIN SELECT RAISE(ABORT,'meta immutable'); END;
CREATE TRIGGER meta_no_delete BEFORE DELETE ON meta BEGIN SELECT RAISE(ABORT,'meta immutable'); END;
CREATE TRIGGER meta_no_replace BEFORE INSERT ON meta WHEN EXISTS(SELECT 1 FROM meta WHERE key=NEW.key)
  BEGIN SELECT RAISE(ABORT,'meta key exists'); END;

-- Append-only log of what the provider served and when we first saw that content.
CREATE TABLE fin_obs(
  obs_id INTEGER PRIMARY KEY AUTOINCREMENT,
  security_id INTEGER NOT NULL,
  statement TEXT NOT NULL, period_end TEXT NOT NULL, period_type TEXT NOT NULL, basis TEXT NOT NULL,
  metric TEXT NOT NULL, source TEXT NOT NULL,
  value REAL, unit TEXT NOT NULL,
  published_at TEXT CHECK(published_at IS NULL OR published_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z'),
  first_observed_at TEXT NOT NULL CHECK(first_observed_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z'),
  known_from TEXT NOT NULL CHECK(known_from GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z'),
  known_from_basis TEXT NOT NULL CHECK(known_from_basis IN ('published','first_observed','assumed_lag')),
  fetch_id INTEGER NOT NULL,
  content_hash TEXT NOT NULL);
CREATE INDEX ix_fin_key ON fin_obs(security_id,statement,period_end,period_type,basis,metric,source,obs_id);
CREATE INDEX ix_fin_asof ON fin_obs(security_id,metric,period_end,known_from);
CREATE TRIGGER fin_no_update BEFORE UPDATE ON fin_obs BEGIN SELECT RAISE(ABORT,'fin_obs is append-only'); END;
CREATE TRIGGER fin_no_delete BEFORE DELETE ON fin_obs BEGIN SELECT RAISE(ABORT,'fin_obs is append-only'); END;
CREATE TRIGGER fin_no_replace BEFORE INSERT ON fin_obs WHEN NEW.obs_id IS NOT NULL AND EXISTS(SELECT 1 FROM fin_obs WHERE obs_id=NEW.obs_id)
  BEGIN SELECT RAISE(ABORT,'fin_obs id exists'); END;
-- point-in-time safety: only rows whose known_from is a published or first-observed instant
CREATE VIEW fin_obs_pit AS
  SELECT *, (known_from_basis IN ('published','first_observed')) AS pit_safe FROM fin_obs;

CREATE TABLE model_registry(
  model_id TEXT PRIMARY KEY, sha256 TEXT NOT NULL UNIQUE, card_json TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK(created_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z'));
CREATE TRIGGER mr_no_update BEFORE UPDATE ON model_registry BEGIN SELECT RAISE(ABORT,'model_registry immutable'); END;
CREATE TRIGGER mr_no_delete BEFORE DELETE ON model_registry BEGIN SELECT RAISE(ABORT,'model_registry immutable'); END;
CREATE TRIGGER mr_no_replace BEFORE INSERT ON model_registry WHEN EXISTS(SELECT 1 FROM model_registry WHERE model_id=NEW.model_id OR sha256=NEW.sha256)
  BEGIN SELECT RAISE(ABORT,'model id or sha exists'); END;

CREATE TABLE analysis_run(
  run_id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL CHECK(kind IN ('ingest','scan','train','export')),
  session_date TEXT NOT NULL CHECK(session_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
  trigger TEXT NOT NULL CHECK(trigger IN ('scheduled','catch-up','manual')),
  status TEXT NOT NULL CHECK(status IN ('running','completed','partial','waiting_data','failed','blocked','abandoned')),
  attempt INTEGER NOT NULL DEFAULT 1,
  supersedes_run_id INTEGER REFERENCES analysis_run(run_id),
  scheduled_for TEXT, started_at TEXT NOT NULL, heartbeat_at TEXT, finished_at TEXT,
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
  session_date TEXT NOT NULL CHECK(session_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
  horizon_sessions INTEGER NOT NULL, target TEXT NOT NULL, prediction REAL NOT NULL,
  created_at TEXT NOT NULL CHECK(created_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z'),
  UNIQUE(model_id,security_id,session_date,horizon_sessions,target));
CREATE TRIGGER fc_no_update BEFORE UPDATE ON forecast BEGIN SELECT RAISE(ABORT,'forecast immutable'); END;
CREATE TRIGGER fc_no_delete BEFORE DELETE ON forecast BEGIN SELECT RAISE(ABORT,'forecast immutable'); END;
CREATE TRIGGER fc_no_replace BEFORE INSERT ON forecast WHEN EXISTS(
  SELECT 1 FROM forecast WHERE (model_id=NEW.model_id AND security_id=NEW.security_id AND session_date=NEW.session_date
    AND horizon_sessions=NEW.horizon_sessions AND target=NEW.target) OR forecast_id=NEW.forecast_id)
  BEGIN SELECT RAISE(ABORT,'forecast exists'); END;

CREATE TABLE exchange_session(
  exchange TEXT NOT NULL, session_date TEXT NOT NULL CHECK(session_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
  state TEXT NOT NULL CHECK(state IN ('open','closed','half_day','unconfirmed')),
  source TEXT NOT NULL CHECK(source IN ('rule_weekend','official_notice','observed_bars','observed_no_bars','manual')),
  note TEXT, PRIMARY KEY(exchange,session_date)) WITHOUT ROWID;
CREATE TABLE calendar_coverage(exchange TEXT PRIMARY KEY, coverage_to TEXT NOT NULL, source TEXT NOT NULL, verified_at TEXT NOT NULL);

CREATE TABLE alert_event(
  event_id INTEGER PRIMARY KEY AUTOINCREMENT, event_key TEXT NOT NULL UNIQUE,
  run_id INTEGER NOT NULL REFERENCES analysis_run(run_id), severity TEXT NOT NULL, context TEXT NOT NULL,
  plan_id INTEGER, late INTEGER NOT NULL DEFAULT 0, synthetic INTEGER NOT NULL DEFAULT 0, payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL CHECK(created_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z'));
CREATE TRIGGER ae_no_update BEFORE UPDATE ON alert_event BEGIN SELECT RAISE(ABORT,'alert_event immutable'); END;
CREATE TRIGGER ae_no_delete BEFORE DELETE ON alert_event BEGIN SELECT RAISE(ABORT,'alert_event immutable'); END;
CREATE TRIGGER ae_no_replace BEFORE INSERT ON alert_event WHEN EXISTS(SELECT 1 FROM alert_event WHERE event_key=NEW.event_key OR event_id=NEW.event_id)
  BEGIN SELECT RAISE(ABORT,'alert_event exists'); END;
CREATE TABLE alert_delivery(
  event_key TEXT NOT NULL REFERENCES alert_event(event_key), channel TEXT NOT NULL, attempt INTEGER NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('sent','failed','abandoned')), at TEXT NOT NULL, failure_code TEXT,
  PRIMARY KEY(event_key,channel,attempt)) WITHOUT ROWID;
CREATE TRIGGER ad_no_update BEFORE UPDATE ON alert_delivery BEGIN SELECT RAISE(ABORT,'alert_delivery append-only'); END;
CREATE TRIGGER ad_no_delete BEFORE DELETE ON alert_delivery BEGIN SELECT RAISE(ABORT,'alert_delivery append-only'); END;

-- app_state.sqlite (written ONLY by the UI process through one commands module)
-- CREATE TABLE alert_ack(event_key TEXT PRIMARY KEY, acked_at TEXT NOT NULL);
-- CREATE TABLE journal_draft(page TEXT PRIMARY KEY, body TEXT NOT NULL, updated_at TEXT NOT NULL);
-- CREATE TABLE journal_note(note_id INTEGER PRIMARY KEY, session_date TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL);
-- CREATE TABLE watchlist(ticker TEXT PRIMARY KEY, tags TEXT, note TEXT, created_at TEXT NOT NULL);
-- CREATE TABLE holding_lot(lot_id INTEGER PRIMARY KEY, ticker TEXT NOT NULL, acquired_on TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0), cost_vnd REAL, source TEXT NOT NULL);
```
