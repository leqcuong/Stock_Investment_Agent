# R09 Findings — Execution Simulation and Backtest Realism on Daily Bars

**Researcher:** multi-agent team (execution quant, market-rules analyst, risk engineer, corporate-actions/data engineer, red team) with a moderator · **Date:** 2026-11-09 · **Effort spent:** ~7 agent-hours (5 agents) · **Spec:** [specs/R09_execution_simulation.md](../specs/R09_execution_simulation.md)

Status labels: **O** = Observed (measured on the local database, script kept), **D** = Documented (a source says it), **I** = Inferred, **A** = Assumption (parameter chosen, nobody can verify it), **U** = Unknown.
Evidence scripts and the agents' working notes are copied to [../notes/R09_evidence/](../notes/R09_evidence/) (scripts, the red-team report and the round-1 digest only; pickles are regenerable, and vendor `events()` CSVs and fetched web pages are not copied because of the vnstock licence and third-party content). Scripts read the git-ignored `data/*.sqlite` and use Windows paths.

## 1. Recommendation (read this first)

- **Recommend:** Build the simulator as an **end-of-day policy simulator**: signal and invalidation are evaluated on the close of day t; entries fill at the **next session's opening-auction price (ATO)** on HOSE only; exits fill at the **earliest eligible OPEN** (that is T+3 open for every lot, old or new settlement regime); a price touch is never a fill; locked, missing or indeterminate bars give no fill and a *pending* state, never cash. Every VND, share, lot, tick and cap check runs on **raw prices reconstructed as-of t** (`raw = adjusted / F_after(t)` from a versioned corporate-action factor table); features stay on adjusted prices as ratios. Slippage lives in the fill price only; the cost ledger holds fee and tax only. Headline results use E_mid; E_low is a separate liquidation-stress column. Report HOSE (headline), HNX (labelled proxy, VWAP fill) and UPCoM (excluded, counted) **separately, never pooled**.
- **Runner-up:** fill at the **day-VWAP proxy** `(H+L+C)/3 + 1 tick` (mean +3.5 bps, MAE 31 bps against the 1-minute VWAP; the open has MAE 115 bps and a +14 bps bias [O, quant]) — choose it instead if the product owner wants one convention for all three exchanges (HNX/UPCoM have no ATO) or if the open-auction capacity rule (§4.4) turns out to leave too many partial fills.
- **Confidence:** Medium. The rule set is conservative and internally consistent after cross-examination and a red-team pass, and most conflicts were resolved with data. But the price-basis fix depends on a corporate-action crawl that has **not** been run (adjusted-only mode is a labelled proxy), the settlement credit time and cash-reuse lag are not verified against a primary text, and several parameters (auction share, z, k, delisting mark, Y) are assumptions.
- **Would flip the decision:**
  1. The product owner says resting broker conditional stops are in scope for Phase 1 → the intraday stop/same-bar work (§4.2) becomes primary, but exits before the T+2 afternoon stay non-executable.
  2. A primary VSD/HOSE text showing the T+2 afternoon sale is not available or cash is reusable earlier → changes the ATC sensitivity and the cash lag only.
  3. The real scanner signal re-fires rarely (low turnover) → the one-position-per-name rule becomes a footnote.
  4. A fresh crawl showing the vendor re-adjusts at announcement rather than at ex-date → ratio features inside a window would no longer be point-in-time safe (test described in §6).
- **Needs user decision / gate:** No G1–G3 gate. Three product-owner decisions are proposed with defaults (§7): stop semantics (EOD vs resting orders), one position per name, and permission to crawl corporate-action events (≈ 500 calls at the 10 s pacing, ~1.5 hours, a few percent of quota).

## 2. Answers to the spec's research questions

| # | Question (short) | Answer | Status | Evidence |
| --- | --- | --- | --- | --- |
| Q1 | Fill conventions | Primary: next-session ATO price (+ slippage), fill only if a row exists, volume > 0, inside the saved entry interval, not locked, and within auction capacity (§4.4). Runner-up: VWAP proxy. Sensitivities: day VWAP, next close, gap interval, T+2 ATC exit. Touch ≠ fill: a trade-through of one raw tick is required for any limit-style variant. | O (daily open = 09:15 print for 97.4% of 27,083 liquid HOSE sessions, 2025+) / A (capacity) | E1, E9 |
| Q2 | Ambiguous bars (A14) | Because invalidation is evaluated on the **close**, a stop/target is a trigger on the close and exits at the next eligible open — no same-bar ordering is needed. Intraday touches are `INTRADAY_TOUCH` diagnostics. Where a label or resting-order variant needs an in-bar ordering: stop-first, flag `AMBIGUOUS`, report a [stop-first, target-first] range. Stop-first agrees with the 1-minute truth in only 61.6% of 842 resolved bars (errors are pessimistic-only); close-direction agrees in 86.8% and is reported as a diagnostic estimate, not used for headline fills. | O (1m era, calm 2023–26 sample) | E2, E8 |
| Q3 | Limit-locked days | Single adverse-side detector on the fill price (§4.3): outputs `NONE`, `LOCKED` or `INDETERMINATE`; locked/indeterminate → no fill, φ = 0. Only 12.6% of liquid HOSE ceiling closes are hard locks, so "close at limit" is a flag, not a lock. | O | E3, E4 |
| Q4 | Gap handling | Open above the interval top → skip, no chase; below the bottom → skip, flagged gap-down invalidation (default). Plans are stored as **ratios to the signal close** and re-based on the exchange reference on an ex-date. Interval-miss rates on scanner-like signals are about 2× the unconditional sample (±2%: 10.5–11.4% vs 5.5%, 2023-09+). | O | E2, E10 |
| Q5 | Slippage and impact | Per side `half_spread = k × tick_raw / price_raw` (k = 1) + `impact = Y × σ20 × sqrt(Q / V20)` (Y = 1), ×2 off HOSE; order cap 0.1% of median-20 raw turnover; fills at an auction clearing price are charged this as a **deliberate conservatism**. Corwin–Schultz and Abdi–Ranaldo estimators are noise at this liquidity and are not used. No VN effective-spread estimate was found in a primary source; all parameters are A. | O (tick/price, cap) / A (k, Y) | E2, E11 |
| Q6 | Settlement and cash | Verified: before 2022-08-25 earliest sale T+3 open; from then the shares are sellable in the T+2 **afternoon**, so on daily bars the earliest sale is the T+2 ATC and the T+2 open is **not** allowed. Primary exit phase is OPEN (earliest T+3 open in both regimes); T+2 ATC is a sensitivity with its own lock test. Sale cash reusable at the T+3 open (conservative, inferred). Lot ledger by (session, phase); sellable = min(ledger, broker) on the live path. | D (VSD, announcement level) / I (cash lag) | ADR-002, R03-S19, E5 |
| Q7 | Corporate actions in backtests | Vendor prices are **adjusted for cash dividends as well as stock distributions** (a total-return series): do **not** add dividends again. Volume is unadjusted, so adjusted close × volume understates turnover (median ≈ 0.31 early 2020 for liquid HOSE; 0.69 in 2021 [O]). Recommendation: versioned factor table from `Reference().company(sym).events()`; compute `raw_t = adj_t / F_after(t)` for every VND/share/tick/cap/gate quantity; keep returns, ranks and indicators on adjusted ratios (point-in-time safe). Share-changing events inside a hold form a `CA_WINDOW` stratum (§4.7). | O / I | E6, E7 |
| Q8 | Reporting | Execution-realism block (§4.9): fill-state counts, pending and blocked exits, indeterminate bars, stale marks, partial auctions, unresolved delisting cohort, utilisation, binding-constraint codes by equity level, price-basis and venue provenance flags. Liquidation uncertainty is shown as E_mid with E_low beside it. | I | — |

