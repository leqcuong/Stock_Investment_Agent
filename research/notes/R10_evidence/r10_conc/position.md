# R10 position: concentration, heat and margin (role: CONCENTRATION, HEAT AND MARGIN ANALYST)

Owner of Q3, Q4, Q7. Date 2026-11-13. Labels: **O** observed (script in this folder), **D** documented (source says it), **I** inferred, **A** assumption, **U** unknown.
Scripts (same folder): `conc_study.py` (+ `conc_study_stdout.txt`, `conc_study_out.json`), `heat_demo.py` (reference code + 19 executed Given/When/Then tests + interaction table), `atr_illustration.py`.
All local-data runs were read-only (sqlite `mode=ro`), no vnstock call, no key touched.

---------------------------------------------------------------------------------------------------

## 0. Short answer

| Q | Recommendation |
| --- | --- |
| Q3 theme cap | **Full counting, per theme, no dilution.** `X_T = Σ_{i with T ∈ themes(i)} value_i / E`; cap applies to `max_T X_T` and each theme separately. One stock in 3 themes consumes 100% of its value in each of the 3 themes. Never sum across themes into one number and never split. Primary ICB level-2 is just one theme family; curated overlapping tags are added to it. Unmapped symbol = **one pooled `UNMAPPED` bucket** (cap applies to the pool) + `SECTOR_UNMAPPED` flag that blocks the label "risk complete"; never "own private bucket", never zero. |
| Q4 heat | Heat = **open equity risk** = `Σ q·(mark − stop) + exit costs`, clipped at ≥ 0 **only for executable stops**; for crossed/blocked/unsettled-blocked lots use the liquidation-stress price, never 0. Pending working orders count at max fill until cancelled/expired. Trailed stops stay in heat (mark-to-stop). Unknown stop/qty/equity = `CANNOT_ASSESS` (never 0, never infinite); an explicit proxy mode (stress loss) is allowed and flagged. |
| Q7 margin | Report-only. Risk is labelled **COMPLETE** only if equity is *net of debt* and the 10 required fields in §3 are present and fresh; otherwise an `ACCOUNT RISK INCOMPLETE` banner lists the missing fields. "No new margin" never implies "no debt". |

---------------------------------------------------------------------------------------------------

## 1. Q3 Overlapping themes

### 1.1 What data exist (O/D)
* Handoff §7.1: Security entity has "sector/theme mapping with effective dates"; "Record overlapping sector themes separately from a single industry classification so concentration is not understated". §11: "Sector/theme exposure maximum 20% of equity, accounting for overlapping themes".
* Local DB (`symbols`): one `icb_code_lv2` per symbol, no effective dates (R02: current snapshot only). HOSE 408 symbols, 18 level-2 codes, none null (O). Liquid HOSE (median-60 turnover ≥ VND 10bn proxy, ≥95% bar coverage in both windows) = **98 names**, 17 codes; Banks 8300 = 18, Real Estate 8600 = 14, Food&Bev 3500 = 10, Financial Services 8700 = 10 (O). Code labels are the ICB supersector list (I; not verified against a code table).
* R06 §4.7 (D, internal): themes are "versioned many-to-many tags", "never sum theme percentages as disjoint market breadth", "Public Investment is a theme requiring documented tagging, not an automatic sector label"; R08: today's mapping cannot be used as historical evidence. **No theme dataset exists in the repo (O)**: theme tags are a future user/curated input. So the cap rule must work with (a) ICB only, (b) ICB + curated tags, (c) a symbol with nothing.
* ICB lv2 alone is a coarse and imperfect proxy: in the 98-name set, P(same est.-window correlation cluster | same ICB) = 0.59 but P(same cluster | different ICB) = 0.06 (O) — ICB captures co-movement but misses ~40% of same-ICB pairs and the cross-ICB clusters.

### 1.2 Methods compared
| Method | Definition | Property |
| --- | --- | --- |
| M1 **full counting, max over themes** (recommended) | stock counts 100% in every theme it belongs to | Upper bound for any single-theme shock whatever the unknown loading is (loading ≤ 1 in the sense of "member loses at most its full weight"). Exposure to a theme never falls below the stock's own weight. Over-conservative when tags are generous. |
| M2 equal split | value/|T_i| to each theme | = assumes loading 1/|T_i| to each theme shock. Understates by exactly factor |T_i| if the stock is a pure play in the shocked theme. |
| M3 learned fractional | normalised NNLS loadings on leave-one-out theme index returns | Right in a factor model only if loadings are stable and sum to 1; needs history of a point-in-time tag set which does not exist (R08). Estimation noise, in-sample. |
| M4 primary + secondary | primary theme 100%, secondary λ (here 50%) | Hard-codes a priority that the shock does not respect; hides the second theme. |
| M5 primary only (ICB) | one family | The handoff's explicit failure mode ("understated"). |
| Sum across themes | Σ_T X_T | Not a cap on a theme; double counts by design; display only ("theme mentions"), legitimate to exceed 100%. |
| Correlation clustering | hierarchical clusters on market-residual returns | Empirical check, not a policy: needs history, windows move, unstable. Used here as the independent yardstick. |

