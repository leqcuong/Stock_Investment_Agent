# Independent verification of R02, R03 and R06 — 2026-11-07

Scope: R03 and R06 were written by another agent; R02 by this project's research agent. Each was re-checked by (a) two independent web fact-checkers (R06 bibliography, R03 market rules) and (b) measurements against the local database (2,479,049 daily rows, 29.4 M 1-minute rows, crawled 2026-11-06/07). Scratch scripts are outside the repo. Nothing in the reports was edited except the R02 banner.

## Result in one line

No fabricated citation or invented rule was found. R06's bibliography is real, R03's ordinary market rules match primary text and our data. The weak points are three things R03/R06 already flagged as open (tax text, exchange regulation on the official sites, historical effective dates) plus two things neither report knew (HNX→HOSE migration, thin liquid universe).

## R06 bibliography (agent check, Crossref + RePEc/arXiv/NBER)

| Item | Verdict |
| --- | --- |
| P01–P12 and the two SHAP papers | All exist; DOI, title, authors, year and venue match. Abstract-level claims match for all. |
| Full-text depth | Only P06 and P10 were read in full by the checker; P01–P05, P08, P09, P11, P12 abstract-only, as R06 itself states. |
| Vietnam share | 5 of 12 (P01–P05). Only P02 is in a mainstream indexed journal; P03 is a 5-page local-journal paper; P04/P05 are SSRN working papers. Evidence weight for Vietnam is therefore low. |
| Small defects | P01 and P03 citations omit the journal; the P01 DOI contains literal parentheses and needs URL-encoding; the P04 "duplicate" SSRN id is inferred from identical text, not a stated relation; the P01 "strongest at 5 days" is a paraphrase of "best to limit trading and holding to 5 days". |
| Missed studies (checker found, not yet read by us) | Tran Viet Ha (2007) price limits and herding, OSF 10.31219/osf.io/6ru75; Nguyen & Tran (2020) MACD/moving-average profitability on Vietnamese stocks, DOI 10.17654/as060020147 (closest to the SMA rule); Vo (2011) foreign ownership and liquidity, SSRN 1777214. |

## R03 market rules

| Claim | Verdict | Basis |
| --- | --- | --- |
| Ordinary bands HOSE ±7%, HNX ±10%, UPCoM ±15%; first day ±20/30/40% | **Verified** | Exchange rule text (Decision 17/QĐ-HĐTV, 34/QĐ-HĐTV, copies hosted by a broker). **Data:** the 99th percentile of one-day close changes is 0.070 / 0.100 / 0.150, exactly the bands (610k, 326k, 497k traded-day pairs). Exceedances (0.2% HOSE, 0.2% HNX, 0.7% UPCoM) are consistent with listing days, ex-dates and stocks that moved venue. |
| Ticks (HOSE 10/50/100 tiers, HNX and UPCoM 100), lot 100, HOSE max 500,000 | **Verified** | Same rule text. HNX/UPCoM maximum order not established. |
| Sessions | **Verified, one conflict closed** | HNX after-hours is 10 minutes periodic then 5 minutes continuous (14:45–14:55, 14:55–15:00), so R03's open conflict resolves that way (secondary article). **Data:** 1m bars span 08:58–15:00; UPCoM has 139k bars after 14:45, HNX only 496, HOSE 18k of 23.2 M (negotiated/auction prints). |
| KRX go-live | **Closed** | HOSE moved to KRX on 2025-05-05; MP became MTL. |
| 2026 closures (14 weekdays) | **Verified (settlement calendar)** | VSDC notices match. **Data:** all 13 closure dates up to 2026-11-05 have no VNINDEX session, and no other 2026 weekday is missing. 2026-11-24 (Culture Day) is future and no HOSE/HNX trading notice was found: the exchanges' closure that day is unconfirmed. |
| T+2; Circular 145/2026/TT-BTC (effective 2026-11-16) | **Partly** | Circular exists and replaces Circular 119/2020 on registration, custody, clearing and settlement (CCP framework, clearing fund). Nothing found that changes T+2. CCP start reported as early 2027. Circular text and VSDC Decision 39 not read. |
| Sale tax 0.1% of sale value | **Partly** | Kept under the new PIT law (effective 2026-07-01) per a Ministry draft and a derivatives-only summary of Decree 253/2026 and Circular 87/2026; the primary text for ordinary shares was not retrieved. Cash dividend 5% per MISA summary only. Stock-dividend tax unverified. **Weakest-sourced item.** |
| TCBS 0.03% total fee, custody 0.3 VND/share/month | **Partly** | Pages returned 403 to the checker; a search summary supports the "exchange fee included" reading but dates the schedule 2023-07-27, not 2025-07-01. Date unresolved. |
| UPCoM negotiated tick | **Conflict closed (leaning)** | Regulation text: negotiated tick 1 đồng; continuous tick 100. |
| Newer rule text | **New** | UPCoM regulation 34/QĐ-HĐTV was replaced by 23/QĐ-HĐTV of 2025-04-18 (effect tied to the new IT system). The listed-securities regulation was reissued in 2025 as 22/QĐ-HĐTV (search summary only). R03 cites 2022 text; effective-date alignment still needs primary documents. |

