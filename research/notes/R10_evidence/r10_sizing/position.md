# R10 sizing algorithm engineer: position (RQ1, A16, A18)

Date 2026-11-13. Folder: `scratchpad\r10_sizing\`. Labels: **O** observed (script in folder), **D** documented (source), **I** inferred, **A** assumption, **U** unknown.
Files: `sizing_ref.py` (reference implementation), `test_sizing_ref.py` (64 pytest cases, all pass; `test_results.txt`), `stop_gap_study.py` + `stop_gap_results.json` (data study), `grid_interaction.py` + `grid_interaction_out.txt` (equity-grid interaction).

## 1. Verdict on the handoff section 11 formula

The `min(...)` structure is sound: every term is a monotone upper bound, so any term that is a known zero decides the result even when other terms are unknown. It is **not complete as written**. Gaps, with the fix built into the reference algorithm:

| # | Gap in handoff 11 | Consequence | Fix in `sizing_ref.py` |
| --- | --- | --- | --- |
| G1 | `q_remaining_heat` and `q_remaining_joint_stress` are never defined | Two implementers get different numbers | Heat = sum over existing positions and pending buys of the loss to the stop from the **current mark** (incl. sale fee and tax at the stop exit); joint = sum of stress loss from the current mark. `q_heat` solves the same planned-loss function as `q_planned` against the remaining heat; `q_joint` solves the stress function against the remaining joint budget. |
| G2 | Pending/unfilled orders | A buy placed at the broker but not filled is invisible to cash, name, sector, heat, joint | `Account.pending` (user-reported broker orders) enters cash (qty x limit + fee), name and theme value, heat (planned loss) and joint (stress). `pending=()` means declared none; `None` means unknown. A saved plan is not a reservation (handoff 11); `reserve_all()` appends each funded plan as a pending buy for the next candidate (A24). |
| G3 | Held name: `q_name` is silent | `q_name` alone would allow an add-on to a held name, contradicting "one position per name" (R09) | A separate `HELD_NAME` constraint: q = 0 when the name is held or has a pending buy (`ZERO_EXHAUSTED:HELD_NAME`). `q_name` keeps computing headroom (existing value at the mark, odd lots included, plus pending) for display, and is the cap if the user later allows add-ons. |
| G4 | Odd lots | Imported 237-share holding; `floor_to_lot` applied to the *new* quantity only is fine, but exposure must use the real quantity | Exposure, heat and joint use actual quantities (odd lots included). New entries floor to 100. Odd-lot sale is a limit-order-only exit (R03/R09 `FILLED_EXCEPT_ODD`), so an odd-lot remainder is risk that may not be exitable at the stop: the algorithm does not credit it with stop protection beyond `sellable_qty`. |
| G5 | Costs `c` as a per-share constant | A min fee makes cost per share fall with size; tax is 0.1% of the **sale** value at the stop exit, not of the entry | Costs are functions of the quantity: `loss(q) = q(P_fill - S_exit) + buy_fee(q*P_fill) + sale_fee(q*S_exit) + tax(q*S_exit)`, all in integer VND with `ceil`, solved by binary search for the largest q (monotone). Brute-force oracle test with min fees 0 / 100k / 1m. |
| G6 | Tick-rounded entry and stop | Stop 95,010 is not a valid price; the sell order fills below the tick-rounded stop | Entry rounded **up** to the raw tick grid (HOSE <10k:10, 10k-49,950:50, >=50k:100; **D** R03 S8, broker), stop rounded **down**, then `entry_slip_ticks` and `stop_slip_ticks` adverse ticks (**A**, default 1 each). Slippage lives only in the price (R09 R-COST-1), never again as a flat deduction. |
| G7 | Gap risk: a stop is not an exit price | Planned 0.5% understates realised loss | See section 2 (O): realised/planned loss multiple. The stress term, not the stop, is the backstop. The stop slippage allowance is an explicit parameter, not a hidden constant. |
| G8 | **Settlement window (new)**: a lot bought at T cannot be sold until T+2 close / T+3 open, so the stop cannot fire for about 2 sessions | The stop-based planned loss is wrong for the first sessions; an existing unsettled position is protected only by the stress scenario | `Position.sellable_qty`: the unsellable part is risked at **stress**, not at the stop, in heat (`unsellable_uses_stress`, default True, **A** my proposal; set False for the handoff's literal reading). A position whose mark is at or below its stop (exit triggered, blocked, or pending) is also risked at stress. |
| G9 | `q_stress` definition missing | The handoff example (20.3) uses a flat 20% plus costs from entry | Stress price = entry fill x (1 - shock), `shock = 1 - (1-band)^3` per exchange (HOSE 19.5643%, HNX 27.1%), **tick-rounded down**, plus the same fee/tax functions; measured from the entry fill, not the reference close. The shock is a plan input; R10-stress owns the scenario table. The example 20.3 is reproduced exactly (600 / 300 shares). |
| G10 | `q_liquidity` definition | Matched vs total turnover unknown (handoff: do not claim matched) | `min( floor(0.1% x median20 volume),  floor(0.1% x median20 turnover / P_fill) )`. The share cap is price-free and valid on adjusted data. `turnover_kind` in {MATCHED, TOTAL, UNKNOWN}; TOTAL yields a number but completeness **PROVISIONAL** with reason `LIQ_BASIS_NOT_MATCHED_TURNOVER`; no turnover at all is UNKNOWN. A new-entry gate only (existing holdings are never made unknown by it). |
| G11 | `q_cash` with unsettled sale proceeds and committed cash | Counting a T+3 sale as spendable cash today, or ignoring other pending buys | `cash = settled + sum(unsettled amounts whose usable session <= the buy session) - committed pending buys (incl. fee)`. Unsettled proceeds with unknown timing are excluded and flagged (`UNSETTLED_EXCLUDED`, PROVISIONAL). Required cash is `q*P_fill + buy_fee`, also solved exactly. Debt must be known (0 or an amount): `DEBT_UNKNOWN` blocks completeness (A16, handoff 11). |
| G12 | Lot floor / minimum viable order (A18) | Rounding up an order to one lot silently breaks every cap | Each constraint is first solved share-exactly, then floored to 100 with integer arithmetic. If a constraint has 1..99 shares the result is `ZERO` with `ZERO_SUBLOT:<constraint>`; if none fit it is `ZERO_EXHAUSTED:<constraint>`. Never round up. |
| G13 | `P > S` | If the stop is at or above the entry, loss per share is only costs and `q_planned` explodes | Hard validation on the user's values first: `stop >= entry_ref` is `INVALID_PLAN` (`STOP_NOT_BELOW_ENTRY`, q = 0), independent of account state. After tick rounding and slippage a stop only one tick below the entry is allowed (risk per share 200 in the test) and is then bounded by `q_stress`. |
| G14 | ATR stops | Distance varies by name | See section 2: stop % p10/p50/p90 of 2xATR14 = 3.7 / 6.0 / 9.85 % (O). With the default 1% stress budget, `q_stress` binds before `q_planned` unless the stop is wider than about 10% (I), so `q_planned` is nearly redundant for ATR stops. |
| G15 | Adjusted vs raw price (R09 4.5) | Adjusted price 0.31 x raw gives about 3x too many shares | `price_basis` must be `RAW` or `RAW_ESTIMATED`; `ADJ_PROXY`/`RAW_UNRESOLVED` makes every VND constraint UNKNOWN. Ratios (stop distance %, ATR %) and the price-free share cap remain valid. |
| G16 | Drawdown multiplier | Handoff halves risk at 4% and pauses at 6% but the formula has no slot | `dd_multiplier` in {1, 1/2, 0, unknown} multiplies the planned budget only (`q_planned`); 0 = `ZERO` with `PLANNED` binding; unknown = CANNOT_ASSESS. Open: whether the stress budget should also halve (**U**, moderator). |
| G17 | Equity definition | Which equity | `equity` = E_mid net of debt (R09). A declared 0 or negative equity is a real value and gives `ZERO`; only `None` is unknown. |

## 2. Observed: stop slippage and settlement window (script `stop_gap_study.py`)

Method (O): 120 most liquid current-HOSE names (adjusted-turnover proxy; ratios only, so adjusted prices are fine), every signal day 2022-09-01 to 2026-09-30, entry at next open `P`, stop `S = P(1-x)` for x = 3/5/7% and `2xATR14(Wilder)/close`, the lot is sellable only from session e+3 (the T+3 open primary of R09), first trigger within 20 sessions, `fill = open` if the open is at or below the stop, else `S`. n = 115,660 entries per stop type. Caveats: current-exchange universe (survivorship), overlapping entries, no tick modelling.

| Stop | P(trigger in 20) | Realised/planned loss multiple R, all triggers: mean / p90 / p99 | R after the first sellable open only: mean / p99 | Gap-through share of those later triggers | Stop touched in first 3 sessions (not sellable) |
| --- | --- | --- | --- | --- | --- |
| 3% | 67.5% | 1.29 / 1.97 / 4.93 | 1.04 / 2.21 | 9.0% | 35.5% |
| 5% | 53.6% | 1.13 / 1.43 / 3.21 | 1.03 / 1.85 | 9.9% | 17.7% |
| 7% | 41.6% | 1.09 / 1.26 / 2.46 | 1.03 / 1.73 | 11.8% | 9.0% |
| 2xATR | 47.9% | 1.07 / 1.18 / 2.22 | 1.03 / 1.72 | 10.9% | 9.7% |

Reading: the gap-through shares after the first sellable open (9.0 / 9.9 / 11.8%) are close to R09's 7.7 / 10.2 / 14.2% (different window definitions). The new fact is the **settlement window**: for a 3% stop, 35% of entries touch the stop while the lot cannot yet be sold, and the mean realised loss is 1.29 times planned (p99 4.9). The more a stop is tight, the more the planned loss is an optimistic fiction; the planned-risk number is only meaningful for stops wide enough that the first 2-3 sessions rarely breach them. Show R quantiles next to every plan (I).

## 3. Unknown-input handling per input

State vocabulary: KNOWN, UNKNOWN, STALE (older than a config limit: **A** account 3 days, entry price 1 session, existing marks 5 sessions per R09 R-STA-3), NOT_APPLICABLE (the user disabled the control, e.g. sector cap None).

| Input | Unknown or stale result | Still valid without it |
| --- | --- | --- |
| Equity E (`None`; 0 and negative are real) | All account constraints UNKNOWN: `CANNOT_ASSESS`, `q_allowed = None`; never 0 | stop distance %, ATR %, risk per share (needs raw price), liquidity cap, hypothetical size at a reference equity |
| Debt (`None` vs 0) | `DEBT_UNKNOWN`: `CANNOT_ASSESS`, completeness UNAVAILABLE | same as above |
| Settled cash, unsettled proceeds, pending orders | `q_cash` UNKNOWN (CANNOT_ASSESS); unsettled with unknown timing is excluded and PROVISIONAL | `q_planned`, `q_stress`, etc. (shown as partial diagnostics, not as a size) |
| Positions list (`None` = not imported; `()` = declared empty) | `HELD_NAME`, name, sector, heat, joint UNKNOWN | planned/stress/liquidity |
| Position mark missing or stale | exposure, heat, joint UNKNOWN (`STALE_MARK`) | planned/stress for the new plan |
| Position stop missing | heat UNKNOWN (default) or stress substituted (`heat_missing_stop="STRESS"`, an explicit option) | joint |
| Theme map missing (plan or position) | sector UNKNOWN (`THEME_MAP_MISSING`) | everything else |
| Drawdown multiplier | `q_planned` UNKNOWN | stress and others |
| Entry price missing/stale/not raw | all VND constraints UNKNOWN (`PRICE_BASIS_NOT_RAW`, `PRICE_STALE`); the ratio outputs stay | stop distance %, price-free share cap |
| Stop missing | every VND constraint UNKNOWN (`NO_STOP`), not zero and not approved (the implementation requires a stop for any size) | liquidity cap |
| Turnover/volume | liquidity UNKNOWN; TOTAL-only = PROVISIONAL | all others |
| Shock | defaults from the exchange band (HOSE/HNX/UPCoM); the plan may override it | n/a |

Combination rule (verified by the fuzz test and mutation checks): (1) any KNOWN constraint with `q_lot = 0` gives `ZERO`, even if others are unknown, because `min` is monotone (completeness UNAVAILABLE if anything is unknown; `ZERO_DECIDED_DESPITE_UNKNOWN`). (2) Otherwise any UNKNOWN/STALE gives `CANNOT_ASSESS` and `q_allowed = None`; the minimum of the known constraints is returned only as `known_upper_bound`, labelled DIAGNOSTIC_NOT_A_SIZE, which the UI should not show by default. (3) Otherwise `OK` with `q_allowed = min` and the list of binding constraints; completeness COMPLETE or PROVISIONAL. (4) The user's reference equity gives `hypothetical()` with completeness HYPOTHETICAL: empty book, all cash, no debt, never labelled as the user's size. A16 is therefore met: discovery works, personalised sizing and risk completeness say "unavailable".

## 4. Literature (short; access date 2026-11-13; results come from web search abstracts and snippets, full texts not opened unless noted)

- **Fixed fractional / Kelly.** Kelly, J. L. (1956), "A New Interpretation of Information Rate", Bell System Technical Journal 35(4), 917-926 (**D**, citation confirmed through several reference lists; paper not opened). Thorp, "The Kelly Criterion in Blackjack, Sports Betting, and the Stock Market", Handbook of Asset and Liability Management (year differs between lists, 2006/2008/2011: check before citing; **D** existence, **U** year). MacLean, Thorp, Ziemba (2010), Quantitative Finance 10(7):681-687, "Long-term capital growth: the good and bad properties of the Kelly and fractional Kelly capital growth criteria" (https://ideas.repec.org/h/wsi/wschap/9789811285530_0015.html, abstract level): full Kelly is risky in the short term and sensitive to estimation error, which is the argument for fractional Kelly (**D** via secondary summaries). Baker and McHale (2013), Decision Analysis 10(3):189-199 (https://pubsonline.informs.org/doi/10.1287/deca.2013.0271, abstract level): Kelly treats estimated probabilities as exact; shrinking the bet improves results under parameter uncertainty (**D**).
- **Why Kelly stays out of Phase 1 (I, consistent with the handoff).** Kelly needs a win probability and payoff; here both are model outputs the project has not yet shown to be calibrated (R08/R09 are still building that evidence), stop slippage is unbounded (section 2: p99 R of 2.2 to 4.9), and settlement locks the lot for 2-3 sessions. Estimation error is the documented reason to shrink; with no calibration evidence the shrink factor is unknown (U). Fixed fractional (risk a fixed % of equity per trade, Vince/Tharp style) needs no probability. Vince (1990, 1992) and Tharp ("Trade Your Way to Financial Freedom") are cited from memory and **not opened**.
- **ATR stops.** Wilder, "New Concepts in Technical Trading Systems" (1978) defines ATR; cited from memory, not opened. ATR-based stops scale distance to volatility, so q_planned shrinks for volatile names; section 2 shows the realised/planned multiple is ordinary (1.07 mean) for ATR stops, not a protection against gaps.
- **Stop-loss evidence is mixed.** Kaminski and Lo (2014), Journal of Financial Markets 18(1):234-254, https://dspace.mit.edu/bitstream/handle/1721.1/114876/Lo_When%20Do%20Stop-Loss.pdf: under a random walk simple stop rules lower expected return; with momentum they can add value (**D**, abstract level). Han, Zhou, Zhu (2016), "Taming Momentum Crashes: A Simple Stop-Loss Strategy", https://www.cicfconf.org/sites/default/files/paper_811.pdf: a 10% stop cut momentum's worst monthly loss (equal-weighted from -49.79% to -11.36%) on US data 1926-2013 (**D**, from the search summary). Neither is Vietnam evidence; treat the stop as a risk-definition device, not an edge (I).

## 5. Verified algorithm (pseudo-code; implemented in `sizing_ref.py`)

```text
INPUT  plan(sym, exchange, entry_ref RAW, stop RAW, price_basis, price_age, themes, exec_session, shock)
       mkt(median20_turnover RAW, turnover_kind, median20_volume RAW)
       acct(equity net E_mid, age, settled_cash, unsettled[(usable_session|None, amt)], debt, positions[], pending[], dd_multiplier)
       cfg  (all rates exact Fractions; lot=100; fees, tax, min fees, slip ticks; caps)  -- editable research defaults
