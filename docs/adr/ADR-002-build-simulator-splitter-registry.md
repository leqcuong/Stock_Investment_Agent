# ADR-002 — Build the execution simulator, the purged splitter and the model registry in-house; adopt only LightGBM and scikit-learn

- **Status:** Accepted by the owner 2026-12-13 (proposed 2026-11-07, Tech Lead synthesis of R04). Not a G2 decision: no framework is adopted as the core.
- **Deciders:** project owner; research input from `research/findings/R04_findings.md`

## Context

Handoff §6 proposes a custom Python application. R04 tested whether adopting a framework would save work or fit the Vietnam rules better.
Facts that decide it (registry facts re-checked 2026-11-07; class and line citations are sub-agent source reads, see R04 §6):

- **Qlib** (MIT) has no Python 3.13 artifact: PyPI 0.9.7 (2025-08-15) ships wheels for cp38–cp312 only and no sdist. Its simulator has one global lot size, no lots per purchase, a one-step cash delay instead of T+2, no entry-price interval, and no stop/target ordering on daily bars. Its purge is a single calendar cut and its recorder is not write-once.
- **Mainstream engines** either fill at the signal bar's close (vectorbt default, zipline), reject missing bars and trade one asset (backtesting.py), or have no settlement or limit concept. Licences constrain sharing: AGPL (backtesting.py), GPL (backtrader), Commons Clause (vectorbt, PyBroker), non-commercial (RQAlpha), paid (mlfinlab, vectorbt PRO).
- **No library** gives whole-decision-date walk-forward with purging by actual label end dates on a ticker-stacked panel (scikit-learn `gap` and skfolio purge by row count).
- **`vn-backtest`** (MIT, 5 months old, one author) is the only project with native Vietnamese rules. Its correctness is unverified.
- The project's environment is Python 3.13.1, pandas 3.1.1, numpy 2.5.4 on Windows, CPU only.

## Decision

1. **Adopt as runtime dependencies only:** LightGBM (regression first; `lambdarank`/`rank_xendcg` only as a later experiment, with per-date integer grades and `group` sizes), scikit-learn (metrics and utilities, not splitters), pandas, numpy.
2. **Write in-house, in the layout of handoff §6:**
   - `models/splits.py` — date-grouped, purged walk-forward splitter. Inputs per row: `decision_date`, `label_end_date`. Test blocks are whole dates; training rows must satisfy `label_end_date < first test date`; the final holdout is excluded from every fold; embargo only where later data are used. It **fails loudly** on `max(label_end[train]) >= min(decision_date[test])` (A08).
   - `sim/` — execution simulator on daily bars: lots with settle sessions, sellable quantity, unsettled proceeds, price-band and lock handling, next-open entry only inside a saved interval, same-bar stop/target marked indeterminate unless a documented conservative order is configured, pending exits retained at the horizon, sequential cash reservation (A10, A12, A13, A14, A24).
   - `models/registry` — a SQLite table with write-once rows plus hashed model files; no MLflow (A20, A26).
   - `features/` — about 100 lines of pandas computed **per ticker**; TA-Lib is allowed only as a dev-time oracle in tests (RSI, ATR, MACD, EMA), never a runtime dependency.
3. **Settlement and sellability rules are date-versioned** (see "Rules the simulator must encode"). A backtest that starts in 2020 crosses the 2022-08-29 change.
4. **Reference, not dependency:** read `vn-backtest` (`TradingRulesManager`, `Broker.settlement_queue`) for rule dates and test cases; cross-check the in-house lot and settlement behaviour against it on synthetic cases. Do not vendor it unless an independent audit succeeds (the runner-up in R04).
5. **Not adopted:** Qlib (any part at runtime), vectorbt, backtrader, zipline-reloaded, bt, backtesting.py, NautilusTrader, mlfinlab, pandas-ta (original), MLflow.
6. **Test first.** The first simulator tests are A10 (old settled lot plus new unsettled lot), A13 (gap outside the entry interval), A14 (stop and target in one bar), plus a look-ahead self-test that recomputes features on data truncated at later dates and requires identical values.

## Rules the simulator must encode (settlement timing)

Verified 2026-11-07 against the issuer's own announcement (VSD news item "Cập nhật ngày 19/08/2022", `vsd.vn/vi/ad/152750`, redirected to `vsdc.vn`), which matches a press article (VnEconomy, 2022-08-19) and the HSC notice (2022-08-23) word for word on the decision numbers, effective date and times. The pages that should hold the decision text itself (`vsd.vn/vi/led/1507` and `/1509`) returned an empty shell, so the regulation text was **not** read. Documented at announcement level, not at regulation-text level. Add to R03 when it is next updated.

| Trade date `T` | Shares bought on `T` can be sold from | Cash from a sale is credited |
| --- | --- | --- |
| Before 2022-08-25 (rule of VSD Decision 211/QĐ-VSD, 2015-12-18) | the `T+3` session | after settlement completes 15:30–16:00 on `T+2`, so usable from `T+3` (inferred from the old settlement time) |
| From 2022-08-25 (settlement date 2022-08-29 or later; VSD Decisions 109 and 110/QĐ-VSD, signed 2022-08-19, effective 2022-08-29) | the **afternoon session of `T+2`** (credit before 13:00 on `T+2`) | before 13:00 on `T+2`; use for a purchase in the `T+2` afternoon is inferred, not stated |

Daily-bar consequence: with a daily bar there is no 13:00 fill, so under the new rule the safe earliest exit is the **`T+2` close (ATC)**; the `T+2` open is not allowed. A configurable conservative convention may also wait for the `T+3` open. Before 2022-08-25 the earliest exit is the `T+3` open. Broker "ứng trước tiền bán" (advance) is a broker product, not an exchange rule; do not assume it unless modelled explicitly. Whether Circular 145/2026/TT-BTC (effective 2026-11-16) changes any of this is unverified.

## Consequences

- **Gains:** correctness for the Vietnam rules is under our control and tested first; no Python 3.13 or licence blockers; the splitter and registry meet A08, A20 and A26 by construction; the dependency list stays small.
- **Costs and risks:**
  - We own the simulator's bugs. The 300–600 line estimate is **inferred, not measured**; the first real measure is P4.
  - **Data limit that no simulator removes:** prices are provider-adjusted with no raw price or adjustment factor, so share counts and lot arithmetic across splits cannot be reconstructed. Research simulation is labelled a **proxy**; the live path uses the user's real prices and holdings.
  - Thin stocks have no row on days without trades; the simulator must carry an explicit no-trade state, and a missing exit price is never a zero return or a dropped loser (§9.3).
- **Revisit when:** Qlib publishes cp313 wheels and a per-board, per-day limit and lot-level position API; or `vn-backtest` is independently audited and exposes an interval-entry and take-profit hook (then the runner-up, vendoring it, becomes attractive); or a prototype of A10, A13 and A14 in a framework takes fewer than about 100 lines.
- **Supersedes:** nothing. **Complements:** ADR-001 (data source).