## Facts neither R03 nor R06 knew

1. **HNX equities are reported to move to HOSE.** One secondary source (Circular 139/2025/TT-BTC of 2025-12-30): last HNX trading day 2026-12-23, first HOSE session 2026-12-28. A summary also says UPCoM stocks must move by 2026-12-31 (unconfirmed). If true, "HNX ±10%" and our tier-3 grouping end within two months. Needs a primary source before any universe or band rule is frozen.
2. **The liquid universe is small.** Using median over the last 20 sessions of adjusted close × volume ≥ VND 10bn (R06's gate, with R06's reservation that adjusted price is not matched turnover, so counts are a lower-bound style estimate):

| Date | Pass | HOSE / HNX / UPCoM / delisted | In today's VN100 |
| --- | --- | --- | --- |
| 2020-12-30 | 127 | 101 / 12 / 11 / 3 | 66 |
| 2021-12-30 | 238 | 156 / 36 / 37 / 9 | 81 |
| 2022-12-30 | 128 | 107 / 13 / 7 / 1 | 77 |
| 2023-12-29 | 131 | 111 / 14 / 5 / 1 | 84 |
| 2024-12-31 | 147 | 119 / 20 / 7 / 1 | 87 |
| 2025-12-31 | 140 | 124 / 10 / 6 / 0 | 94 |
| 2026-11-05 | 139 | 118 / 12 / 9 / 0 | 91 |

R06 left this count "Unknown". It implies roughly 130–240 names per session, about 220k name-sessions over the whole period, strongly overlapping 10-session labels, and a universe where ~90 of ~140 are already in today's VN100. This should drive R08 (effective sample size, purge width) and R06's N ≥ 10 rule (satisfied) and 90th-percentile cut (about 13 names, then at most 5 candidates).

## Data-side defects noticed

- VN30 index has 1,706 sessions vs 1,707 for the other indices: 2025-04-04 is missing from the VN30 series.
- 34 delisted tickers have no prices at all: 25 unknown to the provider plus 9 that returned empty (the earlier "25 unknown, 213 of 238 covered" counted completed jobs, not tickers with rows; corrected 2026-11-09 from the database: 204 of 238 delisted have bars). R08 repeats the 213 figure, which came from our bundle. MES/PX1 identical series.
- R02 sections 1–7 predate the crawl; a banner now lists superseded statements. R06 cites R02 at commit edca46d (before Addenda D–F); its zero-volume figure (21%) is now 32.5%.

## Not verified by anyone

HOSE/HNX official sites (unreachable), TCBS pages (403), thuvienphapluat (403); primary text of the PIT law/decree; VSDC Decision 39 attachments; stock-dividend tax; HNX/UPCoM maximum order size; whether the exchanges close on 2026-11-24; historical (pre-2025) rule effective dates, which matters for a backtest from 2020.

## R08 findings (written by another agent) — verification, 2026-11-07

Method: two independent fact-checkers (S01–S10 and S11–S17; Crossref, arXiv, author and publisher pages, LightGBM v4.6.0 docs) plus a re-run of the document's own arithmetic and a Monte Carlo check by the lead. Scratch scripts are outside the repo. R08 was not edited.