ROUNDING budgets: floor(rate*E) ; costs: ceil ; entry: tick UP ; stop and stress price: tick DOWN ; quantity: floor to lot (integer)

0  if stop >= entry_ref                         -> INVALID_PLAN (STOP_NOT_BELOW_ENTRY), q=0       [any basis, no account needed]
1  outputs always valid: stop_dist_ratio = (entry-stop)/entry
2  if basis not RAW/RAW_ESTIMATED or price stale or stop missing:  every VND constraint = UNKNOWN/STALE with its code
   else P_fill = tick_up(entry)+entry_slip_ticks ; S_exit = tick_down(stop)-stop_slip_ticks ; S_str = tick_down(P_fill*(1-shock))
       loss_plan(q) = q(P_fill-S_exit) + buy_fee(q P_fill) + sale_fee(q S_exit) + tax(q S_exit)
       loss_str(q)  = q(P_fill-S_str)  + buy_fee(q P_fill) + sale_fee(q S_str)  + tax(q S_str)
       cash_need(q) = q P_fill + buy_fee(q P_fill)
3  gate: equity None -> UNKNOWN; age > max -> STALE; debt None -> UNKNOWN ; (equity <= 0 is a real value -> zero budgets)
4  constraints (each KNOWN q shares, or UNKNOWN/STALE with code, or NOT_APPLICABLE):
   HELD_NAME : 0 if sym held or pending buy exists; UNKNOWN if holdings not imported
   PLANNED   : max q: loss_plan(q) <= floor(r_trade * dd_multiplier * E)      (dd None -> UNKNOWN; 0 -> DRAWDOWN_PAUSE)
   STRESS    : max q: loss_str(q)  <= floor(r_stress * E)
   CASH      : avail = settled + sum(unsettled usable by exec_session) - sum(pending q*limit+fee); max q: cash_need(q) <= avail
   NAME      : (floor(name_cap*E) - value_held_or_pending_in_name) // P_fill            [marks, odd lots included]
   SECTOR    : min over the plan's themes of (floor(sector_cap*E) - full exposure in that theme) // P_fill   [full count per theme]
   LIQUIDITY : min( floor(part*median20_volume), floor(part*median20_turnover / P_fill) ); basis TOTAL -> PROVISIONAL
   HEAT      : heat_used = sum over positions: sellable part qty_s*(mark-S_exit_i)+sale costs, unsellable part and exit-triggered
               or mark<=stop positions at stress from the mark ; pending buys at loss_plan ; missing stop -> UNKNOWN (or stress option)
               max q: loss_plan(q) <= floor(heat_cap*E) - heat_used
   JOINT     : joint_used = sum over positions and pending of stress loss from the mark ; max q: loss_str(q) <= floor(joint_cap*E) - joint_used
