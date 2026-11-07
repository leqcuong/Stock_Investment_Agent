# R08 Findings — ML Methodology: Labels, Purged Validation, Ranking Metrics and Overfitting Controls

**Researcher:** Codex, senior ML / quantitative research engineering role  
**Date:** 2026-11-07, Asia/Bangkok  
**Effort spent:** One web-chat research pass; hours not instrumented. No application implementation or project-data backtest.  
**Spec:** research/specs/R08_ml_methodology.md, reproduced in bundle part 02  
**Intended destination:** research/findings/R08_findings.md  
**Status:** Research recommendation; promotion rubric is DRAFT, not approved or evidence of an edge.

### Provenance and claim labels

All claims and proposals in this document are dated **2026-11-07** unless a different source date is stated. A status attached to a heading or table governs its contents unless overridden:

- **Documented:** stated in an opened source, or a binding project specification.
- **Observed:** directly inspected here; project measurements supplied by the user are explicitly called **Observed, project-reported**, not independently reproduced.
- **Inferred:** proposed engineering/statistical choices, arithmetic under stated assumptions, or transfer judgments.
- **Unknown:** unavailable or unverified evidence.

All thresholds, model settings, fold lengths and promotion rules below are **Inferred proposals**, not established Vietnamese optima. Literature results are **Documented author reports**, never evidence of a project edge.

**Observed:** All 11 numbered bundle parts, 00–10, were read. Attachment SHA-256:
e9026f3159fa5e3a83996ddccc6472ebbe9a4579f790a7281dc7bd1ccdcfb510.

Only that attachment, the user's overriding observations, public sources and a small arithmetic probe were used. No repository, project database, private drive, brokerage endpoint or credentials were accessed. Earlier studies cited inside R06 were not silently treated as sources opened by this review.

## 1. Recommendation (read this first)

- **Recommend:** Implement one small CPU regression-to-rank experiment: frozen R06 baseline, date-weighted ridge comparator, and strongly regularized LightGBM regression on a per-date ranked ten-session next-open return proxy; validate chronologically, preserve a sealed final holdout, and retain ML as experimental unless it adds credible value over the baseline.
- **Runner-up:** Ridge on the same target and features. Prefer it when its performance is statistically indistinguishable from LightGBM or the latter's improvement is concentrated in one period. Dedicated ranking objectives are later registered experiments.
- **Confidence:** High in the need for these leakage and provenance controls; medium in the proposed resource budget; low in any claim about predictive or economic value, which has not been measured.
- **Would flip the decision:** Consistent paired out-of-sample improvement over both R06 and ridge, adequate power, no dependence on unresolved outcomes, and later confirmation using defensible point-in-time and execution data. Conversely, instability or a negligible improvement favors ridge or the baseline.
- **Needs user decision / gate:** No broker, product-direction or paid-service change. The Tech Lead must freeze the experiment manifest and promotion rubric before holdout outcomes are examined. G1/G2/G3 definitions are not supplied; do not invent a mapping.
- **Current release boundary:** The observed adjusted-only dataset supports a **retrospective feasibility study**, not certification of strict R06 eligibility or executable net performance. No calibrated probability or demonstrated edge should be displayed.

**Inferred:** A small ML research experiment is justified as a test of the confirmed project direction. ML deployment as an improved scanner is not justified merely because a model trains successfully. An inconclusive or negative comparison is a valid completed research outcome.

## 2. Answers to the spec's research questions

| # | Question | Answer | Status | Evidence |
| --- | --- | --- | --- | --- |
| Q1 | Label design | Next open at t+1 to open at t+11; retain gross and cost-scenario returns, outcome intervals and unresolved cases; regress a per-date centered midrank target. No barrier labels in v1. | Inferred; timing Documented in contract | B01; S01; §4.2 |
| Q2 | Validation | Six chronological 126-session development blocks, actual-event purging, then 378 sealed holdout decision sessions. Date groups are indivisible; future training is prohibited within each prediction step. | Inferred | B01; S01; §4.4 |
| Q3 | Models | Ridge plus four shallow CPU LightGBM configurations. Native NaNs for LightGBM; training-only imputation/scaling for ridge. LambdaRank/rank_xendcg later. | Inferred; APIs Documented | S02–S05; §4.5 |
| Q4 | Metrics/power | Primary: paired mean daily rank-IC improvement over R06's ranking score. Dependence-aware uncertainty, fixed top-5 diagnostics, coverage and separate policy accounting. Holdout is underpowered for a small IC under plausible assumptions. | Inferred; arithmetic Observed | S06; §4.3, §4.6 |
| Q5 | Multiple testing | Preregister and log every trial; cap first campaign at 12 result-bearing configurations; use paired date-block inference with familywise correction. PBO is a secondary selection-instability diagnostic; do not force DSR onto IC or overlapping cohort returns. | Inferred; methods Documented within stated read boundaries | S07–S11; §4.7 |
| Q6 | Calibration | No probability in v1. Later define one binary event, fit calibration on chronologically separate out-of-sample scores, and validate on a later untouched period with clustered uncertainty and complete outcome accounting. | Inferred; methods Documented | S12; §4.9 |
| Q7 | Model card | Version, intended use, data lineage, universe limitations, missing outcomes, costs, leakage checks, trial count, uncertainty, failure modes and measured-versus-assumed results. | Inferred adaptation | S13; §4.10 |
| Q8 | Retraining | Fixed quarterly schedule, only matured labels, locked recipe, append-only forecasts and versioned schemas. Drift triggers review or quarantine, not unregistered performance-driven retuning. | Inferred | B01; §4.11 |

## 3. Options compared

**Inferred, 2026-11-07.**

| Option | Free-first gate | Fit to handoff | Effort / complexity | Key risk | Verdict |
| --- | --- | --- | --- | --- | --- |
| Frozen R06-RS20-SMA20-v1 | CPU/local; VND 0 recurring software target | Required comparator | Low model complexity; substantial data gates | Strict turnover, raw execution and historical status unavailable | Preserve unchanged; distinguish proxy experiment |
| Ridge regression-to-rank | CPU/local | Required simple statistical comparator | Low | Missed nonlinear interactions | Runner-up; potentially preferable |
| Shallow LightGBM regression-to-rank | CPU/local | Confirmed initial ML approach | Moderate | Small effective time sample; unstable interaction discovery | Recommended ML experiment |
| LambdaRank | CPU/local | Later experiment allowed | Moderate | Relevance bins, gains and truncation create extra choices | Defer until regression comparison is informative |
| rank_xendcg | CPU/local | Later experiment allowed | Moderate | Ranking surrogate is not net utility; no guaranteed sample-efficiency gain | Alternative later objective, not a prerequisite |
| Triple-barrier classifier | CPU possible | Changes target/policy alignment | High with present data | Unknown intrabar order, locks, settlement and fills | Reject for v1 |
| Purged K-fold / CPCV | CPU possible | Diagnostic supplement | Moderate/high | Training on future regimes does not reproduce deployment | Do not use as primary evidence |
| Neural / graph / RL stack | GPU-dependent implementations are PAID/OPTIONAL | Unnecessary for confirmed v1 | High | Much larger search space and data requirements | Out of first campaign |
| Paid point-in-time/action/execution datasets | PAID/OPTIONAL | Could improve validity | Procurement and reconciliation | Cost; history still needs audit | Optional upgrade, not a hidden dependency |

## 4. Details and evidence

### 4.1 What is actually available, and what population is being studied?

**Observed, project-reported, 2026-11-07 [B01–B02]:**

- 1,707 index sessions, 2020-01-02 through 2026-11-05: about 6.8 years, not eight.
- Adjusted OHLC in thousand VND; no raw prices, adjustment factors, traded-value field or historical data vintages.
- 32.5% zero-volume daily rows; missing sessions for thin stocks; approximately 0.06% of traded rows fail price/OHLC checks; MES and PX1 have identical series.
- Prices exist for 213 of 238 currently identified delisted names. The unavailable 25 and pre-2020 disappearances remain limitations.
- Current-only index membership and sector assignments.
- Financial statements have approximately eight periods and no publication dates.
- Minute bars start only in September 2023 and contain traded minutes only. They do not repair the daily model's earlier history.
- Adjusted-close-times-volume screening produces about 127–238 names on reported dates, 139 on 2026-11-05, and roughly 220,000 name-sessions in aggregate. These are approximate proxy-universe counts, not validated strict R06 membership.

**Documented contract [B01]:** R06 requires actual matched turnover, a point-in-time ordinary-equity universe and coherent decision-time data. Adjusted close times volume is explicitly not a substitute for matched turnover.

**Inferred resolution:** Preserve three distinct objects:

1. **Strict baseline:** R06-RS20-SMA20-v1, unchanged. Its production-quality historical result is unavailable until its data requirements are met.
2. **Exploratory universe:** U_PROXY_ADJCV20_v1, using 1,000 × adjusted close × volume for the VND 10bn screen, the frozen 21-consecutive-valid-traded-close condition, and explicit retrospective provenance.
3. **Exploratory baseline run:** R06-RS20-SMA20-v1__RETRO_PROXY_v1. This reuses R06's ranking and selection formulas on the proxy universe; it is not represented as satisfying strict R06.

Both ML and the exploratory comparator use the same decision-date universe and quality rules. A finding against the proxy comparator must be named accordingly. The strict comparison remains an outstanding acceptance gate, not an excuse to compare ML with nothing.

