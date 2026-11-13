# R10 stress-scenario analyst: position (research question 2; calibration side of Q4 and Q6)

Date 2026-11-13. Labels: **O** observed (script in this folder), **D** documented (URL), **I** inferred, **A** assumption, **U** unknown.
Scripts (run with `~/.venv/Scripts/python.exe`, DB opened read-only): `s0_prep.py` (panels), `common.py` (gate, venue, periods), `s1_market_sector.py`, `s1b_sector_liq.py`, `s2_calibration.py`, `s3_gap.py`, `s4_joint.py`, `s5_factor.py`, `s6_extra.py`; raw outputs `s1_out.txt`, `s1b_out.txt`, `s2_out.txt`, `s3_out.txt`, `s4_out.txt`, `s5_out.txt`, `s6_out.txt`.

## 0. Sample definitions and caveats (read first)

- Calendar: the 1,707 VNINDEX sessions, 2020-01-02..2026-11-05. Prices adjusted (incl. cash dividends); only ratios are used. No-trade days carry the last close (carry mark) and are not counted as returns.
- "Liquid HOSE" = current exchange HOSE, HOSE-from date = session after the last |ret| in (7.25%, 10.25%] (R09 band-fit rule, date-versioned venue), traded that day, **median-20 adjusted turnover >= VND 10bn (lagged one session)**. This is a *proxy* (**A**): adjusted close x unadjusted volume understates raw turnover (about 0.3x in early 2020, about 1x by 2026), so the gate is effectively stricter in 2020-21 (fewer, bigger names: 29-67 names in 2020 vs 219 in 2023-26). No raw-turnover reconstruction was done, so all sector indices are equal-weight (EW); a variant weighted by adjusted turnover is in `s1b_out.txt` and differs by 0-5 pp.
- Entry = close of day t, horizon 10 sessions (the horizon in the brief), overlapping entries (clustered: effective independent sample is far smaller than n; 2020-03 is about 22 sessions).
- "Loss path" = worst close (or worst low) among t+1..t+10 divided by close t, minus 1. Terminal = close t+10.
- Periods: calm = 2023-01..2026-11 (includes the 2025-04 tariff shock and 2026-03, so it is not tame); "2022 Q2-Q4" = entries 2022-04-01..12-31; "2020-03" = entries in March 2020.
- Sector = current ICB level-2 code in `symbols` (not date-versioned); names are my reading from example tickers (SSI/VND/VCI = 8700, VHM/NVL/DIG = 8600, VCB = 8300, HPG = 1700) and the ICB 2019 super-sector list (**I**; no label table exists in the DB).

## 1. Scenario table: named scenarios with explicit parameters (Q2)

Loss ratios are fractions of the reference price. A "floor chain of k sessions" means k consecutive closes at the floor, measured from the last close before the first locked session.

