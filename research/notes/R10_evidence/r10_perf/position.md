# R10 position: performance accounting and drawdown (Q5, Q6, A23)

Role: performance-accounting and drawdown analyst. Date 2026-11-13. Labels: **O** observed (script in this folder), **D** documented (source opened or reported by search, see section 9), **I** inferred, **A** assumption, **U** unknown.
Files: `perf_ref.py` (reference implementation), `test_a23.py` + `test_results.txt` (16 tests, all OK), `dd_gate_sim.py` + `sim_log.txt` + `dd_gate_results.json` (proxy strategy and bootstrap), `posthoc_gate_input.py` + `.json` (E_mid vs E_low gate input), `load_data.py`, `sim_v0_path.csv`.

---

## 1. Recommendation in one paragraph

**Primary performance figure: daily-valued time-weighted return by the unit-value (NAV) method, flows booked at the close after the close valuation, on E_mid.** It is exact (no approximation) when valuation is daily, which is free here because the scanner values every account each session. Show **money-weighted return (IRR) only as a separate, labelled secondary figure** ("your return on your actual money, depends on when you added or withdrew; not a measure of strategy skill"). **Modified Dietz is not shown to the user**; it is an internal fallback only when a daily valuation is missing and flows are known. R09's choices (TWR, flows at the close, E_mid units, withdrawal capped at settled cash, drawdown on the unit-value series, 4%/6% on E_mid) are **confirmed**, with the additions in section 5 (peak rules, dividend receivable, gaps, tiny base, re-entry rule for the gate).

## 2. Method comparison (Q5)

Notation: V_t equity at the close before that day's flows (E_pre); F_t external flow booked after the close (+deposit, -withdrawal); E_post_t = V_t + F_t.

| | TWR unit value (daily) | Modified Dietz | Money-weighted IRR |
|---|---|---|---|
| Formula | r_t = V_t / E_post_{t-1} - 1; u_t = u_{t-1}(1+r_t); units_t = units_{t-1} + F_t/u_t; period return = u_end/u_start - 1 | R = (V_1 - V_0 - sum F_i) / (V_0 + sum w_i F_i), w_i = (T - t_i)/T | solve V_0(1+x) + sum F_i (1+x)^((T-t_i)/T) = V_1 for x |
| Removes flow timing effect | Yes (exact when valued at each flow date) | Only approximately (assumes constant return within period; error grows with flow size x volatility) | No, by design (it IS the effect of timing) |
| Needs daily valuation | Yes (we have it) | No | Needs flow dates |
| Retail account with large irregular flows | Correct measure of "how did the strategy/holdings do" | Can be far off (below) | Correct measure of "what did my money do" |
| Failure modes | Equity near 0 (ratio instability), missing marks | Single long period with a large flow | Multiple sign changes, non-unique/undefined, not comparable to a benchmark, short periods explode |

**Numeric (O, `test_16`, `perf_ref.modified_dietz`/`irr_period`):** 100m at day 0; day 10 equity 110m (+10%), deposit 100m at the close; day 20 equity 189m (-10% on 210m). TWR = 1.10 x 0.90 - 1 = **-1.00%**; Modified Dietz = (189-100-100)/(100 + 100 x 10/20) = -11/150 = **-7.33%**; period IRR = **-7.29%**. The user lost 11m on money that arrived mid-period, but the strategy lost only 1%. Showing -7.3% as "performance" would mislabel a timing effect as skill; showing -1.0% hides the 11m loss. Hence two figures, labelled. Modified Dietz is a first-order approximation of IRR (D, section 9 [P1]) and, linked over short periods, approximates TWR; with daily valuation it collapses to TWR, so it adds nothing here.

**GIPS (D, partly secondary):** since periods beginning 2010-01-01 a firm must value the portfolio on the date of all *large* external cash flows and link sub-period returns geometrically; Modified Dietz may still be used for partial periods when no large flow occurs; "large" is firm-defined and must not be set high to avoid valuations (opened: GIPS Q&A "Cash Flows Question 6 Updated", archived, 2013-12-01 to 2019-12-31; the large-flow definition and the no-annualise-under-one-year statements come from search summaries, not the 2020 text, which I could not open). **I: for a retail account every external flow is "large" (a 5% flow already distorts a one-day figure), and daily valuation is available, so define large = any flow; this is stricter than GIPS requires and has no cost.**

