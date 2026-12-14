# SPEC — Buy plans, holdings tracking and sell-point alerts (Phase 1, end-of-day, manual execution)

- **Status:** Draft 2026-12-13. Owner answers recorded in §2. No code written.
- **Builds on:** ADR-001 to ADR-011, [SYNTHESIS](../synthesis/SYNTHESIS.md), handoff §10 (states, delivery), §11 (risk), §12 (screens), §13 (work packages).
- **Nature:** analysis and alerts only. Orders are placed by the owner at the broker by hand. Nothing here is a recommendation or a promise of a turning point.

## 1. Scope and assumptions

1. One user, long-only cash account, no new borrowing, orders placed manually.
2. End-of-day cadence on a Windows laptop; the scheduled task is a nudge and nothing runs while logged off (ADR-005).
3. Fills are typed or imported by the owner; there is no broker API.
4. Account equity is **not yet supplied**. Until it is, personalised quantities are not issued (handoff §2, A16): only plan ratios and a labelled `hypothetical(E_ref)` size on the grid VND 100m / 500m / 2bn.
5. Alert delivery starts with the local inbox and daily digest. No external channel is configured.

## 2. Owner decisions recorded 2026-12-13

| # | Question | Answer | Effect |
|---|---|---|---|
| 1 | Equity range | Not sure | Assumption 4 above; sizing stays hypothetical until supplied |
| 2 | ADR-001/002/003 | Accepted | ADR-002 and ADR-003 marked Accepted; G1 cleared (vnstock primary) |
| 3 | Target and trailing rules | Ship defaults flagged experimental | See §4.3 |
| 4 | Alert channel | "yes", no channel named | Inbox and digest only; channel stays open |
| 5 | Backup and logged-off | "yes", no destination named | Logged-off limitation accepted; **backup destination still needed before S5** |

## 3. Workflows

**A. Buy.** The scan produces a saved plan: next-session ATO entry band (HOSE), stop (invalidation), time exit at the open of session t+11, expiry, and the sizing result with its binding constraint. Open above the band: `SKIP_GAP_UP`, no chasing. The owner records "bought N at P on D"; that creates a lot linked to the plan and journals any deviation. A candidate is shown as "for review" with its counter-arguments, never as advice or a probability.

**B. Track.** Ledger of lots (quantity, cost including fees, acquisition date, sellable quantity per ADR-009 settlement). A daily monitor stores mark, net P&L (fees and tax in the ledger only), distance to stop, days held, R-multiple. Stale or missing bars give `INSUFFICIENT_DATA`.

**C. Sell alerts (end-of-day).** See §4.

**D. Journal.** Plan, fill, deviation, outcome, notes; saved before the outcome is known.

## 4. Sell-alert rules

### 4.1 Triggers

| Condition (evaluated on the close) | State | Severity |
|---|---|---|
| Close at or below the plan stop | `INVALIDATED` | HIGH |
| Trailing stop breached | `EXIT_REVIEW` | HIGH |
| Target or profit condition reached | `TAKE_PROFIT_REVIEW` | HIGH |
| Time exit due (alert on the t+10 close, executes at the t+11 open) | `EXIT_REVIEW` | HIGH |
| Stale data, missing bars or suspension | `INSUFFICIENT_DATA` | MEDIUM |
| Name locked at the floor | label "no fill expected" | added to the above |

### 4.2 Invariants

- A HIGH holding alert is never suppressed because sellable quantity is zero (handoff §10.1).
- Events are created inside the analysis transaction, keyed `kind|security|context|from>to|session_date|v<vintage>`, never by clock time (ADR-011).
- A gap through a stop is assumed to fill at the next open, one tick adverse (ADR-009).
- Catch-up runs are labelled LATE; `delivered_at` is the transport acknowledgement time only.
- A synthetic alert is never delivered externally (database trigger).

### 4.3 Experimental parameters (editable, flagged `EXPERIMENTAL`, not validated by any research track)

Initial stop from the plan; trailing stop = max(stop, highest close since entry − N × ATR14) once profit ≥ 1R; target at a multiple of R. N and the multiples are config values to be tested in the ADR-009 simulator before the label is removed. Until then the digest states "experimental rule".

## 5. Delivery slices

| Slice | Delivers | Exit evidence |
|---|---|---|
| S0 Foundation | `pyproject`, config, DDL for the three SQLite files, labelled synthetic demo | One command runs the demo with no credentials |
| S1 Data refresh | Daily incremental update, calendar from observed bars, freshness report | Refresh reports coverage; data no longer 5 weeks stale |
| S2 Holdings and monitor | Fill import, lots, sellable quantity, monitor states | Correct states on fixtures |
| S3 Alerts | Outbox, digest, inbox, triggers of §4 | Replay gives no duplicates; empty day still yields a digest |
| S4 Buy plans | Plan lifecycle, sizing (ADR-010), fill recording | Plan expires or fills correctly |
| S5 UI and scheduler | Overview, Holdings, Journal screens; scheduled run and catch-up; backup | Restore drill; laptop-asleep test |
| S6 Paper pilot | 8–12 weeks of paper alerts and outcomes | Pilot report; no profitability claim |

