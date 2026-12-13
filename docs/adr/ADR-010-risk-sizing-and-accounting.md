# ADR-010 — Keep the §11 `min` sizing shape with a verified algorithm; TWR unit-value accounting; disclose that default sizes are small

- **Status:** Proposed 2026-12-13 (Tech Lead synthesis of R10; reconciles R09). Awaiting owner acceptance of the product decisions below.
- **Related:** [R10](../../research/findings/R10_findings.md), [ADR-009](ADR-009-eod-execution-simulation.md), [synthesis](../synthesis/SYNTHESIS.md) C1, C12–C14.

## Context

Handoff §11 gives a `min(...)` of several limits but leaves the stress shock, heat and joint terms undefined. R10 filled 17 gaps with a reference algorithm (71 reference tests pass; a 27-test red team found 10 failures, all recorded as defects and fixed in design, not implemented). Calibration is **one market, about six years, two crashes, and the volatility floor was tuned in-sample on March 2020**.

## Decision

1. **Algorithm:** integer VND and shares; budgets floor, costs ceil; entry tick up, stop tick down; quantity floored to 100-share lots. Constraints: HELD_NAME, PLANNED, STRESS, CASH, NAME, THEME, LIQUIDITY, HEAT, JOINT. Outputs `ZERO`, `CANNOT_ASSESS` or `OK`; 1–99 shares is `ZERO_SUBLOT`.
2. **Stress shock per position:** `s = max(1 − (1 − band)³, 3 · σ_eff · √10)` with `σ_eff = max(σ20, 2 · σ20(VNINDEX))`; the flat −19.56% is an arithmetic floor, **not a quantile**. A gap allowance of 2.5% of price replaces slippage ticks in the planned-loss term (never also applied in the simulator ledger; one-ledger rule, ADR-009).
3. **Heat** is the loss to each live stop from the current mark; a blocked or below-stop lot is risked at stress from the mark; trailed stops stay in heat. **Joint stress is the additive sum**; correlation shown for information only. A stock counts fully in every theme it belongs to; unmapped names pool into one bucket flagged `SECTOR_UNMAPPED`.
4. **Unknowns:** any unknown or stale input gives `CANNOT_ASSESS`, never zero; a known zero decides. Equity staleness limit 3 sessions (R10's own assumption). `hypothetical(E_ref)` is never labelled as the user's size. Without account state only `INVALID_PLAN` and ratios are valid (A16).
5. **Accounting:** daily unit-value time-weighted return on `E_mid`; flows booked at the close after valuation; receivables count in equity but are not withdrawable (settled-cash cap); drawdown on the unit-value series (the peak is never moved by a flow). At 4% the multiplier halves per-trade budgets **and** the headroom for new risk in heat and joint; at 6% PAUSE, which is absorbing unless a review rule resets it.
6. **Disclosure (required wherever a size is shown):** at the default limits the maximum invested share is about joint cap ÷ stress shock, **6.8–15.3% of equity**; at VND 100m equity, **22% of liquid HOSE names size to ZERO** (all above about VND 50k) and 76% to fewer than 3 lots; at VND 500m, 0.8% ZERO. The report states the binding constraint.
7. **Margin:** a 10-field user-attested checklist labelled "user-attested, as of <date>"; no broker figure is assumed. A search-summary "100/85, VND 10bn, 89 days" for TCBS is **unverified and must not be used**.

## Consequences

- **R10 and R09 disagree** on first-floor statistics (mean −8.5% vs −1.7%) with undeclared baselines; reconcile before relying on the stress calibration. The liquidity term must also take the auction-capacity minimum (ADR-009).
- The 4%/6% rule is a **behavioural guardrail, not an edge**; it must not be claimed to improve return (R10: one proxy drawdown path).
- Reconciliation bands 0.5% / 5% for account snapshots.
- New tables: `theme_membership`, `account_snapshot`, `sizing_decision`.

## Decisions for the owner

Accept small default sizes or raise the joint-stress cap (R10: about 8–10% to reach 30% invested); what the gate measures when mostly cash (account TWR, exposure-adjusted, or sleeve return); re-entry after PAUSE (default: logged review, earliest 20 sessions); minimum equity for personalised sizing; who owns the theme table (ICB level 2 only in the pilot); your broker's margin policy.

Runner-up: the handoff-literal reading (flat −19.56% stress, planned-only multiplier); it invests about 15%. Choose it if the volatility floor proves unstable out of sample.