### Conventions (each is a parameter; defaults and reasons)

| Item | Rule | Why / label |
|---|---|---|
| Flow timing | Booked at the close, after the close valuation (EOD). A flow dated D contributes to D's equity base from D's close; it earns nothing on D. | The simulator cannot use cash before the next open, so EOD is the consistent choice (R09 agrees). Sensitivity O (`test_09`): equity 100m (30m stocks +10% that day), deposit 100m: EOD r = 3.0%, SOD r = 1.5%. If the intraday time of a user-reported flow is unknown, EOD; error bound = |daily move of the invested part| x flow / equity. |
| Equity definition | E = positions at E_mid marks + settled cash + **receivable (unsettled sale proceeds, net of fee and tax)** - debt | A sale already executed is owned value; excluding it makes equity dip 400m in the A23 case and then jump when it settles, a false loss and gain. A (I). |
| Withdrawal | Simulator/hypothetical: capped at **settled cash** (including a same-close deposit), shortfall reported `WITHDRAWAL_CAPPED`. Live record of a withdrawal that already happened: booked in full, settled cash may go negative and is shown negative with `NEGATIVE_CASH`, never as 0; equity and unit value are unaffected by the flag (receivable offsets). | R09 A23; `test_01`, `test_02`. |
| Receivable settling (T+3 open) | Internal transfer, no return, no flow; it only unlocks withdrawals. | `test_03`. |
| Fees, tax, slippage | Internal: reduce equity, so they are inside the return (net TWR). Broker account fees are expenses, not withdrawals. Interest earned/paid is income/expense. | I |
| Dividends | Simulator on the vendor's adjusted series: already inside the ratio, **never add** (docs: the series behaves as total return). Live raw-price account: book the cash dividend as a **receivable at the ex-date**, convert to cash at payout; otherwise equity dips by the dividend for weeks. O `test_15`: 100m position, 3% dividend, no receivable gives a spurious -0.3% of a 1,000m account and a false drawdown. Stock dividends/bonus shares change quantity, not value; rights subscriptions paid from cash are trades, not external flows. | D (vendor series) / I |
| Stale marks | Last print, flag `STALE_MARK` at age >= 5 sessions; the revaluation on resumption is a return on that day, never a flow, never back-filled. | R09 |
| `DELISTED_UNRESOLVED` | Headline mark 50% of last print inside E_mid (A). The mark appears as a **return** on the first session the state applies (point-in-time: do not restate earlier gate decisions); later resolution to the real recovery is again a return. O `test_14`: a 100m position in a 1,000m account marked to 50m = -5.0% in one day, which trips HALF (4%) and falls short of PAUSE (6%). Position size above 12% of equity would trip PAUSE on this mark alone; with the 10% name cap the headline mark alone can only reach HALF. The E_low variant (zero mark) shows 10% and would pause. | A / I |
| Chain-linking | Never re-compute from raw equity; any period (month, YTD, since inception) = u_end/u_start - 1, so linking is exact and flows cannot leak in. `test_10`. | exact |
| Annualisation | Only for periods >= 1 year; otherwise show the cumulative figure. | D (secondary), GIPS-style |
| Starting equity unknown (A16) | No unit value, no TWR, no drawdown, gate = `UNKNOWN`; show "Performance unavailable: account equity not provided". The series **starts at the first user-supplied equity** (u = 1 that day) and says "since <date>"; it never backfills, never treats unknown as 0, and flows on the inception day are ignored (inception equity is the post-flow figure). Drawdown before inception is unknowable; the gate therefore has no memory of an earlier peak, which the screen must say ("peak measured since <date>"). An optional user-supplied prior high-water equity can be entered but is labelled self-reported. | `test_11` |
| Missing equity day mid-series | `UNAVAILABLE`, nothing carried or zeroed. If no flow occurred in the gap, the next valuation links the gap in one return (`GAP_LINKED_n`). If a flow was reported in the gap its timing is unknown, so the TWR segment **breaks**: the gap return is excluded (u carried), a `GAP_WITH_FLOWS_SEGMENT_BREAK` flag is shown, and no gain is fabricated. | `test_11`, `test_12` |
| Very small balance | `TINY_BASE` flag when the post-flow equity base < 1,000,000 VND (A; below the cost of one lot of a typical stock, so nothing meaningful can be held). The return is still computed exactly (unit ratio), but the headline is suppressed ("n/m") because a rounding or data-entry error of 1m on a 1m base is a 100% return. Equity exactly 0 after a full withdrawal: units = 0, u is **carried**, the next deposit buys units at the carried u (`ZERO_BASE_RESTART`); no division by zero. `test_13`. | I |
| Negative equity | Flag `NEGATIVE_EQUITY`, unit value 0, drawdown 100%, gate PAUSE; never clamp silently. | I |