S2 and S3 precede S4: sell protection before new buy ideas.

## 6. Files

| File | Change |
|---|---|
| `pyproject.toml`, `configs/example.yaml` | New |
| `src/ai_stock_scanner/` (`config`, `storage`, `providers`, `market/rules`, `policy`, `risk`, `alerts`, `ui`, `cli`) | New, per handoff §6 |
| `scripts/scan/rs20_scan.py` | Untouched until a later slice; then tick and entry helpers move to `market/rules.py` and the script imports them. Its tests must stay green. |
| `scripts/backfill/backfill.py`, `scripts/scan/qlib_pipeline.py` | Unchanged |
| `tests/` | New tests per slice (§7) |
| `docs/` | Handoff edits of SYNTHESIS §5 applied before S0 |

## 7. Tests (written before the code, synthetic fixtures)

- Alert replay creates no duplicate; a crash between send and acknowledgement gives at most one labelled re-send.
- An empty scan still produces a digest (A25); a catch-up run is labelled LATE (A27); retries stop at the cap (A22).
- Sizing without account state returns only `INVALID_PLAN` and ratios (A16).
- A HIGH alert is created when sellable quantity is 0.
- A synthetic alert cannot reach an external channel.
- Tick, lot and band rounding on raw prices; gap through a stop fills at the open.
- Look-ahead self-test: no feature uses data after the decision time.

## 8. Risks and open items

- The buy signal is weak (Rank IC about 0.07; sealed-holdout excess +0.67%, t = 1.5, gross of costs, not point-in-time). Show that wherever a candidate appears.
- Prices are adjusted-only; settlement, sale tax and corporate-action handling carry unknowns (SYNTHESIS §7). P&L is an estimate.
- End-of-day alerts cannot protect against an intraday crash or a floor lock.
- Still open: equity, alert channel, backup destination, `vnstock status` check, corporate-action crawl permission.

## 9. Implementation notes (kept current as slices land)

### S0 and S1 (committed)
Foundation, settings, SQLite schema, demo; data refresh with a blocked-run path. Live refresh is blocked while the installed vnstock 5.2.1 is rejected by the licence server (owner decision pending: upgrade to generation 6, register, or another source).

### S5b local screens (delivered)
Command: `ai-scanner ui [--port 8765] [--open]`. Modules: `ui/app.py` (server, routing, actions), `ui/views.py` (HTML). Screens: Overview, Holdings, Buy plans (+ plan detail), Inbox, Journal (notes, trades, watchlist), System.

