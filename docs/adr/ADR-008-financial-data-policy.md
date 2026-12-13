# ADR-008 — No financial features in Phase 1 training; a dated display summary only

- **Status:** Proposed 2026-12-13 (Tech Lead synthesis of R07, consistent with R08). Awaiting owner acceptance.
- **Related:** [R07](../../research/findings/R07_findings.md), [R08](../../research/findings/R08_findings.md) L95/L507, [ADR-004](ADR-004-storage-and-run-model.md), [synthesis](../synthesis/SYNTHESIS.md) C21.

## Context

vnstock Community gives financial statements with **no publication date and no vintage**, 8 quarters or 8 years of history, and a probably derived Q4. Observed on a small sample (R07: 9 tickers; `docs/data_capabilities.md`: 5): bank NPL, CAR, NIM, LDR, CASA, credit cost and cost-to-income cannot be computed. P/E and P/B exist only for the latest date. Only 7 of 9 Piotroski signals are computable. Vietnamese factor evidence is thin (11 studies, premia in the least liquid stocks, nothing covering 2023–2026, no net-of-cost estimate).

## Decision

1. **Training:** financial features are **excluded** from every Phase 1 model (R08 agrees: "no arbitrary 45/90-day lag substitutes for a publication timestamp").
2. **Display:** show statements as a **dated summary** (period label only, never an availability claim), raw metrics, and optionally a sector-relative percentile labelled descriptive. Use the 21 ordinary-company metrics (M01–M21) and the 12 reason codes of R07 §4.3; never publish a partial Piotroski score as the full F-score; banks and insurers get "not computable" reasons, not zeros.
3. **If financials ever enter training:** availability = `period_end` + legal deadline (parent-safe), flagged `PROXY_AVAILABILITY`; never mix parent-only and consolidated; pre-listing and possibly-stopped filers excluded.
4. **Forward capture** (observed publication dates from now on) is the only route to point-in-time financial history; it needs the owner's approval (about 14 h per full pass, rotated).
5. Prices are in thousand VND; statements are in VND: convert at the adapter.

## Consequences

- **Unresolved and moot for now:** R07 states the proxy two ways (20/45/90 plus 10–15 days for parents, vs 30/60/90 plus 15 days slack) and did not re-check, after 2026-11-07, whether the replacement circular (draft 2026-09-28) or Circular 145/2026/TT-BTC changed deadlines. Re-open both before any financial feature is trained.
- Legal citations come from a mirror; check Circular 96/2020 articles 10 and 14 against the primary source before hard-coding any deadline.
- Handoff §7.1 already lists basis, publication/availability/retrieval dates and revision ID; R07's genuinely new fields are `period_end` and `availability_source`.
- Runner-up: scrape exchange announcement timestamps (needs the owner's decision; legal and robustness review first).
