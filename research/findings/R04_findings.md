# R04 Findings — Build vs Adopt: Quant Frameworks and Prior Art

**Researcher:** Claude (research agent) with four parallel read-only sub-agents (Qlib; backtest engines; validation and indicator libraries; Vietnam prior art) · **Date:** 2026-11-07 · **Effort spent:** about 1.5 h wall-clock, no application code written · **Spec:** [specs/R04_build_vs_adopt.md](../specs/R04_build_vs_adopt.md)

Evidence labels: **Documented** (a source says so), **Observed** (seen in downloaded source or a registry response), **Inferred**, **Unknown**. Each fact also carries a *verification* tag: **V** = re-checked by the lead against the registry or source after the sub-agent reported; **S** = reported by a sub-agent that read the source, not re-opened by the lead. No third-party code was executed and nothing was installed into any environment.

## 1. Recommendation (read this first)

- **Recommend:** **Option A — build custom**, using libraries only for the parts they do well: LightGBM and scikit-learn for modelling, pandas/numpy for features, and a small in-house simulator, splitter and registry. Read the open-source `vn-backtest` (MIT) for Vietnamese rule handling, but do not depend on it.
- **Runner-up:** **Option B using `vn-backtest` as the simulator core (vendored, pinned)**. Choose it instead if an independent review of its engine finds the price-limit and settlement logic correct *and* it gains history or users (it is about 5 months old, 1 star, single author). Nothing else comes close on native Vietnamese rules.
- **Confidence:** **Medium-High.** The rejection of Qlib and the mainstream engines rests on checked facts (no Python 3.13 artifact; no lot-level or interval-entry concept; default fills at the close or no multi-asset support). The in-house size estimate (300–600 lines) is **Inferred**, not measured.
- **Would flip the decision:** (1) Qlib publishes cp313 wheels *and* gains a per-board/per-day limit and lot-level position API; (2) `vn-backtest` is audited and reaches a stable interval-entry/take-profit hook; (3) a prototype of the three fit-test items (A10, A13, A14) in either takes fewer than about 100 lines.
- **Needs user decision / gate:** **None. G2 is not triggered**, because neither a framework core (C) nor a hybrid on a framework's data layer (B with Qlib) is recommended. If you prefer the runner-up (vendoring `vn-backtest`), that is a dependency decision to confirm with you, not G2.

**One-paragraph rationale.** The Vietnam-specific part of the system is the executable simulation: lot-aware T+2 sellability, entry only inside a price interval at the next open, stop and target in the same bar, locks and pending exits. Every mature framework implements these as a core assumption of *its* simulator, so adopting one means rewriting its core classes (Qlib: 3 classes and 200–300 lines for A10 alone, per the sub-agent) while inheriting its maintenance and install risk. The generic parts (indicators, LightGBM, rank metrics) are small enough to own. The splitter that the ML contract needs does not exist in any maintained library for a ticker-stacked panel, so it must be written either way.

## 2. Answers to the spec's research questions