### 1.3 Algebraic counter-examples (executed in `heat_demo.py` T01–T03) (O, synthetic)
* **Stock in 3 themes** (10% of equity in themes A,B,C): full = 10% in each; equal split = 3.33% each. A shock to any one theme hits the whole 10% if it is a pure play.
* **Two stocks in the same two themes** (10% each, {A,B}): full A = B = 20% → cap reached, third {A,B} name gets 0 lots. Equal split shows A = B = 10% → permits a third and a fourth: **40% of equity in two co-moving themes appears as 20%** and the cap is reported as respected.
* **Breach hidden by a fractional split**: three 10% stocks each tagged in 5 themes: split shows 6% per theme (cap 20%), full shows 30% in every theme. Rule of thumb: equal split understates by |T_i| (any m-theme name hides a factor m).

### 1.4 Empirical check on local data (O; `conc_study.py`)
Design. Liquid HOSE, 98 names. Estimation window = sessions 2024-11-01..2025-11-03 (250), test window = 2025-11-04..2026-11-05 (250). Residual return = stock return minus equal-weight universe mean (removes the market factor). Tags from the estimation window: ICB lv2 + own correlation cluster (K = 12, average linkage) + every other cluster whose mean correlation with the stock ≥ θ; θ = 9.0 (no extras, 2.00 themes/stock), 0.12 (2.22), 0.08 (2.81), 0.04 (4.18) so tag density spans plausible curated levels. **Independent yardsticks in the test window**: (i) variance inflation of the residual portfolio return vs uncorrelated names (VIF); (ii) the largest weight in a K = 20 clustering built *only on test-window correlations*. Candidate flow mimics a scanner that fires in clusters: 12 candidates per day drawn with 10x probability from names sharing a tag with a random seed (R09: ~12 candidates), 10% positions, name cap 10%, filled sequentially under each method's 20% cap until the cap or 10 names.

(a) **Dose-response of tags (pairs, out-of-sample).** Mean test-window residual correlation of a pair by number of shared tags (θ = 0.08): 0 shared −0.044 (n = 3,420), 1 shared 0.046 (956), 2 shared 0.186 (335), 3 shared 0.248 (42). Lower-tail co-exceedance (P(j in its worst 10% days | i in its worst 10%), independence = 0.10): 0.117 / 0.156 / 0.216 / 0.248. At θ = 9 (ICB + own cluster only): 0 shared −0.032, 1 shared 0.080, 2 shared 0.231 (co-exceedance 0.122 / 0.173 / 0.235). So pairs sharing two themes co-move 3–5x more than pairs sharing one; two stocks in the same two themes are the case fractional weights dilute most.

(b) **Fill-to-cap: how often a book that passes the cap is nonetheless concentrated by the independent measure** (share of 1,500 portfolios whose largest test-cluster weight > 20% although the method reported ≤ 20%; mean gross deployed in brackets):

| themes/stock | primary only | **full** | equal split | learned | primary + 50% |
| --- | --- | --- | --- | --- | --- |
| 2.00 (θ=9) | 38% (0.85) | **13%** (0.73) | 54% (0.92) | 26% (0.86) | 32% (0.83) |
| 2.22 (θ=0.12) | 42% (0.87) | **11%** (0.70) | 58% (0.93) | 28% (0.86) | 32% (0.83) |
| 2.81 (θ=0.08) | 48% (0.91) | **5%** (0.61) | 65% (0.97) | 46% (0.91) | 35% (0.84) |
| 4.18 (θ=0.04) | 41% (0.96) | **1%** (0.46) | 56% (1.00) | 46% (0.98) | 19% (0.79) |

Mean VIF (residual co-movement; lower = less concentrated): θ=0.12: primary 1.04, **full 0.93**, split 1.06, learned 1.00, p+50% 0.99. Mean largest test-cluster weight: full 0.19 vs split 0.28.

(c) **Ranking power on fixed books** (3,000 random 6 x 8% books, hot-biased): Spearman rank correlation of method utilisation with realised VIF: full 0.38–0.44, split 0.38–0.45 (identical ordering when every stock has the same tag count, as in θ=9), learned 0.31–0.39, primary 0.27–0.31. Share of books where the method says "within 20%" while the test-cluster weight > 20%: full 0.0–2.6%, primary 8.5–9.8%, learned 9–14%, split 15–20%. Mean utilisation: full 0.22–0.31 vs split 0.08–0.11 (split reports roughly one third to a half of full).

Reading (honest). (1) Fractional weights understate realised concentration most (hidden-breach share 54–65% vs 1–13%), and learned weights only partly repair it. (2) Full counting is **not exact**: 1–13% of cap-compliant books still exceed 20% in a cluster formed from test-window correlations (tags are one year old, K arbitrary), so the cap needs the separate joint-stress limit and periodic tag review. (3) Full counting has a price: gross deployed drops to 0.46–0.73 of equity when the day's candidates cluster (split deploys 0.92–1.00), and at dense tagging 57–98% of random six-name books exceed the cap. That conservatism is the design intent of §11 ("not understated"), but the pilot should show "theme room" explicitly so the user sees why. (4) Caveats: 98 names, 250-session windows, tags **learned from the same data family** (not curated), cluster count K arbitrary, equal-weight residual market, no costs; transfer to curated tags is by analogy (I). VNINDEX beta was not removed per stock (equal-weight mean only).

