# Research synthesis (Tech Lead pass) — R02–R11

**Date:** 2026-12-13 · **Status:** DRAFT for owner review. Nothing here is accepted until the owner says so. · **R01 descoped by the owner on 2026-12-13.**

**How this was made.** Five read-only sub-agents extracted each findings file (R02–R11); I spot-checked the conflicts below against the primary files before relying on them (marked **V**). Anything marked **U** is a sub-agent's reading that I did not re-open. Findings files were not edited; corrections are listed in §6. The handoff was not edited; changes are listed in §5 as proposals.

**One-paragraph state of the research.** The research phase is complete as a design: every track has a recommendation, one recommendation per track is recorded as a proposed ADR (ADR-003 to ADR-011), and no track triggers G2 or G3; G1 is triggered by the R01 descope and resolved by default (§2). **Nothing is built or validated end to end.** The strongest evidence is schema and reference-algorithm tests (R05 27/27, R10 71, R11 15 prototype checks); all execution, calendar and tax rules rest on broker or announcement-level sources, and the only ML result (R04 Addendum C: Rank IC about 0.07 in every fold, sealed-holdout excess +0.67%, t = 1.5) is gross of costs on adjusted, non-point-in-time data and is not evidence for any acceptance check.

---

## 1. Decision register

| ADR | Decision (one line) | From | Status |
| --- | --- | --- | --- |
| [ADR-001](../adr/ADR-001-vnstock-backfill.md) | vnstock Community for backfill and incremental updates until a documented source is validated; 10 s pacing | R02 | Existing; **owner acceptance not recorded** |
| [ADR-002](../adr/ADR-002-build-simulator-splitter-registry.md) | Build simulator, splitter, registry in-house; adopt only LightGBM, scikit-learn, pandas, numpy | R04 | Existing, Proposed; needs the two clarifications in §3 (C20, C9) |
| [ADR-003](../adr/ADR-003-data-source-and-price-basis.md) | vnstock primary (G1), adjusted-only prices, raw prices rebuilt from a versioned corporate-action table | R02, R09 | Proposed |
| [ADR-004](../adr/ADR-004-storage-and-run-model.md) | Three single-writer SQLite files, insert-only observations, UTC instants and ICT session dates, derived missed runs | R05 | Proposed |
| [ADR-005](../adr/ADR-005-packaging-secrets-scheduling.md) | uv + Python 3.13 x64, keyring, Task Scheduler as a nudge over an idempotent `run --auto` | R05 | Proposed |
| [ADR-006](../adr/ADR-006-market-reference-tables.md) | Versioned, source-linked market-rule tables with explicit verification status and coverage boundaries | R03 | Proposed |
| [ADR-007](../adr/ADR-007-baseline-and-ml-methodology.md) | Frozen RS20 baseline; R08 label, purged walk-forward, sealed holdout, DRAFT promotion rubric; ML stays EXPERIMENTAL | R06, R08 | Proposed |
| [ADR-008](../adr/ADR-008-financial-data-policy.md) | No financial features in Phase 1 training; dated display summary only | R07 | Proposed |
| [ADR-009](../adr/ADR-009-eod-execution-simulation.md) | End-of-day policy simulator: next-ATO entry, OPEN-only exits, HOSE headline | R09 | Proposed |
| [ADR-010](../adr/ADR-010-risk-sizing-and-accounting.md) | Keep the §11 `min` shape with a verified algorithm; TWR unit-value accounting; disclosure that default sizes are small | R10 | Proposed |
| [ADR-011](../adr/ADR-011-alert-outbox-and-delivery.md) | Insert-only outbox, write-ahead delivery, at-least-once with channel dedupe, inbox first | R11 | Proposed |

## 2. Gates

