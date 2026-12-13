# ADR-007 — Frozen RS20 baseline; R08 label, purged walk-forward and sealed holdout; ML stays EXPERIMENTAL

- **Status:** Proposed 2026-12-13 (Tech Lead synthesis of R06 and R08, with R04 Addendum C as a feasibility look). Awaiting owner acceptance. **The promotion rubric is DRAFT and needs governance decisions (below) before any holdout access.**
- **Related:** [R06](../../research/findings/R06_findings.md), [R08](../../research/findings/R08_findings.md), [R04](../../research/findings/R04_findings.md) Addenda B–C, [ADR-002](ADR-002-build-simulator-splitter-registry.md), [ADR-009](ADR-009-eod-execution-simulation.md), [synthesis](../synthesis/SYNTHESIS.md) C2–C8, C19, C20.

## Context

R06 found Vietnamese evidence thin (5 of 12 studies, 3 read in full) and established no edge; no backtest was run. R08 designed the ML protocol but measured nothing. R04's local run (LightGBM, rank target, four purged walk-forward folds, sealed 252-session holdout) gave a Rank IC of about 0.07 in every fold and holdout excess +0.67% (Newey-West t = 1.5, not significant), **gross of costs, adjusted prices, not point-in-time**; it is a feasibility look, not an R08 holdout evaluation.

## Decision

1. **Baseline:** freeze `R06-RS20-SMA20-v1` as the *signal*: 20-session rank of stock return minus VNINDEX return (midrank percentile ≥ 90), `close > SMA20`, at most 5 candidates, eligibility and liquidity gates, ties by score then security ID. Failure states: `INSUFFICIENT_CROSS_SECTION`, `NO_CANDIDATES`, `BASELINE_UNAVAILABLE`, `PARTIAL_RANKING`, `ML_UNAVAILABLE`. Entry and exit *handling* belong to the simulator (ADR-009), not the baseline.
2. **Label** `R08-OO10-COSTPROXY-RANK-v1`: adjusted open at session t+1 to adjusted open at t+11 (11 sessions; ten sessions held), cost-proxy net, regressed on a per-date centred rank `z = 2(rank − 0.5)/m − 1` with date-balanced weights; dates with m < 10 or under 95% resolved are excluded; exception statuses (`NOT_MATURED`, `ENTRY_UNOBSERVED`, `EXIT_UNRESOLVED`, `DELISTING_UNRESOLVED`, `CA_UNRESOLVED`, `MISSED_SIGNAL`) are stored, never dropped silently. On vendor data it is a **total-return proxy** (cash dividends are in the adjustment).
3. **Splits:** whole-date purged walk-forward in-house (ADR-002): six development folds of 126 sessions, a separation gap, then a sealed 378-session holdout; expanding training from S[20] with at least 504 usable dates (else `ML_UNAVAILABLE`); refit every 63 sessions; purge by actual label intervals (closed-interval overlap).
4. **Candidates:** the frozen baseline, three ridge models and four shallow LightGBM regressions on 13 numeric features; **at most 12 result-bearing configurations**; ridge preferred if indistinguishable. Financial features are excluded (ADR-008).
5. **Primary metric:** paired mean daily Rank IC difference against R06's continuous RS20 score, with a paired moving-block bootstrap and Newey-West; Holm correction. **The 378-date holdout cannot detect an IC difference of 0.01–0.03** (R08: 80%-power effect about 0.046, sigma 0.10, design effect 10), so a null result is "not detected", never "no skill".
6. **Promotion rubric (DRAFT, 15 gates, none met):** research promotion and validated-scanner promotion are separate; the latter is blocked by data. "Net policy value" gates use **R09's cost ledger**, not R08's 10 bps (synthesis C5).
7. **No probability in v1;** calibration needs a fixed event, a separate chronological calibration period and a later evaluation period.
8. **Model cards say EXPERIMENTAL** unless the rubric is met; the scanner shows the baseline and an honest score label.

## Consequences

- **Owner decisions before the holdout is touched:** approve the rubric and its hash, the minimum useful effect, the trial budget, and sealed-prequential versus never-train holdout semantics (R08 L471). Earlier feasibility runs have already looked at data, so holdout contamination is **partly yes**.
- Check at P3 whether session S[1318] falls near the KRX go-live on 2025-05-05; if so the holdout mixes matching regimes and is labelled so.
- Universe results use the adjusted-turnover proxy and are **era-biased** (adjusted close × volume leaks future corporate actions: R09 found 55 vs 76 passers at 2020-12-30). Do not compare 2020–22 with 2023+ on that gate; rebuild on raw prices after the events crawl.
- Qlib may be used only as a non-runtime sandbox in a separate Python 3.10 environment (ADR-002 clarification); its numbers never feed acceptance checks.
- Runner-up: ridge-only with the same protocol (choose if LightGBM adds nothing).
