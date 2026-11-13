"""Illustration (O): distribution of ATR20/close and 2x/3x ATR stop distance on liquid HOSE names, last 250 sessions. Read-only."""
import sqlite3, numpy as np, pandas as pd
c = sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro", uri=True)
b = pd.read_sql("select symbol,d,high,low,close,volume from daily_bars where d>='2025-06-01' and symbol in (select symbol from symbols where exchange='HOSE')", c)
out = []
for s, g in b.groupby("symbol"):
    g = g.sort_values("d")
    if len(g) < 200: continue
    pc = g.close.shift(1)
    tr = pd.concat([g.high - g.low, (g.high - pc).abs(), (g.low - pc).abs()], axis=1).max(axis=1)
    atr = tr.rolling(20).mean() / g.close
    turn = (g.close * 1000 * g.volume).rolling(60).median()
    out.append(pd.DataFrame({"s": s, "d": g.d, "atrp": atr, "turn": turn}))
o = pd.concat(out).dropna(); o = o[o.turn >= 1e10]
q = o.atrp.quantile([.1, .25, .5, .75, .9]).round(4)
print("n obs", len(o), "names", o.s.nunique()); print("ATR20/close quantiles\n", q.to_string())
for k in (1.5, 2, 3): print(f"{k}xATR stop distance quantiles:", (k * q).round(3).tolist())