5  q_i_lot = floor_to_lot(q_i_shares, 100)  (integer; never up)
6  any KNOWN with q_lot = 0          -> ZERO ; reasons ZERO_SUBLOT:<C> (1..99 shares fit) or ZERO_EXHAUSTED:<C>
   elif any UNKNOWN/STALE            -> CANNOT_ASSESS, q_allowed = None
   else                              -> OK, q_allowed = min q_lot, binding = argmin set, completeness COMPLETE | PROVISIONAL
7  hypothetical(E_ref): same with an empty, debt-free all-cash book; completeness HYPOTHETICAL
```
Reason codes: `ZERO_SUBLOT:*`, `ZERO_EXHAUSTED:*`, `ZERO_DECIDED_DESPITE_UNKNOWN`, `STOP_NOT_BELOW_ENTRY`, `EQUITY_UNKNOWN`, `DEBT_UNKNOWN`, `ACCOUNT_STALE`, `HOLDINGS_NOT_IMPORTED`, `CASH_STATE_UNKNOWN`, `DRAWDOWN_STATE_UNKNOWN`, `DRAWDOWN_PAUSE`, `PRICE_BASIS_NOT_RAW`, `PRICE_STALE`, `NO_STOP`, `STALE_MARK`, `POSITION_STOP_UNKNOWN`, `THEME_MAP_MISSING`, `NO_TURNOVER`, `LIQ_BASIS_NOT_MATCHED_TURNOVER`, `UNSETTLED_EXCLUDED`. Note: in the code the CANNOT_ASSESS reasons are printed as `STATE:CONSTRAINT:code`.

## 6. Tests (`test_sizing_ref.py`, 64 collected cases, 64 pass; run `python -m pytest -q` in the folder)

Covered: A16 (missing equity, no account, each missing account field, declared 0, declared-empty vs not-imported, known zero decides despite unknown); A18 (51 shares fit at E=100m, zero, `ZERO_SUBLOT`; floor-lot epsilon bug demonstrated; fuzz: never above any constraint); each binding constraint (stress, planned, name, sector with odd lot and overlapping theme, cash, heat, liquidity, joint, held name, drawdown pause); equity grid 100m / 500m / 2bn (binding table and hypothetical); cost gaps (brute-force oracle with min fees; min fee shrinks size; tax at stop exit; stop slip; tick rounding; handoff 20.3 reproduced; A17 net 29,970,000); pending orders (same name counts as held; other name reserves cash and sector); unsettled proceeds by session; zero results; stale inputs (price, mark, account); adjusted-price trap; total turnover provisional; unsellable lot and exit-triggered position at stress; missing stop; sequential reservation (A24: 1000/1000/1000/0, fourth `ZERO_SUBLOT:JOINT`). Mutation checks (rounding up the lot: 16 tests fail; zero sale cost: 4; no unsellable stress: 1; removing the zero rule: 1) show the tests are not vacuous.

## 7. Reuse and critique of R09 `risk_sim.py` (what I changed and why)

| R09 item | Problem | Change |
| --- | --- | --- |
| `floor_lot`: `floor(x/L + 1e-12)` | epsilon rounds 2.9999999999995 lots up to 3 (reproduced in `test_floor_to_lot_never_rounds_up_and_old_epsilon_did`) | integer `//` on integer shares; Fractions for rates; no float anywhere |
| `sale_net`: subtracts `slip` after a price that already carries slippage | double count (R09 R-COST-1) | `Costs.sell_cost` = fee + tax only; slippage only in ticks of the fill price |
| `reserve()` `cost_sh` per-share constant, `P*(fee+slip)+S*(fee+tax+slip)` | double-counts slip; no min fee; not tick-rounded; sells at S exactly | quantity-dependent cost functions, tick-rounded entry/stop, binary search |
| `RISK_STRESS = r*E/(P*shock)` | no costs, no tick rounding, one scalar shock | per-exchange chain shock, tick-down stress price, same costs, exact |
| `CASH = cash/(P(1+fee+slip))` | slip taken from cash again; no unsettled proceeds, no pending commitments | cash need `q P_fill + fee`; unsettled by usable session; pending buys committed |
| `NAME` allows adding to a held name | contradicts one-position-per-name | `HELD_NAME` constraint |
| no unknown handling | `E=None` crashes or becomes 0; `S >= P` gives negative loss | tri-state constraints, INVALID_PLAN, CANNOT_ASSESS |
| `heat_used += q*loss` at fill, never re-marked | heat should come from current marks and the settlement window | heat/joint recomputed from positions at review time |
| `bind` code | tie ties arbitrary | `binding` returns all ties; `ZERO_SUBLOT`/`ZERO_EXHAUSTED` kept from R09's `_SUBLOT` idea |
Kept: sequential first-fit reservation (as `reserve_all`), the binding-code idea, unit TWR is untouched (R10 accounting role).

