# R07 Findings — Vietnamese Financial Statements, Banks and Publication Lags

**Researcher:** Claude (research agent) with three read-only web sub-agents and a live probe of vnstock · **Date:** 2026-11-07 · **Effort spent:** about 3 h wall-clock · **Spec:** [specs/R07_vn_fundamentals.md](../specs/R07_vn_fundamentals.md)

**Status: complete for Phase 1 purposes; open items listed in section 10.** All seven questions are answered: deadlines (Q1), statement structure (Q2, insurers unknown), metric catalog (Q3, section 5), banks (Q4), restatements (Q5, frequency unknown), factor evidence (Q6, section 6), source fit (Q7). Probe data: [notes/R07_probe_fundamental_2026-11-07.md](../notes/R07_probe_fundamental_2026-11-07.md). Legal text was read mostly through a third-party mirror (`caselaw.vn`) because `thuvienphapluat.vn` returned 403; **Điều/Khoản numbers must be re-checked against `vbpl.vn` or the official gazette before they are hard-coded.** Labels: Documented, Observed, Inferred, Unknown.

## 1. Recommendation (read this first)

- **Recommend:** **Keep financial features out of ML training in Phase 1 and show financial data only as a dated display summary (raw metrics plus, optionally, a sector-relative percentile summary labelled descriptive).** For any later point-in-time use, set availability = **period end + the legal deadline, using the conservative variant** (20 days quarterly / 45 days reviewed half-year / 90 days audited annual; add 10 days to the quarterly and 15 to the half-year deadline for parents; Q4 is available only at the audited annual date), and flag every training row built that way as `PROXY_AVAILABILITY`.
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
| Q3 | Metric catalog | 21 metrics for ordinary companies with formulas on the vendor ids, invalid-case rules and 12 reason codes; separate lists for banks, securities firms and insurers. **EV/EBITDA, free cash flow, interest coverage and dividend yield are not computable; no historical P/E series exists on adjusted prices; ROE has a minority-interest basis mismatch.** Section 5. | Observed + Inferred | probe |
| Q4 | Bank metrics | CAR is **not** in the main statements: published semi-annually under Circular 41/2016/TT-NHNN (Điều 20), no deadline found. NPL and CASA need the notes. From the main statements one can approximate CIR, credit cost, NIM and LDR — **but vnstock Community does not expose the needed lines** (§4). | Documented + Observed | [S7] + probe |
| Q5 | Restatements | The circular requires an explanation when after-tax profit moves ≥10% against the same period of the previous year, flips sign, or differs by ≥5% before versus after audit or review (Circular 96 Điều 14.4; same thresholds in 155 Điều 11.4). Large post-review swings recur in the 2026 H1 season (PNJ −38%, TDH −85%, KIDO +140% consolidated, per one press article), but **no frequency** was found. | Documented; frequency Unknown | [S8] |
| Q6 | Fundamental factors in Vietnam | Thin and mostly in-sample: size consistent, earnings yield better supported than book-to-market (one paper), profitability and quality weak, F-score positive in two sorts without costs, **no out-of-sample test and nothing covering 2023 to 2026**; premia sit in the least liquid stocks. A sector-relative percentile summary is acceptable as a labelled **descriptive** display, never as a forecast. Section 6. | Documented (agents' reading; DOIs re-checked) | [S10] |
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

## 5. Metric catalog (Q3): what can honestly be computed from the vnstock Community statements

**Basis.** Formulas use only the ids actually returned on 2026-11-07 (ordinary companies: 21 balance-sheet, 20 income-statement and 7 cash-flow lines, all top-level totals; banks, securities firms and insurers have their own, shorter lists, see §4). Quarterly income and cash-flow figures are standalone (cash flow inferred). Periods are the vendor's labels; `TTM` = the sum of the last four consecutive standalone quarters (needs 4 quarters; 8 are available). All amounts are in VND; **prices are in thousand VND**, so any price-over-earnings ratio multiplies the price by 1,000 (unit trap). Return `N/A` with a reason code, never a number, when a rule below fails.

### 5.1 Reason codes

| Code | Meaning |
| --- | --- |
| `NO_PRIOR` | the comparison period is not available (history is 8 quarters or 8 years) |
| `NEG_BASE` | growth or ratio base is zero or negative; show the absolute change and the sign flip instead |
| `NEG_EQUITY` / `NEG_EARNINGS` | equity or earnings is not positive, so ROE, P/B or P/E is not meaningful |
| `MISSING_LINE` | the vendor taxonomy for this company type has no such line |
| `BASIS_UNKNOWN` | consolidated vs parent-only is not labelled; the equity line includes minority interest |
| `UNIT_MISMATCH` | thousand VND vs VND, or per-share figures on a changed share base |
| `NOT_AVAILABLE_TIER` | only on a paid tier (`filing`, `financial_health`, `note`) |
| `NOT_APPLICABLE_SECTOR` | the metric is not meaningful for banks, securities firms or insurers |
| `PRE_LISTING`, `STALE_PERIOD`, `PROXY_AVAILABILITY` | the period is older than the listing, older than the deadline allows, or its date is a deadline proxy (see section 7) |

### 5.2 Ordinary (non-financial) companies

| ID | Metric | Formula (vendor ids) | Computable now | Invalid cases and notes |
| --- | --- | --- | --- | --- |
| M01 | Revenue growth, YoY | `IS_NET_REVENUE` vs the same quarter one year earlier (or year vs year) | Yes (quarter: 4 comparisons; annual: 7) | `NO_PRIOR`; prior ≤ 0 → `NEG_BASE` |
| M02 | Profit growth, YoY | `IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY` | Yes | prior ≤ 0 → `NEG_BASE` and show "turnaround" or "deterioration" with the VND change; a ±10% move triggers an issuer explanation, so expect later revisions |
| M03 | Gross margin | `IS_GROSS_PROFIT` / `IS_NET_REVENUE` | Yes | revenue ≤ 0 → `NEG_BASE` |
| M04 | Operating margin | `IS_OPERATING_PROFIT` / `IS_NET_REVENUE` | Yes | VAS "lợi nhuận thuần từ hoạt động kinh doanh" **includes financial income and associates**; it is not EBIT. Label it as such |
| M05 | Net margin | parent profit / `IS_NET_REVENUE` | Yes | revenue ≤ 0 |
| M06 | ROE (TTM) | parent profit TTM / average of `BS_EQUITY` now and four quarters ago | Approximate | `BASIS_UNKNOWN`: `BS_EQUITY` includes minority interest while the numerator is the parent's profit, so ROE is understated when minorities are large; label "parent profit / total equity"; `NEG_EQUITY` |
| M07 | ROA (TTM) | `IS_NET_PROFIT_AFTER_TAX` TTM / average `BS_TOTAL_ASSETS` | Yes | needs 5 balance sheets (available: 8) |
| M08 | Current ratio | `BS_SHORT_TERM_ASSETS` / `BS_SHORT_TERM_LIABILITIES` | Yes | denominator 0 |
| M09 | Net working capital | `BS_SHORT_TERM_ASSETS` − `BS_SHORT_TERM_LIABILITIES` | Yes | Graham's "long-term debt ≤ NWC" needs interest-bearing long-term debt; only `BS_LONG_TERM_LIABILITIES` exists, so show it as an upper-bound proxy and say so |
| M10 | Liabilities to equity | `BS_TOTAL_LIABILITIES` / `BS_EQUITY` | Yes | **not** interest-bearing debt (no borrowings line); `NEG_EQUITY` |
| M11 | Asset growth, YoY | `BS_TOTAL_ASSETS` | Yes | `NO_PRIOR` |
| M12 | Cash flow vs profit | `CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES` TTM / parent profit TTM | Approximate | profit ≤ 0 → `NEG_BASE`; the standalone quarterly cash flow is derived by the vendor (Inferred) |
| M13 | Accruals ratio | (`IS_NET_PROFIT_AFTER_TAX` TTM − operating cash flow TTM) / average total assets | Approximate | same caveat as M12 |
| M14 | EPS (TTM) | sum of four `IS_BASIC_EARNINGS_PER_SHARE` | Approximate | `UNIT_MISMATCH`: vendor EPS is not necessarily restated for bonus shares or splits; do not sum across a change in share count |
| M15 | P/E | latest close × 1,000 / EPS TTM | **Latest date only** | EPS ≤ 0 → `NEG_EARNINGS`. A historical P/E would pair an adjusted historical price with an unadjusted EPS, so **no historical P/E series** exists on this data |
| M16 | Shares outstanding (derived) | parent profit of a quarter / that quarter's basic EPS | Approximate | weighted average, not period-end; unstable when EPS is near zero; label `DERIVED` |
| M17 | P/B | latest close × 1,000 / (`BS_EQUITY` / derived shares) | Approximate, latest date only | `BASIS_UNKNOWN`, `NEG_EQUITY`; derived share count |
| M18 | EV/EBITDA | needs depreciation and amortisation, borrowings and cash | **No** | `MISSING_LINE`: no D&A line, no debt split |
| M19 | Free cash flow, capex | needs the capital-expenditure line | **No** | `MISSING_LINE`: cash flow has 7 total lines only |
| M20 | Interest coverage | needs interest expense | **No** | `MISSING_LINE`: `IS_FINANCIAL_EXPENSES` mixes interest with other items |
| M21 | Dividend yield, payout | dividend history | **No (not crawled)** | needs `Reference.company.events`; `NOT_AVAILABLE_YET` |

Piotroski-style F-score: 7 of its 9 signals are computable (positive ROA, positive operating cash flow, ΔROA, operating cash flow above profit, Δcurrent ratio, Δgross margin, Δasset turnover); the change in long-term debt (only total long-term liabilities exist) and the no-share-issuance signal (no reliable share count) are not. **Do not publish a partial F-score as if it were the full one**; show the components if it is shown at all (decision after section 6).

### 5.3 Banks, securities firms, insurers

| Type | Computable now | Not computable on this tier |
| --- | --- | --- |
| Banks (e.g. VCB: 12 income-statement lines, 18 balance-sheet lines) | net interest income and fee income (level and growth); parent profit growth; ROE and ROA (same basis caveat); loan growth (`BS_LOANS_TO_CUSTOMERS`); equity-to-assets; latest P/E and P/B (derived share count) | NPL ratio, CAR, NIM, LDR, CASA, credit cost, cost-to-income: the lines (provision expense, operating expense, customer deposits, loan classification) are absent; CAR is a separate semi-annual disclosure |
| Securities firms (e.g. SSI: 18 income-statement lines, 8 balance-sheet lines) | revenue and profit growth, margins on the 18 lines, ROE, ROA, liabilities to equity | margin-loan book, proprietary-book split and the financial safety ratio (published separately at 30/6 and 31/12) |
| Insurers (e.g. BVH: premium-based income statement) | premium and profit growth, ROE, ROA | combined or loss ratio (needs claims and reserve notes) |

Company type comes from the vendor's automatic detection (`com_type=None`); verify it on a sample before relying on it for sector-specific rules. `NOT_APPLICABLE_SECTOR` replaces M08–M10 and M14–M17 for the three financial types where the ratio has a different meaning.

## 6. Evidence for fundamental factors (Q6)

Two read-only agents searched and read the literature; the lead re-checked every DOI below against Crossref (**V** = DOI resolves to the stated title, authors, year and venue). Findings, sample details and results are the agents' reading of abstracts or full texts (not re-read by the lead) unless stated. Two SSRN identifiers (Hyde 2013 and Hou-Zhang) could not be resolved through DataCite and are not cited as verified. Access date 2026-11-07.

### 6.1 Vietnam (11 studies opened and counted)

| # | Study (DOI) | Sample | Result as the authors report it | Lag, quality |
| --- | --- | --- | --- | --- |
| 1 | Huang, Liu, Shu (2023), *Factors and anomalies in the Vietnamese stock market*, Pacific-Basin Finance J. 82 (10.1016/j.pacfin.2023.102176, **V**) | HOSE and HNX (UPCoM excluded), Jul 2007 to Jun 2022; about 177 firms in 2007, 733 in 2021 | Size effect significant; **earnings-to-price beats book-to-market** (Fama-MacBeth t about 2.08 for E/P, -0.23 for B/M); ROA, ROE, gross and operating profitability only marginal (t 1.3 to 1.9); asset and equity growth about zero | June formation using the prior year's profit (about 6 months); peer-reviewed; factors partly found by "trial and error" (the authors' words); delisted and financial-firm handling not stated |
| 2 | Ryan, Ruan, Zhang, Zhang (2021), *Choosing Factors for the Vietnamese Stock Market*, JRFM 14(3) (10.3390/jrfm14030096, **V**) | not accessible (full text 403) | FF5 explains more than FF3; value (HML) stays non-redundant; operating profitability is the best profitability proxy | lag unknown; abstract only |
| 3 | Khanh, Duong, Anh (2024), CBSR 5(1) (10.22495/cbsrv5i1art12, **V**) | nearly 600 firms, monthly, 2008 to 2022 | Carhart four-factor preferred; adding profitability and investment "does not improve" explanatory power | lag unknown; abstract only |
| 4 | Ho, Nguyen, Tran, Vo (2022), *Fundamental analysis and the use of financial statement information to separate winners and losers in frontier markets*, Int. J. Emerging Markets 18(10) (10.1108/IJOEM-03-2020-0279, **V**) | listed firms 2009 to 2019 (501 or 622 depending on the source) | Piotroski F-score high-minus-low about 30% a year (market-adjusted), also in growth stocks; authors "do not examine what drives" it | lag, costs, financials unknown; portfolio sorts, not out-of-sample |
| 5 | Pham, Hoang, Le (2024), F-score on HOSE, HCMCOUJS 19(5) (10.46223/HCMCOUJS.econ.vi.19.5.2968.2024, **V**) | HOSE value stocks 2008 to 2022 | F-score positive, high-minus-low about 0.23 to 0.29 a year, significant at 5% | local journal; text garbled in extraction |
| 6 | Nguyen et al. (2024), *Accruals quality, stock returns and information risk: Vietnam*, J. Economic Development 49(2) | HOSE non-financial, 231 firms, 2007 to 2016 | accruals-quality portfolios overpriced, but accruals quality is not a priced factor | April formation using prior-year accounts |
| 7 | Phan, Bui (2025), asset pricing for bank stocks, IJKSS 16(1) | listed banks, 2010 to 2023 | FF5 explains most (49.2% of variance) | only bank evidence; abstract only |
| 8 to 10 | Local-journal and thesis studies (HSX determinants 2010 to 2020; Fama-French on HOSE 2006 to 2012; a Victoria University thesis) | HOSE/HSX | size and ROA positive in places; details thin or not stated | weak; possible look-ahead |
| 11 | Nhon, Do-Thi, Nguyen-Trang (2025), PLOS ONE 20(9) (10.1371/journal.pone.0332154, **V**) | 26 HOSE real-estate firms, Q3 2019 to Q2 2024 | gradient-boosted trees: test correlation 0.42; the **only out-of-sample test found** (one holdout year) | quarterly features lagged one quarter, no publication-lag adjustment |

