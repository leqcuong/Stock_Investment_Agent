import sqlite3, pandas as pd, numpy as np
con=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro", uri=True)
print(con.execute("select batch,count(*),count(distinct symbol) from daily_bars group by batch").fetchall())
print(con.execute("select * from meta").fetchall())
df=pd.read_sql("select symbol,d,open,high,low,close,volume from daily_bars",con)
df.to_pickle("daily.pkl")
print(df.shape)
sy=pd.read_sql("select * from symbols",con); sy.to_pickle("sym.pkl")
print(sy.head(), sy.exchange.value_counts())