| # | Question (short) | Answer | Status | Evidence |
| --- | --- | --- | --- | --- |
| Q1 | Licence, maintenance, Windows, Python, footprint | See §3 matrix. **Qlib 0.9.7 (2025-08-15) has no cp313 wheel and no sdist** on PyPI; zipline's `bcolz-zipline` has no cp313 Windows wheel; backtrader is unmaintained (last release 2023-04); vectorbt open edition is Apache-2.0 **with Commons Clause**; backtesting.py is **AGPL-3.0** and single-asset; backtrader GPLv3. | Observed (V for Qlib, vectorbt licence, TA-Lib/LightGBM wheels; S for the rest) | [S1][S2][S6][S7] |
| Q2 | Fit to Vietnam rules (12 requirements) | No general framework is native on R1–R3, R6, R9, R12. Best partial fits: backtrader and backtesting.py default to next-open fills; `vn-backtest` is native on limits, lots, T+2 queue, fees. **No candidate has an entry-interval concept or a no-hindsight stop/target rule (except backtesting.py's pessimistic stop-first).** Scorecard in §3. | Observed (S; vn-backtest settlement code V) | [S3][S4][S5] |
| Q3 | Fit to ML contract | Qlib `RollingGen` + `TimeAdjuster.truncate` purges by one calendar cut (`trunc_days`), not by label windows; no embargo; saved predictions are not immutable. `skfolio` purges by row count. `purgedcv` purges by real label intervals but folds are row-based. **No library gives whole-decision-date walk-forward with purge by label end date, so an in-house splitter (about 25 lines) is required.** | Observed (S) | [S2][S8][S9] |
| Q4 | Fit to app needs (daily batch + Streamlit) | Libraries (vectorbt, bt, backtesting.py, backtrader, zipline, vn-backtest) can run in a batch. Qlib, Nautilus and zipline bring heavy stacks (MongoDB for online serving, Rust/Cython 107 MB wheel, bundle ingest + calendar). | Observed (S) | [S2][S3][S4] |
| Q5 | Fit-test sketches for the top two | In §4. Top two: **A (in-house)** and **`vn-backtest`**. Qlib sketched as the spec's headline candidate. | Inferred from source reading | [S2][S5] |
| Q6 | Prior art (5–10 VN projects/products) | §4.6. 9 open-source projects, 11 products. Only 2 projects model the rules explicitly (`vn-backtest`, `vnstock_quant.backtest`, the latter tier-gated). None is mature. | Observed (S) | [S10]–[S12] |

## 3. Options compared

| Option | Free-first gate | Fit to handoff | Effort / complexity | Key risk | Verdict |
| --- | --- | --- | --- | --- | --- |
| **A. Build custom** (LightGBM, scikit-learn, pandas/numpy, in-house simulator, splitter, registry) | Pass (VND 0) | Matches §6 stack and §9 contract exactly | §13 estimate unchanged; custom code Inferred 300–600 lines simulator + about 25 splitter + about 100 indicators | Correctness bugs in own simulator; mitigated by A10/A13/A14 tests first and a cross-check against `vn-backtest` | **Recommended** |
| **B1. Hybrid with Qlib components** | Pass | Needs `.bin` conversion and a separate Python 3.12 environment | Adds conversion and environment work; saves roughly the Alpha158 definitions (re-implementable in pandas) | No cp313 artifact; `LGBModel` accepts only `mse`/`binary`; label NaN-dropping selects on future tradability (Inferred) | Reject |
| **B2. Hybrid with `vn-backtest` as simulator** | Pass (MIT) | Native on bands, ticks, lots, T+2 queue, fees; needs patches for interval entry and stop/target | Saves A10/lock/lot code; adds vendoring and an audit of about 6.8k lines | 5 months old, 1 star, pre-1.0, README written in Vietnamese; correctness unproven | **Runner-up** |
| **C. Adopt a framework core** (Qlib or vectorbt) | Pass, but Commons Clause on vectorbt | Fights the Vietnam rules | Higher than A for the part that matters | Lock-in; maintenance thin (Qlib: 5 commits since 2026-06-01, mostly security/CI) | Reject; **G2 not triggered** |
| vectorbt **PRO** (limit orders, deposits, stop ladders) | **PAID/OPTIONAL** ($25/month, $240/year or $500 lifetime; personal non-commercial) | n/a | n/a | Private repo, licence terms | Not considered |

### Candidate scorecard (12 requirements)

Codes: **N** native, **C** configurable, **X** custom extension, **I** impossible, "?" inferred/unknown. R1 per-board limits by symbol/day · R2 T+2 with lot-level sellability · R3 board lot + odd lots · R4 sale-only tax / asymmetric fees · R5 unfilled at lock · R6 entry only inside price interval at next open · R7 stop+target same bar, no hindsight · R8 no fill at signal-bar close · R9 cash reservation · R10 adjusted data, no double counting · R11 suspensions and missing bars · R12 pending exits kept at horizon.

| Candidate | R1 | R2 | R3 | R4 | R5 | R6 | R7 | R8 | R9 | R10 | R11 | R12 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qlib 0.9.7 | C | X | X | C | N | X | X | N | X | C (partial) | N | X |
| vectorbt OSS 1.2.0 | X | X | C | X | X | C | N (SL first only) | C | C | C | C? | X |
| backtrader 1.9.78 | X | X | C | X (small) | X | C | C | N | X | C | C? | X |
| zipline-reloaded 3.2.1 | X | X (heavy) | C | X | X | X | X | X (fills at close) | X | C | X (calendar) | N |
| bt 1.4.1 | X | I | X | C | X | X | I | C | X | C | C? | X |
| backtesting.py 0.6.6 | X | I | C | C | X | X | N (pessimistic) | N | I | C | **I (NaN rejected; single asset)** | C |
| NautilusTrader 1.231.0 | X (heavy) | X (heavy) | C | X (small) | X | X | X (favourable O>H>L>C) | X? | C? | C | C | C |
| **vn-backtest 0.1.4** | N | N | N | N | N | X | X (SL only) | N | C? | C? | C? | C? |
| **A: in-house** | custom | custom | custom | custom | custom | custom | custom | custom | custom | custom | custom | custom |

Qlib and engine rows are sub-agent reads of the source (S); the pyqlib wheel tags, vectorbt licence, TA-Lib/LightGBM wheels and the vn-backtest settlement queue (R2) were re-checked by the lead (V).

### Licence and install matrix

| Package | Latest (date) | Licence | Python 3.13 / Windows | Verification |
| --- | --- | --- | --- | --- |
| pyqlib | 0.9.7 (2025-08-15); `v0.9.8` git tag, **not on PyPI** | MIT | wheels cp38–cp312 only; **no cp313, no sdist**; CI matrix stops at 3.12 | **V** |
| vectorbt (OSS) | 1.2.0 (2026-10-19) | Apache-2.0 **with Commons Clause** | `>=3.11,<3.15`, pure wheel; pins `numpy>=2.4.6`, `pandas>=3.0.3,<4`, `numba>=0.66`. The lead's venv (pandas 3.1.1, numpy 2.5.4) satisfies the pins; numba on 3.13 untested | **V** (licence, venv); S (pins) |
| backtrader | 1.9.78.123 (2023-04-19) | GPLv3+ | classifiers stop at 3.7; unmaintained | S |
| zipline-reloaded | 3.2.1 (2026-10-25) | Apache-2.0 | `bcolz-zipline` has no cp313 Windows wheel; needs a compiler; `pandas<3.0` pin conflicts with the lead's pandas 3.1.1 | S |
| bt | 1.4.1 (2026-10-10) | MIT | cp311–cp314 win_amd64 wheels | S |
| backtesting.py | 0.6.6 (2026-07-22) | **AGPL-3.0** | `>=3.9`, no 3.13 classifier | S |
| NautilusTrader | 1.231.0 (2026-08-02) | LGPL-3.0+ | cp313 win wheel about 107 MB | S |
| vn-backtest | 0.1.4 (2026-07-19) | MIT | `>=3.12`; polars, numba, plotly | S |
| LightGBM | 4.7.0 (2026-07-18) | MIT | `py3-none-win_amd64` wheel | **V** |
| TA-Lib wrapper | 0.8.3 (2026-10-28) | BSD (C library licence not opened) | `cp313-win_amd64` wheel, bundles the C library | **V** (wheel tag) |
| scikit-learn | 1.9.1 (2026-09-10) | BSD-3 | `cp313-win_amd64` wheel | S |
| skfolio | 1.12.7 (2026-11-06) | BSD-3 | pure wheel | **V** (registry) |
| purgedcv | 0.1.11 (2026-10-16), first release 2026-05-16 | MIT | pure wheel | **V** (registry) |
| mlfinlab | not on PyPI | "All rights reserved", paid | n/a | S — **PAID/OPTIONAL, do not use** |
| pandas-ta (original) | 0.4.71b0 (2025-09-14), beta | MIT | `>=3.12`; pins `numba==0.61.2` | **V** (registry); the sub-agent's "repo is 404" claim was **not** reproduced (the lead's call returned 403, probably a rate limit) |
| pandas-ta-classic | 0.9.0 (2026-10-28) | MIT | needs `pandas>=3.1.0`, `numpy>=2.4.6` | **V** (version); S (pins) |