## 3. Options compared

| Option | Free-first gate | Fit to handoff | Effort / complexity | Key risk | Verdict |
| --- | --- | --- | --- | --- | --- |
| **A. EOD policy simulator, next-ATO fill, OPEN-only exits, raw-as-of-t checks (recommended)** | Pass (daily data + events endpoint on Community) | Matches §9.5 "after-close invalidations produce subsequent-session actions", "do not simulate intraday stop execution" | Medium: factor table, venue table, lot ledger, lock detector | Needs the events crawl; adjusted-only mode is a proxy | **Chosen** |
| B. Same as A but fills at day-VWAP proxy | Pass | Good; one convention for all exchanges | Low | Not executable at one price; HOSE ATO still is the real order | Runner-up |
| C. Resting intraday stops with same-bar ordering | Pass on 1m data from 2023-09 only | Contradicts §9.5/§10.3 unless the policy is pre-planned | High | 50% / 34% / 23% of first stop touches (3/5/7%) occur on entry day or T+1 when the shares cannot be sold [O] — fills would be fictional | Rejected as primary; sensitivity |
| D. Adopt a framework's default fills (vectorbt/backtrader/Qlib style) | Pass | No lot ledger, no T+2 phase, no lock detector (R04, ADR-002) | Low to start, high to patch | Hidden favourable fills | Rejected (ADR-002) |
| E. Close-price fill (ATC) as primary exit | Pass | Earliest legal exit post-2022-08-25 | Needs a CLOSE model nobody validated; UPCoM has no ATC | 29% of liquid HOSE floor closes are produced by the ATC itself | Sensitivity only |

## 4. Details and evidence (the simulator rule book)

Rule IDs are stable names for the code and the tests. Format: **condition → action → rationale → source/status → acceptance check**.

### 4.1 Calendar, phases and eligibility

| ID | Rule | Rationale | Source / status | Check |
| --- | --- | --- | --- | --- |
| R-CAL-1 | Sessions come from an **explicit stored list of trading dates** (not "days with ≥ 50 symbols traded" computed at run time); T+n counts sessions. | A partial crawl must not shift every settlement date. | O: derived calendar clean (1,707 sessions, 79 missing weekdays are all holidays, Tet 2020/2026 match VSDC) | Holiday-week tests |
| R-CAL-2 | Phases are `OPEN` (ATO), `CONT`, `CLOSE` (ATC). Primary fills use `OPEN` only. | No validated CLOSE model (E5). | Decision, §6 | A10, A11 |
| R-SET-1 | Lot eligibility: trade date < 2022-08-25 → eligible at (T+3, OPEN); trade date ≥ 2022-08-25 → eligible at (T+2, CLOSE) (afternoon) and so at (T+3, OPEN) in the open-only primary. Configurable `settlement_regime` for the sensitivity "T+3 open for all". | VSD Decisions 109/110/QĐ-VSD announced 2022-08-19, effective 2022-08-29 for trades from 2022-08-25; shares credited before 13:00 on T+2. | D (announcement level, ADR-002; regulation text not read) | A10 |
| R-SET-2 | Sale cash is spendable at the OPEN of `sale_session + 3` (`cash_release_lag`, parameter). | Brokers differ; T+3 open is conservative (limits capital turnover to ≈ 10/13 = 77% for a 10-session hold). | I (not verified) | A24, A23 |
| R-SET-3 | Live path: `sellable = min(ledger, broker_confirmed)`; broker state always wins. | Handoff §5. | D | A10 |
| R-SET-4 | A T+2 daily bar can say nothing about the morning (unsellable) versus afternoon; a stop/target touch on the T+2 session is `UNOBSERVABLE` — only the T+2 close is usable (ATC sensitivity). | Daily OHLC has no intraday ordering. | I | A14 |

### 4.2 Entries, exits, stops and the same-bar problem

| ID | Rule | Rationale | Source / status | Check |
| --- | --- | --- | --- | --- |
| R-ENT-1 | Entry at the next session's ATO: fill only if the row exists, volume > 0, open inside the saved interval, `lock == NONE`, and venue is HOSE with `VENUE_OK` (§4.6). | No look-ahead; A13. | O (daily open = ATO print 97.4%; first bar not 09:15 in 1.1% → no ATO match, not fillable at an ATO order) | A13 |
| R-ENT-2 | Fill price = open ± slippage (§4.8) on the raw-tick grid, rounded adversely to a whole tick. | Market-style fills at least 1 tick adverse. | A | A17 |
| R-ENT-3 | Open above the interval top → `SKIP_GAP_UP` (no chase). Open below the bottom → `SKIP_GAP_DOWN` flagged as invalidation. Intervals are ratios to the signal close. | A13; vintage safety (§4.5). | Decision | A13 |
| R-ENT-4 | Sizing uses **median-20 turnover and first-bar turnover as of t** — never the entry day's own volume. | Entry-day volume is look-ahead (flagged by risk and market-rules; the quant corrected it). | Decision | A18 |
| R-EXT-1 | Invalidation, stop, target and time exit are **evaluated on the close**; the exit order executes at the **earliest eligible OPEN** after the trigger. | §9.5; no CLOSE model; intraday stop execution is out of scope for an EOD product. | Decision (flips on resting-order scope) | A11 |
| R-EXT-2 | **Latch:** once a stop is triggered on a close the exit executes at the next eligible open even if the price has recovered. `reevaluate_before_exit = true` is the sensitivity. | A decision made on the close is a decision. Mean effect small (−4.93% latched vs −4.71% re-evaluated, 5% stop, n = 16,292 early triggers [O]); the tail differs (sd 4.9 vs 8.5 pp; p5 −13.4 vs −15.6 pp). | O / A | A11 |
| R-EXT-3 | Gap through a stop: fill at the open (+1 tick adverse), never at the stop price (7.7 / 10.2 / 14.2% of first stop triggers for 3/5/7% stops [O]). | Trap "stop price = exit price". | O | A11 |
| R-EXT-4 | A trigger with no eligible OPEN yet (k = 0/1 sessions after entry) is `BLOCKED_UNSETTLED`, not an exit; it is counted in the realism report. Half of all 3% stop triggers fall here (49.9% of first touches on entry day or T+1 [O]). | A11/A12. | O | A11 |
| R-EXT-5 | Time exit at day 10 writes a **label only**; the lot stays open, in equity and in risk, never cash, never forced out. If the exit is unfillable it stays pending. | §9.5 "do not erase an unsold position at the horizon". | D | A12 |
| R-EXT-6 | Exit-day row missing, volume 0, open locked or auction capacity zero → `EXIT_PENDING` carried to the next session. Pending exits use the same fill rules each session. | No fictional sale. | Decision | A11, A12 |
| R-EXT-7 | Partial exit (capacity or odd lot) leaves a pending remainder; the odd-lot remainder is `FILLED_EXCEPT_ODD` and is **not** counted as a failed exit. | Odd lots can only be sold as limit orders in specific sessions (R03). | D / I | A18 |
| R-SAM-1 | **Same-bar rule** (labels or the resting-order sensitivity only): both stop and target inside the bar's range → take stop-first, flag `AMBIGUOUS`, report both outcomes as a range. Never choose the favourable path. | A14. Stop-first is wrong 38.4% of the time but only in the pessimistic direction; both-hit bars are rare (entry-day 0.35% of events for 3%/5%, daily-only 1.15%, peak 2.4% in 2022). | O (calm 1m-era sample; no 2022-like regime in 1m data) | A14 |
| R-POS-1 | **One position per name.** A held name is not re-entered until FLAT (`SKIPPED_HELD` logged). Horizon, stop and target are per position; lots only carry settlement eligibility. Add/roll is a sensitivity. | A guessed scanner signal re-fires within 10 sessions on a held name 90.2% of the time [O, red team]; per-lot stops would sell lots at different phases. | Decision (flips if the real signal is low-turnover) | A10, A24 |

