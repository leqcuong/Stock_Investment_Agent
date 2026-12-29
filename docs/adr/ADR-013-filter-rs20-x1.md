# ADR-013 — Filter `RS20-X1`: RS20 ranking kept, risk exclusions added, the market gate only warns; `MF-v1` rejected

- **Status:** Decided 2026-12-29 by the rules the owner accepted on 2026-12-28, before any result existed. **Decisions 2 and 4 superseded the same day by [ADR-014](ADR-014-exclusions-only-noted.md): no exclusions, version `RS20-SMA20`** ([SPEC v6](../spec/SPEC-v6-multifactor-filter-and-backtest.md) §6.4, E1, E2). EXPERIMENTAL.
- **Supersedes:** [ADR-007](ADR-007-baseline-and-ml-methodology.md) decision 1 (the frozen baseline as the live rule: its ranking stays, exclusions are added). **Amends:** [ADR-008](ADR-008-financial-data-policy.md): statements now also exclude names from the candidates (loss, negative equity); they still do not rank.
- **Related:** [R06](../../research/findings/R06_findings.md), [ADR-009](ADR-009-eod-execution-simulation.md).

## Context

The owner asked for a filter that also uses the market, the sector and the statements, checked by a backtest. `MF-v1` scored technical, sector and financial factors with equal weights. It had to beat the RS20 rule on four criteria, with and without the market gate. Backtest 1 (2022-10-20 to 2026-12-28, statements for 388 of 398 names) gave, on HOSE after fees, tax and 25 bp slippage per side, over the development period (756 sessions to 2025-10-30):

| Rule | Excess per 10-session plan (95% range) | Mean net return | Largest fall |
|---|---|---|---|
| RS20 + SMA20 (old live rule) | +0.21% (-0.69% to +1.11%) | +0.92% | -19.1% |
| `MF-v1` | -0.74% (-1.31% to -0.17%) | -0.41% | -27.8% |
| `MF-v1` without the gate | -1.06% (-1.65% to -0.47%) | -0.39% | -37.5% |
| RS20 + exclusions + gate | +0.01% (-0.98% to +1.00%) | +0.31% | -21.8% |
| **RS20 + exclusions (now live)** | -0.18% (-0.94% to +0.57%) | +0.55% | -23.0% |

`MF-v1` failed all four criteria and was negative in all six segments. Leaving out any one group did not repair it.

## Decision

1. **`MF-v1` is not used.** Names stay ranked by RS20: percentile 90 or more, close above SMA20, at most 5 plans (E1).
2. **Five exclusions are added** (E1): `X1_LOSS`, `X2_NEG_EQUITY`, `X3_VOLATILE`, `X4_CEILING`, `X5_EXTENDED`. An excluded name shows under *Gần đạt* with the reason and gets no plan. Missing statements exclude nothing and are flagged.
3. **The market gate only warns** (E2). It reduced the largest fall (-21.8% against -23.0%) but also the mean net return (+0.31% against +0.55%), and it had to be no worse on both. This agrees with R06, which advised against blocking entries on an untested threshold. Plans made in a `WEAKER` or `UNKNOWN` market carry a warning.
4. **The version is `RS20-X1`**, stored with every run, plan and backtest. `MF-v1` and the gated variants stay in the backtest so that new sessions keep testing them.
5. **No machine-learning model is used** (backtest 2, spec F20.4). The registered rule chose `ridge-0.1`; with the same exclusions its picks had an excess of -0.85% (-1.42% to -0.27%), against -0.18% for the live rule, and failed all four criteria. Its daily Rank IC was +0.032 against -0.010, but the difference (+0.043, -0.003 to +0.088) does not exclude zero. The daily prediction path was therefore not written. The LightGBM models had a higher Rank IC (up to 0.046) but were not clearly better than ridge (difference +0.017, -0.013 to +0.047), so the rule fixed beforehand kept ridge; judging them now would be choosing after seeing.
6. A session on which a whole exchange did not trade is not a missing session for its stocks (HNX, 24 and 25/12/2026).

## Consequences

- **The exclusions are a risk choice, not an improvement shown by data.** With them the excess was 0.34 points per plan lower than without in the development period (95% range -0.83 to +0.15) and 0.17 lower in the seen period (-0.75 to +0.40): not significant, but not in their favour, and the largest fall was not smaller. The owner accepted them before this was known and may want to review that. Turning them off means setting `exclude=()` in `LIVE` and giving the method a new name.
- **No rule here is shown to make money.** The old rule's range contains 0 in the development period, and in the seen period (2025-10-31 to 2026-11-05) RS20 lost to the average eligible name: -2.06% (-3.44% to -0.67%), and -2.28% with the exclusions.
- **The live rule starts with the status `SUY GIẢM`** (backtest 3): over the last 126 finished sessions its excess was -2.06% (-3.64% to -0.48%). The Board, the digest, the plan list and the phone message say so. The tool keeps making plans; whether to act on them is the owner's decision.
- Choosing which exclusions to keep from these same figures would be fitting the past. A change needs sessions after 2026-11-06.
- Known biases: restated statements with an estimated publication date, today's sectors and exchanges, adjusted prices, placeholder fees.