**Result in one line:** no invented citation, no DOI or arXiv id resolves to a different work, every LightGBM claim matches the v4.6.0 pages, and every number in §4.3 and §4.7 reproduces. A handful of bibliographic gaps and two over-simplified descriptions need fixing before R08 is cited elsewhere.

| Check | Verdict |
| --- | --- |
| Bibliography S01–S17 | All exist; titles, authors, years, DOIs and arXiv versions match (S06 Crossref 10.2307/1913610; S07 10.3905/jpm.2014.40.5.094; S09 10.1111/1468-0262.00152; S10 10.1198/073500105000000063; S13 10.1145/3287560.3287596; S15 arXiv 2110.13716v2; S16 10.1145/3292500.3330647). |
| LightGBM claims (S02–S05, v4.6.0) | All confirmed: integer relevance labels for `lambdarank`/`rank_xendcg`, `label_gain` default `0,1,3,7,…`, `lambdarank_truncation_level` 30, `group` with `sum(group)=n_samples`, NaN handling, leaf-wise complexity controls. |
| Power and multiple-testing arithmetic (§4.3, §4.7) | **Reproduced exactly**, including the Newey–West factors 6.70 / 8.43 / 9.20 / 9.46 for lags 9 / 20 / 40 / 60, the 7,849 / 1,963 / 873 dates, and the Bonferroni table. |
| Split arithmetic (§4.4) | Consistent with the data: 1,707 sessions, label end at t+11, last mature decision S[1695], holdout S[1318]–S[1695], development S[551]–S[1306], 520 usable training dates at the first boundary (≥ 504 required). |
| Assumed design effect D = 10 | Lead's Monte Carlo (synthetic, 150 names, 1,700 dates, 10-session overlapping labels, AR(1) scores, iid returns): measured D = 0.7 (independent scores), 3.1 (φ=0.5), 6.9 (φ=0.9), 7.3 (φ=0.97). So D = 10 is **conservative in an idealised world**. It omits cross-sectional correlation and regime clustering, which can raise D; the document already says D = 10 is a planning approximation. |

Problems to fix (none changes a conclusion):
1. **S14 (Gu–Kelly–Xiu) is listed among "three China studies"**; it is a US-equity paper (AQR page says nothing about China). Give it its own label and add the journal reference (Review of Financial Studies 33(5), 2223–2273, 2020, DOI 10.1093/rfs/hhaa009). "May 30, 2020" is the AQR posting date.
2. **S16 (AlphaStock):** the experiments charge a flat 0.1% transaction cost, hold monthly and are long-only in China; the document only says the basic formulation ignores costs.
3. **S17** is Leippold, Wang and Zhou, *Journal of Financial Economics* 145(2), 64–82, 2022, DOI 10.1016/j.jfineco.2021.08.017; the bibliography gives neither authors nor journal. Its sample and method were not checked (publisher page returned 403).
4. **S11 (arch):** "rendered version 7.2.0" could not be confirmed; the docs show the 7.2 line and PyPI's latest is 8.0.0 (2025-10-21).
5. **S13:** the 13-item model card is a project adaptation, not Mitchell's nine sections (Model Details, Intended Use, Factors, Metrics, Evaluation Data, Training Data, Quantitative Analyses, Ethical Considerations, Caveats and Recommendations).
6. **S06:** the academic-hosted PDF is a scan with no text layer; the Bartlett weight 1 − j/(L+1) was confirmed only from a secondary source, and the claim that pages 703–704 were inspected as images could not be reproduced. **S09:** the Wiley page returned 403 (abstract confirmed on RePEc and econometricsociety.org). **S07:** the row says the PDF timed out, but it opened for the checker. **S08:** Crossref gives 2016 online; the author page gives JCF 20(4), 2017.
7. HIST predicts next-day returns (IC, Rank IC, Precision@N) and AlphaStock is a reinforcement-learning strategy evaluated on Sharpe-type metrics, so "three China studies concern cross-sectional ranking" is only loosely true.

Not checked: the full text of S07 (DSR formula and sample-size assumptions), S17's method, S01's chapters.
