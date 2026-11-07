# R07 probe — `Fundamental.equity.*` on vnstock 5.2.1 Community (2026-11-07)

Input to `research/findings/R07_findings.md`. Probe script and raw frames are outside the repo (session scratchpad); nothing here contains credentials. Symbols probed: FPT and HPG (ordinary), VCB (bank), SSI (securities), BVH (insurance). Calls were spaced 10 s apart (upstream `Crawl-delay`). Labels: **Observed** = seen in a response on this machine.

## Result in one line

The Community tier gives the three statements (balance sheet, income statement, cash flow) for **8 quarters or 8 years**, with **no publication date anywhere**; `filing`, `financial_health` and `note` are not available. So no figure can be placed on a date it became public, and financial features stay out of ML training for now (handoff §8.2, A07).

## What each function returns

| Function | Community tier | Observed |
| --- | --- | --- |
| `balance_sheet` | Yes | long format, columns `period, id, name, order, level, off_balance, unit, value`; unit VND |
| `income_statement` | Yes | long format, same columns without `off_balance` |
| `cash_flow` | Yes | same |
| `financial_health` | **No** — `VNSTOCK_TIER_ROUTE` | not callable |
| `note` | **No** — `VNSTOCK_TIER_ROUTE` | not callable (so no notes-based bank metrics) |
| `filing` | **No** — `VNSTOCK_TIER_ROUTE` ("Plan tiers only, the list included", per its docstring) | not callable; its documented columns are `ticker, doc_url, doc_title, doc_name, year, quarter, period`; for financial reports `period` is a label such as `2026-Q2`, and an issue day (`2026-09-29`) appears only for dated documents (e.g. resolutions). Even on a paid tier it would **not** obviously give the statement publication date. |

## Coverage and basis

- **Quarterly:** exactly 8 periods, `2024-Q4` to `2026-Q3` (`period="quarter"`). Nothing before 2024-Q4, so quarterly features for 2020–2024 cannot be built from this tier.
- **Annual:** exactly 8 periods, `2018` to `2025` (`period="year"`), for all three statements. This covers the 2020–2025 research window with about six annual observations per stock.
- **Quarterly income statement is standalone, not cumulative:** FPT 2025 Q1–Q4 sum equals the annual figure (revenue 70,207,688,944,553 VND, ratio 1.0000; net profit after tax ratio 1.0000).
- **Quarterly cash flow looks standalone:** FPT operating cash flow by quarter (VND bn) 2025-Q1 −2,507; Q2 4,190; Q3 4,344; Q4 4,108 does not accumulate. It is **Inferred**, not proven; the vendor may derive quarters from year-to-date figures, and Q4 may then absorb audit adjustments.
- **Latest period is already filed:** `2026-Q3` exists on 2026-11-07, so the frames hold the **latest vintage**. Earlier periods may have been restated; no vintage history is exposed (A26 concern).
- **Consolidated vs parent-only is not labelled** in any column (R07 trap). It must be verified on a sample against a published report before any ratio is shown.

## Line items by company type (taxonomy chosen automatically from `com_type=None`)

| Type | Balance sheet ids | Income statement ids | Notes |
| --- | --- | --- | --- |
| Ordinary (FPT, HPG) | 21 | 20 (FPT 20 in the 2026-Q3 sample; 160 rows over 8 periods) | has revenue, COGS, gross profit, financial income/expense, associates, selling and G&A expense, operating profit, profit before tax, net profit, parent share, EPS (`IS_BASIC_EARNINGS_PER_SHARE`) |
| Bank (VCB) | 18 | **12** | income statement has only net interest income, net fee income, FX/gold, trading and investment securities gains, other income, corporate income tax, net profit, minority interest, parent profit, basic and diluted EPS. **No provision expense, operating expense, total operating income, profit before tax, interest income or interest expense lines.** Balance sheet has loans to customers, total assets/liabilities/equity but **no customer deposits and no non-performing-loan lines**. |
| Securities (SSI) | **8** (coarse: short/long-term assets, total assets, total liabilities, equity, funding sources) | 18 | very coarse balance sheet |
| Insurance (BVH) | 22 | 21 | premium-based income statement |