### 4.3 Limit-lock detector (one spec, entry and exit)

Inputs: raw (or ratio-equivalent) bar, previous close, venue as of the date, raw tick, tolerance of **one raw tick**.

| ID | Rule | Status |
| --- | --- | --- |
| R-LCK-1 | Buy is blocked if the fill price is ≥ ceiling − tolerance; sell is blocked if the fill price is ≤ floor + tolerance. Same test at OPEN and CLOSE. Ceiling rounds **down**, floor rounds **up** (O, grid-verified rows). | O |
| R-LCK-2 | Output `NONE` (may fill), `LOCKED` (no fill, φ = 0, flagged), or `INDETERMINATE` (no fill, flagged). Indeterminate when: floor unknown, reference invalid, UPCoM at the CLOSE phase, session gap > 1, first listing day or first day after a suspension, |return| beyond the band by more than 2%, inconsistent bar, venue not OK, **or the row is an ex-date** unless the price is at least 1 tick beyond the limit (the vendor reference is unrounded; the exchange rounds to a tick; on 38 FPT/HPG/VNM ex-dates the ceiling differs by ≥ 1 tick in 9 and the floor in 4; max reference rounding 0.11% [O, CA]). | O / D |
| R-LCK-3 | Tiers are **flags only**, they never drive fills: T1 rigid (open = high = low = close = limit), T2 (open and close at the limit), T3 (close at the limit). Measured on liquid HOSE: close at ceiling/floor 2.66% / 2.68% of rows; only 12.6% of ceiling closes are hard locks (touched by 11:30, never left, pinned ≥ 50% of the session); the tolerant close-at-limit rule misses 0 of 216 hard-lock days with ≈ 12% false positives; T1 has 100% precision, 57% recall on hard-lock days. | O |
| R-LCK-4 | φ = 0 (no fill) is the default even on the ATC phase although 98% of ATC floor-close sessions still have prints; queue position is unknowable (median volume at the limit on a T1 day = 174× / 302× a 0.1%-of-turnover order, ceiling/floor). Regime flag: before the KRX-era change (≈ 2025-05, TCBS pages dated 2025-05-05/06, effective date not established) ATO/ATC outranked resting limit orders; φ = 0 stays conservative in both regimes. | O / D (press and broker, no primary exchange text) |
| R-LCK-5 | After a locked close the next open gaps by more than 2% in 47.7% (ceiling) / 54.7% (floor) of cases, > 5% in 15.9% / 30.4% — a pending exit **carries the gap loss**, it does not exit at the locked price. | O |
| R-LCK-6 | ATC creates the floor close more often than the ceiling close (29% of liquid HOSE floor closes vs 11% ceiling closes are ATC-produced; the last continuous price was above the floor). Therefore a floor close does not by itself prove the open was blocked intraday. | O |

### 4.4 Capacity, lots and caps

| ID | Rule | Rationale | Status |
| --- | --- | --- | --- |
| R-CAP-1 | Order cap = 0.1% of **median-20 raw turnover as of t** (handoff gate). In shares the cap is price-free and exact (`0.1% × median-20 volume`, volume is raw). Quantity is floored to 100 raw shares; below one lot → `UNFUNDED_LIQUIDITY`; **never round up**; odd lots never for new entries. | A18. Median cap VND 37–45m (IQR 21–111m) on the adjusted panel; below 3 lots in 2.75–3.4% of events, 6.9% at f = 0.69, 24.8% at the hypothetical f = 0.31 bound. | O |
| R-CAP-2 | **Auction capacity:** fill quantity at the open = `min(order, 0.25 × median20(first-bar turnover) / price)`, floored to a lot; the unfilled remainder is dropped (no chase) and recorded `PARTIAL_AUCTION`. First-bar data exist only from 2023-09; before that use `auction_share = 1.34%` of median-20 day volume (HOSE median; q10 0.28%) — **A**, sensitivity at q10. Observed: with only the 0.1% cap the order exceeds 25% of the opening print in 14.7% of events and 100% in 2.5% (HOSE); HNX 43.8% / 18.4%. | The 0.1% cap is not an auction-capacity statement (red team D5). | O / A |
| R-CAP-3 | HNX/UPCoM have no ATO. The first bar carries a median 0.23–0.33% of day volume. They are therefore **not** filled at "open"; HNX uses the VWAP proxy under the same participation test (§4.6). | — | O |
| R-CAP-4 | Sizing at the research level is run on an **equity grid {100m, 500m, 2bn VND}** and the binding constraint (`bind` code) is reported. The 0.1% cap binds in 28% / 60% of events at E = 200m / 500m, 79% at 1bn, 98% at 5bn; the median event is unconstrained only below ≈ 365m VND, and the cap is VND 10m per order at the VND 10bn gate. | Heat, name cap, cash and A24 priority rarely bind at realistic equity; A16 leaves equity unknown. | O |
| R-CAP-5 | Sequential reservation (A24): priority key `(−score_rank, risk per VND ascending, −median turnover, sha256(symbol‖date‖run_id))`, first-fit, no backtracking; a candidate that does not fit is `UNFUNDED` with a binding code (`CASH`, `NAME_CAP`, `SECTOR`, `HEAT`, `LIQUIDITY`, `LOT`). Cash released by a gap-skip at the open is **not** reallocated in the primary; reallocation from the ranked residual list is a sensitivity (it is knowable at the open, so no look-ahead). Scores are rounded to 1e-9 or converted to ranks before sorting. | With 12 candidates per day for ≈ 3 slots, P(at least one of the funded 3 skipped at ±2%) ≈ 30%: idle cash lowers exposure, not per-trade expectancy. | O / Decision |

### 4.5 Price basis and corporate actions (answers Q7, A15)

**Observed facts about the vendor series** (E6, E7; detail in `docs/data_capabilities.md`):
- Prices are adjusted for cash dividends as well as stock distributions; the corporate-actions engineer reproduced the vendor's factor steps to four decimals on 38 FPT/HPG/VNM ex-dates.
- Volume is not adjusted (every 2020 volume of FPT/HPG/VNM is a multiple of 10 on all 252 sessions), so adjusted close × volume understates turnover.
- Only ≈ 16% of 2020 rows and 60% of 2026 rows lie on the raw tick grid; with cash and stock events the raw price was rebuilt exactly on four liquid HOSE symbols (100% of 6,828 rows on the grid).
- The database holds **one** price vintage (batch `bf-20261105`, 2,479,049 rows) and one universe snapshot [O, red team]. An adjusted 2023-01 close sits a median 18.5% (p90 54%) below the as-then raw price; 2025-01 is 7.4% (p90 32%) [O, from 174–192 resolved symbols, partial factors].