## 8. Interaction of the 0.1% cap, 10% name cap, 0.5% budget and 1% stress budget (`grid_interaction_out.txt`, reference implementation, default tariff, entry VND 50,000, no other positions)

- **O/I: the 10% name cap never binds first** under the 3-session chain scenario. The stress budget limits the position to `1% / (19.56% + costs)` = about 4.9-5.1% of equity; the name cap is 10%. It binds only if the stress scenario is milder than 10%.
- **O/I: `q_planned` binds only for stops wider than about 10%** (planned 0.5% / stop vs stress 1% / 19.6%); at 3-7% stops the stress term is half to one third of the planned size. For the ATR stop (p90 9.85%) about 90% of names are stress-bound.
- **O: the cap and the VND 100m boundary.** With the gate-level cap (VND 10m per order at a VND 10bn median turnover) liquidity first binds at equity of about VND 105-110m; with a median cap of VND 40m it binds only from about VND 705-750m. R09's "cap binds above about 100m" is correct only at the gate level, and the stress term is already the binding term from 0 up to those levels.
- **O: below about VND 101m equity no 100-share lot of a VND 50,000 stock fits**: stress 99 shares at E = 100m (`ZERO_SUBLOT:STRESS`). A lot of price `P` needs equity of about `100 P / 5.1%`; for VND 100,000 that is about VND 196m. At E = 100m the user will see zero for most mid-priced names: this is A18, not an error.
- **I (new): total invested exposure at the defaults is capped near 15% of equity**: joint stress 3% / 19.56% = 15.3%, and heat 1.5% with 0.5% per trade gives about three full positions. R09's utilisation discussion (30% exposure) assumed a looser cap. Whether that is intended is a question for the user (the defaults are not mine to choose), but the report must show it.