Reconstruct a historical *observed-security population* from all available histories, including delisted names, with dated observations and known availability. Do not select only current VN100 members or current survivors. First/last provider rows are observation boundaries, not proven legal listing/delisting dates.

Quarantine both MES and PX1 until identity is resolved; do not arbitrarily keep the more favorable series. Preserve all rejected and unavailable securities in coverage accounting.

Financial features, present-day sectors, historical VN100 membership, raw-band features and unverified turnover/volume features are excluded from training. No arbitrary 45/90-day financial lag substitutes for a publication timestamp.

**Inferred:** A common positive adjustment multiplier can cancel from within-window ratios. That fact does not establish that this provider's OHLC, volume, dividend treatment and revisions are coherent or point-in-time. The whole retrospective experiment carries this limitation.

### 4.2 Label spec v1

**Inferred implementation specification, 2026-11-07; timing fixed by B01.**

#### 4.2.1 Identity, clock and outcome

Label ID: R08-OO10-COSTPROXY-RANK-v1.

Let S = (s_0, ..., s_(n-1)) be a verified exchange-session calendar, aligned across the supported venues. Use stable security IDs. Preserve exchange/status as-of-date where known; unknown historical venue must not inherit today's price band.

For a decision after completed session t = s_j:

- Features use information available by the stored decision-ready timestamp after t.
- Entry-price observation: adjusted open O_adj at e = s_(j+1).
- Scheduled exit-price observation: adjusted open at x = s_(j+11).
- Entry-to-exit interval: ten session-to-session intervals.
- Gross price proxy: q - 1, where q = O_adj(x) / O_adj(e).
- Actual label-information interval: entry observation timestamp through exit observation timestamp; record those times if available.
- Conservative split interval: decision session through scheduled exit session, inclusive, with an availability guard.
- A daily bar's open may be its first trade later in the day. Therefore “next open” here means the provider daily opening-price observation, not a proven auction-time fill.
- Daily 07:00 timestamps are session labels, not availability timestamps.
- If the signal was not ready before the live opening attempt, record MISSED_SIGNAL; never backdate it.

At the dataset end, j+11 >= n means NOT_MATURED, not a missing-price failure. A ten-session holding period does not mean exit at t+10.

Keep the model-price target separate from R06's actual capped-entry policy. The model target does not condition the training universe on tomorrow's opening gap or fill success. Those are later outcomes.

#### 4.2.2 Costs: exact proportional-cost scenario

**Observed, project-reported:** Brief assumptions are TCBS fee 0.03% and sale tax 0.1%; the bundle says tariff effective dates and primary tax text are incompletely verified.

**Inferred:** Interpret 0.03% as a per-side proportional fee for this scenario, subject to R03 confirmation:

- f_buy = 0.0003.
- f_sell = 0.0003.
- tau_sell = 0.0010, levied on sale proceeds, not profit.
- No new financing in the research scenario.
- Do not add a second exchange fee if already included in the tariff.

With adverse slippage s_buy and s_sell:

    y_costproxy =
        q * (1 - s_sell) * (1 - f_sell - tau_sell)
          / ((1 + s_buy) * (1 + f_buy))
        - 1

This is return on initial cash outlay, including the entry fee. It is more precise than subtracting a fixed 0.16% from every return.

Prespecify 10 bps per side as the main *assumed* slippage scenario; show 0, 25 and 50 bps per side as fixed sensitivities. They are not measured spread/impact estimates.

**Observed arithmetic; inferred scenarios:**

| Gross open-to-open change | Slippage each side | Cost-proxy return |
| --- | --- | --- |
| 0% | 0 bps | -0.159952% |
| 0% | 10 bps | -0.359433% |
| 0% | 25 bps | -0.657907% |
| 0% | 50 bps | -1.153385% |

The same proportional assumptions across names preserve the gross-return ranking. Therefore the ranked training target is not meaningfully “cost-aware” merely because a constant cost scenario was deducted. Security-specific spread, impact, failed fills and custody would be needed for stronger cost differentiation.

The bundle mentions custody at VND 0.3/share/month. Its applicability, charging convention and raw entry-price denominator are unresolved. Keep custody and other applicable cash-flow deductions as unknown components of a separate full-cost ledger:

    y_fullnet = y_costproxy - custody_fraction - other_cashflow_cost_fraction

Here these fractions are defined relative to initial cash outlay; cash distributions/share changes require the full ledger rather than this simplified expression. If a required component is unknown, y_fullnet is null. Do not call y_costproxy fully net.

Using a current fee/tax scenario throughout 2020–2026 is a constant-cost counterfactual, not a reconstruction of historical tariffs.

#### 4.2.3 Learning target and evaluation target

On each date, let R_t be the subset of decision-time eligible names with numerically resolved proxy labels. Let m_t = |R_t| and r_i,t be the average rank of y_costproxy within R_t, lowest return first.

    p_i,t = (r_i,t - 0.5) / m_t
    z_i,t = 2 * p_i,t - 1

Train ridge/LightGBM regression on z. Preserve q-1 and y_costproxy for all economic diagnostics. A prediction of z is a ranking score, not expected return and not a probability.

- Ties use average ranks; all-equal realized outcomes make that date's rank IC undefined.
- Define date-balanced weights as w_i,t = 1/m_t. For LightGBM, multiply all weights by the training-fold average m_t, giving mean row weight one and equal total weight per date; freeze this normalization so regularization is reproducible. Ridge uses the normalized weighted-mean objective below.
- Exclude dates from fitting if m_t < 10 or fewer than 95% of that date's eligible names have resolved labels.
- The 95% gate is a proposed quality rule, not proof that missingness is harmless.
- Report complete-case ranking statistics alongside original cohort size, missingness and excluded dates.
- Never recompute an inference-time feature or prediction using the future resolved-label subset. Future ranks exist only as training/evaluation targets.
- Label normalization can use same-date future outcomes because it defines the response. It cannot enter the feature pipeline.

**Comparison of alternatives — Inferred:**

| Label | Advantage | Problem here | Decision |
| --- | --- | --- | --- |
| Open(t+11)/Open(t+1)-1 | Matches frozen ten-session convention | Adjusted-price and fill uncertainty | Keep |
| Close(t+10)/Close(t)-1 | Easy to calculate | Includes return before an after-close decision could enter | Reject for this contract |
| Close(t+11)/Open(t+1)-1 | Next-open entry is valid as a proxy | Adds the exit day's intraday exposure; different horizon | Separate version only |
| Return minus same-date universe mean | Removes a common level; retains magnitude | Outliers remain; magnitude mixes volatility regimes | Runner-up target in a later registered trial |
| Per-date ranked return | Bounded, aligned with ordering, limits magnitude dominance | Discards size of payoff and depends on observed outcome coverage | Recommended learning transform |
| Triple barrier | Could align with an explicit stop/target policy | Daily path ambiguity, settlement and limit locks; no such policy in frozen baseline | Defer |

#### 4.2.4 Exceptional-event rules

**Inferred; current-data capability column follows B01–B02.**

| Condition | Label action | Policy/accounting action | Can current data resolve it? |
| --- | --- | --- | --- |
| Zero-volume/filler at t | Ineligible; maintain calendar and reason code | No fresh signal | Filler identifiable; causal status may be unknown |
| Bad OHLC/nonpositive price at t or required history | Invalidate affected feature/bar; enforce frozen core-history gate | Quality block | Many numerical defects identifiable |
| Missing/zero-volume entry observation | y = null, ENTRY_UNOBSERVED; do not enter at the next available row | Opening attempt expires; no assumed position | Cannot distinguish every no-trade/suspension/feed failure |
| Valid traded daily entry open | Compute price proxy; execution state remains unknown | Do not assert fill or timely opening event | Proxy yes; actual fill no |
| Missing/zero-volume scheduled exit | y = null, EXIT_UNRESOLVED | If a position exists, retain pending exit and exposure | No liquidation value or queue evidence |
| Suspension inside horizon but valid entry and scheduled exit observations | Retain price proxy with path warning | Do not assume an intermediate exit was available | Suspension cause often unknown |
| Verified limit touch with traded bar | Retain numerical proxy; flag | Touch is not a fill or a lock | Raw bounds absent, so verification usually unavailable |
| Confirmed locked entry/exit or no opposing liquidity | Keep numerical price proxy only if observed, mark non-executable; otherwise null | No entry fill / pending exit | Current adjusted daily data cannot confirm queue execution |
| Delisted name with valid endpoint observations | Keep, with retrospective security/status provenance | Follow actual supported policy if later known | Partial history available for 213 names |
| Delisted/disappeared name without scheduled exit or recovery | Null, DELISTING_UNRESOLVED | No zero return, no forced cash conversion | Recovery proceeds/actions unavailable |
| Known or suspected corporate-action inconsistency | Quarantine affected label, CA_UNRESOLVED | No fabricated adjusted share/cash ledger | Adjustment methodology/factors absent |
| No known inconsistency but provider-adjusted endpoints exist | Compute retrospective price proxy with CA_SEMANTICS_UNVERIFIED | No claim of total return or cash realizability | Numerical ratio only |
| Label extends beyond data cutoff | NOT_MATURED | Await scheduled outcome | Yes, calendar comparison |
| MES/PX1 unresolved duplicate identity | Quarantine both from fit/evaluation; count in coverage | No double exposure | Identity unresolved |

