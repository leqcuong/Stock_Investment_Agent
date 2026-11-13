# R10 Findings — Risk Sizing, Portfolio Constraints and Performance Accounting

**Researcher:** multi-agent team (sizing engineer, stress-scenario analyst, concentration/heat/margin analyst, performance-accounting analyst, red team) with a moderator · **Date:** 2026-11-13 · **Effort spent:** ~6 agent-hours (5 agents, one cross-examination round) · **Spec:** [specs/R10_risk_sizing_accounting.md](../specs/R10_risk_sizing_accounting.md)

Status labels: **O** = Observed (measured on the local database, script kept), **D** = Documented (a source was opened and says it), **I** = Inferred, **A** = Assumption (a parameter chosen), **U** = Unknown. Evidence (scripts, tests, each role's full position paper, the red-team report) is in [../notes/R10_evidence/](../notes/R10_evidence/); the scripts read the git-ignored `data/*.sqlite` with Windows paths. R10 does **not** choose the user's limits: every number below that is a limit is an editable research default, and the report must show it as such (handoff §11).

## 1. Recommendation (read this first)

- **Recommend:** Keep the handoff §11 `min(...)` sizing shape, but replace its undefined terms with the verified algorithm in §4.1: integer VND and shares, tick-rounded entry and stop, quantity-dependent costs, a per-position stress loss `P·s` with `s = max(1−(1−band)³, 3·σ_eff·√10)`, additive joint stress as the enforced cap (quadrature shown as information), heat defined per lot state, theme exposure **fully counted** in every theme, and a tri-state input model where a missing input is `CANNOT_ASSESS` (never zero) but a known zero decides. Measure performance with the **daily-valued time-weighted return (unit value)** on E_mid; show plain-VND profit and a labelled IRR beside it. Treat the 4%/6% drawdown rule as a **behavioural guardrail**, not an edge, with a defined review/reset after PAUSE.
- **Runner-up:** the handoff-literal reading (flat −19.56% stress, no volatility term, `unsellable_uses_stress = False`, planned-risk-only drawdown multiplier) — choose it instead if the product owner wants personalised sizes that are larger and less conservative. It admits about the same three names but invests ≈ 15% rather than 7–14%, and the red team and the stop study show it understates tail and settlement-window loss (§4.2).
- **Confidence:** Medium. The algorithm is tested (71 reference tests plus 27 adversarial red-team tests, of which 10 failed and are listed as defects to fix) and the stress, concentration and drawdown numbers come from local data. But the stress calibration is one market over six years (two crashes), the volatility floor was tuned in-sample on March 2020, the theme table is ICB level 2 only, the drawdown evidence is one proxy path, and margin figures for the user's actual broker are **Unknown** (TCBS pages returned HTTP 403).
- **Would flip the decision:**
  1. A primary text showing Decision 87/2017 margin ratios or the user's broker policy differ materially from §4.7 → only the checklist changes, not sizing.
  2. Curated overlapping themes (not ICB-only) showing the full-counting theme cap binds often → revisit the "backstop" role of the theme cap.
  3. An out-of-sample regime-break guard that beats the in-sample index floor → replace σ_eff.
  4. The product owner confirming resting broker conditional stops (R09 flip condition) → drop the gap allowance `g` and shrink the settlement-window loss.
- **Needs user decision / gate:** No G1–G3 gate. Four product-owner decisions are proposed with defaults (§7): (1) accept that the default limits make personalised sizes small (max invested ≈ 7–15% of equity, ZERO for most names above ≈ VND 50k at VND 100m) or relax the joint-stress cap; (2) what the 4%/6% gate should measure when most equity is cash; (3) the re-entry rule after PAUSE; (4) the minimum equity at which personalised sizing is shown.

## 2. Answers to the spec's research questions

| # | Question (short) | Answer | Status | Evidence |
| --- | --- | --- | --- | --- |
| Q1 | Fixed-fractional sizing, formula gaps | The `min` structure is sound (each term is a monotone upper bound) but incomplete: **17 gaps** (heat and joint remaining undefined; pending orders; held name; odd lots; costs as a function of quantity incl. sale tax at the stop exit; tick rounding; gap risk; settlement window; stress definition; liquidity basis; cash with unsettled proceeds; lot floor; `P > S`; ATR stops; adjusted vs raw price; drawdown slot; equity definition). All fixed in §4.1. Kelly stays out: probabilities/payoffs uncalibrated, stop slippage unbounded, lot locked 2–3 sessions; fixed fractional needs no probability. | O / I / D (Kelly literature at abstract level) | E-sizing |
| Q2 | Stress scenarios | A named scenario table (§4.2): floor chains by exchange (k = 1, 2, 3, 5), gap-through, market, sector, combined. **−19.56% is arithmetic, not a quantile**: 10-session losses reach it in 3.3% of liquid-HOSE entries overall, 14.2% in 2022 Q2–Q4, 32% for March 2020 entries. Default per-position stress `s = max(chain, 3·σ_eff·√10)`; exceedance 0.87% overall, 7.7% March 2020 (in-sample guard), 2.8% in 2022 Q2–Q4. | O | E-stress |
| Q3 | Overlapping themes | **Full counting**: a stock counts 100% in every theme it belongs to; the 20% cap applies to each theme separately; the sum across themes is display only. Equal-split understates concentration: of fill-to-cap books, 54–65% (equal split), 26–46% (learned weights), 38–48% (primary-only) were still above 20% by an out-of-sample cluster yardstick, versus 1–13% for full counting; cost: gross deployment 0.46–0.73 vs 0.92–1.00 when candidates cluster. Unmapped symbols pool into **one** bucket with a flag. | O (98 liquid HOSE names; tags learned from data, small sample) | E-conc |
| Q4 | Heat and joint stress | Heat = open equity risk per lot state (table §4.3); a blocked, triggered or below-stop lot is risked at stress from the mark, never clipped to zero; an unsettled lot with a live stop is risked at the stop plus a gap allowance and its settlement window is carried by stress and joint, not double-counted in heat. Joint stress cap enforced on the **additive** sum (the all-comonotone bound, the reading of "simultaneous"); quadrature and ρ ∈ {0, 0.5, 1} are printed. At 0.5% per trade and 1.5% heat at most three positions fit at full size. | O (arithmetic and simulation) / I | E-sizing, E-conc, E-stress |
| Q5 | Performance accounting | Primary: **time-weighted return by the unit-value method**, valued daily, flows booked at the close after valuation on E_mid. Secondary (separately labelled): IRR and plain-VND profit. Modified Dietz is not shown. Constructed example: 100m, +10%, 100m deposit, −10% → TWR −1.00%, Modified Dietz −7.33%, IRR −7.29%. Formulas §4.5. | O (constructed) / D (GIPS Q&A opened) | E-perf |
| Q6 | Drawdown response | A **guardrail with a measurable cost, not an edge**. On one proxy path max drawdown fell from 36.6% to 28.9–34.1% but return ranged +4.8% to +68.5% (vs +30.8%), with 143–181 state changes. No conditional weakness after 4% drawdowns in VNINDEX (4.2 bp vs 4.4 bp daily). PAUSE is absorbing without a review rule. The gate fires on accumulated losses, not single shocks, because the 3% joint stress cap is below the 4% threshold. | O (one path) / D (abstract-level literature) | E-perf |
| Q7 | Margin (reporting only) | A 10-field completeness checklist (§4.7); account risk is `COMPLETE` only as "user-attested, this broker account, as of <date>". Regulatory floors are Documented (Decision 87/2017 listed in force on caselaw.vn: initial ≥ 50%, maintenance ≥ 30%, call deadline ≤ 3 working days) but ratios, lists and terms are broker- and date-specific inputs; none are repo constants. | D (partial) / U | E-conc, E-redteam |

## 3. Options compared

| Option | Free-first gate | Fit to handoff | Effort / complexity | Key risk | Verdict |
| --- | --- | --- | --- | --- | --- |
| **A. Verified `min` algorithm with vol-based stress, additive joint cap, full-count themes, TWR (recommended)** | Pass (local data, no paid feed) | Keeps §11 shape, fills 17 gaps | Medium (reference code and 71 tests exist) | Conservative: invested ≈ 7–15% of equity; ZERO common at small equity | **Chosen** |
| B. Handoff-literal (flat 20%, planned-only drawdown multiplier, stop-model heat for unsettled lots) | Pass | Literal | Low | Understates settlement-window and gap loss (3% stop: 35.5% of entries touch the stop while unsellable; realised/planned mean 1.29×, p99 4.9×); drawdown multiplier dormant | Runner-up |
| C. Kelly / fractional Kelly sizing | Pass | Excluded by handoff | Medium | Needs calibrated probabilities (none yet); unbounded stop slippage | Rejected for Phase 1 |
| D. Equal-split theme weights | Pass | Simple | Low | Understates concentration in 54–65% of books | Rejected |
| E. Modified Dietz or IRR as the headline | Pass | Simple | Low | Dietz −7.33% / IRR −7.29% vs TWR −1.00% in the constructed example (flow-timing artefact) | Rejected as headline |

## 4. Details and evidence

### 4.1 Sizing algorithm (verified; implemented in `sizing_ref.py`, reproduced in the evidence folder)

```text
INPUT  plan(sym, exchange, entry_ref RAW, stop RAW, price_basis, price_age, themes, exec_session)
       mkt(median20_turnover RAW, turnover_kind, median20_volume RAW, sigma20 (>=20 returns), vnindex_sigma20)
       acct(E_mid net of debt, age, settled_cash, unsettled[(usable_session|None, amt)], debt, positions[], pending[],
            dd_state{FULL,HALF,PAUSE,UNKNOWN})
       cfg  (rates exact Fractions; lot=100; fees, tax, min fees; caps)         -- editable research defaults
ROUNDING budgets floor(rate*E); costs ceil; entry tick UP; stop/stress price tick DOWN; quantity floor to lot (integers only)

0  stop >= entry_ref                -> INVALID_PLAN (STOP_NOT_BELOW_ENTRY), q=0           [needs no account state]
1  always-valid outputs: stop_dist_ratio, ATR%, risk per share (raw price), liquidity cap in shares
2  basis not RAW/RAW_ESTIMATED, price stale, stop missing -> every VND constraint UNKNOWN with its code
   else  P_fill = tick_up(entry_ref) ; S_exit = tick_down(stop - g*P_fill)   [g replaces separate stop-slip ticks, see 4.2]
         shock s = max(1-(1-b)^3, 3*sigma_eff*sqrt(10)),  sigma_eff = max(sigma20, 2*vnindex_sigma20);
                  sigma unknown or < 20 returns -> sigma_eff = 2*vnindex_sigma20, completeness PROVISIONAL
         S_str = tick_down(P_fill*(1-s))
         loss_plan(q) = q(P_fill-S_exit) + buy_fee + sale_fee(q S_exit) + sale_tax(q S_exit)
         loss_str(q)  = q(P_fill-S_str)  + buy_fee + sale_fee(q S_str)  + sale_tax(q S_str)
         cash_need(q) = q P_fill + buy_fee
3  gate: equity None -> UNKNOWN ; age > limit (sessions) -> STALE ; debt None -> UNKNOWN ; equity <= 0 is a real value -> zero budgets
4  constraints (each: KNOWN shares | UNKNOWN/STALE with code | NOT_APPLICABLE):
   HELD_NAME : 0 if the name is held or has a pending buy (R09 one position per name); UNKNOWN if holdings not imported
   PLANNED   : max q: loss_plan(q) <= floor(r_trade * m_dd * E)          m_dd: FULL 1, HALF 1/2, PAUSE 0, UNKNOWN -> UNKNOWN
   STRESS    : max q: loss_str(q)  <= floor(r_stress * m_dd * E)
   CASH      : avail = settled + sum(unsettled usable by the execution open) - sum(pending q*limit+fee); max q: cash_need(q) <= avail
   NAME      : (floor(name_cap*E) - value held or pending in the name, odd lots included) // P_fill        [display unless add-ons allowed]
   THEME     : for each theme of the plan: (floor(theme_cap*E) - FULL exposure of members) // P_fill ; unmapped -> pooled bucket, flag
   LIQUIDITY : min( floor(0.1% * median20 volume), floor(0.1% * median20 turnover / P_fill) ); TOTAL-only turnover -> PROVISIONAL
   HEAT      : max q: loss_plan(q) <= m_dd * max(0, floor(heat_cap*E) - heat_used)             [heat_used from 4.3 table; cap itself unchanged]
   JOINT     : max q: loss_str(q)  <= m_dd * max(0, floor(joint_cap*E) - joint_used_additive)
5  q_i_lot = floor_to_lot(q_i, 100)   (integer arithmetic; never up)
6  any KNOWN constraint with q_lot = 0   -> ZERO   (ZERO_SUBLOT:<C> if 1..99 shares fit, else ZERO_EXHAUSTED:<C>)
   elif any UNKNOWN/STALE               -> CANNOT_ASSESS, q_allowed = None   (known minimum only as a hidden diagnostic)
   else                                 -> OK, q_allowed = min q_lot, binding = all arg-min constraints, completeness COMPLETE|PROVISIONAL
7  hypothetical(E_ref): same with an empty debt-free all-cash book, completeness HYPOTHETICAL (never labelled as the user's size)
```

**Decisions that differ from the draft reference implementation** (the reference must be updated; see §6 defects D1–D10): drawdown multiplier also scales the *headroom for new risk* in heat and joint at HALF (zero at PAUSE) — scaling only the planned term was dormant; joint cap enforced additive; unknown σ falls back to the index floor, not chain-only; validation of inputs (shock in (0, 1], multiplier in {0, ½, 1}); stale or unmapped holdings give last print + flag + PROVISIONAL, **not** CANNOT_ASSESS for every candidate; ages counted in **sessions**.

**Unknown handling per input** (A16):

| Input | If unknown / stale | Still valid without it |
| --- | --- | --- |
| Equity (`None`; 0 or negative are real) | `CANNOT_ASSESS`, never 0 | stop distance %, ATR %, risk per share, liquidity cap, `hypothetical(E_ref)` |
| Debt (`None` vs 0) | `DEBT_UNKNOWN`, completeness UNAVAILABLE | same |
| Settled cash, unsettled proceeds, pending orders | cash constraint UNKNOWN; unsettled with unknown timing excluded and PROVISIONAL | planned, stress |
| Positions (`None` = not imported; `()` = declared empty) | held-name, name, theme, heat, joint UNKNOWN | planned, stress, liquidity |
| Holding mark stale (age ≥ 5 sessions) | last print + `STALE_MARK` flag, PROVISIONAL (R09 R-STA-3) | everything |
| Holding stop missing | heat UNKNOWN (option: stress substituted, flagged) | joint |
| Theme map missing | theme constraint CANNOT_ASSESS for the plan; unmapped holdings → pooled bucket | everything else |
| Entry price not raw / stale / stop missing | VND constraints UNKNOWN; ratios and share cap valid | stop distance %, share cap |
| Turnover | liquidity UNKNOWN; total (not matched) = PROVISIONAL | all others |
| σ20 | `sigma_eff` = index floor, PROVISIONAL | all others |

### 4.2 Stress scenarios (answers Q2)

| # | Scenario | Parameters (A unless noted) | Per-position loss |
| --- | --- | --- | --- |
| S-CH | Floor chain | HOSE 0.93^k: 7.0 / 13.5 / 19.6 / 30.4% (k = 1, 2, 3, 5); HNX 10 / 19 / 27.1 / 41%; UPCoM 15 / 27.75 / 38.6 / 55.6% | `P·(1−(1−b)^k)`; an arithmetic bound, not a quantile |
| S-GAP | Gap through the stop | R09 EOD-latched exit: exit open below stop in ≈ 85% of triggers; mean exit loss 5.1 / 7.3 / 9.6% for 3 / 5 / 7% stops, p99 14.1 / 16.1 / 18.7% (O). Allowance `g` = 2.5% of P (mean excess 2.06 / 2.30 / 2.62 pp all years; 1.61 / 1.80 / 2.03 pp in 2023+; 3.1–3.4 pp in 2022 Q2–Q4; a constant 2.5 pp fits as well as any formula) | `g` replaces the stop-slippage ticks; the tail is carried by S-VOL |
| S-VOL | Volatility term | `3·σ_eff·√10`, σ_eff = max(σ20, 2×VNINDEX σ20); m = 4 and 5 printed as sensitivities | marginal ≈ 99% 10-session quantile |
| S-MKT | Market shock | VNINDEX worst 1 / 5 / 10 / 20 sessions −6.7 / −16.9 / −21.3 / −27.5% (2020–26); in 2022 Q2–Q4 −5.0 / −11.0 / −13.9 / −20.4%; 2022 peak-to-trough −40.3% (O) | β × shock, β = 1 when unknown |
| S-SEC | Sector shock (equal-weight liquid names) | worst 10 sessions: real estate −26%, securities −31%, banks −19% (O). 2022 peak-to-trough −71 / −76 / −46% are **not** 10-session scenarios | optional floor `s_T`, rarely binding |
| S-COMB | Combined | one formula per position: `s_i = max(chain_i, 3·σ_eff·√10, s_T)`; composing separate market, theme and idiosyncratic quantiles by sum is far too conservative (exceedance 0.04% vs 1% target) and a max with no idiosyncratic term too lax (≈ 5% vs 1%) | — |

Coverage of the 10-session close-path loss of liquid HOSE (O, proxy: median-20 adjusted turnover ≥ 10bn, current HOSE, date-versioned venue, equal weights; the adjusted turnover gate is stricter in 2020–21):

| Period | chain only | m = 3 | m = 4 | m = 5 | m = 3 + index floor |
| --- | --- | --- | --- | --- | --- |
| all | 3.30% | 0.98% | 0.48% | 0.27% | 0.87% |
| 2020-03 | 32.0% | 12.2% | 6.3% | 2.75% | 7.7% |
| 2022 Q2–Q4 | 14.2% | 3.3% | 1.2% | 0.50% | 2.8% |
| 2023–26 | 1.36% | 0.69% | 0.47% | 0.31% | 0.66% |

Observations that must appear in the report: (1) the volatility term is a regime-sensitive guard, not a forecast; the index floor was tuned in-sample on March 2020 and is **not** claimed as a fix (an index-flag variant fixes March 2020 but fires on 71% of 2022 Q2–Q4 days); (2) the index floor sets σ_eff for 58% of liquid names today, so stress is mostly index volatility × 19; (3) first floor closes: mean pre-floor-close to first unlocked open −8.5% (p1 −20%; 4.9% worse than −13.5%); one-price (H = L) first floor days (n = 30–37) mean −9.6% to −19.2%, ≈ 50% worse than the k = 2 band, runs up to 17 sessions — a locked-liquidity tail, not a volatility-regime effect (it was not worse in 2022); (4) a HNX name prints `s = max(27.1%, 3σ_eff√10)` labelled **PROXY** (exceedance 1.0% overall, 4.4% in 2022); UPCoM is excluded (R09); (5) nothing here is a forecast or a bound: one market, ~six years, two crashes (Federal Reserve 2025 scenario page, opened: scenarios "are not forecasts" and hypothetical shocks may produce changes "not observed over history").

**σ stability** (red team, O): σ over 14 returns / σ over 20 has q05–q95 of 0.64–1.18, so sizes vary 0.84×–1.56×; s moves ≥ 5% day to day for 15% of name-days. Require ≥ 20 returns, quantise σ to 1e-6, and store the value used. The hypothesised thin-name loophole (flat σ → chain-only → biggest sizes) was **falsified**: thin names are 0.25% of gate passers and exceedance is lower at low σ.

### 4.3 Heat and joint stress per lot state (answers Q4)

Principle: the held-lot heat term equals the entry planned-loss function with the current mark `M` in place of `P`; state transitions never reduce heat (continuity at M = S).

| State (R09 §4.7 names) | Heat term | Joint-stress term (additive) |
| --- | --- | --- |
| OPEN_SELLABLE, mark above stop | `q·(M − S_exit) + q·c_x(S)` | `q·M·s_i` |
| UNSETTLED, mark above stop | same (the stop arms at sellable time); the settlement window is carried by the stress and joint terms | `s = max(s_i, 1−(1−b)^k)`, k = sessions to sellable |
| EXIT_TRIGGERED (not blocked) | `q·g·M + q·c_x` | `q·M·s_i` |
| BLOCKED_UNSETTLED / BLOCKED_LOCK / BLOCKED_NO_ROW / FILLED_EXCEPT_ODD (odd part) / mark ≤ stop | `q·M·s_blk + c_x`, `s_blk = max(1−(1−b)^k, 1.64·σ√(k+h))` | same number |
| PENDING_BUY | `rem·(limit − S_exit) + c_x` at full remaining quantity until cancelled or filled | `rem·limit·s_new` |
| EXPIRED_UNRESOLVED | `q·marked value` (R09 headline 50% of last print; sensitivities last print, 0) | same |

- **Trailed stops** stay in heat ("risk-free" is a display flag only). Heat is a stop-loss model, **not** a bound on loss in a floor lock; the lock tail goes to joint stress.
- Reason not to risk every unsettled lot at stress in heat (the sizing engineer's round-0 default, retracted): a freshly sized lot already uses the whole 1% stress budget, so two unsettled lots would fill the 1.5% heat cap and a third buy within two sessions would get 0 shares — heat would silently become a second stress cap and the same shock would be counted twice.
- Interaction (O, arithmetic and 3,000 simulated books, 98 liquid names, 2×ATR stops 4.5 / 6.4 / 9.0%): at defaults the **joint cap binds in 69–82% of attempted adds**, stress in 17–24%, heat and planned under 7%, name 0, theme 0. At 0.5% per trade and 1.5% heat at most three full-size positions fit; the 10% name cap binds only for stops under ≈ 5%.
- Joint-stress aggregator: **enforced cap = additive sum** `Σ q_i·M_i·s_i` (no diversification credit); printed beside it: quadrature `J = sqrt(ΣΣ L_i L_j ρ_ij)` with ρ_same = 1, ρ_cross = 0.5, and ρ ∈ {0, 0.5, 1}. Reasons: the handoff says "selected *simultaneous* shock"; ρ = 0.5 is an average daily correlation (empirical daily: cross-sector 0.35 calm, 0.45 in 2022 Q2–Q4, 0.50 in March 2020; same-sector 0.43–0.52) while tail dependence is higher; the red-team counter-example (3 existing names at 0.98% each in 3 groups + candidate: additive q = 0, quadrature q = 200, the simultaneous 19.56% shock loses 3.72% of E = 124% of the cap); 2022 Q2–Q4 exceedance 2.6% (quadrature, m = 3) vs 0.5% (additive); and "any shared tag ⇒ ρ = 1" is not positive-semidefinite for non-transitive tag overlaps (A~B, B~C, A≁C; det −0.25). Both forms admit about the same three names at 1% each, so the choice changes the audit line, not the count.
- Themes enter joint stress only through ρ (and, in a future multi-tag world, a symbol in several themes shares ρ_same with each); exposure sums stay in the theme cap.

### 4.4 Theme overlap (answers Q3)

- **Method:** full counting per theme, one cap per theme, no cap on the sum across themes. The pilot theme table is ICB level 2 (one code per symbol; 0 of 408 HOSE and 0 of 98 liquid symbols lack a code; 19 of 238 DELISTED rows are blank) with no effective dates; curated overlapping tags are a future input and the cap default should be re-tested on them.
- **Unmapped:** one pooled `UNMAPPED` bucket (the 20% cap applies to the pool) with a `SECTOR_UNMAPPED` flag and account-level risk INCOMPLETE; the flag expires after a user-set resolution date (A). A private bucket per unmapped name is rejected (it gives each name fresh room). Pooling does not make small books block each other (it never binds at the stress default; at calm s = 12% it binds in 12 / 16 / 33% of books at 5 / 25 / 50% unmapped).
- **Evidence (O, 98 liquid HOSE names, 250-session estimation and test windows, tags from correlation clusters plus ICB, 2.0–4.2 themes per stock):** share of fill-to-cap books still concentrated above 20% by the out-of-sample yardstick: equal split 54–65%, learned weights 26–46%, primary-only 38–48%, full counting 1–13%. Pairs sharing two tags had out-of-sample residual correlation 0.19–0.23 vs 0.05–0.08 for one tag and −0.03 to −0.04 for none; lower-tail co-exceedance ≈ 0.22–0.23 vs 0.10 under independence.
- **Full counting is not exact:** 1–13% of cap-compliant books still exceed 20% in a test-window cluster, so keep joint stress and review tags periodically. **The theme cap is a backstop at defaults** (binds in 0 of 3,000 books; binds in 10–16% of books only at a calm s = 12% or a 6% joint cap); it binds only if joint stress allows more than 20% in one theme, i.e. joint cap above ≈ 3.9% of equity or shock below ≈ 15%. Show "theme room" and say it is redundant while joint ≤ 3.9%.

### 4.5 Performance accounting (answers Q5)

**Primary — daily-valued TWR by unit value** (`perf_ref.py`, integer VND, `Decimal` ratios):
```text
E_pre_t  = E_close_t - F_t                 (statement equity at the close minus the flow declared for that close)
r_t      = E_pre_t / E_post_{t-1} - 1      E_post_t = E_close_t
u_t      = u_{t-1} * (1 + r_t)             units_t = units_{t-1} + F_t / u_t
period return = u_end / u_start - 1        (chain-linking is exact)
```
- Flows are booked at the **close, after valuation, on E_mid**; a statement equity must be interpreted with its declared flow (red-team D4: feeding `E_close` with an already-included deposit as `E_pre` doubles the return; the interface takes `E_close` and `F` and derives `E_pre`).
- Equity includes the **unsettled receivable** (net proceeds) but it is **not withdrawable**; a withdrawal is capped at settled cash (simulator) or books negative cash with a `NEGATIVE_CASH` flag (record mode). Spec case: equity 1,000m = 500m positions + 100m settled cash + 400m receivable, 300m withdrawal → simulator executes 100m with a 200m shortfall flag; record mode executes 300m, cash −200m, equity 700m.
- Dividends are already inside the vendor's total-return series for a simulation; in a raw-price live account book the dividend receivable at the ex-date. A `DELISTED_UNRESOLVED` mark and a stale-mark resumption are returns, never flows.
- Missing equity is never zero: no series before the first known equity; the gate is UNKNOWN. A gap containing a reported flow, or an undeclared jump, **breaks the segment** (u carried, no fabricated gain). `TINY_BASE`: balance under VND 1,000,000 (A) suppresses the headline. Negative equity (margin) is `UNDEFINED_NEG_EQUITY`: u is frozen and recovery does not divide by zero (red-team D5).
- Stale equity: no interpolation or carry-as-fresh; age limit 3 **sessions** (A) shows the last gate with its age; beyond that UNKNOWN, except a last-known HALF/PAUSE stays visible as "PAUSE (last known <date>, equity stale)". Flows since the last entry is a **required field with no default** (NONE / LIST / UNKNOWN); UNKNOWN breaks the segment and the dashboard says "TWR not computed" rather than 0.00%.
- Secondary: plain-VND profit = `equity_end − equity_start − (deposits − withdrawals)` (VND only, never a percentage); IRR in a labelled block. Example: 100m, +10%, a 900m deposit at the close, then −5% → end 959.5m, profit −40.5m, TWR +4.5%, IRR −7.3%. Dashboard wording: "Strategy return (time-weighted): +4.5% since 2026-01-05. Excludes your deposits and withdrawals; net of costs." / "Profit/loss (VND): −40.5m = equity now − equity then − deposits + withdrawals. Money, not a return." / "Return on your money (IRR): −7.3%. Depends on when you added or withdrew. Not a skill measure."
- **Never shown:** equity change as return or a naive drawdown; IRR or Modified Dietz as skill or against a benchmark; unknown equity as 0; TWR across an unflagged gap or tiny base; a claim that the drawdown rule improves returns. Annualise only at ≥ 1 year.
- Constructed method divergence (O): 100m, +10%, then a 100m deposit, then −10% → TWR −1.00%, Modified Dietz −7.33%, IRR −7.29%.

### 4.6 Drawdown series and response (answers Q6)

- Drawdown is computed on the **unit-value** series `u`; the running peak is never moved by a deposit or withdrawal. Thresholds are inclusive and exact on integers: 96,000,000 of 100,000,000 → HALF; 96,000,001 → FULL; 94,000,000 → PAUSE. Deposit during a 10% drawdown: naive 0%, TWR 10%; withdrawal during a 10% drawdown: naive 60%, TWR 10%; withdrawal at a new high: naive false 40%, TWR 0%. A deposit makes the VND loss from peak smaller than the TWR drawdown (10m / 190m = 5.3% vs 10%): show it as an information line, not a gate input.
- **E_mid, not E_low, drives the gate** (R09 confirmed with a changed reason): E_low's haircut averages 1.76 pp of equity at ≈ 30% exposure (p90 2.32 pp) and trips the first non-FULL state 37 sessions earlier (2020-04-21 vs 2020-06-15) — it penalises ramp-up and rewards idling — but in steady state it cancels (mean drawdown gap −0.15 pp; E_low ≥ 4% while E_mid < 4% in 1.0% of sessions; state changes 66 vs 72), so the red team's "chatter" argument is **weak** at steady state. E_low stays a stress column and sizes BLOCKED/STALE positions.
- **The multiplier must scale risk, not just the planned term.** O: per attempted entry the binding term was joint 913, stress 218, planned 32, heat 32, name 0, cash 0 (E = 500m, defaults). Halving only the planned budget changes nothing when stress binds; red-team D1 (O): 10 candidates, E = 500m: multiplier 1 funds 4 names = 14.03% invested, multiplier ½ funds **7 names = 14.03%** invested, ¼ funds 10 names = 10.02%. Decision: at HALF, halve the per-trade planned and stress budgets **and** the headroom for new risk in heat and joint (existing risk is not re-labelled, the caps are not lowered); at PAUSE, zero.
- **PAUSE is absorbing** with no review rule (proxy: paused 96% of sessions, invested 3.8%; with the peak never reset the drawdown never falls below 6%). Defaults: research runs — pause 20 sessions, then a logged review resets the reference peak (the all-time unit-value drawdown is shown separately and never reset); live product — the PAUSE banner stays until the user explicitly acknowledges a review, with a suggested earliest date 20 sessions after the pause began; stale or unknown equity neither releases nor creates a pause. The 20-session value is an assumption; the rule is the user's.
- **Evidence (O, one sample path, proxy strategy without a demonstrated edge — HOSE momentum, 3 slots at 10%, ≈ 30% exposure, 478 trades, current-listing universe):** max drawdown 36.6% → 28.9–34.1%; total return +30.8% → between +4.8% and +68.5% depending on E_mid vs E_low and the reset rule; 143–181 state changes and 24–29 pause episodes in 6.5 years (≈ one flip per 10 sessions); 83–95% of sessions invested vs 99.9%; mean exposure 20–24% vs 29.9%. Block bootstrap (20 sessions, 500 paths): lower max drawdown in 74–88% of paths, lower median return (strategy 27% → 18%, VNINDEX 76% → 21–35%). Sized-proxy run (budgets as in §4.1, 14.8% exposure): no rule +10.3%, max DD 14.0%; planned-only multiplier +11.0% / 16.0%; all budgets +8.5% / 16.3%; 66–75 state changes — neither lowered max drawdown on that path. Lag-1 autocorrelation 0.13 (strategy), 0.08 (VNINDEX); VNINDEX after a ≥ 4% drawdown 4.2 bp vs 4.4 bp otherwise (no conditional weakness).
- **What the findings may claim:** the rule is a behavioural guardrail with a measurable cost; PAUSE is absorbing without a review rule. **May not claim:** that it improves return or risk-adjusted performance, that the proxy or bootstrap proves anything, that 4% and 6% are optimal. Literature (abstract level, I and D): Grossman–Zhou (1993) and CPPI justify smooth continuous-time scaling; Cederburg et al. contradict Moreira–Muir out of sample; Kaminski–Lo (2014) show stop rules help only with conditional momentum; Odean supports a pre-committed rule against behavioural error.
- **The gate rarely fires on a tail event** (red-team D11, O/I): the 3% joint-stress cap is below the 4% HALF threshold, and at ≈ 10% invested the invested sleeve needs −40% / −60% to trip 4% / 6%. Yet the sized proxy (14.8% exposure) had 14.0% max drawdown and was ≥ 4% under its peak in 69% of sessions, ≥ 6% in 50% — it fires on accumulated losses through whipsaw round-trips. Therefore the dashboard shows exposure and a sleeve (strategy) return beside account TWR, and never compares account TWR with VNINDEX. What the 4%/6% thresholds measure when equity is mostly cash is a product-owner decision (§7).

### 4.7 Margin and risk-completeness preconditions (answers Q7)

Account-level risk is labelled `COMPLETE` only when equity is net of debt, **all 10 fields below are present and fresh**, and the ratio-formula identity is known. The label reads "user-attested, this broker account, as of <date>"; other brokers and loans are invisible; ratios, terms and lists change mid-quarter.

| # | Field | Why needed | Source | If missing |
| --- | --- | --- | --- | --- |
| 1 | Margin loan balance and maturity | net equity; overdue loan is force-sold (MBS: 90-day term, force-sold next business day) | broker statement | `ACCOUNT RISK INCOMPLETE` banner, never 0 |
| 2 | Accrued interest and rate | net equity, carry cost | statement | same |
| 3 | Ratio formula identity | conventions differ: Decision 87/2017 and MBS use net assets over total assets (MBS 50 / 35 / 30); DNSE uses collateral over net debt (call 87%, force-sell < 80%) — not comparable | broker policy | same |
| 4 | Current ratio and call / force-sell thresholds | force-sell outside the stop model | statement/policy | same |
| 5 | Collateral list with eligibility and loan ratios | HOSE excluded 65 tickers from margin for Q4/2026 (+8 vs the 3 Aug list; press 2026-10-06, start date and broker discretion not stated) | broker list | same |
| 6 | Buying power | cash/margin availability | statement | same |
| 7 | Receivables and payables | equity, cash timing | statement | same |
| 8 | Cash-advance (ứng trước) balance | an advance against sale proceeds is debt | statement | same |
| 9 | Pending corporate-action receivables | equity | statement | same |
| 10 | Other debts and negative cash | net equity | user | same |

Plus a timestamped statement. `NO_MARGIN_ATTESTED` is a **dated user attestation**, not a data fact. "No new margin" is **not** debt-free: existing debt reduces net equity, accrues interest and can trigger a broker force-sell outside the stop model. A16: discovery works; sizing, heat and the "complete" label are unavailable.

**Documented vs Unknown (honest status):** Decision 87/2017 (initial ≥ 50%, maintenance ≥ 30%, call deadline ≤ 3 working days; limits 200% / 3% / 10% appear in it, Art. 5 and Art. 9) was opened on caselaw.vn and is listed in force; no repeal or 2026 successor was found; official status **U**. Circular 120/2020 Art. 9 sets contract, list and force-sell rules without numbers; its amendments 68/2024 and 08/2026 did not visibly touch Art. 9 in the text opened (not fully verified). Circular 121/2020 Art. 26 ("5× equity") appears to be the securities company's own debt-to-equity limit, **not** an investor constraint (search summaries; not opened) — **drop it from the account checklist**. Decree 155/2020: no margin text found (U). **TCBS policy (R03 S25) returned HTTP 403 twice: TCBS figures are Unknown** (a search-summary "100/85, VND 10bn, 89 days" is unverified and must not be used). The 10-field list is our own design (I).

### 4.8 Equity, cash and settlement interplay

- Sizing equity = **E_mid at decision time, net of debt, including unsettled receivables at net proceeds**; pending buys are an internal cash-to-order move and do not change equity. `q_cash` excludes receivables until usable. Example (O): E = 1,000m = 800m positions + 20m settled cash + 180m receivable; stress cap 49.9m, planned cap 76.9m (6% stop), name cap 100m → cash (20m) binds; excluding the receivable would understate the stress cap at 40.9m.
- Reconciliation: `|marks + cash + receivables − debt − E| ≤ 0.5% of E` → OK; 0.5–5% → PROVISIONAL and the mismatch shown; > 5% → CANNOT_ASSESS (A). The draft 0.5%-only tolerance let an unreported 5% holding pass as PROVISIONAL with a number (red-team D9). `settled_cash` is defined as available cash excluding pending buys; pending is subtracted exactly once (the draft double-subtracted: 9,000 vs 9,500 shares).
- A receivable usable at session 5 counts for an order executing at the open of session 5 only if the broker releases it by then (U); `q_cash` is labelled conditional. The handoff's "a saved plan is not a reservation" and the A24 first-fit reservation are consistent only if reservation sizes are labelled conditional on higher-ranked plans executing.

### 4.9 Usability — what the default limits do to a user (honesty requirement)

- **Position size ≈ 1%/s of equity** (3–5%); the 0.5% planned term, the 1.5% heat and the 10% name cap rarely bind; max invested = 3%/s: 15.3% (chain), 13.7% (m = 3, σ 2.3%), 10.3% (m = 4, σ 2.3%), 9.0% (m = 3, σ 3.5%), 6.8% (m = 4, σ 3.5%); many small names at ρ = 0.5 admit 9.6–21.7% and at ρ = 0 20–46% (diversified bound).
- **Liquid HOSE at 2026-11-05 raw prices, stops = 2×ATR14 clipped 3–12%, design m = 3 + index floor + g = 2.5% (O, red team, 118 names):** at VND 100m, **ZERO for 22%** (all names above VND 50k, 18% of those at 30–50k) and fewer than 3 lots for 76%; at 500m ZERO 0.8%, fewer than 3 lots 12%; at 2bn fewer than 3 lots 6% and the liquidity cap binds. Median equity for one lot VND 50m, for three lots VND 150m. Blue chips are unsizable below ≈ 150–200m, so the sizeable set skews to cheap volatile names. Stylised grid (sizing engineer, entry 50,000): at 100m position 0; at 500m 4.0% / 3.0% / 2.0% of E for s = 19.56% / 29.1% / 44.3%.
- The product is **honest only if every candidate prints**: lot value as % of equity; one-lot stress loss vs the 1% budget; equity needed for 1 and 3 lots; `ZERO_SUBLOT` vs `ZERO_EXHAUSTED` (a zero is a statement about the account size, never a verdict on the stock); the capacity in shares of every constraint (not only the minimum) and the binding constraint(s); a line "max invested under these limits = X% of equity"; realised/planned loss quantiles next to the planned risk and the label "a stop is not an exit price, and the first 2–3 sessions are unprotected"; the completeness badge (COMPLETE / PROVISIONAL / UNAVAILABLE / HYPOTHETICAL); equity grid 100m / 500m / 2bn only as HYPOTHETICAL columns; liquidity basis (matched vs total) and price basis (raw vs adjusted proxy).
- **Settlement window (O, 120 liquid HOSE names, 2022-09 to 2026-09, ≈ 115,660 entries per stop type, current universe, daily bars):**

| Stop | P(trigger in 20) | Realised/planned loss, all triggers: mean / p90 / p99 | After first sellable open: mean / p99 | Gap-through share (later triggers) | Stop touched in first 3 sessions (not sellable) |
| --- | --- | --- | --- | --- | --- |
| 3% | 67.5% | 1.29 / 1.97 / 4.93 | 1.04 / 2.21 | 9.0% | 35.5% |
| 5% | 53.6% | 1.13 / 1.43 / 3.21 | 1.03 / 1.85 | 9.9% | 17.7% |
| 7% | 41.6% | 1.09 / 1.26 / 2.46 | 1.03 / 1.73 | 11.8% | 9.0% |
| 2×ATR | 47.9% | 1.07 / 1.18 / 2.22 | 1.03 / 1.72 | 10.9% | 9.7% |

A tighter stop makes the planned loss a worse fiction. The stress analyst's 3 / 5 / 7% resting-stop gap-through shares (8.7 / 11.4 / 16.7% overall; 6.9 / 8.7 / 12.9% in 2023+; 12 / 15 / 22% in 2022; 27–39% in 2020 H1) verify R09's 7.7 / 10.2 / 14.2% in order, not exactly (window definitions differ). Overnight gap after a prior-day loss ≥ 3%: P(gap ≤ −3%) = 15.6% (n = 17,771); ≥ 5%: 27%; unconditional 2.5%; by year 4–6% (2023–24), 15.5% (2025), 25% (2020, 2022).

### 4.10 Reproducibility and audit

- Money in integer VND, quantities in integer shares, prices in integer ticks (or `Decimal`), rates as exact fractions; `floor_to_lot` is integer `//` (the R09 prototype's `+1e-12` epsilon rounded 299.99999999995 up to 300 — reproduced; float rounding-up was not observed in 20,000 draws, float-vs-Fraction σ flips 0 of 2,857).
- Store with **every** sizing decision: code sha, config as fraction strings, tariff / calendar / factor / venue / theme-table versions, quantised σ (1e-6), a full account snapshot (usable sessions, drawdown state), the rank list, every constraint's q and reason code, completeness badge, and the input hashes. Validate inputs (shock in (0, 1], multiplier in {0, ½, 1}, finite numbers) — the draft accepted shock −10% (q = 10,000,100 shares) and multiplier 2.

## 5. Impact on the handoff

- **Acceptance checks affected (§14):** A16 (tri-state inputs, `hypothetical`, UNKNOWN never zero), A18 (`ZERO_SUBLOT` vs `ZERO_EXHAUSTED`, integer floor), A23 (TWR interface with declared flows, settled-cash cap, TINY_BASE, negative equity), A24 (reservation labelled conditional; cases must make a constraint bind).
- **Proposed handoff changes (proposal only):**
  - §11 stress: "`q_stress` uses `stress_loss_per_share = P·s + c(q)`, `s = max(1−(1−band)³, m·σ_eff·√10)`; the report prints the chain-only value beside it and its empirical coverage; the scenario set is historical, not a forecast or bound."
  - §11 planned loss: "`planned_loss(q) = q·(P_fill − S_exit) + buy fee + sale fee + sale tax at S_exit`, in integer VND rounded against the user, `S_exit` the tick-down stop less a gap allowance when the stop is evaluated at the close."
  - §11 heat and joint: "heat is the loss to each live stop from the current mark (stress from the mark if the stop is crossed or the lot blocked); joint stress is the additive sum of stress losses; correlation is shown only as an information line."
  - §11 drawdown: "at 4% the new-trade risk budgets (planned and stress) and the headroom for new risk in heat and joint are halved; at 6% new entries are paused until a user-acknowledged review resets the reference peak."
  - §11 unknowns: "any unknown or stale input gives `CANNOT_ASSESS`, never zero; a known zero decides; quantities floor to the lot and 1–99 shares is reported as `ZERO_SUBLOT`; ages are counted in sessions."
  - §11: add "At the default limits the maximum invested share is ≈ joint cap / stress shock (≈ 7–15% of equity) and the planned-risk, heat and name limits rarely bind; the report shows the binding constraint."
  - §11 sector/theme: "A stock counts fully in every theme it belongs to; unmapped names share one bucket."
  - §14 A23: add the declared-flow interface and the settled-cash cap; §14 A17/A18: quote no net amounts, slippage only in the fill price.
  - §16: add the re-entry rule after PAUSE; what the gate measures when most equity is cash; the minimum equity for personalised sizing.
- **Input for `docs/data_capabilities.md` / ADRs:** no new data fact beyond R09; candidate **ADR-005 (sizing algorithm and unknown-handling contract)**; candidate input for R05/R06: `theme_membership` table with effective dates and a version, `account_snapshot` table, `sizing_decision` audit table.

## 6. Risks and traps found

Red-team defects, with disposition (full text in `R10_evidence/r10_redteam/redteam_report.md`; 27 new tests, 17 pass and 10 fail = defect confirmed; the original 71 pass; mutants: the "ceil budget" mutant survives the original 71 tests and is killed by the new M01):

| ID | Sev | Defect | Disposition |
| --- | --- | --- | --- |
| D1 | H | Halving only per-trade budgets does not reduce exposure when joint binds (multiplier ½ funds 7 names = same 14.03% invested) | **Fixed in design:** scale per-trade budgets and new-risk headroom (§4.6) |
| D2 | H | Quadrature joint cap exceeds the cap under the named simultaneous shock; "any shared tag" non-PSD; `Position.group` is one string | **Fixed:** cap on the additive sum; quadrature informational; multi-tag via a set of themes |
| D3 | H | Honesty/usability: ZERO at 100m for 22% of names, fewer than 3 lots for 76% | **Mitigated:** per-candidate disclosure list (§4.9); PO decision on limits |
| D4 | H | TWR double-counts a same-day flow (flat market, 100m deposit, 200m statement → +100%) | **Fixed in design:** `E_close` and declared `F`; `E_pre = E_close − F` |
| D5 | M | Negative equity then recovery: division by zero, u absorbing | **Fixed in design:** `UNDEFINED_NEG_EQUITY`, u frozen |
| D6 | M | Weekly updater with default "flows UNKNOWN": u stays 1.000 after +9.4%; 20% of sessions CANNOT_ASSESS (60% for 10-session updates); calendar-days vs sessions mismatch | **Fixed in design:** flows required, "TWR not computed", sessions everywhere; the dashboard will often show STALE for a sparse updater — stated |
| D7 | M | One halted/stale or unmapped holding turns every candidate into CANNOT_ASSESS; `themes=()` crashes | **Fixed in design:** last print + flag + PROVISIONAL; pooled bucket |
| D8 | M | No input validation (shock −10%, multiplier 2, float into the Fraction path) | **Required** (§4.10) |
| D9 | M | Reconciliation tolerance 0.5% of E = 5% of a 10% sleeve; `settled_cash` ambiguous (double-subtracted pending) | **Fixed in design:** three-band tolerance; single definition |
| D10 | M | σ20 instability at 14–15 returns (0.84×–1.56× size swings); the index floor sets σ_eff for 58% of names | **Fixed:** ≥ 20 returns, unknown → index floor, quantise σ; the floor stays an assumption (in-sample) |
| D11 | M | The 4%/6% gate rarely fires on tail events (joint cap 3% < 4%) and compares poorly with VNINDEX | **Mitigated:** show exposure and sleeve return; PO decision on what the gate measures |
| D12 | M | Cash at the execution-open boundary; reservation sizes conditional | **Labelled** (§4.8) |
| D13 | L | `g` overlaps slippage and ticks by ≈ 0.1–0.5 pp of price; design never larger than literal handoff (0 of 300 random plans) | **Fixed:** `g` replaces the slippage ticks |
| D14 | M | Margin: Circular 121 Art. 26 is the broker's own limit; Decision 87 status unverified; "COMPLETE" unsafe | **Fixed:** drop Art. 26; label "user-attested, as of <date>" |
| D15 | L–M | Reproducibility store list | **Adopted** (§4.10) |

Other traps: treating a missing equity as zero; rounding up to a lot; ignoring costs in risk per share (sale tax at the stop exit); counting a deposit as performance; adjusted prices in a VND or lot calculation; calling total turnover "matched"; a gap-skipped candidate's released cash unused (R09 D11).

**What holds up (red team):** property tests (monotone in equity, never rounds up, never above any single constraint, CANNOT_ASSESS never numeric); a known zero decides despite unknown inputs; the design is never larger than the literal handoff in planned/stress terms; full theme counting; the thin-name loophole does not exist.

## 7. Open questions

- **Answerable later by research:**
  - Out-of-sample validation of the regime-break guard and the choice m = 3 vs 4; raw-turnover and date-versioned sector reconstruction (equal weights are used); the real scanner signal for the settlement-window and gap studies (daily bars only; current universe so survivorship applies).
  - Curated overlapping themes (ICB-only pilot) and a re-run of the 98-name concentration test before freezing the theme-cap default.
  - Primary texts: Decision 87/2017 current status and any 2026 successor; Circular 120/121 and Decree 155 margin provisions; the actual TCBS policy (HTTP 403 from this machine) and at least one other broker; the BCBS 2009 / 2018 stress-testing principles and MAR33 text (summary-level only so far); GIPS 2020 text; Dietz 1966 and Bacon; Odean, Moreira–Muir, Cederburg et al., Kaminski–Lo, Black–Perold full texts.
  - Whether vendor `volume` is matched-only; the true broker tariff and minimum fees (placeholders 0.15% each way, min fee 0 in the reference); sale-tax rate under current law.
- **Needs user input or real credentials:**
  - Product owner: (1) accept small default sizes (max invested ≈ 7–15%) or raise the joint-stress cap (≈ 8–10% needed to run 30% invested); (2) what the 4%/6% gate measures when most equity is cash (account TWR, exposure-adjusted, or sleeve return); (3) re-entry rule after PAUSE (default proposed: user-acknowledged review, earliest 20 sessions); (4) minimum equity for personalised sizing; (5) EOD vs resting stops (R09 decision, affects `g`); (6) the theme table owner and pilot (ICB only?).
  - The user's own broker margin policy and statement fields; whether the broker releases a receivable before the T+3 open and offers an advance on sale proceeds.

## Discussion record

**Method.** Four independent position papers (sizing engineer, stress analyst, concentration/heat/margin analyst, performance analyst), a moderator digest of conflicts, one cross-examination round (all four resumed with targeted questions), a red team over the combined design, then moderator synthesis. Evidence and each role's full paper are in `research/notes/R10_evidence/`.

**Moderator decisions (and why).**

| Conflict | Decision | Reason |
| --- | --- | --- |
| Flat 19.56% (sizing, concentration) vs vol-based `s` (stress) | `s = max(chain, 3·σ_eff·√10)` default; chain printed as "handoff literal"; m = 4/5 sensitivities | Coverage 3.3% → 0.87% overall; 14.2% → 2.8% in 2022 Q2–Q4; the same share count for a 1.4% and a 3.5% σ name is not defensible |
| Gap allowance in planned loss (stress) vs unsettled-at-stress in heat (sizing, concentration) | `g` = 2.5% in a NEW position's planned loss (replacing slip ticks); live-stop lots at the stop; unsettled not at stress in heat; non-executable lots at stress | The sizing engineer retracted the unsettled-at-stress default: heat would double-count the stress shock and become a second stress cap |
| Joint aggregator: additive default (sizing) vs quadrature headline (stress, concentration conceded) | **Additive enforced**, quadrature and ρ shown | Red team D2: quadrature breaks the cap under the named simultaneous shock; ρ is an average, tails are higher; non-PSD tags; same count of names |
| Drawdown multiplier scope: planned only / planned + stress (sizing) / all four (perf) | Planned + stress per trade **and** headroom for new risk in heat and joint; caps unchanged; PAUSE zero | Red team D1: planned-only is dormant; scaling the caps themselves breaches any half-full book at once |
| E_mid vs E_low for gates | E_mid (kept); reason changed | Perf: chatter is weak at steady state; E_low penalises ramp-up and rewards idling |
| Theme method | Full counting, pooled UNMAPPED, theme cap a backstop | Equal split understates in 54–65% of books; theme cap binds in 0 of 3,000 books at defaults |
| Stale/unmapped holdings | PROVISIONAL with flags, not CANNOT_ASSESS for all | R09 R-STA-3 consistency; red team D7 |
| σ unknown | index floor, PROVISIONAL | Chain-only still beats 60% of known-σ names (red team D10) |
| Margin label | "user-attested, this broker account, as of <date>"; drop Circular 121 Art. 26 | Red team D14 |

**Dissents.**
- *Sizing engineer:* prefers additive as default and `unsellable_uses_stress` visible as a flag; accepts additive-enforced with correlated shown, and the stop-model heat for live lots.
- *Stress analyst:* would not accept a flat 20% across regimes, a silent ρ = 0 or 1, a fix claimed from one in-sample crash, or a max composition with no idiosyncratic term; prefers rho 0.5 as the headline (gave way to additive-enforced).
- *Concentration analyst:* would not accept equal-split or learned weights as the default, a heat figure that excludes blocked/unsettled/pending exposure or clips a below-stop position to zero, a "risk complete" label based on the 50/30 regulatory floors, own-bucket handling of unmapped names, or broker margin numbers as repo constants; conceded additive vs quadrature (then the moderator chose additive) and accepts the sizing engineer's flag as a visible option.
- *Performance analyst:* would not accept a gate or headline on raw equity or Modified Dietz, IRR as the headline, PAUSE without a review/reset, a receivable excluded from equity, dividends added on top of the adjusted series, or delisting marks restated retroactively into past gate decisions; wanted all four budgets scaled (partly adopted: headroom, not caps).
- *Red team:* the in-sample index floor is not validated; margin status of Decision 87 unknown; the drawdown evidence is one path; usability needs explicit disclosure.

**Corrections to earlier claims in this track:** R09's "the cap binds above ≈ 100m equity" holds only at the gate-level cap (≈ 105–110m) — with a median cap of VND 40m it binds from ≈ 705–750m, and the stress term binds first in both cases; the round-0 "unsettled lots at stress in heat" was retracted; the red team's thin-name loophole was falsified; an early "TCBS margin 100/85, 10bn, 89 days" claim is unverified and removed.

## 8. Sources

| ID | Title / URL | Type | Access / status |
| --- | --- | --- | --- |
| Handoff | [requirement/AI_Stock_Scanner_Agent_Handoff.md](../../requirement/AI_Stock_Scanner_Agent_Handoff.md) §11, §14, §20 | Internal spec | v1.0 |
| R09 | [R09_findings.md](R09_findings.md) | Internal | 2026-11-09 |
| R03 | [R03_findings.md](R03_findings.md) S8, S25 (TCBS margin: HTTP 403 again 2026-11-13) | Internal / broker | — |
| Fed | Federal Reserve 2025 Stress Test Scenarios, https://www.federalreserve.gov/publications/2025-stress-test-scenarios.htm | Official, **opened (D)** | 2026-11-13 |
| BCBS | BCBS stress-testing principles 2009 / 2018, https://www.bis.org/bcbs/publ/d450.htm; FRTB/MAR33 https://www.bis.org/basel_framework/chapter/MAR/33.htm | Official; summary/title only; MAR33 page fetch failed; the historical / hypothetical / reverse taxonomy is from memory (I) | 2026-11-13 |
| GIPS | GIPS Q&A, https://www.gipsstandards.org/?p=4886 (effective 2013-12-01 to 2019-12-31) | Standard, **opened (D)**; the 2020 text, no-annualise-under-one-year and large-flow rule via search summary only | 2026-11-13 |
| TWR | portfoliooptimizer.io Modified Dietz/TWR formula page (cites Bacon and Hager) | Practitioner, opened | 2026-11-13 |
| GZ | Grossman and Zhou (1993) abstract at IDEAS | Paper, abstract opened | 2026-11-13 |
| Others | Dietz (1966); Bacon; Black–Perold; Moreira–Muir (2017); Cederburg et al.; Kaminski–Lo (2014, J. Financial Markets 18(1)); Hurst–Ooi–Pedersen; Odean; Kelly (1956); MacLean–Thorp–Ziemba (2010); Baker–McHale (2013); Han–Zhou–Zhu | Papers; **search summaries or abstracts only, not opened in full**; Wilder, Vince, Tharp, Elder and the Turtle rules cited from memory/secondary (Tharp attribution unconfirmed) | 2026-11-13 |
| VN margin | Decision 87/2017 (caselaw.vn, opened; listed in force; official status U); Circular 120/2020 Art. 9 (text opened, not to the end); Circular 121/2020 English text (opened, not to the end); Decree 155/2020 (no margin text found); MBS policy 24/09/2025 and DNSE policy (search/opened pages, thresholds as quoted); HOSE 65-ticker margin exclusion: https://doanhnhan.baophapluat.vn/hose-dua-65-ma-chung-khoan-vao-dien-khong-duoc-giao-dich-margin-quy-iv-2026.md (article 2026-10-06, opened 2026-11-13) | Legal / press | as stated |
| Vietnam stress | The Investor, 2022-04-25, "Market dives in historic crash" (−4.95% day, 171 of 443 HOSE losers at the floor, margin calls blamed), https://theinvestor.vn/market-dives-in-historic-crash-d235.html; no peer-reviewed HOSE price-limit study found | Press | D as reported |
| Safety note | One search result (cavac.at) contained embedded instructions addressed to the assistant; they were ignored and the page was not used | — | — |
| E-sizing … E-redteam | [../notes/R10_evidence/](../notes/R10_evidence/) `r10_sizing`, `r10_stress`, `r10_conc`, `r10_perf`, `r10_redteam` (positions, reference implementations, tests, scripts, outputs) | Observed on local data | 2026-11-13 |
