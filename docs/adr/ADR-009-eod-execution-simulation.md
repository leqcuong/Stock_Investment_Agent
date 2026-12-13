# ADR-009 — End-of-day policy simulator: next-ATO entry, OPEN-only exits, HOSE headline

- **Status:** Proposed 2026-12-13 (Tech Lead synthesis of R09; reconciles R06, R08, R10). Awaiting owner acceptance of the defaults in §Decisions for the owner.
- **Related:** [R09](../../research/findings/R09_findings.md), [ADR-002](ADR-002-build-simulator-splitter-registry.md), [ADR-006](ADR-006-market-reference-tables.md), [ADR-007](ADR-007-baseline-and-ml-methodology.md), [ADR-010](ADR-010-risk-sizing-and-accounting.md), [synthesis](../synthesis/SYNTHESIS.md) C1–C4, C9, C12.

## Context

The simulator (ADR-002) must fill on daily bars without pretending to know intraday order flow. R09 calibrated rules on the 2023-09+ one-minute era (a calm sample) and found that a touch is not a fill, same-bar stop/target ordering agrees with one-minute truth only 61.6% of the time, 12.6% of ceiling closes are hard locks, and 47.7% / 54.7% of locked closes gap more than 2% at the next open.

## Decision

1. **Signals are formed at the close; entries fill at the next session's ATO on HOSE only**, inside a saved plan interval. Open above the interval: `SKIP_GAP_UP` (no chase). Open below it: `SKIP_GAP_DOWN`, flagged as invalidation.
2. **Exits are evaluated on the close and executed at the earliest eligible OPEN** (the T+3 open in both settlement regimes on a daily bar); a gap through a stop fills at the open, one tick adverse. The time exit writes a label only; the lot stays open until the exit executes. The time exit is the open of session **t+11** (R09's e+10 wording must be fixed).
3. **A locked, missing or indeterminate bar gives no fill** and a pending state that carries the gap loss. No queue modelling.
4. **Raw prices** (adjusted ÷ F_after(t), ADR-003) drive tick, lot, band and cap checks; the lock test is a single adverse-side test with a one-raw-tick tolerance. Unresolved venue uses a 7% band.
5. **Capacity:** order ≤ 0.1% of median-20 raw turnover and, at the auction, ≤ 0.25 × median-20 first-bar turnover ÷ price; competing buys follow a fixed priority key (R-CAP-5); research runs use an equity grid {VND 100m, 500m, 2bn} and report the binding constraint.
6. **One cost ledger:** slippage and impact only in the fill price (half-spread one tick plus impact; assumptions k = 1, Y = 1), fee and tax only in the ledger; era-versioned fees (40% of entries precede 2023, where commission is unknown).
7. **Venues:** HOSE is the headline; HNX has no ATO and uses a labelled VWAP proxy `(H+L+C)/3 + 1 tick` under the same participation test; **UPCoM is excluded and counted** (A28).
8. **Delisting mark:** equity at 50% of the last print for policy accounting (an assumption; no Vietnamese evidence). Labels (ADR-007) null unresolved delistings and report the cohort.
9. **Risk marks:** `E_mid` drives gates and TWR; `E_low` is a separate stress column.
10. Same-bar stop vs target: stop-first with `AMBIGUOUS` flagged and a range reported; only for resting-order sensitivities.

## Reconciliations with other tracks

- **R06:** the baseline's one-sided entry cap becomes the top of the plan interval; entry-day corporate actions re-base on the exchange reference instead of cancelling (needs owner acknowledgement because the baseline is "frozen"). Baseline exit stays time-only; policy exits are a separate layer and never blended into the baseline metric.
- **R10:** its liquidity term must take the minimum with the auction-capacity bound (R10 omits it today); its correction of R09's participation claim stands: the cap binds from about VND 705–750m at a median cap of 40m, stress first.
- **Cost level:** R08's 10 bps per side applies to the label only; policy value uses this ledger (about 20 bps per side or more).

## Decisions for the owner (defaults proposed)

Stop semantics (EOD evaluation vs resting broker stops; default EOD); one position per name; delisting mark 50%; `E_mid` vs `E_low`; HOSE headline. The **corporate-action events crawl** (about 500 calls, about 1.5 h at 10 s) and the pre-2023 commission you paid.

## Consequences and unknowns

- Not built. A10–A14, A17, A18, A24 are specified as given/when/then scenarios (R09 §6).
- Unknown: the primary text of VSD Decisions 109/110, the KRX priority rule and effective date, sale tax and dividend tax, whether `volume` is matched or total, vendor re-adjustment timing, cash-release lag. No Vietnamese spread estimate exists, so k, Y, z, the auction share and the 50% mark are assumptions.
- Runner-up: a resting-order model with intraday data (needs a tested streaming feed; out of Phase 1).
