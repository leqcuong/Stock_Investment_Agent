# ADR-003 — vnstock Community is the primary data source; prices are adjusted-only and raw prices are rebuilt from a versioned corporate-action table

- **Status:** Proposed 2026-12-13, accepted by the owner 2026-12-13 (Tech Lead synthesis of R02 and R09). **This is the G1 decision**: the owner descoped R01 (TCBS), so there is no other validated source.
- **Related:** [ADR-001](ADR-001-vnstock-backfill.md) (backfill, 10 s pacing), [R02](../../research/findings/R02_findings.md) Addenda A–F, [R09](../../research/findings/R09_findings.md) R-PX-*, [docs/data_capabilities.md](../data_capabilities.md), [synthesis](../synthesis/SYNTHESIS.md) C11, C17.

## Context

R02's original recommendation was TCBS first with vnstock optional. R01 was never run and has been descoped, so vnstock Community 5.x is the only source that has delivered data (7,574 calls, about 23.7 h, no failures in the crawl itself; 1,755 securities; daily bars from 2020-01-02). Observed limits (R02 Addenda): prices are **adjusted and in thousand VND**; volume is **not** adjusted; the adjustment includes cash dividends (R09); 32.5% of daily rows are zero-volume filler; no financial publication dates; the upstream asks for a 10 s crawl delay; the licence is proprietary, the build expires (2027-10-27 observed), and a signed remote policy can disable releases.

## Decision

1. **vnstock Community is the working primary source** for daily bars, the universe snapshot and statements, under ADR-001's rules (10 s pacing, isolated environment, never in the app's lock file). It remains replaceable behind a provider interface; no part of the app may import it directly.
2. **Prices are stored as provided (adjusted, thousand VND) with provenance**, never silently converted; a scale check guards the ×1000 trap (A02).
3. **Raw prices are reconstructed, not assumed:** `raw = adjusted ÷ F_after(t)` from a **versioned corporate-action table** (R09 R-PX-3/4). Lot, tick, band and VND-notional checks use raw prices only; features stay as adjusted ratios.
4. **Until the corporate-action table exists, research mode is an explicit adjusted-only proxy.** Results carry the label `ADJUSTED_ONLY_PROXY`; windows containing share-changing events are a separate `CA_WINDOW` stratum (R09 R-PX-5).
5. **The model card must state:** survivorship (the universe is a current snapshot with 238 delisted names; 204 have prices, 25 unknown to the provider, 9 empty), adjusted-only prices, no point-in-time universe, and that the provider can change or disable its service.
6. **A29 (proposed):** installing or importing a data library must not change agent rule files, shell profiles or global config; verify by hash diff before and after an install.

## Consequences

- The licence that took effect **2026-11-30**, expiry, and remote disable are accepted risks; a `blocked` state (not a failure) handles them (ADR-005).
- Absolute quota is unknown (the meter shows percent); a full refresh of about 1,600 symbols is about 4.4 h at 10 s, so ingestion is tiered (VN100 first) and analysis never waits for the full pass.
- Raw-price reconstruction was observed on 4 liquid HOSE symbols only; the events crawl (about 500 calls, about 1.5 h, owner's terminal and key) is **not yet run** and needs the owner's permission.
- Runner-up: SSI FastConnect (documented, free "for now", needs an SSI trading account, may be stopped at any time). Choose it if vnstock's terms or quota become unworkable.
- Unknown: vnstock v5 source is uninspected; whether a multi-symbol call counts as one quota unit; 25 delisted symbols need another source.