### 1.5 Recommended rule (I, backed by 1.3–1.4)
1. Theme families: `ICB_LV2` (one value per symbol, from the snapshot or later dated mapping) + `CURATED` many-to-many tags with `valid_from/valid_to` (R06/R05 bitemporal). A symbol's theme set = union.
2. `X_T = Σ value_i·1[T ∈ themes(i)] / E_mid`, E net of debt. Cap test for a new name N with quantity q: for every T ∈ themes(N): `X_T + q·P/E ≤ 20%` → `q_sector = floor_to_lot(min_T (0.20·E − Σ_{T} value_i) / P)`; every held theme counts; pending orders at max fill count; unsettled/blocked lots count (they are in equity).
3. Report `max_T X_T`, the binding theme, and the "theme mentions sum" separately. Cap per theme, not on the sum.
4. Unknown handling: (a) symbol with no ICB and no tag → bucket `UNMAPPED` shared by *all* unmapped names, cap applies to the pool, flag `SECTOR_UNMAPPED:<sym>`, the plan is shown but account-level risk label stays INCOMPLETE; (b) theme table stale or missing for all holdings (e.g. broken import) → `q_sector = CANNOT_ASSESS`, discovery still runs (A16 spirit); (c) a held name's tags changed after purchase → recompute with current tags, never grandfather silently; (d) own-bucket-per-unmapped-name is rejected: it makes each unknown a fresh 20% room (n unmapped names = n x 20%).
5. Backtests/replays using today's ICB are a retrospective counterfactual and must say so (R08/R06).
6. Alternative accepted only as research option, not default: learned fractional weights, once a point-in-time tag history exists and out-of-sample hidden-breach share is shown ≤ full counting's.

---------------------------------------------------------------------------------------------------

## 2. Q4 Portfolio heat and joint stress