| ID | Rule | Rationale | Status |
| --- | --- | --- | --- |
| R-PX-1 | **Ratio quantities are point-in-time safe on adjusted prices:** returns, ranks, RSI, ATR/close, stored plan intervals and stop distances (as ratios to `close_t`). Every later ex-date multiplies all bars ≤ t by the same factor. | Derivation (no data needed); red-team check. | I |
| R-PX-2 | **Absolute quantities use `raw_t = adj_t / F_after(t)`** from a versioned factor table (`event_id`, `ex_date`, `factor`, `kind`, `known_at`, `source`): turnover gate, 0.1% cap in VND, lot count, tick tier, band checks that use prices, VND cash. Until the table exists, mark rows `ADJ_PROXY` (VND/tick checks are invalid) or `RAW_ESTIMATED` (grid-fit factor); `RAW_UNRESOLVED` (rights issue without subscription price, etc.) is excluded from the executable stratum and counted. | The adjusted gate leaks future corporate actions: at 2020-12-30 it passes 55 names vs 76 on raw turnover (+38%), 2021: 100 vs 116, 2022: 54 vs 56, 2023: 55 vs 60, 2024: 61 vs 65, 2025: 57 vs 57 [O, 192 of 477 symbols, grid-fit f]. Median raw/adjusted turnover of adjusted passers 1.69 (2020), 1.44 (2021), 1.06 (2025). **Do not compare 2020–22 against 2023+ on the adjusted gate.** | O |
| R-PX-3 | Tick tier from the adjusted price is wrong for 37% / 31% / 21% / 15% / 6% / 2% of HOSE symbol-dates in 2020 / 2021 / 2022 / 2023 / 2025 / 2026; the median tick/price is overstated by 1.18× (2020) to 1.00× (2026), so "one tick ≈ 19 bps" mixes eras (raw vs adjusted-proxy 13.0 vs 16.5 bps in 2020, 11.2 vs 15.3 in 2021, 16.8 vs 17.1 in 2026). | Spread proxy needs raw tick over raw price. | O |
| R-PX-4 | **No explicit dividend adds** to returns (total-return series). Cash dividends inside a hold are booked at the ex-date in the series (reality: cash at the payout date, minus personal income tax, **A**: 5% rate not verified); show a `DIV_TIMING` note, do not model separately in Phase 1. | A15 "no double dividend". | O / A |
| R-PX-5 | **`CA_WINDOW` stratum:** any entry whose planned hold (entry to latest possible exit including pending) spans a share-changing ex-date (stock dividend, bonus, split, reverse split, rights, conversion) is excluded from the **executable lot-level headline** and reported with its count; it stays in the ratio-based return analysis with a flag. Cash-only windows stay in. Reported: 0.6–4.1% of 10-session windows (VNM 0.6%, HPG 3.5%, FPT 4.1%). The corporate-actions engineer gives up a default exclusion around *rights* ex-dates (it becomes a sensitivity); the red team's broader share-changing exclusion is adopted instead because adjusted-only mode has no share ratio `s` and a bonus share count at the listing date lags the ex-date (oversell and odd-lot remainder, A15 case below). | Moderator decision; measure the excluded set's return before keeping exclusion (§7). | O (rates) / Decision |
| R-PX-6 | On an ex-date a saved raw interval is **re-based on the exchange reference**; the simulator compares ratios. Live alerts must do the same (a raw comparison skips as gap-down, an adjusted comparison fills: ≈ 1% of entries). | A13/A15. | I |
| R-PX-7 | The events crawl scope: liquid candidates, the 34 no-price delisted symbols, and every symbol with a `MOVE` or `SUSP` row (≈ 500 calls at ≥ 10 s pacing). | Needed for R-PX-2 and R-VEN-1. | Proposal (needs user go-ahead) |

### 4.6 Venue, exchange scope and states

| ID | Rule | Rationale | Status |
| --- | --- | --- | --- |
| R-VEN-1 | **Venue is a date-versioned input**, never `symbols.exchange` (a current snapshot; 204 delisted names read `DELISTED`; HNX → HOSE moves are reported for 2026-12-28, unconfirmed). Evidence ladder: (1) events `MOVE`/`NLIS` rows (effective date = `display_date1`, announcement = `public_date`; also yields the venue of delisted names: "Delists shares from HOSE" for VIS effective 2022-04-22); (2) 1-minute time-of-day (bars before 09:15 or after 14:45 imply not HOSE; error rate on current HOSE names 1.4% of sessions); (3) band-fit **contradiction** (|ret| in (7.25%, 10.25%] implies HNX/UPCoM; 99.3% accuracy on 9,050 symbol-quarters with 1m data, 54.9% coverage); (4) snapshot. | 25 of 408 current HOSE names have non-HOSE evidence at some time; 79 symbol-quarters (41 current-HOSE symbols, e.g. ACB, SHB, VIX) show ≥ 2 days at 7–10% and none above 10%. | O |
| R-VEN-2 | The band-fit detector is **one-sided**: it can reject HOSE, never confirm it. Unresolved venue → current exchange + `VENUE_UNVERIFIED`; band-fit `NOT_HOSE` overrides it. Rows with unresolved venue are **out of the HOSE headline** (counted). For the lock test of unresolved rows use the **narrowest plausible band (7%)** with `VENUE_INFERRED` — a HOSE name mislabelled HNX/UPCoM would otherwise make a 6.9% ceiling close look ordinary and *fill* locked trades, while the reverse error is caught by the "beyond band by > 2%" test. | Red-team D6: wrong venue is optimistic exactly where the lock matters. | O / Decision |
| R-VEN-3 | **Delisted names are not dropped for lack of venue.** Venue from the delisting event text or the last non-`DELISTED` evidence; otherwise `VENUE_UNKNOWN_SURVIVORSHIP`, a separate stratum entered under the most restrictive band. 204 delisted names are 2.06% of gate name-sessions (5,024 of 243,723) — dropping them is survivorship bias created by the rule. | — | O |
| R-VEN-4 | **Scope:** HOSE = headline executable; HNX = separate "proxy" stratum (VWAP fill, 2× costs and the same participation test); UPCoM = excluded from executable evaluation and counted (no ATO, no ATC — the close is the mean of the last-15-minute trades [D, secondary source, not verified on data], so any CLOSE-phase fill is `INDETERMINATE` and the reference price differs). All three are **reported separately, never pooled**; a pooled number appears only as a labelled sensitivity. HNX + UPCoM are ≈ 18% of liquid name-sessions in 2023–26 and 17–26% in 2021–22. **Dissent recorded:** the quant wanted all three exchanges in the primary with capacity caps and a 2× factor; the market-rules analyst wanted HOSE only. The moderator's compromise reports HNX and UPCoM rather than hiding them. | Both sides' evidence; signals can still be ranked on all exchanges (ranking quality is evaluated separately, §9.3). | Decision |
| R-STA-1 | Honest states, never inferred from absence: `TRADED`, `NO_TRADE_ROW` (volume 0), `NO_ROW`, `PRICE_WITHOUT_VOLUME`, `HALT_UNKNOWN` (no-trade run of ≥ 3 sessions), `DELISTED_EFFECTIVE`, `VENUE_MOVE`. `SUSPENDED` is reportable **only with an event**. The `SUSP` event code is overloaded: in the 9 probed symbols it carries delistings, registration cancellations and venue-shift notices; no pure trading halt was seen; no halt feed was found. | Data patterns do not separate halt from no-trade: 215 no-trade runs among 142 liquid names (length 1: 112, 2: 41, 3–4: 26, 5–9: 26, ≥ 10: 10); 22–40% of resume days have |ret| > 7% regardless of run length. No market-wide provider outage (≥ 118 of ≈ 134 liquid names traded every session). | O |
| R-STA-2 | A last row is **not** a delisting date: 62 of 204 priced delisted names carry a stale zero-volume tail. Exit-end date = event effective date if present, else `UNKNOWN`. | — | O |
| R-STA-3 | Stale mark: flag at age ≥ 5 sessions; `DELISTED_UNRESOLVED` marks (see §4.8). Entry day with no row → no fill; exit day with no row → pending. Exit-day no-trade is rare (0.065% of HOSE gate entries; median 3 sessions, p90 8.7, max 126), so the pending machine is a tail device, not a mean driver. | — | O |