Do not compress session time after removing invalid rows. For a confirmed no-trade session, turnover is zero in an exchange-session liquidity window; for an unexplained absent record, true turnover remains unknown. If the exploratory universe treats absent bars as no-trade proxies, disclose that assumption explicitly rather than upgrading it to official suspension/status evidence.

Do not replace the ten-session target with “the first available later exit.” A later observed price belongs in a separate delayed-resolution field; any later variable-horizon training label requires a new specification and uses that actual later end date for purging.

Do not add cash dividends to an adjusted return without knowing whether they are already included. A large adjusted-price move alone is not proof of a corporate action or a band violation. Detecting no suspicious move does not prove action-free data.

Missingness remains informative. All selected names retain original weights in economic cohort accounting. For N original selections, u unresolved and w known positive outcomes, the full-cohort hit rate is bounded by:

    w/N <= hit_rate <= (w+u)/N

For hypothetical fully paid long positions, assigning unresolved outcomes -100% gives a stress lower bound on terminal asset return, not an observed delisting return; no finite general upside bound is available. Show missing-outcome rank-placement sensitivities as sensitivities, not identified IC bounds. If the conclusion depends on these cases, promotion fails.

#### 4.2.5 Required label record

Store security_id, decision_session, decision_ready_at, entry_session, scheduled_exit_session, observed_entry_at, observed_exit_at, label_available_at, interval_start/end, source_snapshot_id, price_basis, currency/unit, calendar_version, universe_version, label_spec_version, gross_proxy, cost_scenario_id, cost_proxy, full_net_nullable, normalized_target_nullable, status/reasons, execution_status, missingness_status and later_resolution_reference.

Separate the scheduled label end from an actual delayed policy exit. A missing ten-session price label has no invented realized return; an unresolved policy exposure remains open.

### 4.3 Statistical power: what can this sample actually identify?

**Inferred assumptions and derivation; numerical outputs Observed from a Python standard-library arithmetic probe, 2026-11-07. No project IC series was inspected.**

#### 4.3.1 There is no single effective sample size recoverable from row counts

For the primary metric, define I_t = cross-sectional Spearman correlation between scores and outcomes at decision date t.

The inference unit is the **date-level IC**, preserving all names together. Cross-sectional breadth helps estimate each I_t, but does not create 130–240 independent market histories.

Let sigma_I be the standard deviation of I_t and rho(k) its autocorrelation. The long-run design effect is:

    D = 1 + 2 * sum_(k>=1) rho(k)
    T_eff ≈ T / D
    SE(mean IC) ≈ sigma_I * sqrt(D/T)

A finite-sample variance includes weights (1-k/T) in that sum. The long-run form is adequate for the planning arithmetic below.

Assume a stationary ten-day moving-average approximation:

    I_t = mu + (sigma_I/sqrt(10)) * sum_(j=0..9) epsilon_(t-j)
    epsilon iid with mean 0 and variance 1

Then rho(k) = 1-k/10 for k=1,...,9, zero afterward, and D=10.

This is a planning approximation to the IC process, not a theorem that ten-session labels imply exactly that IC autocorrelation. Persistent scores, common factors, corporate-action revisions and regimes can extend dependence; rapidly changing scores can reduce it.

Consequences:

- About 1,700 dates imply approximately **170 independent date-equivalents** if D=10.
- Under D=20 stress, approximately **85**.
- Those are not estimates of the database's actual effective sample size.
- Dividing 220,000 name-sessions by ten gives 22,000 non-overlap-adjusted name-horizons only under additional assumptions; it does not supply the degrees of freedom for mean daily IC.
- The whole 1,700-date history cannot also be claimed as out-of-sample evaluation. The proposed development evaluation uses 756 dates and the holdout 378.

#### 4.3.2 Confidence threshold versus detection power

For a prespecified two-sided 5% test:

    smallest observed mean excluding zero in a normal 95% CI ≈ 1.96 * SE
    mean needed for approximately 80% power ≈ (1.96 + 0.8416) * SE

The first is not an 80%-power minimum detectable effect.

| Evaluated dates T | D | Assumed daily IC SD | T_eff | 95% CI exclusion threshold | 80%-power effect |
| --- | --- | --- | --- | --- | --- |
| 1,700, optimistic whole-history reference | 10 | 0.10 | 170.0 | 0.0150 | 0.0215 |
| 1,700 | 20 | 0.10 | 85.0 | 0.0213 | 0.0304 |
| 756 development evaluation dates | 10 | 0.10 | 75.6 | 0.0225 | 0.0322 |
| 756 | 20 | 0.10 | 37.8 | 0.0319 | 0.0456 |
| 378 final holdout dates | 10 | 0.10 | 37.8 | 0.0319 | 0.0456 |
| 378 | 20 | 0.10 | 18.9 | 0.0451 | 0.0644 |
| 378 | 10 | 0.15 | 37.8 | 0.0478 | 0.0684 |
| 378 | 20 | 0.15 | 18.9 | 0.0676 | 0.0967 |
| 252, shorter holdout illustration | 10 | 0.10 | 25.2 | 0.0390 | 0.0558 |

Under an ideal no-tie independent cross-section null, SD(Spearman) is about 1/sqrt(N-1). N=130–240 gives approximately 0.0880–0.0647. Combined with T=1,700 and D=10, this idealization yields a 95% threshold of 0.0132–0.0097. It is optimistic: clustered stocks and varying market conditions invalidate a literal independent-name interpretation.

**Plain conclusion:** This design cannot reliably detect a mean IC of 0.01–0.02 on the holdout under the stated 0.10-SD assumptions. Such magnitudes are illustrative small-edge scenarios, not verified realistic Vietnamese edges. A 0.03 IC is also below the holdout's 80%-power threshold. The data can reject large failures and identify sufficiently large effects; it cannot guarantee a useful answer about a subtle edge.

For 80% power with sigma_I=0.10 and D=10:

    required T ≈ D * [sigma_I * (1.96+0.8416) / effect]^2

Rounded up: approximately 7,849 dates for IC 0.01; 1,963 for 0.02; 873 for 0.03. More names are not a substitute for that time history, and long histories may introduce nonstationarity.

#### 4.3.3 Paired improvement is the relevant uncertainty

For ML versus baseline:

    Delta_t = IC_ML,t - IC_R06,t
    Var(Delta_t) = Var(IC_ML,t) + Var(IC_R06,t)
                   - 2*Cov(IC_ML,t, IC_R06,t)

Use the measured SD and dependence of Delta, not the SD of IC_ML alone. Correlated models may produce a much less noisy difference, or not. The same power formulas apply after substitution. Current data summaries do not identify sigma_Delta, so no honest precise power claim for incremental value is possible yet.

#### 4.3.4 Estimation protocol and justified lag/block length

Use a paired moving-block bootstrap of the date-level metric vector, with **10,000 replicates and 40-session blocks**, preserving all models and names together. Freeze 20- and 60-session block lengths as sensitivity analyses. Forty sessions covers four label horizons and some score persistence; this is a transparent starting choice, not an empirically optimal bandwidth.

Use Newey–West as a cross-check [S06]:

    gamma_hat(k) = (1/T) * sum_(t=k+1..T)
                   (I_t-I_bar)*(I_(t-k)-I_bar)
    Omega_hat_L = gamma_hat(0)
                  + 2*sum_(k=1..L)(1-k/(L+1))*gamma_hat(k)
    SE_HAC = sqrt(Omega_hat_L/T)

Primary HAC lag L=40; sensitivities 20 and 60, chosen before holdout inspection. Use actual session spacing: do not collapse gaps in usable IC dates into consecutive observations. Resample full session blocks and carry missing-date masks; report usable-date counts.

An instructive calculation under the triangular rho assumption:

| Newey–West lag L | Implied D after Bartlett taper |
| --- | --- |
| 9 | 6.7000 |
| 20 | 8.4286 |
| 40 | 9.1951 |
| 60 | 9.4590 |

Thus “use lag nine because the label is ten days” materially understates the D=10 planning variance even in this simple case. The table above deliberately uses D=10, not the smaller lag-40 tapered number.

Inspect dependence using development data only. If dependence extends beyond 60 sessions, revise the design before unlocking holdout or declare the proposed inference inadequate. Do not choose the block length that gives significance.

A 378-date holdout contains only about 9.5 block-lengths at length 40, or 6.3 at length 60. Bootstrap/HAC intervals are approximate and may be unreliable under major regime changes. Report all prespecified sensitivities; an effect whose conclusion changes across them is not robust enough for promotion. An estimated T_eff below 20 triggers INSUFFICIENT_EVIDENCE under the draft rubric.

Reproducible planning arithmetic:

~~~python
from math import sqrt, ceil
from statistics import NormalDist

normal = NormalDist()
z95 = normal.inv_cdf(0.975)
z80 = normal.inv_cdf(0.80)

for T in (1700, 756, 378, 252):
    for D, sigma in ((10, .10), (20, .10), (10, .15), (20, .15)):
        se = sigma * sqrt(D / T)
        print(T, D, sigma, T / D, z95 * se, (z95 + z80) * se)

for L in (9, 20, 40, 60):
    D_tapered = 1 + 2 * sum(
        (1-k/(L+1)) * (1-k/10) for k in range(1, 10)
    )
    print("NW", L, D_tapered)

for effect in (.01, .02, .03):
    print("required_dates", effect,
          ceil(10 * (.10 * (z95 + z80) / effect)**2))