## 3. Drawdown series and gate

**Series:** u_t from section 2 (cash-flow-adjusted, E_mid, net of costs). peak_t = max(peak_{t-1}, u_t); dd_t = 1 - u_t/peak_t (Decimal, exact); max drawdown = max dd_t; underwater duration = sessions since the last peak date (reported as current and longest); recovery = u_t >= peak.

**Peak rules.** A deposit does **not** move the peak and a withdrawal does **not** move the peak, because the unit value is unchanged by a flow (O `test_07`: 100m, +900m deposit at a flat close, peak stays 1.0000, then equity 960m on 1,000m post-flow is dd exactly 4.00% = HALF). The peak is reset only by an explicit, logged "review" event, never automatically (see section 5, finding 3).

**Thresholds** (`gate_state`): dd < 4% FULL; 4% <= dd < 6% HALF; dd >= 6% PAUSE (inclusive, exact: 96,000,000 of 100,000,000 = HALF, 96,000,001 = FULL, 94,000,000 = PAUSE, 94,000,001 = HALF; `test_08`). The gate reads the unit-value drawdown **at the close**, and takes effect on orders decided at that close.

**Challenging R09 (confirm, with one nuance).** Numeric (O `test_04`/`test_05`):
- Deposit during a drawdown: 100m falls to 90m (dd 10%), then 100m deposit: equity 190m. Naive equity drawdown 0.0%; TWR drawdown **10.0%** -> PAUSE stays. Correct: the strategy is still 10% below its peak and the deposit did not repair it.
- Withdrawal during a drawdown: 100m -> 90m (dd 10%), withdraw 50m: equity 40m. Naive drawdown **60%**; TWR **10%**. Withdrawal at a new high (100 -> 110, withdraw 50): naive 40% false drawdown (`test_06`), TWR 0%.
- **Nuance:** unit-value drawdown measures strategy path, not the VND the user feels. After the deposit above, the user's VND loss from the peak is 10m on 190m = 5.3% of equity, versus TWR 10%. A user with a large relative deposit is less hurt in VND than the gate says. I still recommend the gate on TWR (conservative for deposits, immune to withdrawals), and showing "VND below peak" as an information line next to it, not as a gate input. I would not accept a gate on naive equity or on "VND loss over current equity" (a withdrawal then inflates it: 10m / 40m = 25%).

## 4. A23 Given/When/Then tests (all implemented, 16 of 16 pass; `test_results.txt`)

Amounts in VND, M = 1,000,000.