| ID | Scenario | Parameters | Value | Status |
| --- | --- | --- | --- | --- |
| A1 | Floor chain HOSE | 1-0.93^k, k = 1, 2, 3, 5 | 7.0 / 13.5 / 19.6 / 30.4% | D (band) / arithmetic |
| A2 | Floor chain HNX | 1-0.90^k | 10.0 / 19.0 / 27.1 / 41.0% | D (band) |
| A3 | Floor chain UPCoM | 1-0.85^k | 15.0 / 27.75 / 38.6 / 55.6% | D (band) |
| B1 | Gap through a stop, intraday-resting (entry open, 10 sessions) | stop 3/5/7% | gapped-through share 8.7/11.4/16.7% (all), 6.9/8.7/12.9% (2023+), 12.1/15.4/21.8% (2022 Q2-Q4), 26.8/32.5/39.4% (2020 H1); mean excess beyond the stop when gapped 1.6/1.7/2.1 pp (p95 4.9/5.2/5.9 pp) | O |
| B2 | Gap through a stop, EOD close-basis (R09 primary: exit at next open) | stop 3/5/7% | next open is below the stop in 85% of triggers; mean realised exit loss 5.1/7.3/9.6% (p99 14.1/16.1/18.7%); mean excess 2.1/2.3/2.6 pp over the stop | O |
| C1 | Market shock VNINDEX, h = 1/5/10/20 sessions | worst close-to-close, 2020-26 | -6.7% (2025-04-03; 2021-01-28 -6.67%), -16.9% (2025-04-09), -21.3% (2020-03-24), -27.5% (2020-03-24) | O |
| C2 | Same, 2022 Q2-Q4 (peak 2022-01-06 1,528.6 to trough 2022-11-15 911.9 = -40.3%) | worst h | h=1 -5.0%, 5 -11.0%, 10 -13.9%, 20 -20.4% (2022-05-16) | O |
| C3 | Same, 1% quantile of all windows | q1 | h=1 -4.4%, 5 -8.5%, 10 -12.7%, 20 -18.8% | O |
| C4 | HNXINDEX worst | h = 1/5/10/20 | -8.0% / -18.5% / -21.9% / -29.3% | O |
| D1 | Sector EW (liquid names), worst 10 sessions, all years | real estate 8600 -26.4%, securities 8700 -30.6%, banks 8300 -19.3%, EW liquid market -24.2% | O (EW; 1-5 names per sector in 8 of 18 groups: noisy) |
| D2 | Sector EW worst 5 / 10 / 20 sessions | RE -20.9 / -26.4 / -35.1%; securities -24.6 / -30.6 / -38.3%; banks -15.6 / -19.3 / -28.1%; basic resources -27.3 / -31.6 / -41.7%; construction -25.0 / -32.1 / -43.0% | O |
| D3 | 2022 EW peak-to-trough (Jan -> 2022-11-15) | RE -71%, securities -76%, banks -46%, EW liquid market -65% vs VNINDEX -40% | O (EW incl. small caps; cap-weighting would be milder) |
| D4 | Sector minus market, 10 sessions, 1% quantile | RE about -4.7%, securities -7.8%, banks -9.3%, retail -10.7%; sector-minus-EW-market q1 over liquid names -8.5% | O |
| E1 | Combined, scenario-level (stock 10-session, additive components) | market q5 + sector q5 + idio q5 | -25.4% (all), -36.6% (2022), -19.4% (calm) | O; realised exceedance only 0.56-0.85% against a nominal 5%: sum of component quantiles is comonotonic and over-conservative |
| E2 | Combined, quadrature on sector+idio | M + sqrt(G^2+E^2), p = 5% | -21.6% / -31.7% / -16.2%; exceedance 1.4-1.6% | O |

Notes that matter for the formula:
1. **First locked day.** A holder who cannot sell on the first locked session carries the whole 7% already in the mark; the k in 0.93^k counts floor *closes*, not additional sessions after the trigger. Measured from the pre-floor close, an exit at the first unlocked open after one floor close is bounded below by 0.93^2 = -13.5% (the next floor), so P(loss > 13.5%) = P(at least one more blocked session and no rebound) (**O**, section 3).
2. A stop does not bound this loss: the stop is a trigger, the exit is the next open (R09 R-LCK-5).
3. HNX/UPCoM chains are arithmetic only; HNX proxy coverage in `s6_out.txt`: P(10-session loss >= 19.0%) = 6.9% (all), 25.5% (2022 Q2-Q4), 3.0% (calm) at a 3bn adjusted-turnover gate; P(>= 27.1%) = 2.6% / 11.7% / 0.9%. HNX is therefore not safe at k=2 or 3 in a stress regime; HNX/UPCoM stay a reported-only proxy as in R09.

## 2. Calibration: how often is the scenario loss exceeded (liquid HOSE, 10-session path)? (O)

Share of entries whose 10-session **close-path** loss reaches the level (intraday-low path in brackets):

| Level | all (n=187,809) | 2020-03 | 2021 | 2022 Q2-Q4 | 2023-26 calm |
| --- | --- | --- | --- | --- | --- |
| -7% | 23.1% (30.5) | 70.6% | 23.5% | 48.0% | 18.2% |
| -13.5% (0.93^2) | 8.2% (10.9) | 53.6% | 6.6% | 27.2% | 4.7% |
| -19.6% (0.93^3) | 3.3% (4.5) | 32.0% | 1.8% | 14.2% | 1.4% |
| -20% (handoff flat) | 3.1% (4.2) | 30.0% | 1.7% | 13.5% | 1.25% |
| -30.4% (0.93^5) | 0.50% (0.72) | 3.8% | 0.15% | 2.9% | 0.08% |

Terminal-close exceedance of -19.6% is lower: 2.1% (all), 9.4% (2022), 0.8% (calm). Worst entry: -51.2%.