## 4. Details and evidence

### 4.1 Why not Qlib as core or component (sub-agent read of commit 5435523, 2026-10-08; S unless marked)

- **Install (V):** 0.9.7 wheels cover cp38–cp312. On the project's Python 3.13.1 there is no PyPI artifact. A source build needs a C++ compiler for `rolling.pyx`/`expanding.pyx`. Qlib's own docs still say "recommended to use Qlib in Linux".
- **Maintenance:** 38 commits since 0.9.7, 21 by one contributor; 5 since 2026-06-01, mostly security and CI. The README's focus has moved to RD-Agent. Not archived.
- **Data:** needs its own float32 `.bin` format; there is no SQLite reader. Alpha158 uses `$vwap`; we have no turnover value. Lot maths needs `$factor`; we have adjusted prices only.
- **Simulator (`qlib/backtest/exchange.py`, `position.py`):** `limit_threshold` is a global float or a tuple of expressions over custom bin fields, so per-board per-day limits are possible only through the expression mode. `Position` has no lots. `settle_start/settle_commit` delay proceeds only to the end of the executor step, which is not T+2. `Order` has no limit price or status. `trade_unit` is a single integer. Buys are cash-clipped serially after an equal split.
- **ML contract:** `RollingGen`/`TimeAdjuster.truncate` is a single boundary cut in calendar days; no embargo and no per-sample label-window purge. `LGBModel` accepts `mse` and `binary` only, so no ranking objective. `Recorder.save_objects` writes MLflow artifacts, but `delete_recorder` exists and nothing is write-once.
- **Label bias (Inferred):** a 10-session label built with `Ref($close,-10)` is NaN whenever the exit day has no row, and `DropnaLabel` then drops the sample. For thin stocks that selects on future tradability. This is the exact survivor-style bias §9.3 prohibits.
- **What is reusable as an idea only:** Alpha158 expression definitions (re-implement in pandas), the truncation idea, and the `<date, period, value>` point-in-time record format for R07.

### 4.2 Why not the mainstream engines (S; fill and licence claims partly V)

- **vectorbt OSS:** the default fill is the **signal bar's close** (`Order.price = np.inf` means current close; `-np.inf` means current open). The OSS edition has no limit orders (they are PRO). Vietnam rules would have to live in a numba `order_func_nb` via `from_order_func`, which is the simulator written inside numba. Exit signals that are not filled are lost because signals are precomputed arrays.
- **backtrader:** default fills at the next open (`cheat_on_close` is off), and a custom `CommInfoBase` can charge a sale-only tax. But it is GPLv3, unmaintained since 2023, and has no lot or settlement model. A buy limit that gaps above the limit can still fill later in the bar, so it cannot express "gap outside range means skip".
- **zipline-reloaded:** fills on the next bar's **close** with close-only triggers; no settlement lag (`settled_cash = cash`); needs a bundle and a trading calendar (no Vietnam calendar exists in `exchange_calendars`); `bcolz-zipline` is a build risk on 3.13 Windows; `pandas<3.0` pin conflicts with the current environment.
- **bt:** a weight-based analytics tool with one price per security. No order book, no stops, no settlement.
- **backtesting.py:** one asset only and NaN OHLC is rejected, which disqualifies a 1,750-stock panel with missing days. AGPL-3.0. Its pessimistic stop-first and limit-vs-stop ordering is worth copying.
- **NautilusTrader:** a live-trading stack. The default bar ordering (O, H, L, C) processes a long's target before its stop, the favourable order. `Equity` price limits are static per instrument.
- **Licence constraints on sharing:** vectorbt (Commons Clause), backtrader (GPL), backtesting.py (AGPL), RQAlpha (personal non-commercial) and PyBroker (Commons Clause / non-commercial) each limit later redistribution, though none blocks personal local use.

### 4.3 Validation and indicator libraries (S; install facts V where marked in §3)

