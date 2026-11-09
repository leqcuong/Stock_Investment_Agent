import sqlite3, pandas as pd, numpy as np
c=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro",uri=True)
df=pd.read_sql("select symbol,d,open,high,low,close,volume from daily_bars",c)
sy=pd.read_sql("select symbol,exchange,tier from symbols",c)
df=df.merge(sy,on='symbol',how='left')
df=df[df.exchange.isin(['HOSE','HNX','UPCOM','DELISTED'])]
df['d']=pd.to_datetime(df['d'])
df=df.sort_values(['symbol','d']).reset_index(drop=True)
# session calendar = dates where >=50 symbols traded
cnt=df[df.volume>0].groupby('d').size()
cal=pd.DatetimeIndex(cnt[cnt>=50].index).sort_values()
print(len(cal),cal[0],cal[-1])
cal_idx=pd.Series(np.arange(len(cal)),index=cal)
df['sidx']=df['d'].map(cal_idx)
print('rows with no session idx',df.sidx.isna().sum())
df=df[df.sidx.notna()].copy(); df['sidx']=df.sidx.astype(int)
tr=df[df.volume>0].copy()
tr['prev_close']=tr.groupby('symbol').close.shift(1)
tr['prev_sidx']=tr.groupby('symbol').sidx.shift(1)
tr['gap_sess']=tr.sidx-tr.prev_sidx   # 1 = consecutive
# turnover median trailing 20 sessions (full calendar, zeros for no-trade), lagged one session
piv=df.pivot_table(index='sidx',columns='symbol',values='volume',aggfunc='sum')
pc=df.pivot_table(index='sidx',columns='symbol',values='close',aggfunc='last')
tv=(piv.fillna(0)*pc.ffill().fillna(0))*1000.0  # VND, adjusted
med=tv.rolling(20,min_periods=20).median().shift(1)
mm=med.stack().rename('med20').reset_index()
tr=tr.merge(mm,on=['sidx','symbol'],how='left')
tr.to_pickle('tr.pkl'); pd.Series(cal).to_pickle('cal.pkl')
print(tr.shape, tr.med20.notna().mean())