Read-out:
- **-19.6% is a floor-chain arithmetic bound, not a quantile.** Its realised 10-session exceedance is 1.4% in calm, 3.3% overall, 14% in 2022 Q2-Q4, and 32% for March 2020 entries. Coverage (1 - exceedance) is therefore 96.7% overall and 86% in 2022. The handoff's flat 20% has the same coverage (3.1% exceedance).
- By trailing-volatility tercile the fixed levels differ by 6x: P(>= 19.6%) = 1.1% (sigma20 median 1.4%), 2.1% (2.3%), 6.7% (3.5%) (`s2_out.txt`). A fixed percentage under-protects high-sigma names and over-protects low-sigma names.
- Vol-scaled stress s = m * sigma20 * sqrt(10) (sigma20 = std of the last 20 daily log returns), exceedance by period:

| s | all | 2020-03 | 2022 Q2-Q4 | 2023-26 | mean s |
| --- | --- | --- | --- | --- | --- |
| flat 20% | 3.09% | 30.0% | 13.5% | 1.25% | 20.0% |
| 4 sigma sqrt10 | 0.79% | 7.6% | 1.56% | 0.86% | 30.5% |
| max(19.56%, 3 sigma sqrt10) | 0.98% | 12.2% | 3.3% | 0.69% | 25.3% |
| max(19.56%, 4 sigma sqrt10) | 0.48% | 6.3% | 1.17% | 0.47% | 31.7% |
| max(19.56%, 5 sigma sqrt10) | 0.27% | 2.75% | 0.50% | 0.31% | 38.7% |

  z-multiples (realised loss path / (sigma20*sqrt10)): q5 -2.2, q1 -3.7, q0.5 -4.6 overall; 2022 q1 -4.4; 2020-03 q1 -6.7. Trailing sigma lags a regime break: in March 2020 even m = 5 is breached 2.75%.