| Gate | Result | What the owner must do |
| --- | --- | --- |
| **G1 data source** | **Triggered, resolved by default.** R01 is descoped, so vnstock Community is the working primary source (ADR-001, ADR-003). R02's own recommendation was TCBS first with vnstock optional, so this is a **change of R02's recommendation made by the owner's descope**. | Accept ADR-001/003 knowingly: proprietary licence, build expiry (2027-10-27 observed), remote disable, undocumented upstream endpoints, adjusted-only prices. Confirm whether the **licence that took effect 2026-11-30** was accepted (`vnstock status`; do not paste any key in chat). |
| **G2 architecture** | **Not triggered.** R04 recommends building in-house; no framework becomes the core. | Accept ADR-002 (with the §3 clarifications). |
| **G3 recurring cost** | **Not triggered**, with three unknowns. Free paths exist for data (Community), channel (email, optionally Zalo Bot, Telegram) and storage. Unknown: vnstock Premium pricing, Zalo Bot quota/price, whether Community quota suffices at 1,600 calls per daily refresh (R02: about 4.4 h at 10 s pacing). | Nothing now; re-check if a paid tier is ever wanted. |

## 3. Cross-track conflicts and how this synthesis resolves them

Resolution types: **R** = resolved here as a Tech Lead proposal (owner may overrule); **O** = needs an owner decision; **F** = fix a stale or wrong line in a findings file; **P** = must be settled during a build phase.