- **Splitter:** scikit-learn has only `TimeSeriesSplit` (row-count `gap`; `groups` ignored). `skfolio` purges by row count and expects a wide returns matrix. `purgedcv` purges correctly by `[prediction_time, evaluation_time)` overlap and supports duplicate prediction times, but forms folds from rows, so a boundary can cut a decision date; its own docs say the subclass API is not stable before 1.0. `timeseriescv` has the right design but is dead (last release 2018). `mlfinpy` needs a unique start-time index (a stacked panel has duplicates) and embargoes by row count. `mlfinlab` is paid.
- **In-house splitter sketch (about 25 lines):** inputs per row `decision_date`, `label_end_date`. For each test block of whole dates `[t0..t1]`, train on rows with `decision_date < t0` and `label_end_date < t0`; keep the final holdout out of all folds; apply an embargo only where later data are used; record counts; **assert `max(label_end[train]) < min(decision_date[test])`**.
- **LightGBM ranking:** `lambdarank` and `rank_xendcg` require integer labels (so forward returns must be binned to per-date grades) and a `group` argument whose sizes sum to the row count and whose rows are contiguous by decision date.
- **MLflow:** the model registry needs a database-backed store; the file backend is in maintenance mode. About 15 hard dependencies. A plain SQLite `models` table plus a hashed model file is lighter (Inferred).
- **Indicators:** write about 100 lines in pandas, computed **per ticker** (a call on the stacked frame bleeds across tickers). Use TA-Lib only as a dev-time oracle in unit tests for RSI, ATR, MACD and EMA; its NaN propagation is hostile to zero-volume filler rows. Look-ahead traps exist in the libraries (`dpo` centred by default, `ichimoku` `shift(-kijun)`), none in the indicators we need, but a full audit was not done. Wilder seeding differs between libraries (SMA seed vs first-value seed), so pin and test it.
- **Avoid:** pandas-ta original (beta, strict pins), `ta` (stale since 2023), finta (archived, LGPL), tulipy (no cp313 wheel, LGPL), fracdiff (Python <3.10), mlfinlab (paid). No AGPL package appeared in the validation set.

### 4.4 Fit-test sketches (R04 Q5)

Class and function names were read by sub-agents (S). The `vn-backtest` settlement items marked V were grepped by the lead (`Broker.settlement_queue`, `_process_settlements`, `sellable_shares`).

| Scenario | **A: in-house** | **vn-backtest** | **Qlib** (for reference) |
| --- | --- | --- | --- |
| **A13** gap outside entry interval | `gap_ok = (open >= lo) & (open <= hi)`; fill only where true; never use the prior close as a fill. About 10 lines. | `Broker.execute_orders` limit branch fills at `min(open, limit)` if the low touches it, so a gap above the limit that trades back in-bar still fills. No interval concept. Needs a patch of the limit branch (about 20–40 lines in a vendored copy). | Subclass `TopkDropoutStrategy.generate_trade_decision`; compare `get_deal_price(..., BUY)` with `deal_price="open"` to an interval stored outside Qlib. About 40–60 lines. |
| **A14** stop and target in the same bar | `hit_stop = low <= stop`, `hit_tgt = high >= tgt`; both true → `ambiguous`, take the stop or flag `indeterminate`; on a gap fill at the open. About 15 lines. | `_check_risk_triggers` (`@njit`) checks stop-loss first and returns `min(open, stop)`; no take-profit in the engine. Add a target and an `ambiguous` flag through the caller. About 20–40 lines in 2 places. | No stop orders and no intraday path on daily bars. Needs an `Exchange` subclass or `NestedExecutor` with 1-minute data (1m only since 2023-09, minute calendar for Vietnam would need a patch). 150+ lines. |
| **A10** old settled lot + new unsettled lot | List of `(qty, buy_session, settle_session)` per symbol; `sellable = sum(q for q,_,s in lots if s <= today)`, consume oldest settled first; a `(cash, available_session)` queue for proceeds. About 30 lines. | **Native:** `settlement_queue` holds one item per buy fill, `_process_settlements` moves matured items into `sellable_shares`, and sells are capped by `min(qty, max_sellable)`. Needs a unit test only (not run). | Subclass `Position` (`_buy_stock`, `_sell_stock`, `get_sellable_amount`) plus `Exchange._calc_trade_info_by_order` plus the strategy. 3 classes, 200–300 lines; effectively a simulator rewrite. |

**Reading the table:** A13 and A14 are cheaper and safer outside every engine, because no engine has an entry interval or a hindsight-free same-bar rule. A10 is where `vn-backtest` genuinely saves work, which is why it is the runner-up and a rule-date reference rather than a dismissed candidate.

### 4.5 New fact for R03 and the simulator: settlement rules vary by date

`vn-backtest` tests encode the settlement rule by effective date: T+3 before 2016-01-01; "T+2 before 2022-08-29" (sell possible at the open of T+3); "T+1.5 from 2022-08-29" (sell possible in the T+2 afternoon, so at the T+2 close or T+3 open depending on the fill convention) (**Observed**, `tests/test_trading_rules.py` lines 83–90, and the README per the prior-art agent). `vnstock_quant.backtest` documents "sell from the T+2 afternoon session". This is a **single-ecosystem source, not verified against VSDC or exchange text**. R03 states only "T+2". A backtest from 2020 crosses this date, so the simulator needs a **date-versioned settlement rule** and R03/R09 should verify the 2022-08-29 date and the intraday availability time from primary sources. For the 10-session label the effect is small (the exit is at about the open of day 10 after entry); it matters for early stops, `EXIT_REVIEW` and cash reuse.

### 4.6 Vietnam prior art (R04 Q6; S, accessed 2026-11-07)

Open-source projects (activity hints only; stars are not quality):

| Project | Licence / activity | What matters |
| --- | --- | --- |
| `phongvu2010/backtest-framework` (`vn-backtest`) | MIT; created 2026-06-20, 15 commits, 1 star | Only maintained-looking project that models bands, ticks, lot 100, date-versioned settlement, fees, 0.1% tax, locks, delisting. README flags survivorship. **Correctness unverified.** |
| `vnstock_quant.backtest` (vnstock ecosystem) | licence not stated; tier-gated; "experimental" | Same rules documented. **Look-ahead self-test: rerun the signal on truncated data and flag any bar whose signal changes.** Worth copying as a test. |
| `vietphan98/soibot` | MIT; updated 2026-10-30 | Scores signal bots against VN-Index; warns "won thanks to the market" when win rate ≥55% and alpha is not significant; warns below 20 trades; stop-first on same-bar ambiguity; gap fills at the open. |
| `tosanoob/stock-screener` | no licence | FastAPI/Celery/PostgreSQL screener with a 0–100 "Potential Score" of undocumented basis. |
| `toreleon/Azoth` | MIT | LLM assistant with "advisory mode blocks orders" and "not financial advice". |
| `QuantVn-WalkForward`, an HPG LSTM repo, about 10 VN-Index LSTM notebooks | no licence | Claims such as "strictly eliminate look-ahead", Sharpe 2.15, "nearly 99%" accuracy with no validation shown: a leakage red flag. |

