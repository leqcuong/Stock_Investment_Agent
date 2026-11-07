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