What the report must show so the user is not misled (I): (1) the **binding constraint and the one-lot value** ("a 100-share lot costs VND X = Y% of your equity; the smallest permitted order is Z"); (2) the sequence of capacities in shares for every constraint, not only the minimum, so a zero is explained by `ZERO_SUBLOT` vs exhausted; (3) a column "max invested under these limits = 15.3% of equity" so low utilisation is visible; (4) realised/planned loss quantiles next to each planned risk (section 2) and a label that a stop is not an exit price, and that the first 2-3 sessions are unprotected; (5) COMPLETE / PROVISIONAL / UNAVAILABLE / HYPOTHETICAL badge; (6) equity grid 100m / 500m / 2bn only as HYPOTHETICAL columns; (7) the liquidity basis (matched or total) and the price basis (raw or adjusted proxy).

## 9. What I would not accept, what I give up, open questions

Would not accept: a missing or stale input shown as a number or as 0; a partial minimum shown as a personal size; `q_planned` from a per-share constant `c`; a stop treated as the exit price for heat while the lot is unsettled; add-ons to a held name via `q_name`; any rounding up; adjusted price in a VND or lot calculation; Kelly in Phase 1.
Give up: the settlement-window rule (G8) and the default `unsellable_uses_stress=True` are my proposal and conservative, and the moderator may switch to the literal handoff (flag False); the stop-slip default of 1 tick and the account-age limits are assumptions; `heat_missing_stop` default UNKNOWN is stricter than a stress substitute; I do not choose the user's limits.
Open (U): the real broker tariff and its minimum fee (placeholders 0.15% each way, min fee 0); whether the stress budget scales with the drawdown multiplier; whether the sale tax is 0.1% under the rules in force (handoff, to confirm); whether the vendor `volume` is matched-only; the stress shock choice and sector/theme overlap method (other roles); the stop study covers current names only (survivorship) and daily bars, so intraday stop touches are not modelled.