**What it says (Documented, as read by the agents):** size consistent; value mixed, with earnings yield better supported than book-to-market (one paper); profitability and quality weak or marginal standalone, F-score positive in two in-sample sorts without costs; investment and asset growth consistently null; **leverage and dividend yield not tested as return predictors; banks barely tested**; no study covers 2023 to 2026; only studies 1 and 6 state a publication-lag rule; **no credible out-of-sample test exists**. The Huang et al. turnover result concentrates in small, low-institutional-ownership stocks, and none of the studies applies a liquidity filter before testing fundamental factors. Not counted: three papers whose hosts were unreachable (Dang and Tran 2019, Hoang et al. 2020, Dang et al. 2022) and two master's theses seen only in search snippets.

### 6.2 Reference papers and emerging-market evidence

| Paper | Check | Relevant limit |
| --- | --- | --- |
| Piotroski (2000), JAR 38 suppl. (10.2307/2672906, **V**) | abstract not opened by the agent; return figures taken from a secondary summary | high book-to-market firms only, 1976 to 1996; effect concentrated in small, thinly traded, un-covered stocks (secondary) |
| Fama and French (2015), JFE 116(1) (10.1016/j.jfineco.2014.10.010, **V**) | draft abstract read | US 1963 to 2012; factor premia on diversified portfolios, not a per-stock score; June formation |
| Novy-Marx (2013), JFE 108(1) (10.1016/j.jfineco.2013.01.003, **V**) | working-paper abstract read | financials excluded (including them weakens the spread); accounting data lagged at least 6 months; micro and nano caps dominate equal-weight tests |
| Asness, Frazzini, Pedersen (2019), RAST 24(1) (10.1007/s11142-018-9470-2, **V**) | abstract via OpenAlex | US 1957 to 2016, 24 countries from 1989; emerging and price-limited coverage not inspected |
| Sloan (1996), Accounting Review 71(3) (10.2308/tar-9608042309, **V**) | scanned PDF unreadable; sample taken from citing papers | NYSE and AMEX only |
| Walkshausl (2020), J. Asset Mgmt 21(2) (10.1057/s41260-020-00157-2, **V**) | abstract | F-score about 10% a year across developed non-US and emerging markets, all size segments |
| Hanauer and Lauterbach (2019), Emerging Markets Review 38 (10.1016/j.ememar.2018.11.009, **V**) | abstract (RePEc) | 28 emerging markets: cash flow-to-price, gross profitability, composite equity issuance and momentum are pervasive; FF5 definitions less robust |
| Liu, Stambaugh, Yuan (2019), JFE 134(1) (10.1016/j.jfineco.2019.03.008, **V**) | PDF read | China A-shares 2000 to 2016, **uses actual release dates**; drops the smallest 30% as shell-valued; value measured by E/P |
| Cakici, Fabozzi, Tan (2013), EMR 16 (10.1016/j.ememar.2013.03.001, **V**) | abstract | 18 emerging markets 1990 to 2011, value effect strong; local factors beat global |
| Kaur, Seth, Singh (2024), Managerial Finance 50(9) (10.1108/mf-02-2023-0112, **V**) | abstract | India: quality alone fails to deliver risk-adjusted returns; value plus quality does |
| Jacobs and Muller (2020), JFE 135(1) (10.1016/j.jfineco.2019.06.004, **V**) | abstract | 241 anomalies, 39 markets: a reliable post-publication decline only in the US |
| Net-of-cost evidence: Krauss et al. (US low-liquidity universe, 2005 to 2015); Novy-Marx and Velikov (low-turnover anomalies keep net spreads); Hanauer and Kalsbach (emerging markets, net returns need big stocks); Hyde (Australia, small-cap alpha mainly from the short side) | abstracts read by the agent | all say fundamental premia sit in the least liquid stocks and need a liquid universe to survive costs. **No net-of-cost estimate for Vietnam or any other price-limited market was found (Unknown).** |