# Search-budget illustration on 756 development evaluation dates.
se = .10 * sqrt(10 / 756)
for trials in (1, 4, 8, 12, 20, 50):
    critical = normal.inv_cdf(1 - .05 / (2 * trials))
    print("trials", trials, critical * se, (critical + z80) * se)
~~~

This code computes assumptions and thresholds; it neither estimates real-market dependence nor manufactures model performance.

### 4.4 Concrete split design and embargo implementation

**Inferred proposal, 2026-11-07.**

#### 4.4.1 Parameterized dates

Use the supplied authoritative session vector S, not weekdays and not ticker row counts. The attachment does not contain its complete dated vector, so exact intermediate civil dates must be resolved from that vector during implementation; they are not fabricated here.

Define:

    n = len(S) = 1707
    first_core_decision = 20
    h = 10
    label_offset = h + 1 = 11
    last_mature_decision = n - 1 - label_offset = 1695
    holdout_length = 378
    H_start = last_mature_decision - holdout_length + 1 = 1318
    development_last = H_start - label_offset - 1 = 1306
    fold_length = 126
    development_folds = 6
    first_development_test = development_last - 6*126 + 1 = 551

Known endpoint dates: S[0]=2020-01-02 and S[1706]=2026-11-05. Parameters are exchange-session counts; “126 ≈ half-year” and “378 ≈ 18 months” are planning descriptions, not assertions of exact Vietnamese annual trading counts.

Text split diagram:

    Raw history: S[0] ...................................... S[1706]
    Core warm-up: S[0]..S[19]
    Initial usable training decisions: S[20]..S[539]
    First fit boundary: S[551]; S[540]..S[550] are not mature
    Development assessment: six blocks S[551]..S[1306]
    Holdout separation decisions: S[1307]..S[1317]
    Sealed holdout decisions: S[1318]..S[1695]  (378 dates)
    Final outcomes mature by S[1706]
    Trailing decisions S[1696]..S[1706]: NOT_MATURED

| Fold | Evaluation decision dates | Latest fully mature training decision at block start | Expanding training starts |
| --- | --- | --- | --- |
| D1 | S[551]..S[676] | S[539] | S[20] |
| D2 | S[677]..S[802] | S[665] | S[20] |
| D3 | S[803]..S[928] | S[791] | S[20] |
| D4 | S[929]..S[1054] | S[917] | S[20] |
| D5 | S[1055]..S[1180] | S[1043] | S[20] |
| D6 | S[1181]..S[1306] | S[1169] | S[20] |
| Final holdout | S[1318]..S[1695] | Initially S[1306] | S[20] |

These index limits assume ordinary ten-session endpoint labels. Actual timestamp/availability checks override them. Missing/invalid labels reduce usable names and dates; the table is a ceiling on usable evaluation, not a measured sample count.

#### 4.4.2 Train, tune and evaluate without crossing the boundary

At a fit boundary a:

1. Freeze input snapshot and candidate recipe before accessing that evaluation block.
2. Eligible training decisions must precede a.
3. Every used outcome must end strictly before session a and have been available by the fit cutoff. Require at least 504 usable training decision dates for the v1 fit; otherwise emit ML_UNAVAILABLE rather than shortening history after seeing performance.
4. If any potentially usable outcome in a decision-date group crosses the boundary, purge that whole date group conservatively.
5. Fit scalers, imputers, feature choices and all learned transformations only on retained training observations.
6. The fixed candidate grid is assessed on development blocks; its winner is selected before holdout. Development scores are selection evidence, not a fresh final test.
7. No early stopping on the outer evaluation block. V1 uses fixed tree counts to avoid an extra tuning layer.

If later early stopping is introduced, reserve the last 126 mature training decision dates as an inner validation block, and purge inner training against it. At a=551, inner validation would be S[414]..S[539], and inner fitting ends at S[402]. Such a change is a new registered recipe.

#### 4.4.3 Actual-event purge and embargo

For any training label i and held-out label j, a closed-interval overlap exists when:

    start_i <= end_j and start_j <= end_i

Reject cross-partition overlap and apply the stronger chronology/availability guard above. Use timestamps when known; conservative session endpoints otherwise. Never purge the last “11 rows” of a ticker-stacked dataframe.

For an evaluation decision block ending at b, define:

    protected_end = max(actual label end of the evaluated observations)
    post_block_embargo = decision times after b through protected_end

For ordinary fixed labels, this runs through S[b+11]. A hypothetical later training block cannot begin before S[b+12]. If another approved label has a later actual resolution, its protected interval extends accordingly. Unresolved outcomes do not acquire an invented early end.

**Terminology matters:** The pre-test removal of immature training labels is purging/availability control. The post-test protected interval is an embargo. In forward-only training there is no future-side training set in that prediction step, so a post-test embargo removes no additional rows at that step. It remains a required interval audit.

Previously evaluated dates may become training data for later chronological forecasts once their outcomes have matured. That is ordinary walk-forward learning, not leakage into their original predictions.

Purging is not the same as removing all overlap in backward-looking feature histories. Historical price reuse is legitimate when those prices were known at prediction time. In future-trained purged K-fold/CPCV, label purging alone does not address all shared-feature/regime problems; additional lookback-aware exclusions may be needed. This is another reason not to use them as primary evidence.

#### 4.4.4 Quarterly refitting and sealed holdout semantics

Refit on a fixed 63-session schedule within development and holdout. For example, D1 refits at S[551] and S[614]; the first holdout refit is at S[1318], then S[1381], and so on. Apply actual label maturity at every refit.

Freeze the **entire algorithm** before holdout: candidate configuration, features, target, weighting, training-window rule, refit schedule, costs, eligibility, decision policy, missingness rules, metrics, tests and rubric.

The holdout is a **sealed prequential evaluation**:

- Each forecast is generated using only data available before it.
- Automatically scheduled later refits may use earlier holdout labels after maturity.
- No human/model-selection process receives intermediate holdout performance.
- No hyperparameter, feature, policy or retraining-rule choice is changed using holdout results.
- Predictions are written before the evaluator exposes their outcomes.

This is an untouched holdout for **selection**, not a claim that none of its early outcomes ever enters a later training window. The model card must state that distinction. If project governance requires a literal never-train-on-any-holdout protocol, freeze weights at H_start for all 378 dates instead, and identify that as a different, preregistered stale-model evaluation. Do not choose between these protocols after seeing results.

The recommended protocol is sealed prequential evaluation because it tests the proposed quarterly operating procedure.

#### 4.4.5 Holdout length and inconclusive outcomes

Reserve 378 decisions to improve precision over a one-year 252-date holdout while leaving roughly two years for initial training and three years of development evaluation. It does not ensure multiple independent market regimes.

Before unlocking holdout, estimate sigma_Delta and dependence from development and publish the implied holdout detectable effect. If the study is plainly underpowered for its declared minimum useful effect, retain EXPERIMENTAL status and preregister a prospective extension.

After a holdout result is seen, do not repeatedly add 63 sessions and retest at 5%. Either:

- report the historical result as final and inconclusive, then register a new independent prospective confirmation period; or
- use an explicitly prespecified sequential-testing procedure.

For v1, use the first option. No optional stopping, shrinking the test window to a favorable regime, or silently moving weak holdout dates into development.

### 4.5 Model setup and feature availability

**Documented [S02–S05]:** LightGBM supports regression, LambdaRank and rank_xendcg. Ranking uses integer relevance labels and query groups. Native missing-value handling uses NaN. Its leaf-wise trees require explicit complexity controls.

**Inferred implementation, 2026-11-07:**

#### Features

| R06 inputs | V1 disposition |
| --- | --- |
| F01–F08 | Retain as retrospective adjusted-price features, with exact R06 windows and null rules |
| F09 relative volume | Exclude until volume scope and split normalization are established |
| F10 liquidity level, F11 illiquidity | Exclude: verified matched turnover absent |
| F12 index-relative20 | Retain with benchmark-basis caveat |
| F13 sector-relative20 | Exclude: dated sectors absent |
| F14–F16 high/breakout/pullback features | Retain with OHLC coherence checks; F16 null before 252-session warm-up |
| F17 market trend | Retain; shared per date, useful only through cross-date structure/interactions for ranking |
| F18 breadth | Exclude from historical training until its declared historical universe/coverage is defensible |
| F19 limit touches | Exclude: raw prices/bounds absent |
| Financial statements | Exclude; period end is not publication/availability time |

Thus the initial candidate schema has **13 numeric inputs**, with no secretly added ticker IDs, sector IDs, status/missingness indicators or financial variables. Metadata still accompanies every row.

Do not force all names to have 252 sessions merely because F16 exists. Preserve R06's core eligibility. A feature entirely missing in a training fold is disabled for that artifact and recorded in its schema; do not learn its imputation from later dates.

Ridge: train-fold median imputation, then train-fold mean/SD scaling; constant columns disabled. LightGBM: native NaN, use_missing=true, zero_as_missing=false; no global imputation. A real zero return is not missing.

#### Target, loss and search

Fit weighted squared-error regression on z_i,t. For ridge, define the objective as:

    weighted_mean[(z - intercept - X*beta)^2] + lambda*||beta||^2

Intercept is unpenalized. Candidate lambda values: 0.1, 1, 10. Translate these to the installed library's sum/mean-loss convention; do not assume identical alpha semantics.