| # | Conflict | Check | Resolution |
| --- | --- | --- | --- |
| C1 | R09 says the 0.1% participation cap binds before the 10% name cap above about VND 100m equity. R10 §Corrections says that holds only at the gate-level cap (about 105–110m); at a median cap of VND 40m it binds from about 705–750m, and stress binds first either way. | **V** (R10 L301) | **R.** Adopt R10. Do **not** adopt R09's proposed handoff §11 sentence (R09 L234). |
| C2 | Entry rule. R06 sets a one-sided cap (`1.02 × raw_close_t`) and counts an open at or below it as satisfying the proxy price condition. R09 R-ENT-3 skips a gap **down** below the plan interval as an invalidation. R06 also cancels any entry-day corporate action, R09 re-bases on the exchange reference and still fills. | **V** (R06 L175–177, R09 L64) | **R.** R06 itself defers fillability to R09 (L177). The *signal* stays frozen as `R06-RS20-SMA20-v1`; entry handling is the simulator's, versioned separately (ADR-009). Baseline metrics must be reported under the simulator's rules, and the R06 entry cap is kept as the upper bound of the plan interval. Owner should acknowledge because the baseline is described as frozen. |
| C3 | Exits. R06 baseline is time-only (open of t+11); R09 also evaluates stop, target and invalidation on the close, executing at the next open. R09's "time exit at day 10" is ambiguous between the open of e+10 (= t+11, as R06/R08) and e+11. | R06 L168/L179, R09 L66/L70 (**U**) | **R + F.** Keep two layers: the **baseline label/exit** (time-only, t+1 open to t+11 open) and the **policy exits** (R09). Never blend them in one metric. R09 must state that the time exit is the open of session t+11. |
| C4 | Venues. R06's strict universe covers HOSE, HNX, UPCoM with an opening execution event; R09 says HNX and UPCoM have no ATO, headlines HOSE, uses a VWAP proxy for HNX and excludes UPCoM. | **V** (R09 R-CAP-3) | **R.** Signals may be computed on all three; execution-realistic results are HOSE-headline, HNX labelled PROXY, UPCoM counted and unfilled (A28). |
| C5 | Slippage. R08's label uses 10 bps per side (sensitivities 0/25/50); R09's ledger implies about 20 bps per side or more. | R08 L147, R09 L139 (**U**) | **R.** The label's cost level does not change the ranking (R08 L158), so it only affects net-value gates. The rubric's "net policy value" gates must use **R09's cost ledger**, with R08's 25 bps kept as a sensitivity. |
| C6 | Proxy universe. R08's `U_PROXY_ADJCV20_v1` gates on adjusted close × volume; R09 shows that gate leaks future corporate actions (55 vs 76 passers on raw at 2020-12-30) and warns not to compare 2020–22 with 2023+. | R08 L86, R09 L110/L244 (**U**) | **R + O.** Label every proxy-universe result era-biased. Rebuild the gate on raw prices once the corporate-action crawl exists (needs the owner's permission, §7). |
| C7 | Delisting. R08 sets an unresolved delisting label to null (never zero); R09 marks equity at 50% of the last print. | R08 L211, R09 L143 (**U**) | **R.** Layers: **labels** exclude unresolved names with a status and report the cohort; **policy accounting** marks 50%. Both are reported; the 50% is an assumption (no Vietnamese evidence). |
| C8 | Dividend semantics. R08 treats cash-dividend handling as unverified (`CA_SEMANTICS_UNVERIFIED`); R09 shows vendor prices are adjusted for cash dividends too (a total-return series). | R08 L213/L221, R09 L102 (**U**) | **F.** R08's label is a **total-return proxy** on vendor data; update wording. The vendor-re-adjusts-at-announcement falsifier stays open (R09 L244). |
| C9 | Settlement. R09 says "Verified" for T+2-afternoon sellability but its status is announcement-level; VSD Decisions 109/110/QĐ-VSD primary text and the account release time are unread; R03 verified only 2026 closures. ADR-002 uses both 2022-08-25 and 2022-08-29 for the same change. | R09 L29/L301, R03 L7, ADR-002 L25/L36 (**U**) | **R + F.** Date-versioned rule (trade date 2022-08-25, settlement date 2022-08-29, my reading); label "announcement-level" everywhere; ADR-002 to say trade date vs settlement date explicitly. Safe earliest exit on a daily bar is the **T+2 close (ATC)**, the T+2 open never. |
| C10 | History vs verified rules. Data starts 2020 (daily) and 2023-09 (1-minute); R03 verified only 2026. Backtests over 2020–2025 have no verified calendar or rule history. | R03 L7 (**U**) | **R.** Historical sessions come from observed VNINDEX bars (R05 tri-state calendar, `observed_bars`); backtest claims are limited to intervals with verified rule coverage (ADR-006); everything else is labelled "unverified rules". |
| C11 | Raw prices. R02 says no raw series can be requested; `data_capabilities.md` says cash and stock events rebuilt raw prices exactly on 4 liquid HOSE symbols. R03's tick table is raw-price only; tick/lot checks on adjusted prices are invalid (37% of HOSE symbol-dates wrong in 2020). | R02 L36/L112, data_capabilities L27 (**U**) | **R + O.** Adopt R09 R-PX-3: raw = adjusted ÷ F_after(t) from a versioned corporate-action table. Until the events crawl runs, research mode is an explicit **adjusted-only proxy**. |
| C12 | Participation vs auction capacity. R10's LIQUIDITY term uses only the 0.1% turnover cap; R09 adds an auction-capacity bound `min(order, 0.25 × median-20 first-bar turnover / price)` and says the 0.1% cap is not an auction statement. R10 contains no auction term. | R09 R-CAP-2, R10 L71 (**U**) | **P.** At P4 the sizing LIQUIDITY constraint must take the minimum of the two, or report both with the binding one. |
| C13 | First-floor statistics. R10 reports mean −8.5% from the pre-floor close to the first unlocked open (p1 −20%); R09 reports mean −1.7% (p1 −14.2%). Baselines are undeclared in both. | R10 L118(3), R09 L142 (**U**) | **P.** Reconcile and declare baselines before ADR-010's stress calibration is relied on. Until then the stress scenario is described as an in-sample, single-market calibration (R10 already says so). |
| C14 | R10 quotes the default maximum invested share three ways (≈ 15% vs 7–14%; "7–15%"; computed 6.8–15.3%) and "ZERO for most names above ≈ 50k" while its own table says 22% of liquid HOSE names are ZERO at VND 100m. | R10 L10/L17/L205/L206 (**U**) | **F.** Use the computed range 6.8–15.3% and the 22% / 0.8% figures at VND 100m / 500m. |
| C15 | R09 and R10 propose rewording handoff A17 to remove "quoted net amounts"; handoff A17 contains no amount. | **V** (handoff L528) | **R.** Drop the A17 edit; there is no target text. |
| C16 | R05 proposes removing `mode` from YAML "as a data label". Handoff `mode: paper` is the **paper-operation mode** (handoff L70), not a data label. | **V** (handoff L439, L70) | **R.** Keep `mode` as the operation mode; add per-file `meta.data_mode` for provenance (LIVE / FIXTURE / SYNTHETIC / DEMO). Two different things. |
| C17 | R02 vs ADR-001. R02's proposed handoff text says vnstock is "never the sole input of a trained or traded signal"; ADR-001 uses vnstock for the backfill and incremental updates. | R02 L21, ADR-001 L20 (**U**) | **O (G1).** See §2. Resolved by the descope; the R02 sentence is retained as a **model-card limitation**, not a rule. |
| C18 | Qlib. ADR-002 says no part of Qlib is used at runtime; R04 Addenda A–C run Qlib in a separate Python 3.10 sandbox (and R04's body says 3.12 in places). | R04 L33/L158 vs L223/L239 (**U**) | **R.** ADR-002 should name the sandbox as an explicit non-runtime exception: separate Python 3.10 environment, features and data-layout experiments only, never an input to A-checks. |
| C19 | Holdout and regime change. R08's sealed holdout starts at session S[1318], which a sub-agent estimates lands near early May 2025, close to the KRX go-live on 2025-05-05. | R09 L85 (**U**, inference) | **P.** One-line date check at P3 before the holdout is sealed; if it straddles the change, record it as a regime-mixed holdout. |
| C20 | R04 Addendum C scored a sealed 252-session holdout once. R08 proposes a different split (six 126-session folds + 378-session holdout, sealed prequential). | R04 L273–293, R08 L384–418 | **R.** R04's run is a **feasibility look**; it does not count as an R08 holdout evaluation. Holdout access under R08 needs the rubric hash first (§7). Also record that earlier runs have already seen data, so "whether holdout outcomes already influenced decisions" (R08 L900) is **Yes, partly**. |
| C21 | R07's deadline proxy is stated two ways: 20/45/90 plus 10–15 days for parents (L9) vs 30/60/90 plus a 15-day slack (L158). R07 also never re-checked whether the replacement circular (draft on 2026-09-28) or Circular 145/2026/TT-BTC (effective 2026-11-16, R03) changed deadlines. | R07 L9/L35/L158, R03 L275 (**U**) | **R.** Moot for Phase 1 (financials excluded, ADR-008). Recorded as unresolved; must be re-opened before any financial feature enters training. |
| C22 | R08's "S14 mislabelled", the "213 of 238" delisted figure, and R02's "89.5%". Delisted prices exist for **204 of 238** (85.7%); 213 counts completed jobs including 9 empty. | **V** (R02 L403/L420, R08 L75, verification note) | **F.** See §6. |
| C23 | R05 appendix schema lacks tables for plans, corporate actions, trading snapshot, account snapshot and bars; `alert_event.plan_id` has no foreign key. R11 adds columns to `alert_event` and `alert_delivery`. | R05 App. A, R11 §4.1 (**U** for R05) | **P.** P0 completes the DDL; ADR-004 and ADR-011 together define it. |
| C24 | R05's pins (`exclude-newer` 2026-10-24; "upgrade on or after 2026-11-19") are now seven weeks old; the bundled SQLite 3.45.3 has the WAL-reset bug (fixed in 3.51.3; whether a fixed build exists for Python 3.13 on Windows is unknown). | R05 L61/L111/L125 (**U**), 3.45.3 **V** (local) | **P.** P0 re-locks and checks the SQLite build before any data is written. |

## 4. Acceptance-check coverage (BA check)

Status is **what the research establishes**, not what is built. "Scenario" = a written given/when/then exists; "design" = a mechanism is specified; "tested" = a test or prototype actually ran. **Nothing has an end-to-end application test.**

| Check | Owner tracks | Status | Residual gap |
| --- | --- | --- | --- |
| A01 | R05 | Design + config-path tests | Build P0 |
| A02 | R02, R08 | Research; thousand-VND trap observed; scale-detection design | Adapter untested |
| A03 | R05, R11 | **Tested** (R05 idempotent inserts; R11 prototype replay) | UI/alert path in the app |
| A04 | R05 | Partly. Error-state design; TCBS path is design-only (R01 descoped) | **Proposal:** reword to provider-agnostic `AUTH_REQUIRED` (vnstock key/licence) |
| A05 | R02, R05 | Partly. Tiered ingestion designed; absolute quota unknown | No partial-scan run |
| A06 | R02, R07 | Partly. Reason codes defined | No test |
| A07 | R02, R05, R07, R08 | Partly. `pit_safe`, financials excluded | Synthetic late-publication test only proposed |
| A08 | R04, R08 | Design; R04's notebook asserts purge-by-label-end | In-house splitter not yet built |
| A09 | R03 | **Partly.** Settlement exceptions verified for 2026 only | No exchange trading calendar; account release time unknown |
| A10 | R03, R04, R09 | Scenario (R09) | Simulator not built |
| A11 | R09 | Scenario | Simulator not built |
| A12 | R03, R04, R09 | Scenario | Simulator not built |
| A13 | R03, R04, R09 | Scenario; **conflicts with R06 entry text (C2)** | Resolve C2 |
| A14 | R04, R08, R09 | Scenario, reframed (EOD evaluation, not same-bar) | — |
| A15 | R02, R03, R09 | **Blocked/partly.** Official formulas and rounding missing; corporate-action crawl not run | Events crawl (owner permission) |
| A16 | R05, R09, R10 | Design + 71 reference tests | Not implemented |
| A17 | R03, R08, R09, R10 | Partly. Fee sourced for TCBS; **sale tax unverified**; pre-2023 commission unknown | Tax primary text; user's actual commission |
| A18 | R03, R09, R10 | Design + reference tests | — |
| **A19** | none | **Not researched, by design.** Product logic in handoff §3.1/§10.1 | **Add a P4 unit test**; nothing else needed |
| A20 | R04, R06, R08 | Design (R05 supplies the registry DDL) | — |
| A21 | R02, R08 | Limitations stated; survivorship cohort reported. Figures corrected (C22) | Pre-2020 delistings unrecoverable |
| A22 | R05, R11 | Design + prototype (fake transport) | Real transport untested; wording proposal in §5 |
| A23 | R09, R10 | Design + reference tests | Depends on user-declared flows |
| A24 | R04, R09, R10 | Scenario in R09 (R-CAP-5); R10 only a label | Sequential three-buy test not shown |
| A25 | R06, R08, R11 | Design + prototype (empty digest) | — |
| A26 | R02, R04, R05, R07, R08 | Schema tests 27/27; R07 contribution thin | — |
| A27 | R05, R08, R11 | Partly. Decision logic tested synthetically; **Task Scheduler after Modern Standby resume untested** | P6 test on the real laptop |
| A28 | R02, R03, R06, R08 | Partly. UPCoM listed; restricted-status coverage **unknown** | Needs a status source |
| **A29 (proposed)** | R02 | New | Installing or importing a data library must not change agent rule files, shell profiles or global config (hash diff). R02 observed identical hashes after installing 5.2.1; old versions (≤ 4.0.8) wrote into agent rule files |

Every handoff §16 decision still has a safe default; none blocks P0.

## 5. Consolidated proposed handoff changes (proposals only; the handoff was not edited)

| § | Change | From |
| --- | --- | --- |
| 2 / 4.1 | State that vnstock Community is the working primary source (R01 descoped); add its licence, expiry and remote-disable facts; "roughly eight years of history" is unmeasured (observed: daily from 2020-01-02) | R02, ADR-001/003 |
| 4.3 | `docs/data_capabilities.md`: replace "TCBS not yet evaluated" and "roughly eight years" with observed values (1,707 sessions) | R02, R08 |
| 5 | Settlement row: add the 2022-08-25 regime; "earliest exit on a daily bar is the T+2 ATC, not the T+2 open"; cash lag is a parameter | R09, R04 |
| 5 | New row "corporate-action price basis": vendor prices adjusted for dividends and stock distributions, volume not; compute lot/tick/band/VND checks on raw = adjusted ÷ F_after(t) | R09 |
| 5, 7, 9.5, 21 | Rules carry effective dates and source IDs; separate legal / exchange / broker / model layers; limit backtest claims to verified rule coverage | R03 |
| 6 | Three SQLite files with one writer each; uv lock; Python 3.13 x64; `models/splits.py`, `sim/`; scikit-learn for utilities, not splitters | R04, R05 |
| 7.1, 7.2 | `known_from_basis` / `pit_safe`; all instants UTC `…Z`, session dates ICT; financial observation adds `period_end`, `availability_source` | R05, R07 |
| 8.2 | Phase 1 excludes financial features from training; dated display summary only; observed list of unavailable bank lines | R07 |
| 9.2–9.4 | Seven candidate models, 12-trial cap, ridge fallback; versioned t+1 / t+11 open-to-open label with cost equation; six-fold layout, sealed holdout; look-ahead self-test | R08, R04 |
| 9.5 | Invalidation evaluated on the close, exit at the earliest eligible OPEN; HOSE / HNX / UPCoM reported separately | R09 |
| 9.6 | Paired ΔIC promotion with dependence-aware power; research vs validated promotion | R08 |
| 10.2 | No probability in v1 | R08 |
| 10.3 | Event key = security, context, transition, session date, data vintage, **never wall-clock**; events created in the run transaction; new-setup cap; stale setups not pushed externally | R11 |
| 11 | Replace undefined stress and heat with R10's verified algorithm; **add the disclosure that default limits give max invested ≈ 6.8–15.3% of equity**; drawdown gate scales new-risk headroom; unknowns give `CANNOT_ASSESS`, never zero; **drop R09's "binds above ≈ VND 100m" sentence (C1)** | R10 |
| 12.2 | Keep `mode` as operation mode; move watchlist/holdings to the database (YAML as import hint); add `ingest.crawler_python`, per-exchange `close_time` and `data_ready_lag_minutes`, `assumed_lag_days`; alerts: `max_new_setup_events`, `retry_cap` | R05, R11 |
| 13 P0 | Pin Python 3.13 x64; record exclusions (Qlib, zipline, backtesting.py); re-lock; check SQLite ≥ 3.51.3 | R04, R05 |
| 13 P6 | Task Scheduler sleep/resume/logon test, keyring-from-task test, restore drill, Playwright UI spike | R05 |
| 14 | **A22** → "no signal loss; no re-send after a *failed* attempt; after an *unacknowledged* send one re-send with the same token, labelled where the channel cannot dedupe". **A04** → provider-agnostic `AUTH_REQUIRED`. **A23** add declared-flow interface and settled-cash cap. New **A29**. Add R05's extra tests (REPLACE immutability, A→B→A revision, canonical time format, stale lease, calendar `unconfirmed`, redaction canary) | R11, R02, R10, R05 |
| 15 | Split step 2 into tiered ingestion and analysis; missed runs derived from calendar and run table | R05 |
| 16 | Add decisions: re-entry rule after PAUSE; what the drawdown gate measures when mostly cash; minimum equity for personalised sizing; one position per name; stop semantics; delisting mark; E_mid vs E_low; channel shortlist | R10, R09, R11 |
| 14 A17 | **No change** (C15) | — |

## 6. Corrections needed in findings files (proposals; not made)

| File | Line(s) | Fix |
| --- | --- | --- |
| R02 | L420 and model-card wording | "89.5%" → 204 of 238 = 85.7% (L403 already says 204 with rows) |
| R02 | §5 A21 line, model-card item 1 | Stale "probably not retrievable" (the top banner already corrects this) |
| R02 | L237 | "about 8 years back" vs L9–10 "not measured"; only 2020-01-01 onward was requested |
| R08 | L75–76, L827 | "213 of 238" → 204 of 238 |
| R08 | L32 | Says G1–G3 definitions "are not supplied"; they are in the README §4 |
| R09 | L29 | "Verified" → announcement level; L70 time-exit offset (C3) |
| R10 | L10 / L17 / L273 | One value for max invested (C14); "most names above ≈ 50k" reads stronger than the 22% data |
| R04 | L33/L158 | Qlib Python 3.12 vs Addenda 3.10 (C18); L149/L171 "verify 2022-08-29" already done at announcement level in ADR-002 |
| ADR-002 | L25 vs L36 | Trade date vs settlement date for the 2022 change (C9); name the Qlib sandbox exception (C18) |
| README §6 | R06 row | "liquidity-gate count now estimated": R06 says Unknown; the only estimate is R08's adjusted-turnover proxy (127–238 names), not strict R06 membership |
| R05 | L111/L125 | Pins stale (C24) |

## 7. Owner decisions, in the order they are needed

**Before P0 (blocks starting to code).**
1. Accept or amend **ADR-001, ADR-002, ADR-003** (G1, G2).
2. Confirm the vnstock **licence-2026.11** status (`vnstock status`).
3. Pick the **backup destination** for the system of record (R05: `D:` and `C:` are the same laptop and `data/` is git-ignored, so there is currently no copy).
4. Accept that **nothing runs while logged off** and that you register the scheduled task from the XML the app prints.

**Before P1/P2 (data).**
5. Permission for the **corporate-action events crawl** (about 500 calls, about 1.5 h at 10 s pacing, from your terminal and key). Without it, research stays adjusted-only proxy.
6. Whether you already hold an SSI/DNSE account (only relevant if a second source is ever wanted).
7. Approve **forward capture of financial statements** (rotated; about 14 h per full pass), or accept display-only statements with no history.

**Before P3 (ML).**
8. Approve the **promotion rubric and its hash before any holdout access**; set the minimum useful effect and the trial budget; choose **sealed-prequential vs never-train** holdout semantics (R08 L471).
9. Acknowledge C2/C3 (baseline stays frozen; entry and exits are the simulator's).

**Before P4 (policy and risk).**
10. R09 defaults: stop semantics (EOD vs resting broker stops), one position per name, delisting mark (50%), E_mid vs E_low, HOSE headline.
11. R10: accept small default sizes (max invested ≈ 6.8–15.3%) or raise the joint-stress cap (R10: ≈ 8–10% to reach 30% invested); what the 4%/6% gate measures when mostly cash; re-entry after PAUSE (default: logged review, earliest 20 sessions); minimum equity for personalised sizing; who owns the theme table.
12. Your **broker margin policy** and statement fields (R10 checklist), pre-2023 commission you actually paid.

**Before P5.**
13. **Alert channel** (shortlist in R11 §4.3: email, Zalo Bot, Telegram; none configured) and whether a withdrawn setup deserves an INFO event.

## 8. What would make the synthesis wrong

- A primary-text read of VSD Decisions 109/110, Circular 145/2026 or the sale-tax rule changes the simulator's settlement or cost rules (R03/R09 open items).
- The corporate-action crawl shows the vendor re-adjusts at announcement rather than ex-date (R09 L244); the R08 labels and the adjusted-turnover gate would need rework.
- The P6 laptop test shows no scheduler trigger fires after resume; the missed-run banner becomes the primary alarm (ADR-005).
- A holdout that straddles the 2025-05-05 KRX change (C19).
- R04 Addendum C's signal turns out to be an adjustment artefact (adjusted prices unverified; 42,465 incoherent bars were dropped).

## 9. Suggested build order (unchanged from the handoff, with research-driven P0 additions)

P0 environment and schema (re-lock, SQLite build check, three-file DDL, `meta.data_mode`) → P1 ingest/calendar (tiered ingestion, observed-bars calendar, reference tables) → P2 features and baseline (frozen RS20, look-ahead self-test) → P3 splitter and ML experiment (rubric hash first) → P4 simulator, sizing, accounting (tests A10–A14, A16–A19, A23–A24 first) → P5 UI and alerts (ADR-011) → P6 scheduler and operations (laptop tests, restore drill).
