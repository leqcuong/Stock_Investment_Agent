# ADR-006 — Versioned, source-linked market-rule tables with explicit verification status and coverage boundaries

- **Status:** Proposed 2026-12-13 (Tech Lead synthesis of R03; amended by R04/R09 on settlement). Awaiting owner acceptance.
- **Related:** [R03](../../research/findings/R03_findings.md), [ADR-002](ADR-002-build-simulator-splitter-registry.md) (settlement table), [ADR-009](ADR-009-eod-execution-simulation.md), [synthesis](../synthesis/SYNTHESIS.md) C9, C10.

## Context

Neither `exchange_calendars` nor `pandas_market_calendars` has a Vietnam calendar (R03). R03 **verified only 2026 settlement closures** (14 weekday closures from VSDC notices; six T+2 examples reconcile). Session, band, tick and lot values are SSI/broker summaries, not primary rules. TCBS's published trading fee (0.03%, including the exchange charge) is sourced; the **sale tax (0.1%) is unverified**; Circular 145/2026/TT-BTC took effect 2026-11-16 and has not been re-read. Data starts in 2020, so most of any backtest lies outside verified rule coverage.

## Decision

1. **Rules are rows, not code.** Each reference row carries `valid_from`, `valid_to`, `known_at`, `source_id`, a layer (legal / exchange / broker / model) and a `verification_status` (`primary_verified`, `announcement_level`, `broker_documented`, `assumed`, `pending`). **A `pending` row is rejected from a runnable configuration** (R03 L80).
2. **Settlement and sellability are date-versioned** (ADR-002): before 2022-08-25 first sale from the T+3 session; from 2022-08-25 trade date (settlement date 2022-08-29) the afternoon of T+2. On a daily bar the earliest safe exit is the **T+2 close**, never the T+2 open. The status of this rule is `announcement_level` until VSD Decisions 109 and 110/QĐ-VSD primary text is read.
3. **Calendar:** weekends by rule; historical sessions from **observed benchmark bars** (ADR-004 tri-state); settlement exception dates only where a notice exists (2026 today). Missing provider bars are *missing data* until a closure notice or the benchmark shows otherwise.
4. **Backtest claims are limited to intervals with verified rule coverage;** anything else is labelled "unverified rules" in the output and the model card.
5. **Fees:** investor-paid fee and exchange charge are one line where the broker's fee already includes it (no double counting); sale tax is a configurable assumption flagged `assumed` until verified; the user's actual commission and pre-2023 history are unknown and asked for at setup, not guessed.
6. **Tick, lot and band tables are applied to raw prices only** (ADR-003).

## Consequences

- A09 (holiday settlement) and A15 (corporate-action formulas) stay **partly covered** until primary rule text, official corporate-action formulas and rounding, and exchange trading calendars are collected (R03's five evidence gaps).
- The Circular 145/2026 effective date has passed; its content must be revalidated before parameters are trusted.
- Unknown: HNX after-hours wording, the account-specific release time of sale cash, status effects for restricted stocks (A28).
- Runner-up: a custom `exchange_calendars` adapter over the same tables. Choose it if the calendar logic grows beyond simple arithmetic.