- First floor-close behaviour (R09 re-test; 4,023 first floor closes of liquid HOSE, `floor_events.pkl`): first unlocked-open return vs floor close mean -1.7%, p5 -6.9% (R09: -1.7 / -6.9, matches). Measured **from the pre-floor close** (the holder's view): mean -8.5%, median -7.5%, p5 -13.4%, p1 -20.0%, worse than -13.5% 4.9%, worse than -19.6% 1.6%; at least one extra blocked session 11.5%, at least 2: 3.7%, at least 3: 2.1%, max 17. **One-price first floor days: n = 30 (R09: 37; definitional difference, tiny sample)**: mean -19.2% from the pre-floor close (-13.2% vs floor close), median -14.3%, p5 -50.9%, 50% worse than -13.5%, 36.7% worse than -19.6%, 80% with at least one further blocked session, 47% with at least three. Directionally confirms R09 (28.6% worse than the k=2 band on its 37); my numbers are larger, treat both as small-sample. Regime split of the all-events sample is *not* monotone (2022 Q2-Q4 worse-than-13.5% 2.5% vs calm 5.8%; 2022 rebounds were fast): the floor-chain tail is not a volatility-regime story, it is a locked-liquidity story (**I**).
- Therefore: -19.6% is neither a bound for the liquid HOSE holder (min -72%, max 17 blocked sessions) nor a fixed quantile. Report it as "three-lock arithmetic reference", and keep a vol-scaled term next to it.

## 3. Gap risk (O; `s3_out.txt`)

Overnight gap = open_t / close_{t-1} - 1 for liquid HOSE, consecutive rows.

| Condition | n | mean | p5 | p1 | P(gap <= -3%) | P(<= -5%) |
| --- | --- | --- | --- | --- | --- | --- |
| all days | 189,145 | +0.11% | -1.79% | -5.82% | 2.5% | 1.3% |
| prior day <= -3% | 17,771 | -0.71% | -6.82% | -6.97% | 15.6% | 10.2% |
| prior day <= -5% | 8,802 | -1.35% | -6.92% | -6.99% | 27.2% | 18.9% |
| prior day floor (<= -6.7%) | 5,416 | -2.05% | -6.95% | -6.99% | 38.0% | 27.6% |

By year, prior day <= -3% (P(gap <= -3%) / P(<= -5%)): 2020 25.8/17.7; 2021 15.1/10.0; 2022 24.2/15.3; 2023 5.6/1.9; 2024 4.0/2.3; 2025 15.5/13.5 (tariff shock); 2026 7.1/4.0. By year, prior day <= -5%: 2020 42.1/31.4; 2022 33.9/22.4; 2023 10.6/4.1; 2025 32.2/29.0. March 2020 only, prior day <= -5%: 52.7% gap <= -3%, 42.4% <= -5%. Unconditional all days by year, P(gap <= -3%): 2020 3.8%, 2022 6.5%, 2023 0.8%, 2024 0.5%, 2025 1.8%. A prior large loss multiplies the chance of a >= 3% gap by 6x in calm and 3.5-4x in stress years (the "p5 = -6.9%" is the floor mass: the next open is at the floor).

R09's gapped-through shares (7.7 / 10.2 / 14.2% for 3/5/7% stops): **order of magnitude and ordering verified, exact values not reproduced.** My intraday-resting-stop definition (first low <= S within 10 sessions of an open entry; gapped = open < S at day >= 1) gives 8.7 / 11.4 / 16.7% (all), 6.9 / 8.7 / 12.9% (2023-26), 12.1 / 15.4 / 21.8% (2022 Q2-Q4), 26.8 / 32.5 / 39.4% (2020 H1, n of triggers 535-915, small). R09's figures lie between my calm and all-period numbers; I did not find the script that produced them. **Correction that matters:** under the R09 *primary* EOD close-basis stop (trigger = close <= S, exit = next open), the exit is below the stop in 83-89% of triggers; mean realised exit loss is 5.1 / 7.3 / 9.6% for 3 / 5 / 7% stops (calm 4.6 / 6.8 / 9.0%; 2022 6.1 / 8.1 / 10.4%), mean excess 2.1 / 2.3 / 2.6 pp (2022: 3.1 / 3.1 / 3.4 pp), p99 exit loss 14.1 / 16.1 / 18.7%. So `planned_loss_per_share = P - S + c` understates the expected EOD-stop loss by about 2-2.6 pp of price for a latched EOD stop, a gap not in the handoff formula (**I**: add `gap_allowance` = 2.5% x P to planned loss if the stop is EOD-evaluated; zero for a resting-stop assumption plus a separate gap term of about 0.2-0.4 pp).

## 4. Regime dependence and recommended defaults (Q2 / Q4 calibration)

- Same ratio, different regime (10-session, liquid HOSE): P(>= 19.6%) 1.4% (calm) / 3.3% (all) / 14.2% (2022 Q2-Q4) / 32% (2020-03). VNINDEX q1 10-session: -8.5% (calm) / -12.7% (all) / -13.3% (2022) / -20.4% (2020 H1). Worst index 10-session: -17.8% calm (2025-04), -13.9% (2022), -21.3% (2020-03). Median stock sigma20 ranges 1.4-3.5% by tercile; daily gap p5 -1.2% (calm) vs -3.85% (2022).
- Pairwise correlation (daily returns, liquid HOSE, `s4_out.txt`): cross-ICB 0.05 (quiet days), 0.35 (calm 2023-26), 0.45 (2022 Q2-Q4), 0.50 (2020-03); same-ICB 0.17 / 0.43 / 0.52 / 0.52. Conditioning on index-down days gives 0.21-0.28 cross, which is a *selection artefact* (conditioning on the market return level removes the common factor's variance) and must not be read as "correlation falls in stress" (**I**; a Forbes-Rigobon-type bias).
- Stock response to index in 10-session windows (`s4_out.txt`): index10 <= -15%: stock mean -19.6% (ratio 1.07), P(stock <= -19.6%) = 58% (n = 8 windows); -15..-10%: mean -15.7% (ratio 1.29), 36%; -10..-7%: -11.4% (1.37), 17%; -7..-3%: -5.5% (1.24), 4.1%; calm +/-3%: 0.6%.
- **Recommendation (A/I):** keep the three-lock arithmetic (1 - (1-band)^3 by exchange and date) as a fixed *floor* of the stress ratio, and add a volatility term so the scenario scales with the regime: `s = max(1-(1-b)^3, m * sigma20 * sqrt(10))` with m = 4 as a research default (exceedance 0.48% all / 0.47% calm / 1.2% in 2022 / 6.3% in 2020-03), editable m in {3, 4, 5}. A pure fixed constant under-covers by 6x between regimes; pure vol-scaling under-covers regime breaks (trailing sigma). Do **not** tie the default to an unobserved "regime label"; use the instrument's own sigma20 and, as a second guard, `sigma_floor = max(sigma20, 0.5 * sigma60)`-type smoothing if the engineer wants one (not tested; **A**). A second, hypothetical regime overlay (VNINDEX below its 200-session average or index sigma20 above an editable threshold) may multiply m by 1.25 in the report view only; this was not tested here and should be sensitivity-only.
- **What the report must say (Documented principle, my wording):** the scenario set is built from six years of one market (about 1,707 sessions, two crashes, one 2022 drawdown), not a probability model; the 20% / 19.6% / 29% numbers are scenarios, not forecasts, and nothing guarantees that a future shock stays inside 2020-26 magnitudes or inside the exchange band (limit-down chains continue until buyers appear, up to 17 locked sessions observed; exits are delayed, not capped); results use a liquidity proxy that over-selects 2020-21; sectors are today's ICB codes; correlations rise toward 0.5 in 2022 and 2020 and approach 1 in individual names; a scenario fitting the past is not a bound.

## 5. Per-position and joint formulas

### 5.1 Per-position (for `stress_loss_per_share`)

Inputs the scanner has: raw price P (entry price used for sizing), exchange band b(date) (0.07/0.10/0.15), `sigma20` (std of daily log returns, last 20 traded rows, ratio-based, needs >= 15 rows else `CANNOT_ASSESS`), exit cost allowance c_x per share (fee + sale tax + half-spread; about 0.15-0.3% of P).

```text
k_lock      = 3 (research default; editable 2..5)
chain_i     = 1 - (1 - b)^k_lock                    # HOSE 0.1956; HNX 0.271; UPCoM 0.386
vol_i       = m * sigma20 * sqrt(h)                 # m = 4, h = 10 (editable)
s_i         = max(chain_i, vol_i, sector_floor_g)   # sector_floor_g optional, see below
stress_loss_per_share = P * s_i + c_x
q_stress    = floor_to_lot(0.01 * E / stress_loss_per_share, L)
```

If sigma20 is missing: use `chain_i` only and tag `STRESS_VOL_UNKNOWN`; if b(date) unknown: `CANNOT_ASSESS`. `sector_floor_g` is optional: the 1%-quantile of the sector's EW 10-session loss (RE about 19-26%, securities 23-31%, banks 14-19% in liquid EW) is dominated by the market component; I do **not** recommend adding it on top of vol_i (it would double count); keep it for the report column only (**A**).

Worked example (handoff example, P = 30,000 VND, E = 200m, c = 150): handoff flat 20% gives stress loss 6,150 and 300 shares. With sigma20 = 2.3% (median): vol_i = 29.1%, stress loss 8,880, q_stress = 200. With sigma20 = 3.5% (high tercile): 44.3%, 13,440, q_stress = 100. With sigma20 = 1.4% (low): vol_i = 17.7% < chain 19.56%, so 6,018, q_stress = 300.

**Consequence the moderator should see (I):** with planned risk 0.5% and a stop distance of 5-8% of P, `q_stress` binds almost always (it binds whenever s_i / stop_distance > 2, i.e. stop distance < s_i/2 = about 10-15%). A position then holds 1% / s_i = 5.1% of equity at s = 19.6% and 3.3% at s = 30%. The 0.5% planned-risk constraint is effectively dormant. That is acceptable (stress is the binding limit by design) but it must be reported in the binding-constraint code (R09 R-CAP-5) and the handoff table should say so.

### 5.2 Joint stress with explicit correlation

Position stress loss as a fraction of equity: L_i = (V_i / E) * s_i, with V_i the marked value including pending buys and unsettled/locked lots (a locked or pending-exit lot keeps its full exposure; a missing equity is unknown, never zero).

```text
J = sqrt( sum_i sum_j L_i * L_j * rho_ij )
rho_ij = 1                    if i == j
       = rho_same            if same ICB level-2 group (default 1.0, i.e. comonotone inside a sector)
       = rho_cross           otherwise   (default 0.5)
```

Defaults and justification: empirical cross-ICB daily correlation 0.45-0.50 in 2022 and March 2020, same-ICB 0.52 (**O**, averages; position-level tail dependence is higher), calm 0.35 / 0.43. The conditional-on-down-days 0.21-0.28 is a selection artefact (section 4). I therefore recommend rho_same = 1, rho_cross = 0.5 as the default, and the report prints J for rho_cross in {0, 0.5, 1}. Showing the numeric effect (each position has L_i = 1% of equity, the position-stress limit; J cap 3%):

| Case | rho = 0 | calm emp. (0.43 / 0.35) | 2022 emp. (0.52 / 0.45) | defaults (1.0 / 0.5) | rho = 1 |
| --- | --- | --- | --- | --- | --- |
| 3 names, 3 sectors | 1.73% | 2.25% | 2.39% | 2.45% | 3.00% |
| 3 names, 1 sector | 1.73% | 2.37% | 2.47% | 3.00% | 3.00% |
| 6 names, 6 sectors | 2.45% | 4.04% | 4.42% | 4.58% | 6.00% |
| 6 names, 2 sectors x 3 | 2.45% | 4.17% | 4.51% | 5.20% | 6.00% |
| 9 names, 3 sectors x 3 | 3.00% | 5.95% | 6.53% | 7.35% | 9.00% |

(The 'defaults' column is from `s7_defaults.py`; the other columns are `s4_out.txt`. With the default rho_cross = 0.5 and rho_same = 1, n names in distinct sectors give J = sqrt(n + 0.5 n(n-1)) x 1%: 1.73% at n=2, 2.45% at n=3, 3.16% at n=4, so the 3% cap admits 3 distinct-sector names, or 3 in one sector.)

Number of 1%-stress positions admitted by a 3% cap: rho = 0: 9; calm emp.: 4 (3 in one sector); 2022 emp.: 3; rho = 1: 3. So **the 3% joint cap is about three full-stress positions for any rho >= 0.45**, which with section 5.1 is roughly 3 x 3.3-5.1% = 10-15% of equity invested. Silent rho = 1 would be harmless to the cap but hides that rho = 0 admits 9 names (27% of equity under 5.1% each). The default must therefore be an explicit editable parameter with printed sensitivity.

Alternative factor form (reported next to the matrix, helps explain J to a user): L = |sum_i w_i beta_i M| + sqrt(sum_g (sum_{i in g} w_i G_g)^2) + sqrt(sum_i (w_i e_i)^2), with M = market 10-session shock (EW liquid q5 -7.6% calm / -18.6% 2022; VNINDEX worst 10-session -21.3% / -13.9% / -17.8%), beta_stress about 1.07-1.37 (**O**), G_g = sector-minus-market q5 about -4.4% calm / -6.7% 2022, e = stock-minus-sector q5 about -7.4% / -11.3%. The quadrature of sector+idio around an additive market term is conservative at 5% targets (exceedance 1.4-1.6%) while summing quantiles is far too conservative (0.4-0.9% for a 5% target; 0.0-0.05% for a 1% target), so do not add component quantiles linearly.

## 6. Method sources (access date 2026-11-13)

- **Documented.** Federal Reserve, "2025 Stress Test Scenarios", https://www.federalreserve.gov/publications/2025-stress-test-scenarios.htm : severely adverse scenario equity prices fall 50% from Q4 2024 to Q4 2025, VIX peaks at 65; scenarios are "not forecasts"; the global market shock is a separate hypothetical shock applied to positions with losses recognised in the first quarter; "some shocks are based on historical episodes, some on hypothetical events, and some on a combination"; "a market shock based on hypothetical events may result in changes in risk factors that were not observed over history." (Opened.)
- **Documented (title/date only; text not retrieved).** BCBS, "Principles for sound stress testing practices and supervision", 20 May 2009 (superseded), https://www.bis.org/publ/bcbs155.htm ; BCBS, "Stress testing principles", 17 October 2018, https://www.bis.org/bcbs/publ/d450.htm . The pages are summaries only; I could not read the principle text (the PDF fetches returned the summary page). **Not verified:** the taxonomy of historical / hypothetical / reverse scenarios and the "scenarios should include events not seen in history" principle are from my background knowledge (**I**, from memory, not quoted).
- **Documented via search summary, MAR33 page not opened (fetch failed).** Basel Framework MAR33 (FRTB internal models): 97.5% expected shortfall, calibrated to the worst 12-month stressed period within the observation history, liquidity horizons 10/20/40/60/120 days, stressed observations equally weighted, stressed period reviewed at least quarterly. https://www.bis.org/basel_framework/chapter/MAR/33.htm (search result, not read directly); also https://www.bis.org/committees/bcbs/basel-framework/81333/chapter.pdf . Use: justifies "worst-12-month stress calibration" and horizon scaling idea; the project has a 10-session horizon, which equals the FRTB base horizon (**I**).
- **Unverified analogy (A).** CFA Institute/GARP treat stress testing as scenario analysis (historical, hypothetical) plus reverse stress testing (find the shock that exhausts the limit); not sourced here (no URL opened). Section 8 gives the project-level reverse-stress statement.
- **Vietnam-specific.** (a) The Investor, "Market dives in historic crash", 25 April 2022, https://theinvestor.vn/market-dives-in-historic-crash-d235.html : VN-Index closed at 1,310.92 (-68.31 points, about -4.95%), nearly -80 points intraday (biggest intraday drop), 171 of 443 HOSE losers and 16 of 30 VN30 names at the floor; ACB Securities and Yuanta analysts blamed brokerage margin calls (Documented as reported; opinions). (b) Diendandoanhnghiep, "What the Vietnam stock market swings in 2022 tell us", https://en.diendandoanhnghiep.vn/what-the-vietnam-stock-market-swings-in-2022-tell-us-n36064.html and Vietnam News, "Vietnamese stock market loses $20.2 billion in first half of November", https://vietnamnews.vn/economy/1396378/vietnamese-stock-market-loses-20-2-billion-in-first-half-of-november.html : 2022 -36.5% (search summary), VND 463tn lost in the first half of November (search summary; not opened). Note: a search summary quoted a 2022 low of 952.1 on 22 November, but my local close series puts the closing trough at 911.9 on 2022-11-15, so the search summary is not consistent with the local data (U; I trust the local series for returns). (c) Price-limit literature: no peer-reviewed HOSE-specific test of reversal after a limit hit was found. The tidy-finance-VN chapter https://mikenguyen13.github.io/tidy_finance_vn/55_price_limits_and_volatility.html describes the Kim-Rhee (1997) delayed-price-discovery / spillover framework and gives test code, without Vietnamese results in the part read (secondary; Documented as a description only); an unpublished 2013 Nottingham dissertation, "Can price limit effectively reduce stock price volatility? An empirical evidence from Vietnam Stock Exchange", https://eprints.nottingham.ac.uk/26807 , concludes limits reduce volatility (not peer-reviewed; abstract only via search). Our own data are the only direct evidence (section 2, mean -8.5% to the first unlocked open and 1.6% worse than -19.6% after a first floor close, 30 one-price events).

## 7. What I would not accept from the other roles

- A single flat -20% (or -19.6%) as "the" stress for all names and regimes: its coverage swings from 98.6% (calm) to 86% (2022) and 68% (March 2020); it also gives the same share count to a 1.4% and a 3.5% sigma name.
- Correlation set to 1 without being shown or to 0 to "diversify" the 3% cap; the correlation default must be explicit, with the effect of 0 / 0.5 / 1 printed.
- Any claim that the stop or the heat limit bounds the loss, or that -19.6% bounds a held position.
- Using the conditional-on-down-days correlation (0.21-0.28) to argue that stress diversifies.
- Sector stress taken from the equal-weight 2022 numbers (-71% RE, -76% securities) as a per-position scenario: these include thin small caps and are a sector drawdown over months, not a 10-session loss.

## 8. What I give up

- I do not insist on 4 sigma: m = 3 gives exceedance 0.98% overall / 0.69% calm and mean s = 25%; the choice is a user limit. I insist on printing coverage next to it.
- I accept that `chain_i` with k = 3 is a floor and that k = 2 or 5 are sensitivities (R09 R-RSK-2).
- I give up a sector-specific floor in `stress_loss_per_share` (double counting); sector enters through the 20% sector exposure cap and the joint-stress rho_same.
- I give up full-precision turnover weighting (equal-weight sectors only) and HNX/UPCoM calibration (proxy only).

## 9. Reverse stress (A, for the report)

Given the limits (1% per position, 3% joint, about 10-15% invested), a reverse stress asks what uniform market loss exhausts 3% of equity: invested fraction / loss = 3% / (12% invested) = 25% decline of the invested book, inside the 2020-03 / 2022 range of EW liquid markets (-24% 10-session, -65% peak-to-trough), so the joint cap is *reachable in historical stress*. The report should state this reverse-stress line.

## 10. Open items

- Venue and sector are not date-versioned (R09 R-VEN-1 evidence ladder is used only for the HOSE band-fit rule here).
- Raw-turnover reconstruction would remove the proxy bias (needs corporate-action factors; R09 CA probe).
- Cap-weighted sector series need raw turnover or market-cap weights (not available locally).
