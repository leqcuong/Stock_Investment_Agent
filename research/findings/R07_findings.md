# R07 Findings — Vietnamese Financial Statements, Banks and Publication Lags (PARTIAL)

**Researcher:** Claude (research agent) with one read-only web sub-agent and a live probe of vnstock · **Date:** 2026-11-07 · **Effort spent:** about 1.5 h wall-clock · **Spec:** [specs/R07_vn_fundamentals.md](../specs/R07_vn_fundamentals.md)

**Status: partial.** Answered: Q1 (disclosure deadlines), Q2 (statement structure, partly), Q4 (banks, partly), Q5 (restatements, partly), Q7 (source fit). **Not done:** Q3 (the full metric catalog with formulas and reason codes) and Q6 (evidence for fundamental factors in the Vietnamese cross-section). Probe data: [notes/R07_probe_fundamental_2026-11-07.md](../notes/R07_probe_fundamental_2026-11-07.md). Legal text was read mostly through a third-party mirror (`caselaw.vn`) because `thuvienphapluat.vn` returned 403; **Điều/Khoản numbers must be re-checked against `vbpl.vn` or the official gazette before they are hard-coded.** Labels: Documented, Observed, Inferred, Unknown.

## 1. Recommendation (read this first)

- **Recommend:** **Keep financial features out of ML training in Phase 1 and show financial data only as a dated display summary.** For any later point-in-time use, set availability = **period end + the legal deadline, using the conservative variant** (20 days quarterly / 45 days reviewed half-year / 90 days audited annual; add 10 days to the quarterly and 15 to the half-year deadline for parents; Q4 is available only at the audited annual date), and flag every training row built that way as `PROXY_AVAILABILITY`.
- **Runner-up:** use observed disclosure timestamps scraped from the exchanges' announcement pages instead of the deadline proxy. Choose it if the owner wants financial features in training; it is the only way to catch late filers and restated figures, but it is a new collection project (and outside what vnstock Community offers).
- **Confidence:** **Medium** on the deadline table (secondary legal mirror), **High** that the vendor data cannot support point-in-time use (observed on this machine).
- **Would flip the decision:** a paid tier or another source exposing publication timestamps and report vintages; or an exchange feed with filing times that can be collected within the free-first gate.
- **Needs user decision / gate:** None. Any paid tier (`filing`, `financial_health`, `note`) is `PAID/OPTIONAL` and would be a G3 question.

## 2. Answers to the spec's research questions