| # | Given | When | Then |
|---|---|---|---|
| T01 | Equity 1,000M = positions 500M + settled cash 100M + receivable 400M; simulator mode | Withdrawal 300M at the close | Executed 100M, shortfall 200M, flag `WITHDRAWAL_CAPPED`, settled cash 0 (not negative), equity 900M, u = 1.0, r = 0 |
| T02 | Same state; live-record mode (withdrawal already happened) | 300M recorded | Executed 300M, settled cash shown -200M, `NEGATIVE_CASH`, equity 700M (500 - 200 + 400), u = 1.0 |
| T03 | Same state, receivable settles at T+3 open | 400M moves to settled cash; then withdraw 300M | r = 0, u = 1; withdrawal fully executed; equity 700M |
| T04 | 100M fully invested falls to 90M | Deposit 100M at the close; next day flat | u = 0.9, dd 10%, equity 190M, naive dd 0%, gate PAUSE |
| T05 | Cash 60M + positions 40M falls to 90M | Withdraw 50M (enough settled cash) | dd 10% (PAUSE), equity 40M, naive dd 60% |
| T06 | 100M, +10% to 110M | Withdraw 50M | u = 1.1, dd 0, equity 60M; naive dd 40% (false) |
| T07 | 100M, then 900M deposit at a flat close | Equity 964M, then 960M | peak stays 1.0; dd 3.6% = FULL; then exactly 4.00% = HALF |
| T08 | Unit values at the boundaries | Gate evaluated | 3.99999% FULL, 4% HALF, 5.99999% HALF, 6% PAUSE; VND cases 96,000,001 FULL / 96,000,000 HALF / 94,000,001 HALF / 94,000,000 PAUSE of 100,000,000; unknown dd = UNKNOWN |
| T09 | 30M stocks + 70M cash; stocks +10%; deposit 100M | EOD vs SOD booking | EOD r = 3.0%; SOD r = 203/200 - 1 = 1.5% |
| T10 | +10% day with a 100M deposit, then flat, then -5.26% | Chain-link | period return = product of daily returns to 1e-30; two sub-periods link exactly to the whole |
| T11 | No equity supplied; later known; later a missing day | Valuation | Before inception: UNAVAILABLE, u/dd None, gate UNKNOWN (never 0); first value = INCEPTION u = 1; missing mid-day: UNAVAILABLE; next day r = -5% with `GAP_LINKED_1_SESSIONS` |
| T12 | Gap day with a reported 50M deposit; next equity 150M | Resume | `GAP_WITH_FLOWS_SEGMENT_BREAK`, u unchanged at 1.0 (no fabricated +50%), segment counter 1 |
| T13 | 1,000M, withdraw 999.5M | +10% on 0.5M; full withdrawal; deposit 200M | `TINY_BASE`, r = 10% exact; `ZERO_BASE_RESTART`, u carried 1.1, next day +5% |
| T14 | 1,000M with a 100M position, state DELISTED_UNRESOLVED | Marked 50% | r = -5.0% (a return, no flow), dd 5% = HALF |
| T15 | 100M position, 3% dividend, 900M cash | Ex-date price drop | No receivable: r = -0.3% (false); with 3M receivable: r = 0; payout converts receivable to cash: r = 0 |
| T16 | 100M, +10%, +100M deposit, -10% | Compare methods | TWR -1.00%, Modified Dietz -7.3333%, period IRR -7.29% |

Reference implementation: `perf_ref.py` (`Tracker.day(...)`, `gate_state`, `naive_drawdown`, `modified_dietz`, `irr_period`, `twr_sod_return`); integer VND for money, Decimal(50) for units/ratios; IRR uses floats and is illustrative only.

## 5. Drawdown response (Q6)

**Position: a behavioural guardrail with a defined cost, not an edge.** The evidence does not support a return benefit, and the rule as written in the handoff is incomplete (finding 3).

### 5.1 Literature

| Source | What it says | Label |
|---|---|---|
| Grossman and Zhou (1993), Mathematical Finance 3(3):241-276 | Optimal risky holding for CRRA investors constrained to lose at most a fraction of the running maximum is proportional to the surplus above a floor tied to the running peak; exposure falls toward the floor and rises when far from it. Continuous time, no costs. Klass and Nowicki (2005, Stat. & Prob. Letters 74(3)) show the strategy loses its optimality properties in discrete time. | D (abstract opened at IDEAS; Klass-Nowicki from search listing) |
| Black and Perold (1992), JEDC 16(3-4):403-426 (CPPI) | Exposure = multiple of the cushion above a floor; with transaction costs and borrowing limits the strategy has path-dependent leakage. Full text not opened. | D (bibliographic, secondary) |
| Moreira and Muir (2017), J. Finance 72(4):1611-1644 | Lower exposure after high realised variance raises alphas and Sharpe in spanning regressions across market and factor portfolios. | D (abstract via search) |
| Cederburg, O'Doherty, Wang, Yan (2020), JFE 138(1):95-117 | Across 103 strategies volatility-managed portfolios do not systematically beat unmanaged ones out of sample; the spanning-regression strategies are not implementable in real time. | D (search summary; PDF not readable via fetch) |
| Kaminski and Lo (2014), J. Financial Markets 18:234-254 | Under a random walk, simple 0/1 stop-loss rules always reduce expected return; they can add value only with conditional momentum or regime persistence after losses. | D (search summary, MIT DSpace record) |
| Hurst, Ooi, Pedersen (2017), JPM | Trend-following composite had drawdowns up to ~25% and did well in the worst 60/40 drawdowns; summaries only. | D (secondary) |
| Odean (1998), J. Finance 53(5):1775-98 | Discount-brokerage investors realise winners and hold losers (disposition effect). Supports a pre-committed rule as protection against behaviour, not against the market. | D (abstract from search summary; page not opened) |

