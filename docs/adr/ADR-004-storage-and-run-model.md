# ADR-004 — Three single-writer SQLite files, insert-only observations, UTC instants, derived missed runs

- **Status:** Proposed 2026-12-13 (Tech Lead synthesis of R05; extended by R11). Awaiting owner acceptance.
- **Related:** [R05](../../research/findings/R05_findings.md) §4.1–4.4 and Appendix A, [ADR-011](ADR-011-alert-outbox-and-delivery.md), [synthesis](../synthesis/SYNTHESIS.md) C16, C23, C24.

## Context

The handoff says "start with SQLite". R05 tested the pattern (schema tests 27/27, red-team defects fixed). Key observed facts: SQLite's `INSERT OR REPLACE` bypasses update and delete triggers; a `+07:00` timestamp sorts after an earlier `Z` timestamp in text comparison; the bundled SQLite 3.45.3 on this machine has the WAL-reset bug fixed in 3.51.3; all 2.48M price rows were retrieved on one day, so retrieval time is not availability time.

## Decision

1. **Three SQLite files in WAL mode, each written by exactly one process:** the crawl cache (crawler), `scanner.sqlite` (the batch `run`), `app_state.sqlite` (the UI through one `commands.py`). Plain `sqlite3`, a small custom migrator, no ORM. Readers open `mode=ro`.
2. **Observations are an append-only log** with a valid-time key plus `known_from` and `known_from_basis` ∈ {`published`, `first_observed`, `assumed_lag`}; `pit_safe` is true only for the first two. A row is inserted only when its content differs from the latest row for the key. Vendor backfill is `assumed_lag` and **not point-in-time safe**.
3. **Immutability is enforced in the database:** BEFORE UPDATE/DELETE **and BEFORE INSERT** guards, `recursive_triggers=ON`, inserts written as `WHERE NOT EXISTS`. Applies to runs, forecasts, alert events, delivery attempts and the model registry.
4. **One time convention:** stored instants `YYYY-MM-DDTHH:MM:SSZ` (enforced by `CHECK … GLOB`); session dates are ICT dates in a separate column; the data-ready time is per exchange in configuration (15:30 is a placeholder, not a measured latency).
5. **Run table:** one `analysis_run` lifecycle (statuses `running, completed, partial, waiting_data, failed, blocked, abandoned`); terminal rows immutable; `completed` unique per kind, session, config hash, universe version, model and data vintage; "missed", "superseded", "incomplete" are **derived** by one shared query, because a sleeping machine writes nothing.
6. **Calendar is tri-state** (`open`, `closed`, `unconfirmed`); an unlisted weekday is unconfirmed, then resolved from observed bars (`observed_bars` / `observed_no_bars`).
7. **Parquet is an immutable hashed export for training only** (about 33× faster than SQLite on the synthetic 2.6M × 40 matrix; real bars 4.98 s vs 0.15 s).
8. **Backup:** after each run, checkpoint then `Connection.backup()` to a dated copy in a **second location** (owner's choice), integrity check on the copy weekly, a restore drill before the paper pilot, and a `restore_epoch` that suppresses delivery of events created before a restore.

## Consequences

- **P0 must** complete the DDL: R05's appendix has no tables for plans, corporate actions, trading snapshot, account snapshot or bars, and `alert_event.plan_id` has no foreign key; add R11's columns.
- **P0 must** find a SQLite build at 3.51.3 or newer (or a patched 3.44.6 / 3.50.7 line) for Python 3.13 on Windows, or record the residual risk. Unknown today.
- Two processes writing one file is refused by design (a second writer with `timeout=0` gets "database is locked").
- Past statement revisions cannot be recovered; point-in-time financial history exists only by forward capture (about 14 h per full pass at 10 s spacing, rotated).
- Handoff `mode: paper` (operation mode) stays; provenance uses per-file `meta.data_mode`.
- Runner-up: one file with schemas. Choose it only if cross-file reads prove painful; it removes the single-writer guarantee.