Public products (feature ideas only; no content copied): 24HMoney signal screener, Simplize, FireAnt (screener is **PAID**), Vietstock, CafeF, StockBiz, TradingView ratings, Vietcap IQ, VNDirect DStock, Wichart/WiData. TCBS and SSI screener pages could not be opened. **Ideas to copy:** show the raw indicator reading instead of a verdict; a liquidity gate before any signal; ceiling/floor awareness; a visible cost line; a disclosure block with data source, as-of date and adjusted/unadjusted; benchmark-adjusted scoring with a small-sample warning. **Pitfalls:** opaque scores and "AI" claims without evidence; win-rate marketing; forced "top picks". None of the products shown conditional setups with an explicit expiry, which is the §10.1 design and a point of differentiation (Inferred).

## 5. Impact on the handoff

- **Acceptance checks affected (§14):**
  - **A08** — an in-house splitter with `assert max(label_end[train]) < min(decision_date[test])` makes the overlap test implementable; no library does it.
  - **A10, A13, A14** — implement as the first simulator tests (about 30, 10 and 15 lines of logic); they are the most Vietnam-specific cases and no framework provides them.
  - **A12** — locks and pending exits are custom everywhere except `vn-backtest`; own the pending-exit state.
  - **A20, A26** — registry as a SQLite table with write-once rows and hashed model files; Qlib's recorder is not immutable.
  - **A24** — cash reservation is custom in every framework (Qlib splits equally then clips serially).
- **Proposed handoff changes (proposal only):**
  - §6 stack: keep as written; add `models/splits.py` (date-grouped purged walk-forward), `sim/` (settlement lots, fills, locks) and state that scikit-learn is used for utilities, not splitters.
  - §5/§9.5: add "settlement and sellability rules are **date-versioned**; verify the 2022-08-29 change before any backtest that starts in 2020."
  - §9.4: add an automatic **look-ahead self-test** (recompute features on data truncated at later dates and require identical values), as `vnstock_quant` does.
  - §13 P0: pin Python 3.13 and record that Qlib, zipline and backtesting.py are excluded for the reasons above.
- **Input for `docs/data_capabilities.md` / ADRs:**
  - Draft **ADR-002: Build the simulator, splitter and registry in-house; adopt LightGBM and scikit-learn only** (supersedes nothing).
  - Data limitation that applies to *any* simulator, ours included: with adjusted prices only (no raw price or factor), share counts and lot maths across splits cannot be reconstructed; research simulation must be labelled a proxy, and the live path must use the user's real prices and holdings.

## 6. Risks and traps found

- **Qlib on Python 3.13:** no installable artifact; it would force a separate 3.12 environment.
- **Qlib label NaN-dropping** can select on future tradability for thin stocks (Inferred, matches the §9.3 trap).
- **vectorbt default fill is the signal bar's close** (the trap named in the spec), and its stop priority is hard-coded without an "indeterminate" outcome.
- **Licence landmines:** AGPL (backtesting.py), GPL (backtrader), Commons Clause (vectorbt, PyBroker), non-commercial (RQAlpha), paid (mlfinlab, vectorbt PRO).
- **`vn-backtest` is a README-level claim set** from a 5-month-old single-author repo. Treat as a design reference until audited.
- **Row-count purging** (skfolio, mlfinpy, scikit-learn `gap`) is wrong for a ticker-stacked panel.
- **In-house risk:** owning the simulator means owning its bugs; mitigate with tests for A10, A13, A14 first and a cross-check of lot/settlement behaviour against `vn-backtest` on synthetic cases.
- **Sub-agent claims not reproduced:** the "pandas-ta repo returns 404" claim (lead got 403); GitHub stars, issue counts and every cited class/line number outside the items marked V.

## 7. Open questions

- **Answerable later by research:**
  - Verify the 2022-08-29 settlement change and the intraday availability time against VSDC/HOSE primary text (R03/R09).
  - Audit `vn-backtest`'s `TradingRulesManager` and `Broker.execute_orders` on synthetic cases (price-limit dates, lot-size dates).
  - Check whether `vnstock_quant.backtest` is open enough to read; its licence is unstated.
  - Measure, rather than estimate, the in-house simulator size by writing the A10/A13/A14 tests first (this is P4, not research).
  - Confirm numba on Python 3.13 Windows if vectorbt is ever used for research-only parameter sweeps.
- **Needs user input or real credentials:**
  - Whether to prefer the runner-up (vendoring `vn-backtest`) over writing the simulator; this is a dependency and licence-risk preference.
  - None of this needs credentials.

## 8. Sources