LightGBM: two profiles crossed with two fixed boosting lengths:

| Setting | Profile A | Profile B |
| --- | --- | --- |
| num_leaves | 7 | 15 |
| max_depth | 3 | 4 |
| min_data_in_leaf | 1,000 | 2,000 |
| learning_rate | 0.03 | 0.03 |
| lambda_l2 | 10 | 10 |
| num_iterations | 100 or 200 | 100 or 200 |
| max_bin | 63 | 63 |
| feature_fraction | 1.0 | 1.0 |
| bagging_fraction / bagging_freq | 1.0 / 0 | 1.0 / 0 |
| device | CPU | CPU |

Use deterministic settings where supported, one registered seed, fixed dependency/build versions and recorded thread count. The reference documentation inspected is LightGBM **4.6.0**, not a claim that it is the newest release.

Audit leaf support in distinct dates as well as rows. A thousand correlated rows are not a thousand independent observations. Log leaves supported by fewer than 20 decision dates as a stability warning; do not retune leaf thresholds repeatedly after looking at results.

Three ridge plus four LightGBM configurations gives **seven initial learned candidates**. Fixed costs/diagnostic views do not become opportunities to select a different winner. No automated optimizer, feature-subset search, horizon search or seed shopping.

#### Dedicated rankers

A date is one query group; never mix different dates into one query. With 130–240 names, there are many pairs but only one contemporaneous cross-section. Pair generation does not multiply independent information.

For a later LambdaRank experiment, a prespecified five-level relevance label can be:

    relevance = min(4, floor(5*p_i,t))

Use an explicitly declared gain vector, e.g. [0,1,2,3,4], and evaluate NDCG@5 plus the same external rank-IC and economic measures. Gains, bins and truncation are research choices, not returns. A proposed LambdaRank truncation level of 8 focuses on approximately the top five while retaining some ranking context.

rank_xendcg also requires an explicit integer-relevance contract. Verify the exact installed objective's treatment of gains before claiming it matches LambdaRank's utility; do not infer identical behavior from an option name.

Neither objective has established superior statistical efficiency for this dataset. They may improve top-of-list ordering while worsening full-cross-section IC or net results. If tested, register at most one configuration of each, charge both to the campaign budget, and freeze them before holdout. Prefer regression first because it introduces fewer target-specific decisions.

### 4.6 Metric definition sheet

**Inferred definitions, 2026-11-07.** Report metrics for each fold, pooled development, each holdout year/segment and the full holdout. Dates receive equal weight unless explicitly stated.

| Metric | Exact definition / denominator | Interpretation and handling |
| --- | --- | --- |
| Daily rank IC | Spearman(score_i,t, y_costproxy_i,t) over common resolved names; average ranks for ties | At least 10 names; undefined for a constant vector; report excluded dates |
| Mean rank IC | Arithmetic mean of valid daily ICs | Primary absolute skill diagnostic; no row-weighted pooling |
| Paired incremental IC | mean_t(IC_ML,t - IC_R06,t), same names/dates | **Primary comparison endpoint**; baseline uses its continuous RS20 score, before selection filter |
| ICIR | mean(IC_t)/sample_SD(IC_t) | Unannualized; not a t-statistic |
| NDCG@5, later ranker diagnostic | DCG@5 = sum_(j=1..5) gain(relevance_j)/log2(j+1); divide by the maximum DCG@5 for that date | Freeze relevance/gains; undefined if ideal DCG is zero; not a monetary utility |
| HAC statistic | mean(Delta)/SE_HAC(mean Delta) | Dependence-aware approximate inference; paired bootstrap is primary |
| Top-5 minus universe spread | Mean y of five highest ex-ante scores minus equal-weight mean y in the declared universe | Ranking diagnostic, not a shortable or funded portfolio; no selection using future resolvedness |
| Top-decile hit rate | Positive y count / original membership in predicted top decile | Give resolved-only estimate and full-cohort bounds |
| Decile curve | For each predicted decile, mean y and positive-outcome share | Predicted midrank percentiles define groups; ties can produce unequal/empty bins |
| Candidate-policy result | R06 percentile≥90, C>SMA20, at most five; swap only ranking score for ML variant | Evaluate same entry cap, expiry, exit timing, costs and R09 rules |
| Net expectancy | Sum realized full-net P&L / original filled-trade denominator, with open/unresolved cohort separately retained | Unavailable as complete realized result when exits unresolved |
| Equity total return / drawdown | Cash-flow-aware funded equity including positions and stale marks | Requires R09/R10; do not compound overlapping cohort returns |
| Turnover | Declared traded notional / stated average equity convention | Requires actual funded accounting; score churn is separate |
| Exposure and tails | Gross exposure, concentration, worst daily return, 5% expected shortfall of daily funded returns | Include nonliquidated positions; limited tail sample disclosed |
| Coverage | Eligible/assessable/declared; resolved labels/eligible; scored/eligible | Report by date, venue, current/delisted status, missingness reason |
| Reliability | Freshness, successful scans, failed jobs, duplicate/missed alerts | Prospective product measures, not ML backtest alpha |

Do not silently drop a selected name lacking an exit and select the sixth name instead. If top-5 components are unresolved, the full top-5 return is unresolved; report available components and sensitivity/bounds without renormalizing.

For an ML score comparison, R06's continuous ranking score is the appropriate IC comparator. Beating its IC does not establish that ML beats the complete R06 candidate policy. Both comparisons are required at their respective evidence levels.

For model-policy candidate comparisons, use identical percentile formula, trend condition, maximum five, tie-breaking by stable ID and entry/exit constraints. Retain genuine no-candidate days. A model percentile can be high even when all absolute returns are negative.

Report stability by:

- Calendar year and the six development blocks.
- Venue where historical assignment is known; otherwise unknown.
- Decision-time VNINDEX above/below/equal SMA50, frozen as a diagnostic.
- Liquidity-proxy bands fixed before evaluation.
- Delisted-history versus other observed securities and label-resolution states.
- Sector only with dated membership. Current-sector breakdown may appear as explicitly retrospective descriptive analysis, not historical sector-neutral validation.

Do not mine subgroups to rescue an unsuccessful aggregate result. Funded comparisons need matched exposure or explicit exposure attribution; an apparent ML gain from taking materially different market exposure is not isolated ranking value.

### 4.7 Multiple testing a solo project can run

#### 4.7.1 Trial ledger and budget

**Inferred proposal, 2026-11-07.**

Create an append-only trial ledger before the first result-bearing run. Each entry records:

- Trial/family/parent IDs, creation timestamp and author.
- Hypothesis, configuration hash and code/dependency versions.
- Data snapshot, universe, label, feature, cost and split versions.
- Forecast-generation rule, seeds and fit schedule.
- Intended primary metric and selection rule.
- All inspected metrics/plots, failed attempts and manual changes.
- Per-date out-of-sample predictions and scores for every completed candidate.
- Whether any holdout outcome was exposed.
- Reason for discontinuation, including negative or unusable results.

A changed feature, target, universe, horizon, filter, cost choice used for selection, objective, hyperparameter or performance-selected seed is a trial. Repeating an identical deterministic run solely to verify a bug-free reproduction is not a new hypothesis, but is logged. Outcome-informed bug fixes may invalidate an earlier test; the history is not erased.

Budget: **seven initial learned candidates; at most 12 result-bearing configurations total before final selection**, including any approved ranker extensions. Unused slots are not an instruction to search. Any R06 variant considered for selection also counts; keep the frozen comparator recoverable.

This cap is a governance limit, not a theorem that the sample “affords 12 trials.”

For T=756, D=10 and SD=0.10, a two-sided Bonferroni planning calculation gives:

| Number of tested candidates | 95% familywise threshold | Approximate 80%-power effect |
| --- | --- | --- |
| 1 | 0.0225 | 0.0322 |
| 4 | 0.0287 | 0.0384 |
| 8 | 0.0314 | 0.0411 |
| 12 | 0.0330 | 0.0426 |
| 20 | 0.0348 | 0.0445 |
| 50 | 0.0378 | 0.0475 |

For an effect of 0.02 or 0.03, this development sample cannot reach 80% power even for one comparison under these assumptions. For an effect of 0.04, the same conservative formula allows only about five comparisons at 80% power. Replace SD/dependence with those of paired Delta before treating this as a project-specific budget.

#### 4.7.2 Primary control

Use paired date-block bootstrap tests for all registered candidate-versus-R06 differences, then Holm familywise correction at 5% over the candidate family. Preserve candidate dependence by resampling the same date blocks for every model.

For each candidate, generate a null-centered bootstrap distribution by subtracting its observed mean difference before resampling; compare the observed absolute mean to the resulting null distribution for a two-sided p-value. Obtain confidence intervals from the uncentered paired resamples. Use 10,000 replicates, a fixed seed and all prespecified block sensitivities.

If claiming LightGBM superiority to ridge, also correct across every prespecified LightGBM-versus-ridge pair assessed in development, rather than treating the best selected ridge as a fixed comparator after selection. With four LightGBM and three ridge configurations, there are 12 such pairs in addition to seven baseline comparisons. The trial cap counts configurations; multiplicity counts tested claims. The preceding power table covers only its stated candidate-versus-baseline family and is optimistic for the expanded family.

Holm is not a cure for invalid marginal p-values, nonstationarity or an unlogged adaptive search. Development inference remains approximate selection evidence. A single frozen winner then faces the separate sealed holdout comparison; do not inspect all candidates there and choose the winner.