### 2.1 Standard definitions and sources
* **Portfolio heat / open risk**: total capital at risk across open positions if all stops were hit, as % of equity: `heat = Σ |entry or mark − stop|·units / equity`. Secondary sources only (web search 2026-11-13: therighttrader.com/learn/risk-management/portfolio-heat; luxalgo.com/library/concept/max-heat; a document based on Tharp's *Definitive Guide to Position Sizing Strategies*): "total heat"; the exact attribution to Van Tharp (*Trade Your Way to Financial Freedom*, 1998) could not be confirmed from primary text — the mql5-hosted Tharp PDF could not be read (binary). Label: **D (secondary), attribution U**. Caps of 6%/10% are conventions, not Tharp-specific.
* **Elder**: 2% per trade and a 6% portfolio rule. incrediblecharts.com/trading/6_percent_rule.php (opened 2026-11-13): open risk = Σ (distance close-to-stop x shares); stop opening trades if month-to-date net losses exceed 6% of prior month capital; book attribution (*Come Into My Trading Room* vs *Trading for a Living*) disputed across sources. **D (secondary)**. The handoff's drawdown pause at 6% echoes this rule (I).
* **Turtle limits (correlated groups counted at full units)**: 4 units single market, 6 closely correlated, 10 loosely correlated, 12 single direction; unit = 1% risk by one account, 2% in another (secondary forum/blog transcriptions via search 2026-11-13; no primary rulebook opened). **D (secondary)** — relevant as precedent for caps on correlated groups with each position counted fully.
* Risk budget: an upper limit on total modelled loss; heat is the stop-loss version, joint stress is the shock version (I).

### 2.2 Definitions I recommend (I)
Notation: `E` = E_mid, net of debt, as of review time; `q_i` shares; `M_i` raw mark; `S_i` stop; `c_exit(x)` = exit costs per share at price x (sale tax 0.1% + fee + slippage allowance; A17: zero commission keeps tax and slippage); `L_i` = conservative executable price for a position whose stop is not executable (R09 `E_low` per share, or the floor-chain bound `M(1 − band)^k`).

* Executable-stop position: `R_i = q_i·(M_i − S_i) + q_i·c_exit(S_i)`, with `M_i > S_i`.
* **Open equity risk, not initial R.** Using the mark (E_mid) keeps the cap a statement about current equity: a trailed stop 10% below a price that has doubled still puts that distance of equity at risk. Initial R (entry − initial stop) is shown as `R_initial` for the journal only. Tharp-style "risk-free" (stop ≥ cost basis) is a display flag, **not** a heat exclusion (otherwise unrealised profit is spent twice). (I; a deliberate departure from the R-multiple view.)
* Position whose stop has been crossed or cannot be executed (states `EXIT_TRIGGERED`, `BLOCKED_UNSETTLED`, `BLOCKED_LOCK`, `EXPIRED_UNRESOLVED`, or `M_i ≤ S_i`): `R_i = q_i·(M_i − L_i)⁺ + q_i·c_exit(L_i)`. Never clip `(M − S)` to 0 (a losing, blocked name would release heat precisely when risk is realised) — heat for such a position must not fall below its heat at the stop. If `L_i` unknown → UNKNOWN.
* Unsettled lots (bought today / within 2 sessions): enter heat like any open position (stop model); their inability to exit shows in **joint stress** (horizon k) and in the handoff's own caveat "heat is a stop-loss model, not a bound in a floor lock". They are never excluded from heat or equity.
* Pending/working buy orders: `R_j = (q_j − filled_j)·(limit_j − S_j + entry_fee·limit_j + c_exit(S_j))` at maximum fill, counted until cancelled/expired/filled; the filled part is a position. A *saved plan* that the user has not placed is not a reservation (handoff §11), but if the user declares it placed it is pending. Unknown whether placed → plan screen shows the budget both ways; no silent release.
* Costs: planned loss per share for a *new* name = `P − S + c` (entry cost + exit tax/fee + slippage), the same denominator as `q_planned`; for held names the entry cost is sunk (it lowers E_mid already) so only exit costs enter `R_i`.

### 2.3 Formulas for the sizing terms
```
heat_used = Σ_held R_i + Σ_pending R_j
rem_heat  = 0.015·E − heat_used
q_remaining_heat = floor_to_lot( rem_heat / (P − S + c) )      if rem_heat > 0 else 0

joint_used = Σ_held [ q_i·M_i·s_i + q_i·c_exit(M_i·(1 − s_i)) ] + Σ_pending [ rem_j·limit_j·s_j + costs ]
s_i = max( β_i·s_M , max_{T ∈ themes(i)} s_T , 1 − (1 − band_i)^{k_i} )   # worst applicable theme: full counting; k_i = lock horizon
rem_joint = 0.03·E − joint_used
q_remaining_joint_stress = floor_to_lot( rem_joint / (P·s_new + c_exit(P(1 − s_new)) + c_entry) )  if rem_joint > 0 else 0
```
Interface the stress analyst must supply (numbers are theirs, mine are parameters): `s_M` (market shock, fraction), `β_i` (unknown → 1, never 0), theme shock table `s_T` with a `default` = max of the table for unmapped/unknown themes, `band_i` by exchange (HOSE 7, HNX 10, UPCoM 15), `k_i` = sessions until the position can be sold (2 for a fresh lot, ≥ k_lock while BLOCKED; R09 `k=2` median, sensitivities 1/2/4/5), how market and theme shocks compose (max, chosen here; multiplicative is a possible alternative), the per-position scenario (for `q_stress`), and exit-cost model. Joint shocks are applied **simultaneously with no diversification credit** (additive), consistent with full theme counting.
Unknown handling: `E` unknown or ≤ 0 → both `CANNOT_ASSESS`; any held position with qty/mark unknown → `CANNOT_ASSESS` (lower bound shown); stop unknown → `CANNOT_ASSESS` unless `proxy=True`, in which case `R_i = q·stress_loss_px + costs`, flagged `PROXY_USED` and the account label drops to INCOMPLETE; `rem ≤ 0` → quantity 0 with status `HEAT_FULL` / `HEAT_EXCEEDED` / `JOINT_EXCEEDED` (no forced sale recommendation; show the negative remainder in the report only). A pending order whose limit/stop is unknown counts at stress proxy; if no proxy → CANNOT_ASSESS.
Aggregate sequential reservation (A24): evaluate candidates in R09's priority order, subtract each accepted candidate's `q·(P − S + c)` from `rem_heat`, `q·P·s` from `rem_joint`, and its full value from every theme in its theme set, before the next candidate.

### 2.4 Interaction of 0.5%, 1.5%, 10% (O arithmetic; `heat_demo.py` table) — equity-independent
Risk budget 0.5% per trade, heat cap 1.5% → at most **3 positions at full 0.5%** (a 4th gets 0; lot flooring leaves a residual slot below a full position, test T07). Name cap 10%: position value = 0.5%/d (d = stop distance as fraction of price, costs ignored). The name cap binds when d < 5%:

| stop d | position value % E | binder | risk % E per name | names inside 1.5% heat | max gross % E |
| --- | --- | --- | --- | --- | --- |
| 2% | 10.0 | name | 0.20 | 7 | 70 |
| 3% | 10.0 | name | 0.30 | 5 | 50 |
| 4% | 10.0 | name | 0.40 | 3 (+0.3% left) | 30–37 |
| 5% | 10.0 | both | 0.50 | 3 | 30 |
| 6% | 8.3 | risk | 0.50 | 3 | 25 |
| 8% | 6.2 | risk | 0.50 | 3 | 18.8 |
| 10% | 5.0 | risk | 0.50 | 3 | 15 |

Local illustration (O; `atr_illustration.py`, liquid HOSE rows since 2025-06, 37,131 obs, 162 names): ATR20/close quantiles p10/p25/p50/p75/p90 = 1.9/2.4/3.2/4.0/5.0%; a 2xATR stop distance p25/p50/p75 = 4.9/6.3/8.0%, 3xATR 7.3/9.4/12.1%. So with ATR stops the name cap rarely binds (only below d = 5%, about the lowest quarter at 2xATR); heat caps gross exposure at ≈ 1.5%/d ≈ 19–31% of equity. **Key interaction for the synthesis (I):** if the per-position stress scenario is the 3-floor chain s = 19.6%, then `q_stress` (1%/s = 5.1% of E per name) binds before `q_planned` whenever d < s/2 = 9.8% (i.e. nearly always, as in handoff §20.3 where it halves the size), and the joint cap 3% allows only `3%/19.6% = 15.3%` gross — tighter than heat (1.5%/6.3% = 24%). Heat then rarely binds; the joint-stress limit and the position stress limit decide exposure. That is a parameter consequence for the stress analyst and the user, not a defect, but the UI must show the binding constraint (R09 `bind` code) so the user is not misled by the heat figure. Also, per R09 R-CAP-4 the 0.1% participation cap (VND 10m/order at the VND 10bn gate) binds before heat or name cap above ~VND 100m equity.

### 2.5 Items asked: (a)–(e)
(a) unsettled/pending exits: in equity, in heat at stop-model or `L_i`, in joint stress with `k_i`, in theme exposure; never cash. (b) locked positions: stop not executable → `L_i` (heat) and floor-chain `s_i` (joint); label "heat is not a bound in a lock". (c) pending orders and reserved cash: heat at max fill; cash reserved reduces `q_cash`, not heat; the saved-plan-is-not-a-reservation rule stays. (d) trailed stops: mark-to-stop stays in heat; "risk-free" flag only for display. (e) costs: exit tax/fee/slippage in `R_i`; entry cost in `P − S + c` for new names.

---------------------------------------------------------------------------------------------------

## 3. Q7 Margin (reporting only) and risk-completeness preconditions

### 3.1 What the rules and brokers actually say (verified vs unknown)
| Item | Finding | Label / source (accessed 2026-11-13) |
| --- | --- | --- |
| Law basis | Circular 120/2020/TT-BTC Art. 9: a margin contract is required before margin trading; foreign investors barred; one margin account per securities company, separate from the trading account; eligible securities = listed/registered stocks and listed fund certificates meeting criteria, exchange publishes lists, each broker selects and discloses its list; investor must meet initial and maintenance ratios; below maintenance the broker issues a margin call; non-eligible securities are excluded from the ratio; if not topped up the broker may sell collateral after notifying; SSC may suspend margin trading. Numeric ratios are not in the Circular text. | **D**: english.luatvietnam.vn Circular 120/2020 page and luatvietnam.vn VBHN 44/2025 consolidated text |
| Amendments | 120/2020 amended by 68/2024/TT-BTC (18 Sep 2024, effective 2 Nov 2024) and 08/2026/TT-BTC (3 Feb 2026). The 68/2024 change opened was Art. 7(1)(a) and new Art. 9a (foreign institutions buying without full funds); 08/2026 touches Art. 9a, clearing-margin accounts (Art. 6, 7(2)(b)) and Circular 121 Art. 16(9), 28, 15a. **Art. 9 itself shows no amendment in the text I read** (the marker extraction was unreliable: verify on the official consolidation). 18/2025/TT-BTC amends 119/2020 and 96/2020 (settlement/disclosure), no margin or advance-of-sale provision found in the part I read. | **D** (08/2026 page, VBHN 44, 18/2025 page: partial text) / **U** for Art. 9 changes |
| Ratios | Decision 87/2017/QD-UBCK (effective 1 Apr 2017; page said "in force"): `EB = CB + PV` (cash + receivables from pending sales + marginable securities value), `AB = EB − DB`, margin ratio = AB/EB; **initial ≥ 50%, maintenance ≥ 30%** (Art. 5; SSC may adjust); margin call deadline ≤ 3 working days (Art. 7); limits: company-wide margin ≤ 200% of equity, per customer ≤ 3% of company equity, per security ≤ 10%, pledged shares of one issuer ≤ 5% of its listed shares (Art. 9); regular statements to the customer (Art. 13). Whether a 2026 replacement exists: search found none (**U**). | **D** (caselaw.vn page) / **U** current-in-force status |
| Circular 121/2020 margin article, Decree 155/2020 | Not opened (only partly via search summaries). | **U** |
| Broker A: MBS (policy dated 24/09/2025, PDF opened and text-extracted) | initial 50%, maintenance (MR) 35%, force-sell 30%; loan term 90 days, extension ≤ 3 months at a time; per-customer assessed limit VND 15bn; purchasing power counted at 100% for margin-list stocks and 0% for others; rights (quyền) converted to collateral at 0% unless notified; 5 additional-margin notices over 5 consecutive trading days then sale on the 5th notice day; force sell at once below 30%; overdue loan sold next business day; interest collected monthly on the 25th; disbursement T+1; **cash advance of sale proceeds (ứng trước)** on T and/or T+1, amount = min(proceeds to be advanced, total margin debt), with its own interest rate. | **D** |
| Broker B: DNSE (help page opened) | Different ratio: `Rtt = collateral value / (actual debt − cash − pending sale proceeds)`; safe ≥ 100%, maintain 100–87%, call 87–80%, **force sell < 80%** (sale at floor price). Cash and pending sale proceeds reduce debt in the denominator. | **D** |
| Broker C: TCBS (R03 S25) | `help.tcbs.com.vn/chinh-sach-margin/` returned HTTP 403 to my fetch (also two sibling pages). A web-search summary of that page (not the page itself) reports an Rtt convention with initial 100%, maintenance 85%, general limit VND 10bn, loan term 89 days, and warning/force-sell levels not stated; page dates unknown. | **U** (not opened; summary only) |
| Collateral lists are time-varying | HOSE excluded 65 tickers from margin for Q4/2026 (+8 vs the list updated 3 Aug 2026), reasons include warning/control/restriction status, losses, listing < 6 months; HNX removed 58 tickers from 10 Jul 2026 (search summary, not opened). Broker-level selection is a separate layer. | **D** (baophapluat article, opened) / **D-summary** (HNX) |
| Market rate drift | A search summary reports TCBS standard margin rate raised to 13.5%/yr in 2026 (not opened). | **U** |

**Consequences (I).** (1) Two ratio conventions exist: "net assets / total assets" (Decision 87: 50/30; MBS 50/35/30) and "collateral / net debt" (DNSE 100/87/80; TCBS reportedly 100/85). Their thresholds are not comparable (collateral value there uses a broker loan ratio), so a stored threshold without the *formula identity* is uninterpretable. (2) Loan terms are 89–90 days: a maturity date is a risk fact (overdue loan = forced sale next business day at MBS). (3) Ratio thresholds, margin lists, loan ratios and rates are broker- and date-specific: always user/broker input with an as-of timestamp, never a repo constant. (4) Margin force-sell is the broker's discretionary sale (floor price at DNSE), which the stop model does not model; a position that is also collateral can be sold at a time and price not set by the user's stop.

### 3.2 Checklist: field → why → source → missing behaviour
`R` = required to label account-level risk COMPLETE when margin debt exists or is unknown. `O` = optional display.

| # | Field | Why needed | Where from (Phase 1) | If missing / stale |
| --- | --- | --- | --- | --- |
| 1 R | **Margin loan principal balance** per loan (with draw date, maturity date) | Net equity `E = assets − debt` (all caps use E); overdue/maturity risk | User input from broker statement; broker API only if one ever exists (analysis-only Phase 1) | Banner `ACCOUNT RISK INCOMPLETE: debt unknown`. Sizing for the account unavailable (A16), research/discovery unaffected. Never debt = 0. |
| 2 R | **Accrued interest + rate** (base, advance-of-sale rate, overdue rate) | Debt grows; part of net equity; forced-sale cost | statement | Incomplete; show equity as "before accrued interest" with a flag |
| 3 R | **Ratio formula identity** (`NET_ASSETS/TOTAL_ASSETS` or `COLLATERAL/NET_DEBT` or other), tick: which items enter numerator and denominator | Thresholds are uninterpretable without it | broker policy page, user selects | Incomplete; ratio cells blank, never recomputed with the wrong formula |
| 4 R | **Current margin ratio and thresholds**: initial, maintenance/call, force-sell (+ call grace days) with the broker's as-of date | Distance to call/force-sell; whether positions can be sold outside the user's stop | statement/app + policy page | Incomplete. Show "call distance unknown"; do not infer from regulatory minima (50/30 are floors, brokers use 35/30, 100/85, ...) |
| 5 R | **Collateral list**: each holding with margin-eligible flag, loan ratio (tỷ lệ vay), price-basis/haircut ("giá tính"), quantity pledged | Which holdings count in the ratio; a holding removed from the list (HOSE Q4/2026 −65 names) silently lowers the ratio; names without margin have 0% | broker margin list (quarterly) + statement | Incomplete; holdings with unknown eligibility are treated as 0% collateral in any distance calc (conservative), flagged |
| 6 R | **Buying power / margin availability** | Real cash/credit limit vs scanner `q_cash` | statement | Incomplete for any "can afford" claim; `q_cash` uses settled cash only, never buying power (no new margin) |
| 7 R | **Unsettled receivables and payables** (T+1/T+2 buys and sells, with settle dates) | Debt vs cash; Decision 87 counts receivables from sales in total assets; lots not yet sellable | statement / R09 lot ledger | Incomplete; unsettled lots remain in equity and heat, never cash |
| 8 R | **Cash-advance (ứng trước tiền bán) usage**: amount, rate, repayment date | It is a debt even if the margin loan is 0; MBS: amount ≤ total margin debt context, own rate | statement | Incomplete; advance treated as debt of unknown size, not 0 |
| 9 R | **Pending corporate-action receivables/payables** (cash dividends receivable, rights/odd lot payments, share dividend) | Cash receivables enter assets only if broker counts them; MBS counts rights at 0% collateral; double count risk with adjusted prices (§7.2 handoff) | statement / R04-corp-action calendar | Incomplete if material (> 0.1% E, A); never credited to cash before settlement |
| 10 R | **Other debts at the broker** (overdue fees, other loan products, negative cash) and **negative-cash flag** | Equity net of all liabilities; R09 flag for withdrawal beyond settled cash | statement | Incomplete |
| 11 O | Per-stock concentration limits imposed by the broker (e.g. loan cap per stock) | Explains refused orders | broker policy | no effect on the label |
| 12 O | Distance-to-force-sell calculator `x*` | Reporting only: price fall that hits the force-sell level, e.g. Decision-87 convention `1 − x* = DB / (EB(1 − m_fs))`; EB 150, DB 50, m_fs 30% → x* = 52.4% uniform fall | computed | Not computed unless fields 1,3,4,5,7 present; never a margin-call simulation (out of scope) |
| 13 R | **Statement as-of timestamp and reconciliation state** (handoff §7.1 Account snapshot) | Staleness; ratio moves daily | user import | Older than N sessions (A: 1 session while a loan exists) → incomplete / stale |

### 3.3 Behaviour rules (I)
* Completeness is a **per-account tri-state**: `COMPLETE` (all `R` fields present, fresh, formula known), `INCOMPLETE(missing=[...])` (banner, red, lists missing fields; per-name numbers still shown but labelled "not account-level"), `NO_MARGIN_ATTESTED` (user states "no margin loan, no advance of sale proceeds, no other debt" as of date; this is an attestation with a timestamp, never inferred from silence or from the policy "no new borrowing").
* **A16**: missing equity/cash/debt state → discovery, scanning, research work; personalised sizing, heat, joint stress and the "complete" label are unavailable (each shows `CANNOT_ASSESS`); no number is computed with debt = 0 or equity = gross assets.
* **"No new margin ≠ debt-free"**: the strategy setting forbids new borrowing, but existing debt reduces net equity (a VND 150m asset base with VND 50m debt has E = 100m; caps computed on 150m are 50% too loose), can trigger broker force-sell outside the stop model, and accrues interest. Any held-position report with `debt > 0` or unknown shows the debt line and the force-sell caveat.
* Equity used by every cap is net of margin debt and accrued interest (E_mid − debt side); the TWR/drawdown series (A23) must treat debt draw/repay as an internal transfer, not performance (loan drawdown into the account is not a deposit; interest is a cost).
* No broker-specific margin-call simulation (spec out of scope). The report can show reported ratios and the user's own thresholds only.

---------------------------------------------------------------------------------------------------

## 4. Pitfalls (concrete)
1. Dividing a multi-theme stock across themes (equal split or "learned" weights) and calling the cap respected; the local test shows a 54–65% share of cap-compliant books hidden-concentrated.
2. Treating ICB lv2 as the only family (8700 Financial Services lumps brokers with other financials; Real Estate vs Construction are separate codes though they co-move) or assuming ICB gives Steel/Securities/Banks separately (R06).
3. An unmapped symbol getting a private bucket (n x 20% room) or no bucket (value vanishes).
4. Using the *current* ICB snapshot for historical caps in a replay (look-ahead).
5. Clipping `max(M − S, 0)` for a position below its stop: heat drops to zero exactly when a name is blocked and losing.
6. Excluding trailed "risk-free" positions from heat; or measuring heat from entry R rather than mark.
7. Counting only filled positions: working orders and partial-fill remainders consume heat and theme room until cancelled/expired.
8. Rounding up (`floor_to_lot` only) and dropping costs from the heat/loss-per-share denominator; zero commission still leaves 0.1% tax.
9. Treating equity as gross assets while a margin loan exists; treating missing debt as zero; treating "no new margin" as no debt.
10. Mixing ratio conventions: applying 30% (Decision 87 floor) to a DNSE/TCBS-style Rtt where 100/85 apply.
11. Letting a 3% joint cap and a 19.6% shock silently cap gross exposure at ~15% while the UI only shows the 1.5% heat figure.
12. Sum of themes used as a cap, or theme exposure shown as if disjoint (R06: "never sum theme percentages as disjoint breadth").
13. Overdue-loan forced sale next business day (MBS) and loan term 89–90 days are outside any stop model.

## 5. Given / When / Then tests
Executed in `heat_demo.py` (T01–T19 pass). Short form:
* **T01** Given one stock = 10% E tagged A,B,C; When exposure is computed; Then full = 10% in each, split = 3.33%.
* **T02** Given two 10% stocks both {A,B}, cap 20%; When a third {A,B} name is sized; Then full gives 0 lots, split would allow 20% more (and a 4th: 40% real, 20% shown).
* **T03** Given three 10% stocks each in 5 themes; Then split shows 6% per theme, full 30%.
* **T04** (A24) Given theme room for 2 names and 3 candidates ranked c1,c2,c3; When reserved sequentially; Then c1,c2 funded, c3 = 0 with `SECTOR`; reversed order flips the loser.
* **T05** Given two unmapped holdings at 10% each and an unmapped candidate; Then pooled bucket 20% → 0 lots, `SECTOR_UNMAPPED` flag.
* **T06** Given themes=None; Then the value appears in a bucket (never dropped).
* **T07** Given E=1bn, heat 1.5%, three positions at 0.5% planned; When a 4th is sized; Then residual slot only (< one fifth of a full position), never a full position.
* **T08** Given rem heat 1.5m and loss/share 1,650; Then 900 shares, not 909/1,000; below one lot → 0 (A18).
* **T09** Given entry 100k, qty 1,000, price 120k, stop trailed to 110k; Then heat = 10m (not 5m, not 0); cost-basis risk is negative (display flag only).
* **T10** Given price below stop and state BLOCKED_LOCK, `L` = 24k; Then heat > q(M − L) ≥ 3m; with `L` unknown → UNKNOWN (never 0).
* **T11** Given a working buy of 1,000; Then it consumes heat; partial fill 400 → 600 pending + 400 held; cancelled → 0.
* **T12** Given a holding with no stop; Then `q_remaining_heat` = CANNOT_ASSESS; with proxy → number + `PROXY_USED`.
* **T13** (A16) Given equity unknown; Then heat and joint = CANNOT_ASSESS (None), not 0/∞.
* **T14** Given heat used 1.8% > cap; Then q = 0, status `HEAT_EXCEEDED`, no sale instruction.
* **T15** Given d = 3%; Then name cap binds (10% value, 0.3% risk each, five names fit in heat); d = 8% → heat binds (3 names, 62.5m each).
* **T16** Given P=30,000, S=28,500, c=150, budget 1m; Then 600 shares; budget < 100 shares → 0.
* **T17** Given a blocked lot and a working order; Then lot shock = `1−0.93^k` when it exceeds theme/market shock; pending counts at max fill with 2-session horizon.
* **T18** Given unknown themes; Then joint shock = max of the theme table.
* **T19** Given a lot bought today; Then it is in heat (stop model) and in joint stress with horizon 2, never excluded.
Margin tests (to implement with the account module; not in the script):
* **T20** Given a margin loan > 0 and no ratio-formula identity; Then label INCOMPLETE listing the field; ratio cells blank.
* **T21** Given strategy "no new borrowing" and debt balance unknown; Then banner `debt unknown`, never "debt-free"; E not computed from gross assets.
* **T22** Given gross assets 150m and debt 50m; Then caps use E = 100m (a 10% name cap = 10m, not 15m).
* **T23** Given the broker's margin list drops a held name (as in HOSE Q4/2026); Then its collateral weight = 0 until a fresh list is imported; label INCOMPLETE if list older than the as-of limit.
* **T24** Given statement older than one session while a loan exists; Then stale → INCOMPLETE.
* **T25** Given an advance-of-sale balance with margin loan 0; Then still debt, label not `NO_MARGIN_ATTESTED`.

---------------------------------------------------------------------------------------------------

## 6. What I would not accept / what I give up
Would NOT accept: (a) equal-split or normalised "learned" weights as the default theme-cap method on current evidence; (b) a heat figure that excludes blocked, unsettled or pending exposure, or clips a below-stop position to zero; (c) a "risk complete" label from regulatory minima (50/30) instead of the user's broker policy; (d) own-bucket handling of unmapped names; (e) any use of the margin policy numbers as repo constants.
Give up: full counting is conservative (gross deployed falls to 0.46–0.73 when candidates cluster) and I accept an explicit theme-room display and a user-editable theme list as the remedy; I accept learned weights as a later research option; I accept heat as stop-model only (the joint stress/lock-horizon carries the lock tail); I accept proxy-mode sizing for unknown stops if flagged, though I prefer CANNOT_ASSESS.

## 7. Open questions
1. Curated theme table: who owns it, and does the pilot start with ICB only (then full = primary and the 20% cap is a pure ICB cap)? (U)
2. Stress analyst: market/theme shock composition (max vs multiplicative) and whether the joint cap 3% is consistent with a 19.6% per-position scenario (gross ≤ 15%).
3. Exact current Circular 121/Decree 155 margin provisions and any 2026 replacement of Decision 87 (U; verify on official consolidation).
4. TCBS actual current Rtt thresholds (page returned 403) (U).
5. Whether heat should be computed per theme (Σ R_i within a theme) as a complement to exposure; not needed for the cap, I think optional.
6. The 98-name, 1-year test is small; repeat with curated tags before the cap default is frozen (A).

## 8. Sources (accessed 2026-11-13)
* english.luatvietnam.vn — Circular 120/2020/TT-BTC (Art. 2(10), Art. 9) — opened. D
* luatvietnam.vn — VBHN 44/VBHN-BTC 2025 consolidated Circular 120/2020 — opened; amendments 68/2024 (eff. 2 Nov 2024). D
* english.luatvietnam.vn — Circular 08/2026/TT-BTC (3 Feb 2026) — opened (partial). D
* english.luatvietnam.vn — Circular 18/2025/TT-BTC — opened (partial, 100,000 chars). D
* caselaw.vn — Decision 87/QD-UBCK (25 Jan 2017) margin regulations — opened. D
* mbs.com.vn/files/uploads/2025/09/CSDV-Margin_24.09.2025.pdf — MBS margin policy — opened via pdftotext. D
* hdsd.dnse.com.vn — "Ti le ky quy thuc te (Rtt)" — opened. D
* help.tcbs.com.vn/chinh-sach-margin/ — HTTP 403; content only via search summary. U
* doanhnhan.baophapluat.vn — HOSE 65 tickers excluded from margin Q4/2026 (6 Oct 2026) — opened. D
* incrediblecharts.com/trading/6_percent_rule.php — Elder 6% rule — opened. D (secondary)
* therighttrader.com, luxalgo.com, completetradersedge.com, eliteforextrading (portfolio heat definitions) — search results only. secondary
* Turtle limits — search results (fxopen, elitetrader forum). secondary, no primary rulebook opened.
* Internal: handoff §7.1, §11, §14, §20.3; R06 §4.7; R08; R09 §4.4, §4.7, §4.8; spec R10.