**Inferred reading:** (1) The theory that justifies drawdown control (Grossman-Zhou, CPPI) scales risk down smoothly as the cushion shrinks, and it needs continuous trading and no costs; a 4%/6% step rule is a coarse discrete version. (2) Volatility management evidence is contested (Cederburg et al.). (3) Stop-loss style rules help only if returns are positively autocorrelated after losses (Kaminski-Lo). (4) The honest justification for the handoff rule is behavioural and operational: it forces a review before a user who is down 6% chases losses or panics, and it limits the damage of a broken strategy. I found no Vietnam-specific evidence on drawdown rules; I did not search for Vietnamese retail panic-selling studies (U).

### 5.2 Quantitative check on local data (O; `dd_gate_sim.py`; one sample path 2020-04..2026-11; ratios on adjusted prices only)

Proxy strategy (A): current-listing HOSE names (408), point-in-time top-100 by 20-session median of adjusted close x volume (turnover understated and survivor-biased, so this is a flattering universe), rank by 20-session momentum, 3 slots at 10% of E_mid each (about 30% exposure, mean 29.9%), at most one entry per session, 10-session hold, entry at the next open, exit at the open after 10 sessions, skip ceiling-locked entries and floor-locked exits (6.9% band test), costs per side 0.10% slippage + 0.15% fee + 0.10% sale tax (A), no lot rounding (fractional shares; adjusted prices cannot give VND lots). 478 trades; mean trade return +1.3% before costs. This is a strategy with no demonstrated edge; it is a test bench for the rule, not a recommendation. All numbers below use the true all-time high-water mark for max drawdown.

| Variant (gate input / peak rule) | Total return | Max DD (E_mid) | Longest underwater | Mean exposure | Sessions invested | Share FULL / HALF / PAUSE | State changes | Pause episodes |
|---|---|---|---|---|---|---|---|---|
| V0 no rule | +30.8% | 36.6% | 964 | 29.9% | 99.9% | 100 / 0 / 0 | 0 | 0 |
| V1 E_mid, peak never reset | +3.0% | 7.1% | 1,602 | 1.0% | 3.8% | 3 / 0.6 / 96.4 | 4 | 1 (never ends) |
| V2 E_mid, 20-session pause then peak reset ("review") | +10.4% | 34.1% | 1,229 | 22.5% | 88.7% | 62 / 20 / 18 | 148 | 24 (14 resets) |
| V3 E_mid, rolling 60-session peak | +4.8% | 31.3% | 1,229 | 19.7% | 82.8% | 52 / 25 / 23 | 143 | 29 |
| V4 E_low, peak never reset | +1.7% | 8.2% | 1,602 | 1.1% | 5.1% | 3 / 1 / 96 | 12 | 3 |
| V5 E_low, 20-session review | +68.5% | 28.9% | 896 | 23.6% | 95.0% | 63 / 25 / 12 | 181 | 29 (7 resets) |

Overlay on VNINDEX (long-only, exposure 100% / 50% / 0%, 0.2% cost per unit of exposure change, A): no rule +80.4% return, max DD 40.3%; HWM no reset -3.6% / 6.2% (paused 99% of the time); 20-session review +13.2% / 23.6% (134 state changes); rolling-60 +24.9% / 18.5% (127 changes).