### 4.7 Pending-exit state machine

`EXIT_TRIGGERED → ORDER_ELIGIBLE → FILLED | PARTIAL_AUCTION → … | BLOCKED_LOCK | BLOCKED_UNSETTLED | BLOCKED_NO_ROW | EXPIRED_UNRESOLVED | FILLED_EXCEPT_ODD`.
Each state persists across sessions, stays in equity and in risk, and is carried to the report. `EXPIRED_UNRESOLVED` is used only for delisting/no-data after the event date and gets a marked value (§4.8), never silent removal.

### 4.8 Costs, marks and the risk band

| ID | Rule | Status |
| --- | --- | --- |
| R-COST-1 | **One cost ledger.** The fill price carries slippage and impact; the ledger carries commission, exchange fee and sale tax only. Today's code draft subtracts a flat slip after a price that already carries slippage (double count); the A17 figure 29,931,000 (30,000,000 sale, 0.1% tax, flat 0.1% slip) is gross of that and must be recomputed (§Tests). | O (code review) |
| R-COST-2 | Per side: `half_spread = k × tick_raw/price_raw` (k = 1) + `impact = Y × σ20 × sqrt(Q/V20)` (Y = 1; 6.5 bps at the 0.1% cap); non-HOSE ×2. Danyliv: an additive cost may double count; fills at an auction clearing price are charged the haircut as deliberate conservatism, which overlaps the measured +14 bps open-vs-VWAP bias — **do not add the two**. | A (parameters); sensitivities k ∈ {0, 1, 2}, Y ∈ {0, 1, 2} |
| R-COST-3 | Fee/tax table is **era-versioned** (`tariff_version` in the run id). TCBS zero commission starts 2023-01-01 (R03-S13) and the 0.03% fee dates from 2025-07-01 with row-specific dates (R03-S15); 40% of 2020–26 gate entries (76,519 of 191,512) fall before 2023 where commission is **unknown**. A backtest with today's tariff is a counterfactual and must be labelled. Sale tax 0.1% (handoff, R03) remains to be confirmed against current law. Zero commission is a parameter (A17: tax, other charges and slippage remain). | D / U |
| R-RSK-1 | **E_mid** (last mark, costs ignored beyond the ledger) drives unit value, TWR, drawdown gates, promotion and returns. **E_low** is a separate liquidation-stress column: `E_low = last × (1 − z σ_d √(stale + days_to_liquidate + blocked)) − costs`, z = 1.64, k = 2 locked sessions (**A**); for BLOCKED/STALE positions only it also feeds sizing. The hard floor-chain bound `last × (1 − band)^k` is shown separately from the statistical band. | Red-team D7: routine E_low haircut is exposure × 1.64σ = 0.8–1.7 pp of equity at 30% exposure with no price move (σ20 median 2.3%, top-RS decile 3.0%, monthly median 1.3–4.2%), against 4%/6% gates — every entry opens with a drawdown and the gate chatters; promotion on E_low penalises exposure, not realised risk. |
| R-RSK-2 | k = 2 is a median, not a conservative choice: first floor closes of liquid HOSE (n = 3,969) realise first unlocked open −1.7% mean, p5 −6.9%, p1 −14.2% (1.6% worse than the −13.5% chain); but on **one-price (H == L) first floor days (n = 37 only)** mean −9.6%, p5 −37.9%, 28.6% worse than the k = 2 band, 43% with a run ≥ 3. Floor-run share ≥ 3 sessions was 10% in 2022, 8.5% in 2025. Use k ∈ {1, 2, 4, 5} as sensitivities with the empirical run-length table. | O (small sample) |
| R-RSK-3 | `DELISTED_UNRESOLVED` marks, three sensitivities `{last print, 50% of last print, 0}`; **headline 50%** (A). Observed: 83% of 167 delisted names with ≥ 15 trades closed ≤ −6.75% at least once in their last 10 traded sessions, 51% at least three; median last-20-session return −19% (p10 −52%); terminal ratio (last close / trailing-250-trade high) median 0.36, below 0.25 for 33%, below 0.10 for 7% (n = 166; the 19 gate passers: median 0.16). Mean effect on aggregate expectancy is small (33 gate entries = 0.0135%, −12.5% mean to last print: ≈ −0.2 bp at the last print vs ≈ −1.2 bp at a zero mark) — it is a tail event on one tiny position. The corporate-actions engineer proposed ≈ 0.1 for E_low; the zero stays a named stress tail. | O / A |
| R-RSK-4 | Delisted-by-last-trade-year shows a coverage ramp: 2021: 5, 2022: 26, 2023: 55, 2024: 27, 2025: 39, 2026: 32, none in 2020; 34 names have no bars at all (events work for them: effective date for BLU and VIS, none for DKH). Early years are survivorship-biased; the report must say so and never call the result "survivorship-free". Proxy: ≈ 3 of the 34 may have passed the gate (9.3% of the priced delisted did). | O / I |
| R-RSK-5 | Cash-flow accounting (A23): unit-value TWR with flows booked at the close on E_mid units; a withdrawal is capped at **settled cash** or raises a negative-cash flag. Drawdown is computed on the unit-value series (a deposit during a drawdown: naive 0% vs TWR 10%). | I |

### 4.9 Reproducibility and reporting

| ID | Rule | Status |
| --- | --- | --- |
| R-REP-1 | **Run identity** hashes: DB batch ids and file sha256 (or `max(retrieved_at)` + row counts), the factor table, the venue table with its evidence-ladder version, the explicit calendar, tariff and rule tables (cutover dates, tick tiers, band constants), the full config as canonical JSON, model file hash and score precision, code git sha with pandas/numpy/lightgbm versions, seeds. Money in integer VND, quantities in integer shares, prices in integer ticks (or `Decimal`). `floor_to_lot` uses integer/`Decimal` arithmetic (the current `+1e-12` epsilon would round 2.9999999999995 lots up, violating "never round up"); float risk is otherwise small (0 of 200,000 disagreements vs Decimal). | O |
| R-REP-2 | **Execution-realism block** in every simulator report: counts of `NO_FILL` by code (`LOCKED`, `INDETERMINATE`, `NO_ROW`, `ZERO_VOLUME`, `GAP`, `UNFUNDED_*`, `PARTIAL_AUCTION`, `SKIPPED_HELD`, `CA_WINDOW`, `RAW_UNRESOLVED`, `VENUE_*`), pending/blocked exits and their age, `AMBIGUOUS` bars with the [stop-first, target-first] range, stale marks, unresolved-delisting cohort, utilisation (mean exposure and idle-cash share), binding-constraint codes by equity level, price-basis provenance (`ADJ_PROXY` / `RAW_ESTIMATED` / raw), venue provenance, tariff era, and results split by era (2020–22 vs 2023+) and exchange. | I |