#### 4.7.3 DSR, PBO, White and SPA: recommended roles

**Documented source boundaries:**

- DSR addresses search selection and non-normal return distributions according to the authors' opened descriptions [S07]. Its full original PDF could not be retrieved here. No numerical implementation/formula is certified from memory.
- PBO assesses how often a specification selected as best in-sample ranks poorly out-of-sample; its CSCV procedure uses synchronized performance series [S08].
- White's opened publisher abstract describes testing whether the best model in a specification search outperforms a benchmark [S09].
- Hansen's original paper uses studentization and a data-dependent null; it explicitly excludes recursively estimated expanding-window parameters from its stated stationary framework, while permitting fixed and rolling schemes [S10].

**Inferred project decision:**

| Method | V1 role | Reason |
| --- | --- | --- |
| Trial log + Holm-corrected paired block tests | Primary development control | Small candidate family, transparent and feasible on CPU |
| PBO/CSCV | Secondary diagnostic | Exposes selection fragility but cannot create new market histories |
| DSR | Deferred | No valid executable return series yet; not a rank-IC statistic |
| White Reality Check | Not necessary in addition to primary tests | Useful familywise benchmark framework; extra implementation has little initial value |
| Hansen SPA | Optional later diagnostic, not current promotion gate | Original expanding-window assumptions do not match this design |

For a practical **PBO-IC selection diagnostic**, retain each fixed candidate's development out-of-sample IC series. Partition the 756 dates into the six 126-date blocks. For each of the 20 ways to choose three blocks, select the best mean-IC candidate on that half and record its rank among candidates on the other half. Purge event-overlapping boundary observations across halves. Report the proportion ranking below the other half's median, ties and all 20 outcomes.

This adaptation studies selection instability of IC streams, not a probability that live trading loses money. The 20 partitions are dependent, give coarse resolution, and sometimes select using chronologically later blocks. They are not 20 independent forward tests. A favorable number cannot override a weak holdout.

When funded daily returns exist, DSR would require the complete tried-strategy family, return length/frequency, Sharpe estimates, skewness/kurtosis, search dispersion and a defensible treatment of trial dependence and serial dependence. Do not insert overlapping ten-session cohort returns as if they were independent daily portfolio returns; do not replace sample length by T_eff inside an unread formula and call it standard DSR.

A maintained CPU SPA implementation is documented in arch 7.2.0 [S11]. Availability of code does not repair a violated statistical assumption. Any later SPA run must use a justified sampling scheme, aligned losses, a declared benchmark, frozen block settings and its full candidate family.

### 4.8 DRAFT promotion rubric — freeze before holdout access

**Inferred DRAFT, 2026-11-07. Tech Lead approval and timestamp/hash are required before any holdout performance is examined. No criterion below has been met by this literature review.**

Promotion has two distinct meanings:

1. **Research promotion:** a reproducible, sufficiently supported ranking experiment can move to prospective shadow evaluation.
2. **Validated scanner promotion:** evidence also passes data-availability and execution/policy gates. Current data do not support this second claim.

| Gate | Draft criterion | Failure result |
| --- | --- | --- |
| Freeze and audit | Manifest, all trials and complete holdout protocol frozen; prior outcome access disclosed | INVALID_EVALUATION if contaminated |
| Leakage | Zero known cross-split outcome overlaps; no unavailable financials; all preprocessing fit inside folds | Reject |
| Data validity | Snapshot/vintage limits explicit; strict versus proxy universe unmistakable; duplicates quarantined | Proxy-only status or reject |
| Coverage | At least 95% label resolution on fitted/evaluated dates; at least 90% of scheduled holdout dates yield valid IC; all exclusions counted | INSUFFICIENT_EVIDENCE; no silent replacement |
| Development value | Positive corrected paired improvement, and positive Delta in at least 4 of 6 chronological blocks | Remain experimental |
| Minimum useful ranking effect | Proposed pooled Delta-IC point estimate ≥0.01, with positive lower 95% paired interval | Smallness and uncertainty evaluated separately |
| Holdout confirmation | One frozen winner; mean IC>0 and paired Delta lower 95% bound>0; positive Delta in both prespecified 189-date halves | Inconclusive or reject; do not retune on holdout |
| Dependence robustness | Conclusion survives block lengths 20/40/60 and HAC cross-check; estimated T_eff ≥20 | INSUFFICIENT_EVIDENCE |
| Simplicity | LightGBM must show credible added value over ridge; if indistinguishable, select ridge using the pre-holdout selection rule | Keep simpler model; no holdout winner shopping |
| Missing outcomes | Advantage does not rely on dropping unresolved selections or unsupported corporate-action treatments | Reject promotion |
| Policy value | Identical R06/ML policy assumptions; positive net incremental expectancy interval under base and 25-bps-per-side scenarios; report 50-bps stress | Cannot claim implementable benefit |
| Risk | R09/R10-approved exposure/drawdown/tail tolerances frozen before evaluation; pending exits and cash constraints retained | Gate remains blocked until tolerances exist |
| Probability language | Scores labeled as scores/ranks; no unsupported probability | Reject release |
| Reproducibility | Forecast hashes and versions reproduce; prior forecasts unchanged after refits/revisions | Reject |
| Prospective operation | At least 63 sessions of shadow operation without material untracked failures | Operational check only, not statistical proof |

Clarifications:

- The proposed Delta-IC floor of 0.01 is a product/research hypothesis, not a proven economic threshold. The power analysis shows it may be too small to establish with this history.
- “Positive lower bound” means uncertainty excludes zero, not that the entire interval exceeds 0.01.
- Absolute skill and baseline improvement are conjunctive requirements. A less bad model with negative IC does not pass.
- Ridge selection is decided in development. If LightGBM fails holdout, do not inspect ridge on the same holdout and quietly promote it as a fresh winner.
- For holdout confirmatory claims across additional endpoints/models, use a preregistered hierarchical test or multiplicity correction. Descriptive subgroup tables cannot become new success criteria.
- The 63-session operational shadow period cannot resolve the statistical-power deficit.
- Missing raw prices, point-in-time universe evidence and credible fills currently block validated scanner promotion regardless of a significant retrospective IC.
- Insufficient power is neither proof of no edge nor permission to claim one.

### 4.9 When could a score be displayed as a probability?

**Documented [S12]:** Sigmoid/Platt-style and isotonic calibration map scores to event probabilities using separate calibration data; reliability diagrams and proper scores assess different aspects. Isotonic is more flexible and can overfit limited calibration data.

**Inferred proposal, 2026-11-07:**

No probability in v1. A percentile of 90 means a high relative rank, not a 90% probability of profit.

First define the event and denominator, for example:

    P(positive full-net result by the specified exit deadline
      | eligible signal, specified entry attempt, frozen execution policy,
        information available at decision time)

That differs from P(price-proxy return>0), P(entry fills), and P(profit | entry filled). A probability conditional on a fill must be labeled that way. For a signal-to-success probability, a failed entry is not a profitable filled trade; pending exits require a defined failure/censoring policy.

Required data:

- Immutable prediction and decision-time input snapshots.
- The exact policy and model versions.
- Reliable entry/exit event times and fill/no-fill/partial-fill states, if claiming trading probability.
- Applicable fees, taxes, slippage, distributions and share-count actions.
- Delistings, suspensions, censored cases and delayed exits.
- Availability timestamps and matured event outcomes.
- Coverage of the same venues/universe/regimes as the intended display population.
- Representative negative outcomes; no complete-case-only calibration hidden from users.

Use base-model training, then a later purged calibration period, then a still later untouched probability-evaluation period. Historical walk-forward scores can supply calibration examples only if each was produced before its own outcome; their generation/selection history must be recorded.

Start with a two-parameter sigmoid calibration on a stable raw score scale. Do not fit it by random-row cross-validation. Treat isotonic as a later alternative when independent coverage and reliability support its extra flexibility.

Evaluate Brier score and log loss against a past-only base-rate predictor, calibration intercept/slope, reliability plots, date-block confidence intervals, and performance by available groups. Lower Brier score alone is not proof of good calibration.

A simple binomial planning bound illustrates the data demand: at p=0.5, approximately 384 independent outcomes are required for a 95% interval with ±5 percentage-point precision. At least about 96 are needed for ±10 points. Correlated stocks/overlapping labels reduce effective information; thousands of raw rows are not necessarily enough in each calibration bin.

Do not promise a universal calibration sample threshold. Freeze an accuracy/coverage target before testing; with sparse effective bins, display no probability. A calibrated price-proxy probability, if eventually supported, must still be labeled as a proxy event rather than executable profit.

### 4.10 Model-card outline

**Inferred adaptation of Mitchell et al. [S13], 2026-11-07.**