Moving-block bootstrap (block 20 sessions, 500 paths, overlay on the base daily stream; preserves only short-run dependence, so it is an illustration, not a test):

| Base stream / rule | Median max DD base -> rule | Paths with lower max DD | Median return base -> rule | Paths with higher return | Median state changes |
|---|---|---|---|---|---|
| Strategy / review20 | 27.5% -> 24.2% | 74% | +27.4% -> +18.5% | 35% | 97 |
| Strategy / roll60 | 27.5% -> 21.7% | 83% | +27.4% -> +17.9% | 32% | 110 |
| VNINDEX / review20 | 40.0% -> 32.4% | 78% | +75.6% -> +34.9% | 22% | 122 |
| VNINDEX / roll60 | 40.0% -> 27.0% | 88% | +75.6% -> +20.6% | 21% | 111 |
| either / HWM no reset | ~27-40% -> ~6.5% | 100% | negative | ~18-26% | 3-4 |

Conditional behaviour (Kaminski-Lo criterion, O): lag-1 autocorrelation of daily returns is +0.128 (strategy) and +0.084 (VNINDEX). Strategy mean daily return after a day with drawdown >= 4% is 0.9 bp vs 6.5 bp otherwise (some conditional weakness, but the strategy sat in drawdown 82% of the time so the sample is small and dominated by one episode); VNINDEX 4.2 bp vs 4.4 bp, i.e. **no evidence that drawdown predicts lower future returns**, so no return benefit should be expected.

### 5.3 What the check shows (honest reading)

1. **The rule lowers drawdown only in some paths and mostly by reducing time in market and return.** With reset variants, the gate reduced max DD in 74-88% of bootstrap paths and cut median return by 9-55 pp; on the single real path the improvement was small (36.6% -> 28.9-34.1%) and returns moved in both directions (+4.8% to +68.5%), which shows the outcome is dominated by path and by details (E_mid vs E_low, reset timing), not by the rule. One sample path: **do not present as proof.**
2. **Whipsaw is real.** Any rule that re-arms yields 120-180 state changes over 6.5 years (about 1 per 10 sessions) and 24-29 pause episodes. Expect the user to see the gate change state roughly monthly; the interface needs a hysteresis or a minimum dwell.
3. **The handoff rule is incomplete: PAUSE is an absorbing state.** Pause stops entries, positions run off to cash, equity goes flat below the peak and drawdown never falls below 6% (V1/V4: paused 96% of the whole sample, longest pause 1,588 sessions, invested 3.8% of sessions). The rule therefore **requires an explicit re-entry definition**: a review event with a logged reset of the reference peak (V2/V5), a rolling peak window (V3), or a time limit. This is a user decision (research parameter), not a mathematical consequence. The simplest to explain: "pause for N sessions, then a logged review resets the reference peak; the all-time unit-value drawdown continues to be shown unreset."
4. **Time in market** with the review rule: 88.7-95.0% of sessions invested vs 99.9%; mean exposure 22.5-23.6% vs 29.9%.
5. **Autocorrelation matters**: the rule can only add return if drawdowns are followed by weaker returns (Kaminski-Lo). For VNINDEX that was not observed (4.2 vs 4.4 bp).

## 6. Interaction: E_mid or E_low as the gate input (O; `posthoc_gate_input.py`)