### 4.10 Sensitivity scenarios (all run; the headline is the primary)

| # | Dimension | Variants |
| --- | --- | --- |
| S1 | Fill convention | ATO (primary) / day VWAP + 1 tick / next close |
| S2 | Exit phase | OPEN-only (primary) / T+2 ATC with lock test (post-2022-08-25) / T+3 open for all lots |
| S3 | Stop semantics | EOD latched (primary) / EOD re-evaluated / resting intraday stop (1m era only; same-bar stop-first) |
| S4 | Same-bar | stop-first (primary) / target-first / close-direction |
| S5 | Gap interval | ±1% / ±2% / ±3% of the previous close; skip vs wait one session |
| S6 | Costs | k, Y ∈ {0,1,2}; non-HOSE multiplier 1× / 2×; fee tariff era (today's tariff as a labelled counterfactual) |
| S7 | Cap | 0.05% / 0.1% / 0.2% of median-20 turnover; auction share q10 / median |
| S8 | Touch vs trade-through | touch / one-tick trade-through (14–16% of target-touch days are touch-only [O]) |
| S9 | Lock | floor-lock pending 1 / 3 / 10 sessions; tolerance 0 / 1 tick |
| S10 | Position policy | one per name (primary) / add and roll |
| S11 | Reallocation | none (primary) / next ranked candidate at the open |
| S12 | Delisting mark | last print / 50% / 0 |
| S13 | Risk band | z ∈ {1.28, 1.64, 2.33}, k ∈ {1, 2, 4, 5}; E_mid vs E_low |
| S14 | Venue | HOSE only / + HNX / + unverified venue with 7% band |
| S15 | Equity | 100m / 500m / 2bn VND |
| S16 | Price basis | raw-as-of-t (once the table exists) vs `ADJ_PROXY` |
| S17 | Era | 2020–22 vs 2023+ |
| S18 | Cash lag | T+3 open (primary) / T+2 close |

### 4.11 Given / When / Then tests

All money figures are VND; dates are real trading dates (calendar from the stored list). Prices below are raw.

**A10 — lot-aware sellability**
- *Given* L1 = 200 sh bought at the open Mon 2026-11-02 and L2 = 100 sh bought at the open Tue 2026-11-03 (new regime), a stop triggered on the Tue close, **When** the simulator looks for the exit, **Then** Wed 11-04 open sells 0 (L1 sellable from the T+2 afternoon, L2 from Thu), and the primary exits at Thu 11-05 open: sells L1 (200) and, because L2 is still not eligible until its own T+2 afternoon, L2 stays pending and sells Fri 11-06 open. Under the per-position stop (R-POS-1) the trigger is latched for both lots; the report shows two exits for one position.
- *Given* a buy on Wed 2022-08-24 (old rule: T+3) and one on Thu 2022-08-25 (new rule: T+2 afternoon), exit trigger on the Fri 2022-08-26 close, **When** exits are simulated under the ATC sensitivity, **Then** the 08-24 lot is eligible Mon 08-29 open, the 08-25 lot Mon 08-29 ATC at the earliest in the sensitivity and Tue 08-30 open in the primary. The cutover is by **trade date**.
- *Given* sellable 300 per the ledger but 100 per broker (live path), **Then** sellable = 100.

**A11 — stop crossed while the shares cannot be sold**
- *Given* entry 100, stop 95, d1 low 94 and close 98, d2 close 99, d3 open 92, **When** the policy evaluates on closes, **Then** no stop trigger on d1 (close above stop; `INTRADAY_TOUCH` logged); no trigger on d2; no fill at 95. A close at 94 on d1 → `EXIT_TRIGGERED`, state `BLOCKED_UNSETTLED` on d2 (open not sellable), exit at the d3 open = 92 (+ slippage), realised −8%, **not** −5%.
- *Given* d3 is a floor-locked open, **Then** the exit stays `BLOCKED_LOCK`, the position stays in equity at the E_mid mark and in E_low.

**A12 — floor lock**
- *Given* the exit session's open is within one tick of the floor on HOSE, **Then** no fill, `EXIT_PENDING`, equity includes the position at the mark; the next open carries the gap loss (47.7–54.7% of locked closes gap by more than 2%).
- *Given* a one-price (H == L) floor day on a name with unresolved venue, **Then** `INDETERMINATE`, no fill, venue band 7% applied, `VENUE_INFERRED`.
- *Given* the position remains locked beyond the 10-session horizon, **Then** a label is written, the lot is not closed and not marked as cash.

**A13 — gap outside the interval**
- *Given* previous close 30,000, interval ±2% (29,400–30,600), open 30,900 (gap up), **Then** `SKIP_GAP_UP`, no fill at 30,000, no chase.
- *Given* a cash dividend 1,500 going ex tomorrow, previous close 30,000, **When** the open is 28,500 (the exchange reference), **Then** the plan is re-based on the reference and the entry is judged against 28,500 ± 2%; the adjusted-series ratio and the live raw comparison agree.
- *Given* 3 funded of 12 candidates and two gap-skips, **Then** the primary leaves the cash idle (utilisation reported); the reallocation sensitivity funds the next ranked candidate at the open.

**A14 — both stop and target reachable in one bar**
- *Given* a T+1 bar touching both stop and target, **Then** neither is executable (shares unsold); only the close is evaluated.
- *Given* a T+2 bar touching both, **Then** `UNOBSERVABLE` for the touches; use the close.
- *Given* a resting-order sensitivity bar where the open is strictly between stop and target and both are reached, **Then** stop-first, `AMBIGUOUS`, range reported.

**A15 — corporate action in the hold**
- *Given* 150 sh and a 20% stock dividend going ex inside the hold, **Then** the entry is in the `CA_WINDOW` stratum (excluded from the executable lot-level headline, counted). If simulated anyway: 30 bonus shares arrive at the listing date (lag A), the exit sells 100 round + `FILLED_EXCEPT_ODD` for the 80 odd and never reports a failed exit.
- *Given* a cash-only dividend inside the hold, **Then** the total-return series applies it once; no explicit dividend add; `DIV_TIMING` note.
- *Given* a rights issue lacking the subscription price, **Then** `RAW_UNRESOLVED`, excluded and counted.

**A17 — zero commission, other costs remain**
- *Given* a 30,000,000 sale at the filled price, commission 0, sale tax 0.1% (30,000) and the draft tariff's other charge of 0.03% (9,000; R03-S15, from 2025-07-01, to be confirmed), **Then** the ledger gives 29,961,000; slippage and impact are in the fill price only, so the net is **not** reduced again by a flat slip. (The earlier draft's 29,931,000 additionally deducted a flat 0.1% slip (30,000) after a price that already carried slippage: a double count. The test asserts that costs other than commission are present and that nothing is deducted twice; exact rates stay parameters.)

**A18 — below one lot**
- *Given* cap 10,000,000 and a 200,000 VND raw price → 50 shares → `UNFUNDED_LIQUIDITY`, no round-up; *Given* the same stock on adjusted-only mode at 0.31 × raw → the simulator must **not** claim 161 shares — `ADJ_PROXY` and the lot check on raw price; *Given* 130 sh after a bonus, the 30 odd are `FILLED_EXCEPT_ODD`.

