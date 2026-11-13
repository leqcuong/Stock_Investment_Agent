"""Build wide panels from the local DB (read-only). Output: panel.pkl (dict of DataFrames dates x symbols)."""
import sqlite3, pandas as pd, numpy as np
c=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro",uri=True)
df=pd.read_sql("select symbol,d,open,high,low,close,volume from daily_bars",c)
sy=pd.read_sql("select symbol,exchange,icb_code_lv2 from symbols",c)
idx=df[df.symbol.isin(['VNINDEX','VN30','HNXINDEX','UPCOMINDEX'])]
df=df[~df.symbol.isin(['VNINDEX','VN30','HNXINDEX','UPCOMINDEX'])]
cal=pd.DatetimeIndex(sorted(pd.to_datetime(idx[idx.symbol=='VNINDEX'].d)))
df['d']=pd.to_datetime(df.d)
print('calendar',len(cal),cal[0],cal[-1],'stock dates not in cal:',(~df.d.isin(cal)).sum())
df=df[df.d.isin(cal)]
P={}
for k in ['open','high','low','close','volume']:
    P[k]=df.pivot(index='d',columns='symbol',values=k).reindex(cal)
ix=idx.copy(); ix['d']=pd.to_datetime(ix.d)
P['idx_close']=ix.pivot(index='d',columns='symbol',values='close').reindex(cal)
P['idx_open']=ix.pivot(index='d',columns='symbol',values='open').reindex(cal)
P['sym']=sy
pd.to_pickle(P,'panel.pkl')
print({k:v.shape for k,v in P.items()})