Consequences for the bank/securities question (R07 Q4), Observed on this tier: **NPL ratio, CAR, NIM, LDR, CASA, credit cost and cost-to-income are not computable.** Only growth of net interest income, fee income and net profit, ROE, ROA (from equity, total assets and net profit), loan growth, P/B and P/E (with price) can be shown. Securities firms' balance-sheet-based ratios are mostly unavailable.

## Settled rows of the Graham screening table (`Graham_Intelligent_Investor_fit.md`)

| # | Criterion | Result on this tier |
| --- | --- | --- |
| 1 | Size (revenue) | Computable (annual and 8 quarters). Threshold in VND still to choose. |
| 2a, 2b | Current ratio, long-term debt vs net working capital | Computable for ordinary companies (current assets/liabilities in the balance sheet), 8 quarters or 8 years. Not meaningful for banks, securities firms and insurers. |
| 3 | Positive earnings in each of 10 years | **8 years only** (2018–2025). Report as "8 of 8 years" and label the shorter window. |
| 4 | Uninterrupted dividends for 20 years | **Not computable** from statements; corporate-actions crawl not done. |
| 5 | EPS growth over 10 years (3-year averages) | **8 years** only; a 3-year-average comparison is possible (first average 2018–2020, last 2023–2025). Needs EPS per share on a consistent share basis (dilution, splits). |
| 6 | Price ≤ 15 × 3-year average EPS | Possible with annual EPS (3 years); label the basis. |
| 7 | Price ≤ 1.5 × book; P/E × P/B ≤ 22.5 | Possible (equity, EPS, price); watch the units (VND vs thousand VND prices) and shares outstanding. |

## Extended sample (4 more tickers, same day)

| Ticker | Why | Observed |
| --- | --- | --- |
| HNF (UPCoM, thin) | small, illiquid | same shape as large caps: 8 quarters (2024-Q4 to 2026-Q3), 8 years (2018–2025), 21 balance-sheet and 20 income-statement ids |
| GLT (HNX, thin) | small, illiquid | same as HNF |
| AAN (HOSE, listed 2026-05-22) | recent listing | balance sheet 6 quarters (2024-Q4 to 2026-Q3), income statement 7 quarters starting **2024-Q3**, annual only **2023–2025**. The history **before the listing date** is present (it comes from listing documents), so those periods were not public on any decision date before the listing. |
| BCG (HOSE, delisted 2025-10-08) | delisted | statements **are still served**, but only up to the last filed period: 8 quarters **2023-Q1 to 2024-Q4**, annual 2018–2024. No 2025 figures. |

Consequences: (1) small caps behave like large caps, so coverage does not depend on size; (2) a recent listing carries pre-listing figures that must not be used before the listing date; (3) delisted names keep annual data back to 2018, which can reduce survivorship bias for annual features, but their quarterly window ends at the last filing; (4) BCG's last period is 2024-Q4 and HOSE named BCG among companies past the 90-day limit for FY2024 audited statements (R07 findings §3), so "no later data" can mean "stopped filing" and must not be read as zero.

## Not tested

- Whether quarterly figures are later overwritten by audited ones (no vintages), restatement frequency, and the real publication dates (R07 legal research and the owner's tier decide this).
- Whether `financial_health` or `note` on a paid tier would add bank metrics (`PAID/OPTIONAL`, not tested).
- Companies with parent-only reporting and companies with changed fiscal-year ends (9 tickers probed in total).
- Annual-only `period` for `balance_sheet`/`cash_flow` was confirmed for FPT and VCB only.

## Tooling notes

- The symbol is bound by `Fundamental().equity("FPT")`; the methods take no symbol argument. `vnstock doc` shows `balance_sheet(symbol, **kwargs)`, but passing the symbol positionally sets `com_type` and raises `VNSTOCK_INPUT_COMPANY_TYPE`. Likewise `note("FPT")` raises `TypeError`. The real signatures (via `inspect`) are `balance_sheet(com_type=None, *, period=None, lang='vi', drop_empty=False, format='long', source=None)`.
- `period` values are strings (`2026-Q3`) for quarters but integers when read back from CSV for years; normalise the type before comparing.