**A23 — deposit / withdrawal**
- *Given* equity 1,000m = positions 500m + settled cash 100m + receivable 400m (sale yesterday) and a 300m withdrawal at the close, **Then** the withdrawal is capped at the 100m of settled cash (or a negative-cash flag); TWR deducts the flow on E_mid units; a deposit during a 10% drawdown yields TWR drawdown 10%, naive 0%.

**A24 — three simultaneous buys**
- *Given* 12 candidates, room for 3, cash binding (equity in the 100–300m band), **Then** the priority key selects three; the rest are `UNFUNDED` with `CASH`/`HEAT`; reversed order and 200 random permutations of the tie-break are reported as sensitivity; a held name among the candidates is `SKIPPED_HELD`.

**Holiday and venue cases**
- Tet 2020: sessions 01-22 and 01-30, buy 01-21 → T+2 = 01-30 by session count. 2026-02-12 → 02-23 and 2025-12-30 → 2026-01-05 follow the VSDC examples (R03-S19, S17).
- *Given* a name labelled UPCoM in 2021 that moved to HOSE before 2023-09, **Then** the event table (not the snapshot) provides the venue; if absent, `VENUE_UNVERIFIED` → out of the HOSE headline.

## 5. Impact on the handoff

- **Acceptance checks affected (§14):** A10 (lot eligibility is by trade date, primary exit OPEN), A11 (EOD trigger, pending until an eligible open), A12 (detector and state machine), A13 (ratio plans, ex-date re-base), A14 (not a same-bar problem under EOD evaluation; stop-first range for the resting-order sensitivity), A15 (`CA_WINDOW`, `FILLED_EXCEPT_ODD`), A17 (one place for slippage; era-versioned tariff), A18 (lot check on raw price), A23 (withdrawal capped at settled cash; E_mid units), A24 (cases must make cash bind).
- **Proposed handoff changes (proposal only):**
  - §5 table row "Settlement": add "Before 2022-08-25 trades are first sellable at the T+3 open; from that trade date the shares are sellable in the T+2 afternoon (so the earliest sale on a daily bar is the T+2 ATC and **not** the T+2 open). Cash reuse lag is a parameter." — ADR-002/VSD.
  - §5: add a row "Corporate-action price basis": "Vendor prices are adjusted for cash dividends and stock distributions and volume is not; do not add dividends again; compute lot/tick/band/VND checks on raw prices reconstructed from events (`raw = adj / F_after(t)`)". Reason: this session's data check (data_capabilities.md).
  - §9.5, after the intraday sentence: "Invalidation is evaluated on the close; the exit executes at the earliest eligible OPEN; same-bar ordering applies only to resting-order sensitivities and labels."
  - §9.5: add "Report HOSE, HNX and UPCoM results separately; unresolved venue, `CA_WINDOW` and unresolved-delisting cohorts are counted, never silently dropped."
  - §11 sizing: "The VND 10bn gate's 0.1% participation cap is VND 10m per order and binds before the 10% name cap above ≈ VND 100m equity; research runs use an equity grid."
  - §14 A17: replace the quoted net amounts by "slippage and impact only in the fill price; fee and tax only in the ledger".
  - §16 (open decisions): add one position per name; stop semantics (EOD vs resting orders); the delisting mark; E_mid vs E_low for gates.
- **Input for `docs/data_capabilities.md` / ADRs:**
  - Already added this stretch: adjusted-with-dividends, unadjusted volume, turnover understated (data_capabilities.md "Price units / adjustment", "Corporate actions", delisted rows).
  - Candidate **ADR-003 (price basis and versioned corporate-action factor table)** and **ADR-004 (EOD policy simulator: stop semantics, exit phases, state machine)**; both Proposed.
  - Candidate input for R05/R06: store `ca_event`, `ca_factor`, `venue_history` tables and the explicit calendar; store plan intervals as ratios.

## 6. Risks and traps found

- **Price-vintage trap:** the database has one vintage; any absolute level (turnover gate, cap, lots, ticks) computed on the adjusted series leaks **future corporate actions** into the universe of past dates (names with large later stock dividends look illiquid in 2020–22). Falsification test for the point-in-time claim: crawl one name with a known ex-date, diff the bars before and after the ex-date (if the vendor re-adjusts at announcement, even ratios inside the window move).
- **Venue label trap:** the `exchange` snapshot used as history, and the wrong-venue error being **optimistic** at the lock test.
- **Settlement trap:** treating the T+2 open as sellable, or the T+2 daily bar's stop touch as observable. Early triggers are common: first stop touch on entry day or T+1 in 49.9% / 34.2% / 23.2% of first touches for 3/5/7% stops (targets 44.8% / 28.4% / 9.7% on k ≤ 1) [O, 191,512 HOSE gate entries]. Naive fill (stop price or open) vs first eligible price: mean delta ≈ 0 (−0.01 / +0.19 / +0.50 pp) but p10 −6.4 / −7.0 / −7.2 pp; 28.5–29.5% of early triggers exit more than 2 pp worse than the stop; 52–55% of early triggers have a T+2 close back above the stop.
- **Capacity trap:** 0.1% of median turnover is not an auction-capacity statement (14.7% of events exceed 25% of the HOSE opening print).
- **Spurious era trend:** spread/tick proxies on adjusted prices drift with time; compare eras only on raw-basis quantities.
- **Optimism sources not removable with this data:** no queue position, no intraday order, no halt feed, matched vs negotiated volume unknown (the 0.1% cap assumes matched), HNX post-close mechanics unresolved.
- **Calm-sample calibration:** all 1-minute measurements (same-bar truth, ATO share, interval misses) come from 2023-09 to 2026; there is no 2022-like regime in the 1-minute data.
- **Signal assumptions:** the repeat-signal rate (90.2%) and interval-miss rates of scanner-like signals use the red team's *guessed* signal families (top-decile 20-session return with close above SMA50; breakout + volume surge); re-measure with the real signal. Buy-side φ = 0 bias: ceiling-open signals are 1.1% / 0.8% of those signals and the 10-session mean return is unchanged to within noise [O].
- **Small samples:** one-price floor days n = 37; the venue detector validated on one symbol's events (VND) plus 9,050 symbol-quarters; events probed on 9 symbols; gate-bias numbers from 192 of 477 symbols with sparse-window factors.
- **Data-quality items already in R02:** 32.5% zero-volume rows, 62 of 204 delisted names with a stale tail, two identical series (MES, PX1).

## 7. Open questions

- **Answerable later by research:**
  - Crawl `events()` for liquid candidates, the 34 no-price names and every `MOVE`/`SUSP` symbol; build the factor and venue tables; re-run the gate-bias and tick-tier measurements on exact factors.
  - Verify the vendor re-adjustment timing (announcement vs ex-date) with one fresh crawl.
  - Primary-text checks: VSD Decision 109/110/QĐ-VSD body (credit before 13:00, T+2 afternoon), HOSE/HNX rules on KRX matching priority and its commencement date, HNX post-close, UPCoM close definition, odd-lot sale sessions, current sale-tax rate, personal income tax on dividends, the Circular 145/2026/TT-BTC effect (effective 2026-11-16).
  - Whether `volume` is matched or total (negotiated deals inflate turnover and the cap).
  - Calibrate the half-spread and impact on VN data if any primary study exists (none found).
  - Measure the return of the `CA_WINDOW`-excluded set before keeping the exclusion.
  - Re-run D2/D11 measurements on the real scanner signal when it exists.