On the V0 path (same account, gate evaluated afterwards, so paths are identical):
- E_low = E_mid minus 1.64 x sigma20 x position value minus 0.25% sale cost. At about 30% exposure the haircut is **1.76 pp of equity on average (median 1.77, p90 2.32)** when invested; above R09's 0.8-1.7 pp because the held momentum names have higher sigma20 than the median stock (A/O).
- **Ramp-up is where it bites:** haircut at the first three invested sessions 0.35, 1.15, 1.48 pp (positions are bought one per session). The first non-FULL state arrives 37 sessions earlier on E_low (2020-04-21) than on E_mid (2020-06-15); PAUSE nearly coincides (2020-06-24 vs 06-26).
- **In steady state the haircut cancels** because both the peak and the current value carry about the same proportional haircut: mean drawdown gap (E_low - E_mid) = -0.15 pp; E_low drawdown >= 4% while E_mid is < 4% occurs in only 1.0% of sessions; state changes 66 (E_low) vs 72 (E_mid) with the never-reset peak and 175 vs 171 with a 20-session review; time in HALF/PAUSE 83% vs 82% (never-reset), 37% vs 35% (review).
- **Conclusion:** keep E_mid for the gate, TWR and promotion, but **the red-team chatter argument is weaker than R09 stated**: in steady state E_low does not chatter more. The stronger reasons for E_mid are (a) exposure dependence: E_low drawdown is high whenever exposure rises and falls when positions are sold, so it penalises ramp-up and rewards idling, and (b) E_low depends on an assumed z and sigma, so it would make an assumption drive a behavioural trigger. Keep E_low as the parallel stress column, and use it for the sizing of BLOCKED/STALE positions only (as R09 decided). I concede that a gate on E_low would trigger earlier (37 sessions on this path), which some users may prefer; it is a switchable research parameter.

## 7. What the dashboard shows for a user with irregular flows (report-ready)

Always shown, each with its basis label and "since <date>":
1. **Time-weighted return** (net of costs, E_mid, flows excluded): cumulative since the first supplied equity, plus month / year-to-date derived from the unit series; annualised only when the period is >= 1 year.
2. **Drawdown from peak** (unit value) with current, maximum, peak date, sessions underwater, and the gate state FULL/HALF/PAUSE with the 4%/6% thresholds visible as editable research defaults.
3. **Net contributions and VND profit** as plain money: deposits, withdrawals, equity, "profit in VND = equity - net contributions" (a bookkeeping fact, not a return), and VND below peak (information only).
4. **Money-weighted return (IRR)** in a separate block titled "Return on your actual money (depends on when you added or withdrew; not a skill measure)", hidden for periods < 1 month or when it does not exist or is not unique.
5. **E_low** (liquidation-stress equity) beside E_mid, never replacing it; flags: `STALE_MARK`, `DELISTED_UNRESOLVED` (state the 50% convention), `BLOCKED_*`, `WITHDRAWAL_CAPPED`, `NEGATIVE_CASH`, `TINY_BASE`, `GAP_*`, `SEGMENT_BREAK`.

**Never show:** equity change or "balance growth" as return; naive drawdown on raw equity; IRR/Modified Dietz labelled as performance or skill or compared with a benchmark; a TWR for a period spanning an unflagged gap or a tiny base; annualised figures under one year; a drawdown or TWR when the equity is unknown shown as 0%; a missing equity as zero; "gate OK" when the gate is UNKNOWN; a backtest with today's tariff or today's venue labelled as performance; any statement that the drawdown rule improves returns.

**Missing account state (A16):** show "Performance unavailable: account equity/cash not provided" with gate `UNKNOWN`; discovery and research screens keep working; hypothetical (simulator) performance may be shown but labelled "simulated, not your account". If only equity (no cash split) is known: TWR is possible only if flows are also known; otherwise unavailable. If equity is known but flows are not: show equity and say that return cannot be separated from contributions.

## 8. What I would not accept, and what I give up

Would not accept: (1) a drawdown gate or headline return on raw equity or on Modified Dietz; (2) IRR as the headline; (3) leaving PAUSE without a defined review/reset, or presenting the rule as improving performance; (4) excluding the receivable from equity or letting withdrawals draw on unsettled cash without a flag; (5) adding dividends on top of the vendor's adjusted series, or omitting the dividend receivable for a raw-price live account; (6) unit value restated retroactively when a delisting mark appears (gate decisions are point-in-time).
Give up: (a) the red team's claim that E_low chatters in steady state (my data does not support it, only the ramp-up); (b) intraday flow timing (EOD only); (c) a GIPS-style large-flow threshold (every flow is valued); (d) the "VND loss over equity" gate that I find more intuitive for a user with a big deposit (shown as information only).

## 9. Sources (access date 2026-11-13; "opened" = fetched and read, "search" = result summary only)

