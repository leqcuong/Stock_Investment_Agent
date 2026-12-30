# ADR-015 — Price signals describe; they make no plan and change no ranking

- **Status:** Accepted on 2026-12-29 (spec v7, S31–S32). EXPERIMENTAL.
- **Owner's decisions:** own descriptive names (H1); signals are reported on the phone (H2, against the team's proposal to keep them on the screen). Reporting is all H2 was read to mean: a signal creates no buy plan.

## Context

The owner wanted the chart labels of a site they use. Such labels look like advice. The definitions (`SIG-v1`, `analysis/signals.py`) and the rule for judging them were fixed before any result was seen, then measured with the rules of the existing backtest: HOSE, bought at the next open unless at the ceiling, sold at the open ten sessions later, against the average eligible stock of the same day.

The labels: *Có lợi thế* when the 95% range **after** costs is above 0 and at least 4 of 6 segments are positive; *Kém trung bình* when the whole range is below 0 **before** costs; otherwise, or with fewer than 100 sessions, *Chưa có bằng chứng*. "Worse" is judged before costs on purpose: after about 0.9 points of costs nearly everything is negative, which says something about trading, not about the signal.

## Result (development period, 2022-10 to 2025-10, before costs)

| Signal | Excess | 95% range | Times | Verdict |
|---|---|---|---|---|
| Bật từ đáy | −1.20% | −1.71 to −0.69 | 2,270 | Kém trung bình |
| Về EMA10, with volume (*Vừa*) | −0.79% | −1.21 to −0.38 | 1,744 | Kém trung bình |
| Thủng đáy bật | −0.74% | −1.31 to −0.17 | 1,026 | Kém trung bình |
| Vượt đỉnh 20 | −0.43% | −1.02 to +0.15 | 4,600 | Chưa có bằng chứng |
| Mất EMA20 | −0.16% | −0.52 to +0.20 | 5,582 | Chưa có bằng chứng |
| Về EMA10 | −0.12% | −0.50 to +0.27 | 10,549 | Chưa có bằng chứng |
| Vượt EMA20 | −0.01% | −0.33 to +0.31 | 5,242 | Chưa có bằng chứng |
| Dưới EMA10 | +0.19% | −0.27 to +0.65 | 3,446 | Chưa có bằng chứng |
| Tăng nóng | +0.61% | −1.89 to +3.12 | 40 | Chưa có bằng chứng |

No combination of signal and level has an edge. In the short new period (from 2026-11-06) *Bật từ đáy* is at +1.97% over 23 sessions: too few to say anything, and the label does not use it.

## Independent check on older prices

Prices of HOSE and delisted names back to 2015 were downloaded on 2026-12-29, after the rules were fixed, so nobody chose the rules on them. `ai-scanner backtest signals` measured 1,881 sessions from 2015-04-01 to 2022-10-04, 438 names, the same way (excess over the average eligible name after 10 sessions, before costs):

| Signal (level) | Excess | 95% range | Times | Result |
|---|---|---|---|---|
| Bật từ đáy (Lỏng) | −1.64% | −2.29 to −0.99% | 2,434 | Worse than average, as in the development period |
| Bật từ đáy (Vừa) | −3.74% | −5.25 to −2.22% | 237 | Worse than average |
| Thủng đáy bật | −1.46% | −2.34 to −0.59% | 1,182 | Worse than average, as in the development period |
| Mất EMA20 | −0.33% | −0.64 to −0.01% | 6,030 | Worse than average here only |
| Vượt EMA20 (Vừa) | −0.70% | −1.28 to −0.12% | 966 | Worse than average here only |
| Về EMA10 (Vừa) | −0.45% | −1.05 to +0.16% | 1,577 | Not confirmed (−0.79% in the development period) |
| Vượt đỉnh 20 (Lỏng) | +0.98% | +0.28 to +1.69% | 6,588 | +0.08% after costs; −0.43% in the development period |

The other seven combinations show no difference from the average. None of the 14 has an edge after costs, so the decision below stands. Two results hold in both periods: *Bật từ đáy* and *Thủng đáy bật* are followed by worse than average returns. *Vượt đỉnh 20* was better before costs in the older years and not since, which is no reason to act on it.

Limits: the source's adjusted prices did not match the stored ones for 11 symbols, so nothing older was stored for them (HNXINDEX, VN100, GEE, SHB, ACG, AGG, TMS, DAR, DVT, GDA, TQN). HNX and UPCoM names still listed were not downloaded; the measurement covers HOSE only.

## Decision

1. Signals enter neither the ranking, nor the checklist C1–C7, nor a buy plan. Tests hold this.
2. Every place that names a signal of the day also gives its past result: the *Tín hiệu* tab and the phone message.
3. *Bật từ đáy* is drawn in a neutral colour, not green.
4. Fourteen combinations are measured at once, so one can pass by luck. A pass would need its own spec before it could make a plan. Changing a constant means `SIG-v2` and a new measurement.

## Consequences

- The owner gets the look they asked for, together with the evidence against acting on it.
- The weekly `backtest run` repeats the measurement; the figures on the screen follow it.
- The older prices are today's survivors plus the delisted names the source still serves, so survivorship is reduced, not removed.