1. **Identity:** model, feature-schema, label, policy and cost versions; owner; creation time; code/dependency hashes.
2. **Intended use:** analysis-only ten-session cross-sectional ranking; watchlist/discovery context; unsupported uses.
3. **Training data:** dates, snapshots, providers, adjusted-price semantics, financial exclusion, historical-universe construction.
4. **Evaluation data:** chronological folds, sealed holdout protocol, cutoff/maturity rules, exclusions and contamination audit.
5. **Model:** objective, hyperparameters, target transform, weighting, missing-feature handling, retraining schedule.
6. **Results:** baseline/ridge/ML metrics, uncertainty, trial count, detectable effects and all negative/inconclusive findings.
7. **Coverage:** venues, delisted/unavailable names, duplicates, zero-volume rows, unresolved outcomes and current-sector limitations.
8. **Economic assumptions:** fee/tax versions, slippage scenarios, custody unknowns, execution and settlement constraints.
9. **Limitations:** survivorship, revisions, missing publication dates, price-limit/fill uncertainty, dependence and regime instability.
10. **Reliability:** failed jobs, stale inputs, monitoring, schema compatibility, immutable forecasts and rollback.
11. **Interpretation:** score meaning; attribution is noncausal; probabilities unavailable unless separately validated.
12. **Evidence ledger:** separate measured project results, synthetic checks, literature claims and assumptions; link reproducible artifacts.
13. **Release decision:** frozen rubric, passed/failed/blocked gates, authorized scope and next prospective review date.

Leave performance fields “NOT MEASURED” until evaluated. Do not fill them with paper results or synthetic fixtures.

### 4.11 Retraining cadence and immutability

**Inferred proposal, 2026-11-07.**

Retrain every 63 verified trading sessions, using an expanding window and only labels available before the fit boundary. Freeze the date schedule in the experiment manifest. Quarterly means this operational session schedule, not a guarantee of exactly three calendar months.

Keep the feature and hyperparameter recipe fixed during a campaign. New labels update model parameters; new hypotheses require a new registered campaign and a new future evaluation opportunity.

Monitor feature availability, input distributions, score distributions, eligible-universe counts, unresolved-label rates and delayed realized ranking metrics. Drift may prompt investigation, shadow comparison or quarantine. Do not automatically search models or change horizon after a losing month.

A required input/schema failure blocks affected output. Optional feature NaNs follow the trained schema; an unexpectedly all-missing formerly active feature triggers a visible degradation state and review.

For each forecast, append:

    forecast_id
    security_id and decision_session
    generated_at and market_data_asof
    original input_snapshot_hash
    feature_schema_version and feature_values_hash
    model_artifact_hash and training_cutoff
    calendar/universe/label/policy/cost versions
    score, percentile, eligibility and reason codes
    intended entry/exit sessions
    experimental/validated status
    emission/delivery timestamps and outcome linkage

The original forecast is write-once. A source correction or new model creates a new snapshot and, if desired, a separately marked retrospective recomputation. It never overwrites the original score, plan or delivery time.

Outcome revisions are append-only records with observed_at, known_at and supersedes references. “As originally evaluated” and “re-evaluated using corrected outcomes” are distinct views.

Feature schemas specify ordered names, types, units, price bases, nullability and semantic version. Reject an incompatible artifact rather than silently filling new fields. Preserve rollback artifacts and dependency/build versions. A catch-up job records its actual late generation time.

### 4.12 Literature evidence and transfer to Vietnam

**Documented author findings; Inferred transfer judgments; sources opened 2026-11-07.**

The three China studies below concern cross-sectional prediction/ranking or winner selection. They do not all optimize a learning-to-rank loss. Their reported out-of-sample findings are not replications or evidence for this project.

| Study | What was actually read and established | Transfer judgment |
| --- | --- | --- |
| Gu, Kelly and Xiu, Empirical Asset Pricing via Machine Learning, 2020 [S14] | Author-affiliated AQR research summary: comparison of linear, dimension-reduction, tree and neural methods; reported gains from nonlinear interactions, with momentum/liquidity/volatility important. Original journal/NBER full text unavailable here. | Supports a simple-to-complex comparison. Does not justify transplanting performance, sample size or architecture into this small VN universe. |
| Xu et al., HIST, arXiv v2, 2022 [S15] | Relevant full-text data/method/evaluation sections: CSI100/CSI300; 2007–2014 training, 2015–2016 validation, 2017–2020 test; 60-day Alpha360 inputs, per-date label normalization and concept relationships; top-k prediction ranking; stated buy/sell costs 0.05%/0.15%. | Useful support for date-normalized targets and chronological evaluation. Much longer history and richer concept/VWAP data; its top-k rebalancing is not our ten-session next-open policy. Raw limit-lock/queue realism and point-in-time concepts were not established by this reading. |
| Wang et al., AlphaStock, 2019 [S16] | Relevant full-text model and China experiment: cross-asset winner scores with attention/RL; 1,131 A-shares, June 2005–December 2018; training/validation through December 2011, later test; China experiment uses the long side. Its basic formulation explicitly simplifies away real-world transaction costs. | Evidence that cross-asset dependence matters conceptually, not that RL is appropriate here. Larger/longer panel and different holding/portfolio design; no verified VN cost/fill transfer. WIND access, if required for replication, is PAID/OPTIONAL. |
| Machine learning in the Chinese stock market, university-hosted research abstract [S17] | Abstract only: reports liquidity importance, retail-investor-related short-horizon predictability, differences by size/state ownership and performance after transaction costs. Full publisher text blocked. | Particularly relevant warning that liquidity and costs can drive rankings. The current VN data lack verified traded value. Sample dates, detailed methodology and cost assumptions were not verified; no quantitative transfer is justified. |

**Inferred synthesis:** Emerging-market papers strengthen the case for careful liquidity, dependence and market-rule analysis, not for adding model complexity. None verifies this project's exact universe, t+1/t+11 label, proxy adjustments, missing-delisting handling, fees, entry cap or feasible exits. Prefer the prescribed small regression experiment.

López de Prado's author page documents purging/embargo, triple-barrier labeling and CPCV at a high level [S01]. The full AFML chapters were not accessible in this pass; the timestamp specification above is this report's explicit implementation proposal, not a claimed quotation of an unread book algorithm.

## 5. Impact on the handoff

**Inferred proposals only, 2026-11-07. No handoff or application files were changed.**

### Acceptance checks affected

| Check | Proposed R08 acceptance evidence |
| --- | --- |
| A07 | Financial features absent without publication/availability timestamps; synthetic future-publication case cannot enter earlier snapshot |
| A08 | Interval-based date-group purge; assert disjoint training/evaluation outcome intervals; variable-end, holiday, missing and stacked-row cases |
| A20 | No trained artifact → ML_UNAVAILABLE; unvalidated artifact → explicit EXPERIMENTAL; proxy baseline identified; no probability relabeling |
| A21 | Include available delisted history; report missing 25 and pre-2020/current-universe limitations; no survivorship-free claim |
| A26 | Retrain/revision replay leaves historical forecast hashes unchanged; corrected outcomes and recomputed forecasts are separate records |
| A02 | Thousand-VND conversion applied to liquidity proxy; ratios remain dimensionless |
| A09–A14 | Policy evaluation respects settlement, limits, capped entry, missing fills and intrabar uncertainty; no fake label-to-fill conversion |
| A15 | No double-counted dividend or fake split crash; unknown corporate actions block full-net claims |
| A17 | Fee, sale tax and slippage remain nonzero in scenario accounting; no duplicated exchange fee |
| A24 | Overlapping candidates are not treated as a funded unconstrained portfolio |
| A25 | No-candidate, insufficient cross-section and unavailable-model states remain distinct |
| A27 | Late generation/delivery is never backdated |
| A28 | Unsupported or historically unknown venue/status remains visible |

Meaningful numerical tests include t+1/t+11 timing, actual-window overlap across holidays, one long unresolved event, no last-row purging, zero-volume gaps, original selected weights with a missing exit, all-equal ranks, fold-only imputation, action ambiguity, paired metric alignment and forecast immutability.

### Proposed handoff changes

| Section | Existing intent | Proposed clarification | Reason |
| --- | --- | --- | --- |
| §9.2 | Regression baseline and CPU LightGBM | Seven initial learned candidates; 12-trial cap; ridge fallback | Limit selection burden |
| §9.3 | Next-session entry, ten-session exit | Adopt versioned t+1/t+11 price-proxy label, cost equation and exception states | Remove off-by-one and missing-exit ambiguity |
| §9.4 | Grouped walk-forward and untouched holdout | Parameterized six-fold layout and 378-date sealed prequential holdout; actual-end purge and explicit maturity/embargo semantics | Reproducible chronology |
| §9.4 | Historical universe where recoverable | Strict versus retrospective proxy universe IDs; preserve delisted/unavailable cohorts | Avoid laundering proxy counts into strict baseline |
| §9.6 | Credible value over baseline | Primary paired Delta-IC; dependence-aware power and intervals; staged research/validated promotion | Statistical and economic evidence are different |
| §10.2 | Honest scores/probabilities | No v1 probability; calibration event/denominator and independent data required | Prevent false precision |
| §14 A26 | Immutable historical forecasts | Append-only forecast/outcome revisions and schema compatibility checks | Reproducibility after refits |

Inputs for docs/data_capabilities.md / ADR proposals:

- Replace “roughly eight years” with the observed 1,707-session endpoints.
- Record approximate proxy-universe size without claiming verified turnover or a mathematical lower bound.
- Record full-cost and execution labels as unavailable, with numerical adjusted-price proxies separate.
- Disable financial, sector-history, matched-turnover and raw-band features until evidence exists.
- Record the final experiment manifest, trial ledger, source-read boundaries and holdout access policy.
- Record literal never-fit holdout versus sealed prequential semantics before implementation; recommended default is the latter.
- Do not hard-code the reported future HNX migration without primary confirmation.

## 6. Risks and traps found

**Observed contradictions in supplied documents; Inferred consequences, 2026-11-07.**