Do not cite from the agent's source review (a secondary review paper): the Hyde and Deng identifiers it printed (one DOI resolves to an unrelated paper, the other returns 404). Hyde's correct reference is Accounting & Finance 58(2), 10.1111/acfi.12216 (**V**, Crossref lists 2016 online).

### 6.3 Conclusions for the product

- **Display summary:** a simple sector-relative percentile summary (for example E/P, ROE or operating profitability, leverage, F-score components) is acceptable as a **descriptive** aid shown next to the raw metrics, labelled "descriptive, not tested for forward returns in 2023 to 2026", never as a forecast or a probability. Within-industry construction has support (Novy-Marx demeans by industry; Asness et al. use industry effects). No study of how retail users react to such scores was found.
- **Failure modes to design around:** value traps (more than half of high book-to-market firms underperform, per a secondary summary of Piotroski), banks and financials (score separately or not at all), shell-valued and illiquid small caps (flag them visibly), concentration of premia in the least liquid names.
- **Lag convention:** academic studies use at least 6 months (June rule) or actual release dates (Liu, Stambaugh, Yuan); the Vietnamese 90-day audited-annual cap is shorter than the academic rule but is a deadline, not a date, so use the deadline plus slack in section 7 as a fallback and prefer observed dates.
- **Weight of evidence for the research baseline:** weak and old for Vietnam. Fundamental factors should not displace the R06 technical baseline and should enter the ML model only after availability dates are solved (consistent with the Graham note's caution).

## 7. Availability-date policy (proposal for handoff §8.2 and A07)

1. **Display layer (Phase 1):** show the latest figures with the period label and the source, never an availability claim; show "N/A + reason code" for banks' unavailable metrics and for ratios on a non-positive base.
2. **Training layer:** exclude financial features until real or proxied dates exist. If they are introduced, then:
   - `available_date = period_end + deadline`, with 30 / 60 / 90 days (parent-safe) for quarterly / reviewed half-year / audited annual; **Q4 and annual figures at 90 days**; add a fixed slack of 15 days for the late-filer tail; mark rows `PROXY_AVAILABILITY`.
   - For recent listings, do not use any period before the listing date.
   - Exclude firms whose last available period is older than the deadline would allow (a possible stopped filer) from financial-feature rows, and record the exclusion count.
   - Store the vendor vintage date (the crawl date) with each figure and treat it as the real lower bound for first availability when it is later than the proxy. Test A07: a statement published after a decision date must not appear in that decision's snapshot.
3. **Do not mix** parent-only and consolidated series; record the basis once it is established from a sample of published reports (not labelled in the data).

## 8. Impact on the handoff

- **Acceptance checks affected (§14):** **A06** (missing statements → explicit gaps; bank metrics show reason codes), **A07** (availability-date rule above), **A26** (vendor figures are the latest vintage; store the crawl date and never overwrite a past snapshot).
- **Proposed handoff changes (proposal only):**
  - §8.2: "historical ML financial features are conditional on knowing publication dates" → add: "with vnstock Community there is no publication date or vintage; Phase 1 excludes financial features from training and shows a dated display summary".
  - §8.2 bank paragraph: add the observed list of unavailable bank lines.
  - §7.1 Financial observation: add `period_end`, `basis` (consolidated / parent), `vintage_date`, `availability_source` (`PROXY_DEADLINE` or `OBSERVED`).
- **Input for `docs/data_capabilities.md` / ADRs:** updated in this session; a future ADR may fix the proxy policy if the owner wants financial features in training.

## 9. Risks and traps found

- **Late filers and the 90-day proxy:** a proxy date earlier than the true publication date is a look-ahead error, not a conservative one.
- **Q4 standalone ≠ annual minus Q1–Q3 when the audit adjusts figures** (spec trap): the vendor's Q4 is probably derived; restated and audited amounts therefore shift between quarters.
- **Template break:** Circular 99/2025 applies from fiscal years starting in 2026; 2026 quarters use new templates and names (Inferred effect on comparability; recognition changes not checked).
- **Spec premise correction:** Circular 96/2020 took effect on 2021-01-01, not 2020-11-16.
- **Legal sources:** most pages are a mirror and an LLM summariser read them; primary check pending.

## 10. Open questions

- **Answerable later by research:** primary text of Circular 96 Điều 10 and 14 (and whether it has an extension clause for annual statements); whether the replacement circular was issued; insurer regime; exchange listing-rule deadlines; COVID relief for 2019–2020; Circular 99 recognition changes; a measured late-filing rate (could be estimated from scraped announcement dates); a sample check of consolidated vs parent-only basis and of the vendor's company-type detection; the factor studies' own tables for Vietnam (only abstracts or partial texts were read).
- **Needs user input or real credentials:** whether to pay for a tier exposing `filing`/`note` (G3), and whether to collect exchange announcement timestamps.

## 11. Sources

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
| S10 | Vietnamese factor studies and reference papers listed in section 6 (DOIs re-checked via Crossref 2026-11-07; two SSRN identifiers unverified) | papers (agents' reading) | 2026-11-07 |