| ID | Title / URL | Type | Version / access date |
| --- | --- | --- | --- |
| S1 | PyPI JSON `https://pypi.org/pypi/pyqlib/json` (release list and wheel tags, checked by the lead) | official registry | 0.9.7, 2026-11-07 |
| S2 | `github.com/microsoft/qlib` commit 5435523 (2026-10-08): `pyproject.toml`, `qlib/backtest/{exchange,position,decision}.py`, `qlib/workflow/task/{gen,utils}.py`, `qlib/contrib/model/gbdt.py`, docs | OSS source (sub-agent read) | 2026-11-07 |
| S3 | PyPI JSON and sdists/wheels of vectorbt 1.2.0, backtrader 1.9.78.123, zipline-reloaded 3.2.1, bt 1.4.1, backtesting 0.6.6, nautilus_trader 1.231.0, rqalpha 6.5.0, lib-pybroker 2.0.2, quantvn 0.1.25, slim-backtrader 2.2.0 | OSS source (sub-agent read) | 2026-11-07 |
| S4 | `vectorbt-1.2.0/LICENSE.md` (Apache-2.0 with Commons Clause, grepped by the lead); `vectorbt.dev/getting-started/upgrade`; `vectorbt.pro` pricing | official / OSS | 2026-11-07 |
| S5 | `vn-backtest` 0.1.4 sdist: `src/vn_backtest/broker.py` (`settlement_queue`, `_process_settlements`, `sellable_shares`, grepped by the lead), `tests/test_trading_rules.py` (settlement by date), `github.com/phongvu2010/backtest-framework` | OSS source | 2026-11-07 |
| S6 | PyPI JSON for `ta-lib` 0.8.3, `lightgbm` 4.7.0, `purgedcv` 0.1.11, `skfolio` 1.12.7, `pandas-ta` 0.4.71b0, `pandas-ta-classic` 0.9.0 (checked by the lead) | official registry | 2026-11-07 |
| S7 | PyPI/GitHub metadata for scikit-learn 1.9.1, mlflow 3.18.0, mlfinpy 0.1.2, timeseriescv 0.2, finta, tulipy, `ta` 0.11.0, mlfinlab | official registry (sub-agent) | 2026-11-07 |
| S8 | `purgedcv` and `skfolio` source (`_purge.py`, `_combinatorial.py`, `_walk_forward.py`); scikit-learn `TimeSeriesSplit` docs `https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html` | OSS source / docs (sub-agent) | 2026-11-07 |
| S9 | LightGBM docs `https://lightgbm.readthedocs.io/en/latest/Parameters.html` and `.../pythonapi/lightgbm.LGBMRanker.html`; MLflow backend-store docs `https://mlflow.org/docs/latest/self-hosting/architecture/backend-store/` | official docs (sub-agent) | 2026-11-07 |
| S10 | Vietnam OSS repos: `vietphan98/soibot`, `tosanoob/stock-screener`, `toreleon/Azoth`, `nguyentobinh12x5/QuantVn-WalkForward`, `phamdinhkhanh/vnquant`, `thinh-vu/vnstock` (GitHub pages/API) | OSS (sub-agent) | 2026-11-07 |
| S11 | `vnstock_quant.backtest` docs `https://vnstocks.com/docs/vnstock_quant/backtest/gioi-thieu` | official docs (sub-agent) | 2026-11-07 |
| S12 | Public product pages: 24hmoney.vn, simplize.vn, fireant.vn, finance.vietstock.vn, cafef.vn, stockbiz.vn, TradingView ratings help, vietcap.com.vn, widata.vn | product pages (sub-agent) | 2026-11-07 |

## Addendum A — Re-check against an external resource list and a local Qlib run (2026-11-20)

Trigger: the owner collected `temp_file/stock_trading_resources_vietnam_ai_scanner.md` (compiled 2026-11-19) and a Qlib Colab notebook. Both were checked against this file, ADR-001/ADR-002 and R08. **Outcome: the R04 recommendation (Option A, G2 not triggered) is unchanged.** Two facts are refined and one resource link is stale.

**Facts re-checked on 2026-11-20 (Observed unless noted)**

| Claim | Result | Evidence |
| --- | --- | --- |
| pyqlib 0.9.7 is the newest release and has wheels for CPython 3.8–3.12 only | **Confirmed.** `requires_python >=3.8`; no cp313 wheel and no later PyPI release | PyPI JSON `pypi.org/pypi/pyqlib/json` |
| "v0.9.8" exists | **Refined.** R04 §3 called it a git tag. It is a **GitHub release published 2026-10-08**, still not on PyPI | GitHub API `repos/microsoft/qlib/releases/latest` |
| Vnstock updated licence is effective 30 Nov 2026; Community is for personal, study and research use | **Confirmed.** Published 10/11/2026, applies from 30/11/2026. The resource's wording is correct but understates the licence: it is proprietary, with build expiry and a remote policy (R02 Q1, `docs/data_capabilities.md`) | `vnstocks.com/policies/license` (redirected from `/onboard/giay-phep-su-dung`) |
| `github.com/thinh-vu/vnstock` is a starting point for the library | **Stale.** `LICENSE.md` says the repository records an earlier stage and **no longer contains the current product's source**; generation 5+ ships prebuilt packages; new code projects live under `github.com/vnstock-hq`. GitHub's licence API returns NOASSERTION | `raw.githubusercontent.com/thinh-vu/vnstock/main/LICENSE.md` |
| FinRL-Trading (resource item 8) | Apache-2.0, last push 2026-09-18. No change; RL stays out of scope until baselines exist | GitHub API |

**Resource list versus project decisions**

| Resource suggestion | Project decision | Action |
| --- | --- | --- |
| Start with Qlib (step 1) | Qlib is not a runtime dependency (ADR-002). Reading it for ideas (Alpha158 expressions, `.bin` layout) is fine | None; keep as learning material |
| TA-Lib for features | Runtime indicators are about 100 lines of pandas per ticker; TA-Lib is a dev-time test oracle only | None |
| VectorBT or Backtesting.py for backtests | Rejected: vectorbt Commons Clause and close-fill default; backtesting.py AGPL and single-asset (R04 §4.2). The resource's own licence caution agrees | None |
| "Licensed financial datasets" for fundamentals | Breaks the free-first gate; mark `PAID/OPTIONAL` (R07) | None |
| Vnstock for Vietnamese data | Matches ADR-001 (optional, isolated, non-blocking) | None |
| Vietnam considerations (survivorship, point-in-time, purge, costs, no auto-trading) | Already specified in R02, R08, R09, R10 | None |