1. R08's older “roughly eight years” premise is superseded by the user's 1,707 sessions.
2. R06's strict matched-turnover gate conflicts with describing adjusted-close × volume counts as actual R06 eligibility. The proxy is useful for planning, but not equivalent.
3. The verification note's “lower-bound style” description is not a proven bound. Unknown adjustments and volume scope prevent that guarantee.
4. The 32.5% filler statistic supersedes the older pilot value. Deleting rows and shifting by ten then produces the wrong horizon.
5. Missing provider rows do not independently prove the cause is no trading rather than suspension or data absence. Preserve the project's no-trade interpretation as a stated proxy where status evidence is absent.
6. Delisted-history recovery materially improves coverage but does not establish a complete historical security master or recovery returns.
7. Current-sector diagnostics cannot establish historical sector-neutral robustness.
8. With common proportional costs, ranking after deduction is unchanged. “Net-return ranking” does not mean the model learned heterogeneous implementation cost.
9. Label overlap does not imply exactly T/10 independent observations; actual score/outcome dependence must be measured.
10. A 95% interval exclusion threshold is smaller than an 80%-power detectable effect. Reporting the former as power exaggerates evidence.
11. Lag-nine Newey–West with Bartlett weights understates even the simple triangular overlap variance.
12. Generating many ranking pairs, CPCV paths or bootstrap replicates does not generate new independent market history.
13. Original Hansen SPA assumptions do not automatically cover expanding-window retraining.
14. Positive IC does not prove top-five net utility, capacity, executable returns or superiority to the complete frozen policy.
15. Retrospective provider revisions and unknown corporate actions survive otherwise correct purging.
16. The future HNX-to-HOSE move is unconfirmed in the supplied evidence. If established, dated venue/rule changes must enter the policy data, not a silently revised historical assumption.

## 7. Open questions

### Answerable later by public research or permitted project verification

**Unknown as of 2026-11-07:**

- Actual out-of-sample IC/Delta variance, dependence, coverage, regime stability and minimum economically useful improvement.
- Exact dated calendar vector and mapped civil-date boundaries; historical venue/status and trading calendars.
- Actual matched traded value, raw OHLC, adjustment factors, adjustment methodology and revision vintages.
- Missing-price causes, corporate-action cash/share treatment and delisting recovery proceeds.
- Financial publication timestamps; no financial training features until resolved.
- Current tariff interpretation/effective dates, custody calculation and primary ordinary-share sale-tax text.
- Primary confirmation of the reported HNX migration and relevant effective rules.
- R09 fill assumptions, slippage/capacity evidence and R10 risk tolerances needed for economic promotion.
- Exact installed LightGBM rank_xendcg gain behavior if that later experiment is registered.
- Full AFML chapters and the original DSR full text; no book-algorithm or DSR-formula fidelity claim is made here.
- Full Gu–Kelly–Xiu and Chinese-market paper methods not available in this pass.
- Whether historic holdout outcomes have already influenced any prior project decisions. Dataset collection/aggregate quality inspection alone is not proof of performance leakage, but it is not proof of pristine holdout provenance either.

### Needs user input or real credentials

No credentials are needed or requested for this design study. Later operational account-specific fees, position data and risk constraints belong to their authorized tracks. They must not be invented to complete a backtest.

Tech Lead decisions needed before evaluation: approve the rubric, minimum useful effect, complete trial budget, sealed prequential interpretation and policy-risk tolerances. These are governance decisions, not requests to provide secrets.

## 8. Sources

**Access/read date: 2026-11-07 for all external sources.** Source identity and content are separate: an inaccessible paper is not counted as read. URLs below are public references; source descriptions specify the actual reading boundary.

| ID | Title / URL | Type | Version / read boundary |
| --- | --- | --- | --- |
| B01 | R08_agent_bundle.md, user attachment | Project source | Parts 00–10 read in full; SHA-256 recorded above |
| B02 | User's “Facts that override older text” | Project observations | Observed by project 2026-11-07; accepted as supplied, not independently queried |
| S01 | López de Prado, [Innovations](https://www.quantresearch.org/Innovations.htm); [Publications](https://www.quantresearch.org/Publications.htm); [AFML publisher record](https://www.wiley-vch.de/en/areas-interest/finance-economics-law/finance-investments-13fi/finance-investments-special-topics-13fiz/advances-in-financial-machine-learning-978-1-119-48208-6) | Author/publisher | Author descriptions of purging, embargo, barriers and CPCV read; AFML 2018 identity verified; full chapters not read. Book purchase PAID/OPTIONAL |
| S02 | [LightGBM Parameters](https://lightgbm.readthedocs.io/en/v4.6.0/Parameters.html) | Official OSS docs | Pinned 4.6.0; objective and parameter definitions inspected |
| S03 | [LightGBM Advanced Topics](https://lightgbm.readthedocs.io/en/v4.6.0/Advanced-Topics.html) | Official OSS docs | 4.6.0; missing values and ranking relevance labels |
| S04 | [LightGBM LGBMRanker](https://lightgbm.readthedocs.io/en/v4.6.0/pythonapi/lightgbm.LGBMRanker.html) | Official OSS docs | 4.6.0 API; ranking/query interface |
| S05 | [LightGBM Parameters Tuning](https://lightgbm.readthedocs.io/en/v4.6.0/Parameters-Tuning.html) | Official OSS docs | 4.6.0; leaf-wise complexity and validation controls |
| S06 | Newey and West (1987), [A Simple, Positive Semi-Definite, Heteroskedasticity and Autocorrelation Consistent Covariance Matrix](https://faculty.utrgv.edu/diego.escobari/teaching/Econ8370/Papers/NeweyWest(1987)Econometrica-Juan.pdf) | Original paper, academic-hosted copy | Econometrica 55(3), 703–708; DOI 10.2307/1913610. Scanned paper opened; printed pp.703–704 inspected as images, including weighted autocovariance estimator. NBER route returned 403 |
| S07 | Bailey and López de Prado (2014), The Deflated Sharpe Ratio; [author summary](https://www.quantresearch.org/Publications.htm); [author bibliography](https://www.davidhbailey.com/dhbpapers/) | Author records; original paper unavailable | DOI 10.3905/jpm.2014.40.5.094. Author summaries read. [Original PDF](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf) timed out; SSRN/publisher routes blocked. No full-text/formula claim |
| S08 | Bailey, Borwein, López de Prado and Zhu, [The Probability of Backtest Overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) | Author-hosted original paper | Revised February 27, 2015 manuscript; abstract and framework/CSCV sections read; journal identity JCF 20(4), 2017 verified on author publications page |
| S09 | White (2000), [A Reality Check for Data Snooping](https://onlinelibrary.wiley.com/doi/10.1111/1468-0262.00152) | Original publisher record | Econometrica 68(5), 1097–1126; DOI 10.1111/1468-0262.00152. Abstract read; page's later online date is not the journal year |
| S10 | Hansen (2005), [A Test for Superior Predictive Ability](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Hansen.pdf) | Original paper, academic teaching copy | JBES 23(4), 365–380; DOI 10.1198/073500105000000063. Introduction, scheme assumptions and bootstrap implementation passages read |
| S11 | [arch.bootstrap.SPA](https://arch.readthedocs.io/en/latest/multiple-comparison/generated/arch.bootstrap.SPA.html) | Maintainer documentation | Rendered version 7.2.0; API and bootstrap options inspected, not installed/run |
| S12 | [scikit-learn Probability calibration](https://scikit-learn.org/stable/modules/calibration.html) | Official OSS docs | Rendered version 1.9.1 at access; calibration/reliability guidance; production version must be pinned separately |
| S13 | Mitchell et al., [Model Cards for Model Reporting](https://arxiv.org/html/1810.03993v2) | Original author paper | arXiv v2, January 14, 2019; framework/section structure read; DOI 10.1145/3287560.3287596 |
| S14 | Gu, Kelly and Xiu, [Empirical Asset Pricing via Machine Learning](https://www.aqr.com/Insights/Research/Journal-Article/Empirical-Asset-Pricing-via-Machine-Learning) | Author-affiliated research summary | May 30, 2020 summary read. NBER full-text route blocked and journal route inaccessible; no full-paper methods claim |
| S15 | Xu et al., [HIST](https://arxiv.org/html/2110.13716v2) | Original author paper | arXiv:2110.13716v2, January 20, 2022; data, target, evaluation and simulation sections read |
| S16 | Wang et al., [AlphaStock](https://arxiv.org/pdf/1908.02646) | Original author paper | arXiv v1, July 24, 2019; KDD 2019; DOI 10.1145/3292500.3330647; formulation and China experiment read |
| S17 | [Machine learning in the Chinese stock market](https://zibs.zju.edu.cn/enzibs/2024/0729/c82471a2972355/page.htm) | University-hosted paper abstract | University page dated July 29, 2024; abstract read. Linked publisher article S0304405X21003743 blocked; sample/method details unverified |

**Final recommendation — Inferred, 2026-11-07:** Run the small, preregistered CPU regression-to-rank comparison against the unchanged R06 baseline and clearly identified retrospective proxy counterpart. Use ridge as runner-up and default to the simpler model when evidence cannot distinguish them. Only robust incremental results, adequate uncertainty, and repaired data/execution validity would justify promoting LightGBM; weak or inconclusive results should preserve experimental status rather than trigger a larger search.