- **Deviation from ADR-005 item 6 (Streamlit), for the owner to confirm.** ADR-005 is still "Proposed". The screens are server-rendered HTML from the Python standard library (`http.server`), so there is **no new dependency** (Streamlit would pull in pandas, numpy and pyarrow), every request path is testable without a browser (the ADR's own Playwright spike was a prerequisite for `st.data_editor`), and the same functions the CLI uses feed the screens, so swapping the front end later loses nothing. Cost: plainer forms, no live widgets. Revisit if a richer UI is wanted.
- **Request security.** Bound to 127.0.0.1 only; the Host header must be `127.0.0.1:<port>` or `localhost:<port>` (DNS-rebinding); every POST needs a per-process random token (CSRF) and a same-origin `Origin` if one is sent; bodies over 64 KB are refused; `_next` is whitelisted (no open redirect); no cookies, no external loads, CSP `default-src 'none'`, no framing, no caching; unexpected errors show only a generic page (the class name goes to the terminal); every dynamic value is HTML-escaped including quotes. No authentication: single user, single computer.
- **One writer.** Actions call `holdings/commands.py` (the single writer of app_state.sqlite) and the backup service; the screens hold no rules. New commands: `add_journal_note`, `watchlist_add/remove`, `known_symbols`; `plans/store.load_plan_status` is shared with the CLI.
- **Not on screen:** live restore (destructive, CLI only), running the baseline scan, building plans (`buy scan` stays a command), refreshing prices, editing sizing or account settings (YAML file).
- **Not built:** charts, an equity curve (no equity history), the weekly review page, per-position journal threads, any login.
- **Not verified visually:** layout was checked through rendered HTML and HTTP behaviour, not in a browser. Open `ai-scanner ui --open` and tell me what looks wrong.

### S5a backup, restore and scheduler (delivered)
Commands: `ai-scanner backup now|status|verify|drill|restore [--apply]`, `schedule xml|status`, `run --auto`. Modules: `backup/service.py`, `scheduling.py`; scanner migration 4 (`restore_epoch`).

- **Backup** (ADR-004 item 8). SQLite's online backup API copies `app_state.sqlite` and `scanner.sqlite` (WAL contents included; the re-downloadable price cache is excluded) into `<UTC stamp>.partial`, each copy is checked (`integrity_check`, `foreign_key_check`), converted to a single file, hashed (SHA-256), row-counted, a manifest is written, and only then the folder is renamed. A folder without a manifest, or still `.partial`, is never listed or trusted. The newest `keep` (14) are kept; a run inside `min_interval_minutes` (60) does not copy again unless forced. Failures return `failed` with a short class and message and leave no partial folder; they never fail the run.
- **Destination.** The owner said yes to backup but named no destination: default `data/backups` (same drive) with the digest and status saying plainly that this does not protect against disk loss. Set `backup.dir`.
- **Restore drill** verifies a backup (hashes, integrity, manifest row counts), then opens and migrates it in a scratch folder; the result is stored and the digest keeps saying "a restore drill has not been run" until one passes. **Live restore** (`--apply`) re-verifies, refuses while a run is active, moves the current files to `data/pre-restore-<stamp>/` (never deletes), restores, migrates, and writes a `restore_epoch` row. Alert events older than the latest epoch are not offered to any non-inbox channel (R11 `restore_epoch`; today the inbox is the only channel, so the rule is in place but dormant).
- **Scheduler** (ADR-005 item 3). `schedule xml` prints one task with three triggers (daily 15:40 local, logon, resume from sleep via Power-Troubleshooter event 1), `InteractiveToken`, `LeastPrivilege`, `StartWhenAvailable`, `IgnoreNew`, one-hour limit; no password is stored and no elevated rights are requested. The owner registers it; `schedule status` only queries. A non-UTC+7 machine clock is warned about.
- **`run --auto`** = best-effort refresh if prices are behind (a blocked or crashing refresh is reported and ignored; the run still happens and is honestly `partial`), then the run, then the backup. Trigger is `catch-up` when the next open has passed, else `scheduled`.
- **Untested on the real laptop (ADR-005 P6):** `StartWhenAvailable` for the daily trigger, the resume trigger under Modern Standby, and running from a task context. Nothing was registered by the tool.
- **Digest footer** now reports the real backup state (none / ok / stale, same-drive caveat, drill status).
- **Not built:** weekly integrity re-check of older copies on a schedule (`backup verify` does it on demand), external-channel circuit breaker.

### S4 buy plans, sizing and fills (delivered)
Commands: `ai-scanner buy scan|list|show|cancel|skip`, `trade add --plan`. Modules: `plans/` (entry, sizing_inputs, build, store, report) and `sizing/engine.py`.

- **Candidate source.** The RS20 ranking still runs in the vnstock environment (ADR-005) and writes `data/scans/rs20_sma20_<signal session>.csv`; the app reads it. The frozen rule (percentile >= 90, `trend_ok`, best score first, ties by symbol, top 5) is applied in `plans/entry.py`. The entry band is parity-tested against the real functions in `scripts/scan/rs20_scan.py` (extracted by AST, so pandas is not needed).
- **Stale input is never saved.** A scan whose date is not the latest expected session, or local prices that are not FRESH, gives a labelled `STALE_INPUT` preview and no rows.
- **Storage.** `entry_plan` (scanner.sqlite) is immutable; identical inputs create nothing, changed inputs (a new equity, new data) create revision `rN+1` and keep the old row. The owner's outcomes (`plan_outcome`: CANCELLED / SKIPPED_GAP_UP / SKIPPED_OTHER) and fill links (`trade_plan_link`, with deviations) live in app_state.sqlite, so each file keeps one writer. Status is derived: FILLED > owner outcome > SUPERSEDED > EXPIRED (entry session over) > ENTRY_SETUP. Voiding a linked trade reopens the plan.
- **Sizing** is the R10 reference implementation (`sizing_ref.py`, R10 4.1), vendored without change in behaviour; a parity test runs both on 300 random inputs whenever the research file is present. Unknown inputs give CANNOT_ASSESS (never zero); a known zero decides; `hypothetical(E_ref)` examples on 100m / 500m / 2bn are always labelled as not the owner's size. Plans in one list reserve cash and risk in rank order (A24). Shock `max(3 limit-down days, 3 x sigma_eff x sqrt(10))` with `sigma_eff = max(sigma20, 2 x VNINDEX sigma20)`; gap allowance 2.5%.
- **Default stop (EXPERIMENTAL, new in S4).** Entry cap minus clip(2 x ATR14%, 3%, 12%), ticked down. The baseline scan has no stop (R06) and R10 treats 2 x ATR clipped 3-12% as its design assumption. After a fill the owner can replace it with `plan`; `trade add --plan` seeds `holding_plan` from it unless the fill is at or below it.
- **Assumptions to confirm:** (1) fee 0.15% each way and sale tax 0.1% are R10's placeholders, flagged on every plan (the TCBS tariff in R03 is 0.03% total, not yet entered); (2) the drawdown multiplier is fixed at 1 (no equity history); (3) `account.cash_vnd` is settled cash and unsettled proceeds are ignored (this can only lower the size); (4) no pending broker orders (day orders do not carry over); (5) theme = vendor ICB level-2 code; (6) price basis is `RAW_ESTIMATED` (the latest adjusted bar approximates the raw close); (7) vendor volume is not known to be matched volume, so volume-limited sizes are PROVISIONAL; (8) a missing `account.as_of` counts as stale; (9) price age is measured to the signal session, because a stale scan is flagged separately.
- **Digest.** Section 2 now lists open setups. Setups raise no alert events (digest only, the default of the open product choice). A new plan changes the run fingerprint, so it starts a new vintage instead of being swallowed as a replay.
- **Not built:** running the scan from the app, discovery beyond the baseline, alerts for setups, the drawdown brake, a broker-order reservation (a saved plan is never a reservation), corporate-action handling.

### S3 alerts, digest and inbox (delivered)
Commands: `ai-scanner run`, `digest`, `inbox [ack]`. Design follows ADR-011 and R11 §4.2/4.4/4.5/4.6.

- Events are created inside the run's single transaction (state rows, events, digest, final run status); a crash rolls everything back and the run is marked `failed` (class name only). Delivery is a separate step: a write-ahead `started` row, then `sent`/`failed`/`abandoned`; retries use not-before times (+5 min, +30 min, +2 h, +6 h) and stop at 5 attempts; HIGH is sent first; a synthetic event is never offered to a non-inbox channel and the database refuses it anyway.
- **Vintage** = a counter per session that increases whenever the run's inputs change (new bars, a new trade, an edited plan, a broker snapshot). Identical inputs are a replay and create nothing (A03). This is stricter than R11's "data vintage only" because the owner's own edits can flip a state back and forth inside one session, and each qualifying flip must still alert.
- **CLOSED** state rows mark positions that no longer exist, so a re-bought name is compared with nothing, not with an old alarm.
- **LATE** = the next session's 09:00 ICT has passed; stored as `on_time=0`, `late_by_s`, `late=1`, and stated in the digest (A27).
- Only `VNSTOCK_AUTH_REQUIRED` is pushed as an operational event (once per session and vintage); other conditions are digest footer lines.
- Not built: external channels and their circuit breaker, the new-setup cap (needs discovery, S4), `restore_epoch`, the scheduler (S5), digest file export.
- Product choices still open: whether a withdrawn alerted setup (`ENTRY_SETUP -> WAIT`) sends an INFO event (default: digest only); whether a long-running unresolved HIGH should be re-announced daily (default: digest only).

### S2 holdings and monitor (delivered)
Commands: `ai-scanner trade add|void|import|list`, `plan`, `broker`, `holdings`. Records live in `app_state.sqlite` (append-only: a mistake is voided, a plan is superseded). The monitor reads only and writes nothing; S3 persists transitions as alert events.

Assumptions to confirm or change:
1. **FIFO**: a sell consumes the oldest lots first. Brokers may differ; the broker snapshot is the check.
2. **First sellable open = third session after the trade session** (R09 R-SET-1; verified against the research's worked example). Sellable at the next open is `min(ledger, broker)` when a fresh broker snapshot exists; a snapshot older than your last trade or more than 5 sessions old is not used.
3. **Fees and tax are only what you enter.** A missing value is treated as 0 and flagged, so P&L is shown as gross. No tax rate is hard-coded because the primary legal text is not yet verified (SYNTHESIS §7).
4. **Corporate actions on holdings (bonus shares, splits, rights) are not modelled.** A quantity mismatch with the broker snapshot raises `RECONCILIATION_GAP`.
5. **Marks use the newest vendor bar** (adjusted-only, thousand VND, unverified against raw). The latest bar equals the raw close at retrieval, but this stays an estimate.
6. **New state `HOLD`** (a held position with no trigger) is added to the handoff 10.1 words; to be merged into the handoff with the other proposed edits.
7. **Time exit:** the exit executes at the open of the Nth session after the entry session (N = 10, plan-overridable); the alert state appears on the close of the session before. Counting uses the observed-bars calendar; days beyond its coverage are flagged `SESSION_DATES_UNCONFIRMED`.
8. **EXPERIMENTAL rules** (trailing stop = highest close since entry minus 3 x ATR14 once the high is at least entry + 1R; target = entry + 2R when the plan names none) are configurable under `sell_rules` and listed as fired in every report.
9. One position per name (ADR-009 R-POS-1); a stop at or above the average cost is refused when saving a plan.