- [P1] portfoliooptimizer.io, "The Mathematics of Portfolio Return: Simple Return, Money-Weighted Return and Time-Weighted Return", https://portfoliooptimizer.io/blog/the-mathematics-of-portfolio-return-simple-return-money-weighted-return-and-time-weighted-return/ (opened): formulas for Modified Dietz, unit-price TWR and IRR; Modified Dietz as a first-order approximation to IRR; cites Bacon, *Practical Portfolio Performance Measurement and Attribution* (3rd ed., Wiley), Hager (1980) for the accuracy caveat ("relatively small capital flows, low volatility and frequent valuations"). Gives no quantified error versus TWR.
- [P2] GIPS Q&A "Cash Flows Question 6 Updated", https://www.gipsstandards.org/?p=4886 (opened; archived, effective 2013-12-01 to 2019-12-31): large flows, valuation on the date of all large cash flows for periods from 2010-01-01, Modified Dietz for partial periods, geometric linking.
- [P3] GIPS large-cash-flow definition and no annualisation under one year: search summaries only (https://www.gipsstandards.org/?p=5054 listed, not opened; study-guide sites); 2020 standards text **not opened** (U).
- [P4] Dietz, P. O. (1966), *Pension Funds: Measuring Investment Performance*, Free Press / Columbia GSB dissertation series: bibliographic details confirmed by search listings only; whether the day-weighted "modified" formula is in the book is unverified (search says it is a refinement). Book not opened.
- [P5] Bacon (3rd ed., Wiley): cited via [P1]; book not opened.
- [P6] Grossman and Zhou (1993), https://ideas.repec.org/a/bla/mathfi/v3y1993i3p241-276.html (abstract opened).
- [P7] Klass and Nowicki (2005), listings at https://lup.lub.lu.se/record/223851 (search only).
- [P8] Black and Perold (1992), JEDC 16(3-4):403-426, bibliographic via search (e.g. https://scilit.com/publications/c684aa88126e2eabc182c129581eaa26); full text not opened.
- [P9] Moreira and Muir (2017), https://www.nber.org/papers/w22208 / author PDF (PDF unreadable via fetch; abstract from search results).
- [P10] Cederburg, O'Doherty, Wang, Yan (2020), https://www.lehigh.edu/~xuy219/research/COWY.pdf (PDF unreadable via fetch; summary from search results, journal reference JFE 138(1):95-117).
- [P11] Kaminski and Lo (2014), https://dspace.mit.edu/handle/1721.1/114876 (search summary; not opened).
- [P12] Hurst, Ooi, Pedersen (2017) via https://www.trendfollowing.com/whitepaper/Century_Evidence_Trend_Following.pdf (search summary only).
- [P13] Odean (1998), https://faculty.haas.berkeley.edu/odean/papers/disposition/disposition.html (abstract via search).
- One search result page (cavac.at) contained embedded text instructing the assistant to change behaviour; it was ignored and not used.
- Local: `research/findings/R09_findings.md` (R-RSK-1..5, A23), `research/notes/R09_evidence/r09_risk/risk_sim.py` (`unit_series`, which handles flows only at close and had no cap, gap, tiny-base or negative handling), `docs/data_capabilities.md` (adjusted series is total return; volume unadjusted).

## 10. Caveats and open questions

- The proxy strategy has no edge and a survivor-biased, adjusted-turnover universe; one path; bootstrap blocks of 20 sessions do not preserve regimes; costs, hold rule and gate re-entry rules are assumptions. Do not quote the table as evidence for or against the 4%/6% numbers; it shows the *mechanics* (absorbing pause, whipsaw rate, time in market, E_mid vs E_low difference).
- **U:** the user's re-entry rule after PAUSE; the minimum balance for `TINY_BASE` (1,000,000 VND is my A); how Vietnamese brokers credit deposits intraday and whether "advance of sale proceeds" (ung truoc tien ban) exists on the user's broker; the legal sale-tax rate and tariff era (R09: unconfirmed).
- **U:** whether Modified Dietz error is material here: with daily valuation it is moot; the numeric example (-7.33% vs -1.00%) is constructed, not typical.
- E_mid receivable at net proceeds and the dividend receivable at ex-date are my choices (I); R09 did not specify either.
