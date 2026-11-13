# R10 round 1 answers (perf/drawdown analyst)
Files here: sim_sized.py, sim_sized_log.txt, sim_sized_results.json (multiplier scope test); stale_rules.py, test_stale.py, test_stale_results.txt (6 tests pass); profit_and_equity_demo.py, profit_equity_out.txt; perf_ref.py (copy with the new `gap_unknown` field; the 16 A23 tests still pass).

## Multiplier scope test (O; proxy with sizing-engineer budgets: planned 0.5%, stress 1% at 19.56%, heat 1.5%, joint 3%, name 10%; stop = clip(2 x sigma20, 3%, 12%) EOD; 5 slots; 10-session hold; review20 = 20-session pause then peak reset)
| Variant | Total return | Max DD | Mean exposure | Sessions invested | State changes | Pauses |
|---|---|---|---|---|---|---|
| no rule | +10.3% | 14.0% | 14.8% | 99.9% | 0 | 0 |
| (a) planned only, review20 | +11.0% | 16.0% | 14.0% | 96.6% | 66 | 10 |
| (b) all budgets, review20 | +8.5% | 16.3% | 12.0% | 97.5% | 75 | 11 |
| (a) planned only, peak never reset | +16.8% | 6.6% | 4.1% | 28.2% | 14 | 3 (paused 72%) |
| (b) all budgets, peak never reset | +12.3% | 6.3% | 3.9% | 31.4% | 16 | 1 (paused 69%) |
Binding counts (no rule, per attempted entry): joint 913, stress 218, planned 32, heat 32, name 0, cash 0. So planned binds ~2.6% of binding events: dormant confirmed; joint binds most because 5 slots x ~5% exceed the 15.3% joint cap.
Reading: halving planned only cuts mean exposure by 0.8 pp (5%); halving all four budgets cuts it by 2.8 pp (19%). Neither lowered max drawdown on this path (14.0% -> 16.0 / 16.3%): whipsaw and one path. Only the absorbing variants have a low drawdown, by being out of the market.
