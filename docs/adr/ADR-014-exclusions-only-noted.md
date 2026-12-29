# ADR-014 — The risk rules only leave a note; the live filter is `RS20-SMA20`

- **Status:** Decided by the owner on 2026-12-29. EXPERIMENTAL.
- **Supersedes:** [ADR-013](ADR-013-filter-rs20-x1.md) decisions 2 and 4 (five exclusions, version `RS20-X1`). Its other decisions stay. The part of ADR-013 that amended [ADR-008](ADR-008-financial-data-policy.md) lapses: statements no longer drop a name.

## Context

ADR-013 added five exclusions by a rule fixed before any result. The backtest then did not support them: 0.34 points less excess per plan than without them in the development period (95% range -0.83 to +0.15), 0.17 less in the seen period (-0.75 to +0.40), and no smaller largest fall. The owner was asked whether to keep them and said no.

## Decision

1. **No risk rule drops a name.** Candidates are the ranked names with an RS20 percentile of 90 or more and a close above SMA20; at most 5 plans, highest RS20 first. This is the rule that was live before spec v6.
2. **The facts stay visible.** A loss, negative equity, ATR14 above 12% or a close more than 4 x ATR14 above SMA20 is a risk comment on the Board (`R10`) and a "reason not to act" in the plan; a close at the ceiling already had its own. Criterion C8 is gone: the checklist is C1-C7 again.
3. **The version is `RS20-SMA20`**, backtest variant `rs20`. The variants with exclusions stay available with `backtest run --ablation`.

## Consequences

- This is not a repair of the filter. The switch follows the owner's choice of the simpler rule, and the difference between the two is within chance.
- **The status is still `SUY GIẢM`** (backtest 4, signals 2026-06-15 to 2026-12-11), now for both reasons: the excess is -2.01% per plan (-3.66% to -0.36%), and the fall of -30.5% is past the alarm level of -28.7% (1.5 times the worst of the development period, -19.1%).
- Changing the window, the limits or the rule until the status looks better would hide the warning, not remove its cause.
