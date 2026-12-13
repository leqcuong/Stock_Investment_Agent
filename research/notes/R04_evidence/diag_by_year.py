import sqlite3, pandas as pd, numpy as np
from pathlib import Path
CSV=Path(r"D:\AI\VN_Stock_Scanner\data\qlib_csv")
df=pd.concat([pd.read_csv(p) for p in CSV.glob("*.csv")]); df["date"]=pd.to_datetime(df["date"])
cal=pd.DatetimeIndex(sorted(df.date.unique()))
P={k:df.pivot(index="date",columns="symbol",values=k).reindex(cal) for k in ["open","close","volume"]}
O,C,V=P["open"],P["close"],P["volume"]
gate=((C*V).rolling(20,min_periods=1).mean()>=1e7)&O.notna()
gap=O/C.shift(1)-1; intra=C/O-1
eq_prev=(O==C.shift(1)); eq_c=(O==C)
conn=sqlite3.connect(r"file:D:\AI\VN_Stock_Scanner\data\market_daily.sqlite?mode=ro",uri=True)
ix=pd.read_sql_query("select d,open,close from daily_bars where symbol='VNINDEX' order by d",conn,parse_dates=["d"]).set_index("d").reindex(cal)
rows=[]
for y in range(2020,2027):
    m=(cal.year==y)
    g=gate.loc[m]; n=g.sum().sum()
    rows.append(dict(year=y,names_per_day=round(g.sum(axis=1).mean(),0),
        gap_mean=gap.where(gate).loc[m].stack().mean(), intraday_mean=intra.where(gate).loc[m].stack().mean(),
        open_eq_prev_close=(eq_prev&gate).loc[m].sum().sum()/n, open_eq_close=(eq_c&gate).loc[m].sum().sum()/n,
        idx_gap=(ix.open/ix.close.shift(1)-1).loc[m].mean(), idx_intraday=(ix.close/ix.open-1).loc[m].mean(),
        idx_year_move=ix.close.loc[m].iloc[-1]/ix.close.loc[m].iloc[0]-1))
pd.set_option("display.width",220)
t=pd.DataFrame(rows).set_index("year")
for c in ["gap_mean","intraday_mean","idx_gap","idx_intraday"]: t[c]=(t[c]*100).round(3)
for c in ["open_eq_prev_close","open_eq_close","idx_year_move"]: t[c]=(t[c]*100).round(1)
print(t.to_string())