**Local run of the Qlib notebook (Observed, Python 3.10.11, pyqlib 0.9.7, synthetic data only)**

The notebook was made runnable outside Colab (`temp_file/`, see its README) and executed end to end: CSV → `dump_bin.py` v0.9.7 → Qlib expressions → purged split → LightGBM → rank metrics → 6 exports. This confirms Qlib is **usable as an isolated research sandbox in a separate Python 3.10 environment**, not as part of the project's Python 3.13 stack. The synthetic result (best iteration 1, mean daily Rank IC 0.0036, Precision@5 0.49) is what a no-signal control should give; it says nothing about Vietnamese data.

**Where the notebook differs from the project contracts (so its numbers must never feed A-checks)**

1. **Label:** raw `close[t+5] / open[t+1] − 1`. R08 label spec v1 is next open to open at t+11, cost-proxy net, regressed on a per-date centred midrank.
2. **Label NaN dropping:** `dropna(subset=forward_return)` is the survivor-style selection on future tradability that §4.1 above (Inferred) and handoff §9.3 prohibit. On synthetic data it drops only the last 5 dates (120 rows), so the bias is invisible here but would appear with thin or suspended stocks.
3. **Liquidity feature:** `turnover_20 = Mean($close * $volume, 20)` uses adjusted close times volume. R08 §4.1 (via R06) says this is not a substitute for matched turnover. The floor is 0 (off) by default.
4. **Calendar and rules:** synthetic dates use a business-day calendar and `region="us"`; neither is Vietnamese. Acceptable for features only, not for any execution or backtest result.
5. **Validation:** one global-date purged split (60/20/20) versus R08's six 126-session blocks plus a sealed 378-session holdout. The notebook's own assertions on the purge gap are correct for its 5-day label.

**Open (not done):** exporting the project's SQLite prices to the notebook's CSV schema for a real-data trial. The data are adjusted-only (R04 §5), so `ADJUSTED_PRICES_CONFIRMED=True` would need explicit evidence first; ask the owner before doing it.

Sources added: PyPI JSON for pyqlib; GitHub API for `microsoft/qlib` and `AI4Finance-Foundation/FinRL-Trading`; `vnstocks.com/policies/license`; `thinh-vu/vnstock` `LICENSE.md` (all accessed 2026-11-20).

## Addendum B — Retrospective feasibility run of the Qlib/LightGBM notebook on project data (2026-11-20)

**Label: retrospective feasibility on provider-adjusted prices; not point-in-time, not net of costs, not evidence for the acceptance checks.** The owner approved running the notebook on `data/market_daily.sqlite` after Addendum A. Method (Observed; the CSV exporter and the Colab-derived notebook used for this run were deleted on 2026-12-02 and replaced by `notebooks/qlib_local_scanner.ipynb`, which reads the database directly and uses the R08 label): an exporter wrote 1,574 symbols (146 delisted included; 3-character tickers only), dropping 42,465 incoherent bars and 763,942 zero-volume bars; the notebook ran with `QLIB_ADJUSTED_CONFIRMED=1` (an owner decision, **not** a verification of the adjustment) and a point-in-time liquidity floor of 1e7 (thousand VND x shares, about 10 bn VND, adjusted-close proxy). Python 3.10, pyqlib 0.9.7, LightGBM 4.7.0. Single purged split: train 2020-01-02 to 2024-01-26, validation 2024-02-05 to 2025-06-17, holdout 2025-06-25 to 2026-11-05 (337 scored days, about 158 names per day).

| Holdout result (gross, overlapping 5-session label open t+1 to close t+5) | Mean per cohort | Excess vs universe mean | Newey-West t |
| --- | --- | --- | --- |
| Universe mean (equal weight) | -0.20% | n/a | n/a |
| LightGBM top 5 | -0.07% | +0.13% | 0.38 |
| Momentum-only top 5 (`ret_20`) | -0.43% | -0.23% | -0.48 |
| `R06-RS20-SMA20-v1` rule, top 5 | -0.42% | -0.22% | -0.45 |

ML mean daily Rank IC 0.020; `ret_20` alone -0.030; ML Precision@5 0.468.

**Reading (Inferred):** no strategy is distinguishable from zero. LightGBM early-stopped at iteration 2, so it found almost no learnable structure in these 14 features, and its latest watchlist contains tied scores (the ordering among ties is arbitrary, so that watchlist is not informative). The frozen rule shows slightly negative excess over this one 17-month window, with a negative short-horizon momentum IC (a reversal-leaning window); this is one regime and one split, not a refutation of R06's hypothesis, but it gives no support for acting on the scanner's candidates. **No change to the R04 recommendation or ADR-002.**

**Caveats that could change the numbers:** 985,227 of 2.44 M panel rows have no label because the t+5 bar is missing or was dropped as zero-volume (the label NaN-dropping bias of §4.1, now measured as large); the universe mean of -0.2% per 5 sessions while the index rose is explained in the follow-up below (not a data bug); one holdout, no walk-forward, no costs, no price-limit handling, adjusted-only prices (R04 §5), and unverified adjustment quality (42k incoherent bars were dropped).

**Next experiments (not done):** R08 label spec v1 (open t+1 to open t+11, cost-proxy net, per-date centred midrank) with the splitter of ADR-002; an investigation of the negative universe mean; a walk-forward comparison against the same rule baseline.