| # | Question (short) | Answer | Status | Evidence |
| --- | --- | --- | --- | --- |
| Q1 | Disclosure deadlines in force 2020–2026 | Circular 155/2015/TT-BTC until 2020-12-31; **Circular 96/2020/TT-BTC from 2021-01-01** (dated 2020-11-16, so the spec's "2020-11-16" is its signing date, not its effective date). Amended by Circular 68/2024/TT-BTC (effective 2024-11-02) and 08/2026/TT-BTC (2026-02-03); consolidated text 10/VBHN-BTC of 2026-04-20. A replacement circular was only a draft on 2026-09-28. Table in §3. | Documented (mirror); effective dates need a primary check | [S1][S2][S3] |
| Q1b | Is period end + deadline a safe proxy? | **Acceptable conservative default, not a guaranteed bound.** The deadline is publication (simultaneous report to the SSC and the exchange, plus website), but late filers exist: 10 companies past the 90-day limit for FY2024 audited statements (HOSE reminder, 2025-04-03); DRH and VNE warned for FY2025 filings more than 15 days late (2026-04). **No aggregate late-filing rate was found.** | Documented (press); rate Unknown | [S4][S5] |
| Q2 | Statement structure | Corporates: VAS under Circular 200/2014 (B01/B02/B03/B09-DN), replaced by **Circular 99/2025/TT-BTC from fiscal years beginning on or after 2026-01-01** (B01-DN renamed "báo cáo tình hình tài chính"; interim sets B01a/b …): a template break for 2026 quarters. Banks: SBV forms under Circular 49/2014/TT-NHNN as amended by 27/2021/TT-NHNN. Securities firms: Circular 334/2016/TT-BTC. Insurers: **Unknown**. Parents must publish parent-only and consolidated statements. Interim cash flow is **cumulative from the start of the year** under VAS 27, so standalone quarters need differencing. IFRS: voluntary 2022–2025 under Decision 345/QĐ-BTC; no mandatory IFRS for ordinary listed firms found as of 2026. | Documented (secondary) | [S2][S6] |
| Q4 | Bank metrics | CAR is **not** in the main statements: published semi-annually under Circular 41/2016/TT-NHNN (Điều 20), no deadline found. NPL and CASA need the notes. From the main statements one can approximate CIR, credit cost, NIM and LDR — **but vnstock Community does not expose the needed lines** (§4). | Documented + Observed | [S7] + probe |
| Q5 | Restatements | The circular requires an explanation when after-tax profit moves ≥10% against the same period of the previous year, flips sign, or differs by ≥5% before versus after audit or review (Circular 96 Điều 14.4; same thresholds in 155 Điều 11.4). Large post-review swings recur in the 2026 H1 season (PNJ −38%, TDH −85%, KIDO +140% consolidated, per one press article), but **no frequency** was found. | Documented; frequency Unknown | [S8] |
| Q7 | Source fit | Community gives statements without dates or vintages; the document list (`filing`) and the notes are tier-gated; see §4. R02's "8 periods, no dates" is now measured. | Observed | probe |

## 3. Disclosure deadlines (legal summary)

| Item | Circular 155/2015 (to 2020-12-31) | Circular 96/2020 (from 2021-01-01; amended 2024, 2026) |
| --- | --- | --- |
| Quarterly (not reviewed) | 20 days after quarter end (Điều 11) | 20 days (Điều 14.3); **30 days for a parent or head accounting unit** |
| Quarterly or half-year **reviewed** (optional) | 5 days after signing, ≤45 days | same |
| Half-year reviewed | ≤45 days; extension ≤60 | ≤45 days (Điều 14.2); parent ≤**60 days** |
| Annual audited | ≤**90 days**; consolidated extension ≤100 days with written approval (Điều 8) | ≤**90 days** (Điều 10.1.c); extension clause not seen |
| Annual report | ≤120 days after year end | ≤**110 days** (Điều 10.2) |
| Banks | no separate deadline seen | no separate deadline seen in the visible text |
| Securities firms | not checked | follow Điều 14; also publish the financial safety ratio at 30/6 and 31/12 (Điều 22.1) |
| Insurers | Unknown | Unknown |

Notes: the Securities Law amendment 56/2024/QH15 (effective 2025-01-01) adds loss of public-company status if audited annual statements are not disclosed for two consecutive years; no change to the periodic deadlines was found. Non-large public companies fall under the lighter Điều 10 and have no quarterly or semi-annual duty (Inferred). COVID-era relief for the 2019 and 2020 filings, exchange-level rules, and whether the replacement circular was issued between 2026-09-28 and 2026-11-07 are Unknown.

## 4. Fit with what vnstock Community actually returns (Observed 2026-11-07, 9 tickers)

- **No publication date, no vintage.** `period` is a label (`2026-Q3`, `2025`); the latest vintage only. Restated figures replace earlier ones silently.
- **Depth:** 8 quarters or 8 years, for large and small caps alike. Quarterly features for 2020–2024 do not exist; annual features cover about six observations in the research window.
- **Quarterly income statement is standalone** (FPT Q1–Q4 2025 sum = annual, ratio 1.0000). Because VAS interim cash flow is cumulative, a standalone Q4 is most likely **annual minus nine months (Inferred)**; the vendor Q4 therefore depends on the audited annual figure, so **its availability is the annual deadline (90 days), not the 20–30 day quarterly deadline.**
- **Recent listings** carry figures from before the listing (AAN: income statement from 2024-Q3, listed 2026-05-22): not public on earlier dates. **Delisted names** keep statements up to their last filing (BCG: quarters to 2024-Q4, annual to 2024) and may have stopped filing before delisting.
- **Banks:** the income statement has 12 lines and no provision expense, operating expense, total operating income, profit before tax, interest income or interest expense; the balance sheet has no customer deposits and no non-performing-loan lines. **So none of NPL, CAR, NIM, LDR, CASA, credit cost or cost-to-income can be computed on this tier**, although the law says CIR, credit cost, and approximate NIM and LDR could be derived from the main statements. Show for banks: net interest income, net fee income, net profit and growth, ROE, ROA, loan growth, P/B, P/E.
- `filing` (documents, with `period` labels and issue days only for dated documents), `financial_health` and `note` are tier-gated, so their value for dates and bank metrics is untested (`PAID/OPTIONAL`).

## 5. Availability-date policy (proposal for handoff §8.2 and A07)

1. **Display layer (Phase 1):** show the latest figures with the period label and the source, never an availability claim; show "N/A + reason code" for banks' unavailable metrics and for ratios on a non-positive base.
2. **Training layer:** exclude financial features until real or proxied dates exist. If they are introduced, then:
   - `available_date = period_end + deadline`, with 30 / 60 / 90 days (parent-safe) for quarterly / reviewed half-year / audited annual; **Q4 and annual figures at 90 days**; add a fixed slack of 15 days for the late-filer tail; mark rows `PROXY_AVAILABILITY`.
   - For recent listings, do not use any period before the listing date.
   - Exclude firms whose last available period is older than the deadline would allow (a possible stopped filer) from financial-feature rows, and record the exclusion count.
   - Store the vendor vintage date (the crawl date) with each figure and treat it as the real lower bound for first availability when it is later than the proxy. Test A07: a statement published after a decision date must not appear in that decision's snapshot.
3. **Do not mix** parent-only and consolidated series; record the basis once it is established from a sample of published reports (not labelled in the data).

## 6. Impact on the handoff

- **Acceptance checks affected (§14):** **A06** (missing statements → explicit gaps; bank metrics show reason codes), **A07** (availability-date rule above), **A26** (vendor figures are the latest vintage; store the crawl date and never overwrite a past snapshot).
- **Proposed handoff changes (proposal only):**
  - §8.2: "historical ML financial features are conditional on knowing publication dates" → add: "with vnstock Community there is no publication date or vintage; Phase 1 excludes financial features from training and shows a dated display summary".
  - §8.2 bank paragraph: add the observed list of unavailable bank lines.
  - §7.1 Financial observation: add `period_end`, `basis` (consolidated / parent), `vintage_date`, `availability_source` (`PROXY_DEADLINE` or `OBSERVED`).
- **Input for `docs/data_capabilities.md` / ADRs:** updated in this session; a future ADR may fix the proxy policy if the owner wants financial features in training.

## 7. Risks and traps found

- **Late filers and the 90-day proxy:** a proxy date earlier than the true publication date is a look-ahead error, not a conservative one.
- **Q4 standalone ≠ annual minus Q1–Q3 when the audit adjusts figures** (spec trap): the vendor's Q4 is probably derived; restated and audited amounts therefore shift between quarters.
- **Template break:** Circular 99/2025 applies from fiscal years starting in 2026; 2026 quarters use new templates and names (Inferred effect on comparability; recognition changes not checked).
- **Spec premise correction:** Circular 96/2020 took effect on 2021-01-01, not 2020-11-16.
- **Legal sources:** most pages are a mirror and an LLM summariser read them; primary check pending.

## 8. Open questions

- **Answerable later by research:** primary text of Circular 96 Điều 10 and 14 (and whether it has an extension clause for annual statements); whether the replacement circular was issued; insurer regime; exchange listing-rule deadlines; COVID relief for 2019–2020; Circular 99 recognition changes; Q3 metric catalog; Q6 factor evidence in Vietnam (the Graham note lists the screening criteria); a measured late-filing rate (could be estimated from scraped announcement dates).
- **Needs user input or real credentials:** whether to pay for a tier exposing `filing`/`note` (G3), and whether to collect exchange announcement timestamps.

## 9. Sources

| ID | Title / URL | Type | Version / access date |
| --- | --- | --- | --- |
| S1 | Circular 155/2015/TT-BTC and Circular 96/2020/TT-BTC text on `caselaw.vn` (mirror); effective dates from the same pages | legal mirror | 2026-11-07 |
| S2 | Circular 68/2024/TT-BTC, 08/2026/TT-BTC, consolidated text 10/VBHN-BTC (2026-04-20) via `luatvietnam.vn`; Law 56/2024/QH15 | legal mirror / press | 2026-11-07 |
| S3 | Vietstock, 2026-09-28: draft circular replacing Circular 96 (annual report deadline 120 days) | press | 2026-11-07 |
| S4 | VnEconomy, 2025-04-03: HOSE reminder, 10 companies past the 90-day limit for FY2024 | press | 2026-11-07 |
| S5 | Vietstock, 2026-04-20: HOSE warnings for DRH and VNE; HNX and SSC late-filing press 2018 | press | 2026-11-07 |
| S6 | Circular 99/2025/TT-BTC (2025-10-27) via `luatvietnam.vn`, `amis.misa.vn`; Decision 345/QĐ-BTC via `bizhub.vn`; Circular 118/2026/TT-BTC via `thoibaotaichinhvietnam.vn`; VAS 27 via `tapchicongthuong.vn` | press / mirror | 2026-11-07 |
| S7 | Circular 41/2016/TT-NHNN Điều 20, amended by 22/2023/TT-NHNN; Circular 49/2014/TT-NHNN, 27/2021/TT-NHNN | legal mirror | 2026-11-07 |
| S8 | Stockbiz 2026-08-19 and Báo Đầu tư 2026-09-20 (profit differences after review) | press | 2026-11-07 |
| S9 | vnstock 5.2.1 `Fundamental.equity.*` probe on 9 tickers (FPT, HPG, VCB, SSI, BVH, HNF, GLT, AAN, BCG) | Observed | 2026-11-07 |