- **Needs user input or real credentials:**
  - Product owner: stop semantics (EOD default vs resting broker conditional stops), one position per name, delisting headline mark (50%), E_mid vs E_low for gates, scope (HOSE headline).
  - Permission to run the events crawl (≈ 500 calls, ~1.5 h at the 10 s pacing, a few percent of the 24 h quota; the user's own terminal and key).
  - The pre-2023 commission schedule the user actually paid, if they want a non-counterfactual cost era.

## Discussion record

**Method.** Four independent position papers (execution quant, market-rules analyst, risk engineer, corporate-actions/data engineer), a moderator digest of conflicts, one cross-examination round (the quant, rules and risk replies; the corporate-actions reply last), then a red-team reviewer over the combined design, and moderator synthesis. Evidence scripts are in `research/notes/R09_evidence/`.

**Agreements reached in round 1.**
- One lock-detector spec (adverse-side test on the fill price; three outcomes; tiers become flags) — the quant, rules and risk accepted it; the risk engineer's proposal to use tiers to forecast lock length in E_low was kept only as a report flag.
- Phase-consistent exit rule ("execute at the earliest (session, phase) at/after trigger where lot eligibility is met"), a single `ExecutionAssumptions` config, HOSE-only headline.
- Entry-day-turnover look-ahead: all roles agree sizing must use median-20 as of t; the quant corrected it.
- The quant's settlement sensitivity "T+2 open" was corrected (not allowed under the verified rule).

**Resolved by the moderator after the red team (and why).**
| Conflict | Decision | Reason / evidence |
| --- | --- | --- |
| Primary exit phase: T+3 open (quant, red team) vs T+2 ATC (rules, risk) | **OPEN-only primary**, ATC a sensitivity | Nobody owns a validated CLOSE model; UPCoM has no ATC; the rule makes the primary independent of the settlement regime |
| Stop semantics: resting intraday vs EOD | **EOD**, intraday touches are diagnostics | Handoff §9.5/§10.3; the same-bar machinery only serves a resting-order variant |
| Same-bar: stop-first vs close-direction | stop-first primary (labels/sensitivity), close-direction as a diagnostic | Handoff: no favourable hindsight without evidence; stop-first 61.6% (pessimistic-only), close-direction 86.8% but calibrated on a calm 2023–26 sample |
| Latch vs re-evaluate | latch primary, re-evaluate sensitivity | Mean differs 0.2–0.3 pp; tail differs (PO to confirm) |
| E_low for gates (risk) vs E_mid (red team) | **E_mid for gates, TWR, promotion**; E_low stress column | Haircut 0.8–1.7 pp at 30% exposure with no price move; chatter; promotion rewards low exposure |
| HOSE-only (rules) vs all exchanges (quant) | HOSE headline; HNX proxy stratum; UPCoM excluded; separate reporting | HNX+UPCoM ≈ 18% of liquid name-sessions; no ATO; UPCoM close INDETERMINATE |
| Rights ex-date exclusion (CA gives up) vs `CA_WINDOW` for all share-changing events (red team) | `CA_WINDOW` for share-changing events in the executable lot-level headline; rights is part of it | Adjusted-only mode has no share ratio; bonus shares list weeks after the ex-date (A) |
| Venue default (current exchange, CA) vs narrowest band (red team) | Both: out of the HOSE headline, and 7% band for the lock test of unresolved rows | Wrong venue is optimistic at the lock test |
| Delisted mark: 0 (risk), 0.1 (CA), 50% (red team) | headline 50% with {last, 50%, 0} | Median last-20-session return −19%; the mean effect is small (0.0135% of entries) |
| Cost double counting | one ledger: slippage in the price, fee/tax in the ledger | Code review (`sale_net()` subtracted a flat slip) |
| φ = 0 vs fill at the limit | φ = 0 in both KRX regimes | Queue unknowable; conservative |
| Reallocation of cash released by a gap-skip | not in the primary; sensitivity | Idle cash lowers exposure, not per-trade expectancy |

**Dissents and what each role would not accept.**
- *Quant:* unhappy with excluding UPCoM from the executable set and with OPEN-only exits (the quant measured the open as MAE 115 bps and a +14 bps bias against 1m VWAP); accepted the runner-up VWAP as the one convention for HNX.
- *Market-rules:* would not accept a pooled three-exchange number or a "fill at the limit" rule; accepted HNX as a labelled proxy stratum.
- *Risk:* would not accept a drawdown gate without a liquidation-stress view; accepted E_low as a parallel column and for blocked/stale sizing.
- *Corporate actions:* would not accept any tick, lot or VND check on adjusted prices without an `ADJ_PROXY`/`RAW_ESTIMATED` label, the exchange snapshot used as a historical band, `SUSPENDED` without an event, or a last-row date as a delisting date; gave up the default rights-ex-date exclusion (now covered by `CA_WINDOW`).
- *Red team:* the settlement credit time, the cash lag and the 5% dividend tax are still assumptions treated as facts in places; the KRX-era priority rule has a date-versioning gap.

**Corrections to earlier claims made in this track:** the early "213 delisted have prices" is **204 of 238** [O]; the quant's "median 19 bps tick" mixes eras (13 bps raw in 2020); the adjusted-price turnover gate is not era-comparable.

## 8. Sources

| ID | Title / URL | Type | Version / access date |
| --- | --- | --- | --- |
| ADR-002 | [docs/adr/ADR-002-build-simulator-splitter-registry.md](../../docs/adr/ADR-002-build-simulator-splitter-registry.md) | Internal decision (cites VSD Decisions 109/110/QĐ-VSD, announced 2022-08-19, effective 2022-08-29) | 2026-11-08 |
| R03 | [R03_findings.md](R03_findings.md): sources S8–S9 (SSI rules, KRX FAQ), S12 (SSI UPCoM), S13/S15 (TCBS zero fee, tariff), S16–S22 (VSDC calendar and notices), S23–S24 (TCBS HOSE/HNX KRX rules) | Official / broker | read 2026-11-06 |
| R04 | [R04_findings.md](R04_findings.md) | Internal | 2026-11-07 |
| Handoff | [requirement/AI_Stock_Scanner_Agent_Handoff.md](../../requirement/AI_Stock_Scanner_Agent_Handoff.md) §5, §9.5, §10.1, §11, §14 | Internal specification | v1.0 |
| DC | [docs/data_capabilities.md](../../docs/data_capabilities.md) | Internal, Observed | 2026-11-09 |
| E1–E11 | Evidence scripts in [../notes/R09_evidence/](../notes/R09_evidence/): E1 `r09_exec` (panel, ATO, fills), E2 (one-minute and same-bar), E3 `r09_rules` (lock measurements), E4 (tiers), E5 `r09_risk` (risk_sim), E6–E7 `r09_ca` (factors, gate bias, venue, delisting), E8 red-team `m_*.py`, E9 (daily vs 1m open), E10 (signals), E11 (tick tier) | Observed on local data | 2026-11-09 |
| Vendor | `Reference().company(sym).events()` (vnstock 5.2.1), probed on 9 symbols (10 of 12 budgeted calls used) | Vendor API | 2026-11-09 |