**Follow-up: why the holdout universe mean is negative (Observed 2026-11-20; scripts in `research/notes/R04_evidence/`).** Reproduced from the exported bars with the same liquidity gate: label mean -0.16% (per-date mean -0.20%).

| Holdout 2025-06-25 to 2026-10-29, liquid names | Mean | Same quantity for VNINDEX |
| --- | --- | --- |
| Label open t+1 to close t+5 | -0.16% | +0.20% |
| Open t+1 to open t+6 | +0.02% | n/a |
| Close t to close t+5 | +0.01% | +0.39% |
| One-day overnight gap (open / previous close) | +0.18% | +0.19% |
| One-day intraday (close / open) | -0.16% | -0.11% |

1. **The label buys at the open, which captures only the weak intraday leg.** Since 2023 the average liquid stock gains overnight (gap +0.09% to +0.24% per year) and loses intraday (-0.08% to -0.13% per year), and so does VNINDEX. In 2020-2021 intraday was positive (+0.18% to +0.19%) and in the 2020-02 to 2024-01 training window the label mean was +0.17%. The split is regime-dependent, so absolute label levels are not stable across the train and holdout windows.
2. **"The index rose" is not "the typical stock rose".** VNINDEX gained 28.5% over the holdout, but the equal-weight liquid names compounded -1.1% (close to close). The cap-weighted index reflects a few mega-caps; our universe is equal-weight about 160 names a day.
3. **The open price is consistent, not a feed artefact.** For 20 sampled liquid names (5,415 days since 2025-09), the daily open equals the first 1-minute bar's open on 100% of days (first bar at 09:15 on 4,753 days) and the daily close equals the last 1-minute close on 100%. About 28% of name-days have open equal to the previous close, stable at 23% to 31% in every year; whether that is a genuine opening-auction fact or a provider fill is **Unknown** (not resolved from our data).
4. **Label coverage is not the cause:** 99.3% of gated holdout name-days have a label.

**Consequence (Inferred):** the intraday offset is common to every name, so the *excess versus universe* comparisons in the table above remain valid, but absolute label means do not transfer between regimes, and the notebook's open-to-close label is the wrong construct for a plan that enters at the open and exits at an open. R08's open t+1 to open t+11 label removes the close-exit leg; adopt it for the next experiment. The ML and rule conclusions of Addendum B are unchanged.

## Addendum C — Qlib + LightGBM re-run with the R08 label and purged walk-forward (2026-12-02)

**Label: retrospective feasibility on provider-adjusted prices; gross of costs; not point-in-time; a first look, not a validated edge.** New code: `notebooks/qlib_local_scanner.ipynb` + `scripts/scan/qlib_pipeline.py` (tests: `tests/test_qlib_pipeline.py`, including a Qlib read-back of the `.bin` files we write). Differences from Addendum B: label = open t+1 to open t+11 (R08 v1, ten sessions held), target = per-date centred rank, 21 Qlib-expression features + two VNINDEX features, four whole-date walk-forward folds (126 sessions each) with purging by label end (asserted), and a sealed 252-session holdout scored once. Hyperparameters were fixed before the run and not changed afterwards. Python 3.10, pyqlib 0.9.7, LightGBM 4.7.0, 1,684 symbols (238 delisted in the universe), about 146 eligible names per day (median 20-session turnover proxy of at least 10 bn VND).

| Mean 10-session label (gross), top 5 per day | Development, 504 days (4 folds) | Sealed holdout 2025-10-31 to 2026-11-05, 241 days |
| --- | --- | --- |
| Equal-weight eligible universe | +0.70% | -0.49% |
| LightGBM top 5: excess / Newey-West t | **+1.45% / 4.2** | **+0.67% / 1.5** |
| Momentum-only top 5: excess / t | +1.02% / 1.7 | -0.49% / -0.6 |
| `R06-RS20-SMA20-v1` rule top 5: excess / t | +1.00% / 1.7 | -0.54% / -0.6 |
| Mean daily Rank IC: model / `ret_20` | +0.070 / -0.011 | +0.075 / -0.029 |

Per-fold model Rank IC: 0.085, 0.059, 0.102, 0.034 (always positive).

**Reading (Inferred):**
- Unlike Addendum B (raw 5-day open-to-close label, early stop at iteration 2, Rank IC 0.02), the rank target with the 10-session open-to-open label gives a consistently positive Rank IC of about 0.07 in every fold and in the holdout. The likely reason is that centring ranks per date removes the outlier-dominated raw-return target and the regime-dependent intraday leg (follow-up in Addendum B).
- **Controls passed:** the model is not a liquidity or size proxy. Its score correlates -0.01 with turnover rank per date; a top-turnover picker earns about 0 excess in development and negative excess in the holdout.
- **The holdout excess is not statistically distinguishable from zero** (t = 1.5, 241 overlapping days). The development t of 4.2 is stronger but reuses the same fixed design that the holdout then supports only weakly. The RS20 rule shows no support in the holdout (negative excess).
- **Not yet shown:** that this survives costs. With an *unverified* 0.4% round-trip proxy the holdout excess would be about +0.27%; real fees and tax are an open item (R03). Also not modelled: price-limit locks, T+2, lot sizes, fill probability at the open, and top-5 concentration. Adjusted prices are unverified, so a leak or artefact from adjustment cannot be excluded.

**Decision impact:** none on ADR-002 or the build-vs-adopt choice (Qlib is used here only as a sandbox for features and data layout). The result justifies one more experiment, not any trading use: repeat with rolling folds and a cost sensitivity, then check against the R09 execution policy before any plan is shown as actionable.
