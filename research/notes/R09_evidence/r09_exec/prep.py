import sqlite3, numpy as np, pandas as pd
c=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro",uri=True)
print(c.execute("select batch,count(*),min(d),max(d) from daily_bars group by batch").fetchall())
df=pd.read_sql("select symbol,d,open,high,low,close,volume from daily_bars",c)
sy=pd.read_sql("select symbol,exchange,tier,in_vn100 from symbols",c)
print(sy.exchange.value_counts())
df['d']=pd.to_datetime(df.d)
cal=np.sort(df.d.unique())
print(len(cal),cal[0],cal[-1])
# calendar = sessions where at least 50 symbols have volume>0
cnt=df[df.volume>0].groupby('d').size()
print(cnt.describe()); print(cnt[cnt<100])
df.to_pickle("daily.pkl"); sy.to_pickle("sy.pkl")
print(df.describe())
