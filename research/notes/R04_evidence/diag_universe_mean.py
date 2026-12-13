import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

pd.set_option("display.width", 200)
CSV = Path(r"D:\AI\VN_Stock_Scanner\data\qlib_csv")
frames = [pd.read_csv(p, usecols=["symbol", "date", "open", "high", "low", "close", "volume"]) for p in CSV.glob("*.csv")]
df = pd.concat(frames)
df["date"] = pd.to_datetime(df["date"])
cal = pd.DatetimeIndex(sorted(df.date.unique()))
W = {k: df.pivot(index="date", columns="symbol", values=k).reindex(cal) for k in ["open", "close", "volume"]}
O, C, V = W["open"], W["close"], W["volume"]

# point-in-time liquidity gate as in the notebook: mean(close*volume, 20) >= 1e7 (rows missing -> NaN skipped by qlib Mean)
turn20 = (C * V).rolling(20, min_periods=1).mean()  # approximates qlib Mean over available rows
gate = turn20 >= 1e7

lab = C.shift(-5) / O.shift(-1) - 1                      # notebook label
lab_oo = O.shift(-6) / O.shift(-1) - 1                   # open t+1 -> open t+6
lab_cc = C.shift(-5) / C - 1                             # close t -> close t+5
intraday = C / O - 1                                     # same-day close/open
gap = O / C.shift(1) - 1                                 # overnight (previous calendar row)
cc1 = C / C.shift(1) - 1

hold = (cal >= "2025-06-25") & (cal <= "2026-10-29")
train = (cal >= "2020-02-06") & (cal <= "2024-01-26")


def stat(x, mask):
    v = x.where(gate).loc[mask].stack()
    return f"mean {v.mean():+.4%}  median {v.median():+.4%}  n {len(v):,}"


for name, mask in [("HOLDOUT 2025-06-25..2026-10-29", hold), ("TRAIN 2020-02..2024-01", train)]:
    print("==", name)
    for k, x in [("label open t+1 -> close t+5 (notebook)", lab), ("open t+1 -> open t+6", lab_oo),
                 ("close t -> close t+5", lab_cc), ("intraday close/open (1 day)", intraday),
                 ("overnight gap open/prev close (1 day)", gap), ("close/prev close (1 day)", cc1)]:
        print(f"  {k:42s} {stat(x, mask)}")

# per-date equal-weight mean then average over dates (what the notebook reports) vs VNINDEX over same dates
perdate = lab.where(gate).mean(axis=1)
print("\nper-date mean of label, holdout:", f"{perdate.loc[hold].mean():+.4%}")

conn = sqlite3.connect(r"file:D:\AI\VN_Stock_Scanner\data\market_daily.sqlite?mode=ro", uri=True)
ix = pd.read_sql_query("select d,open,close from daily_bars where symbol='VNINDEX' order by d", conn, parse_dates=["d"]).set_index("d")
ix = ix.reindex(cal)
ix_lab = ix.close.shift(-5) / ix.open.shift(-1) - 1
ix_cc = ix.close.shift(-5) / ix.close - 1
print("VNINDEX label open t+1->close t+5 holdout mean:", f"{ix_lab.loc[hold].mean():+.4%}",
      "| close->close:", f"{ix_cc.loc[hold].mean():+.4%}",
      "| index total move over holdout:", f"{ix.close.loc[hold].iloc[-1] / ix.close.loc[hold].iloc[0] - 1:+.1%}")
print("VNINDEX intraday close/open mean (holdout):", f"{(ix.close / ix.open - 1).loc[hold].mean():+.4%}",
      "| overnight gap mean:", f"{(ix.open / ix.close.shift(1) - 1).loc[hold].mean():+.4%}")

# equal-weight cumulative of liquid names (close->close, daily rebalanced) vs index over holdout
ew = cc1.where(gate).mean(axis=1).loc[hold]
print("equal-weight liquid names daily close->close, compounded over holdout:", f"{(1 + ew).prod() - 1:+.1%}",
      "| mean/day", f"{ew.mean():+.4%}")

# names per date and label availability
print("\nmean gated names/day (holdout):", round(gate.loc[hold].sum(axis=1).mean(), 1),
      "| share of gated name-days with a label:", f"{(lab.where(gate).loc[hold].notna().sum().sum() / gate.loc[hold].sum().sum()):.1%}")
# open price sanity: how often is open == previous close or open == close (stale-looking)?
g = gate & O.notna()
print("share of gated name-days with open == close:", f"{((O == C) & g).loc[hold].sum().sum() / g.loc[hold].sum().sum():.1%}",
      "| open == prev close:", f"{((O == C.shift(1)) & g).loc[hold].sum().sum() / g.loc[hold].sum().sum():.1%}")
