import numpy as np, pandas as pd
df=pd.read_pickle("daily.pkl"); sy=pd.read_pickle("sy.pkl")
sy=sy[sy.exchange!='INDEX']
df=df[df.symbol.isin(sy.symbol)]
cal=pd.DatetimeIndex(np.sort(df.d.unique()))
syms=sorted(df.symbol.unique())
P={}
for f in ['open','high','low','close','volume']:
    P[f]=df.pivot(index='d',columns='symbol',values=f).reindex(index=cal,columns=syms)
turn=(P['close']*1000*P['volume']).fillna(0.0)
med20=turn.rolling(20,min_periods=20).median()
P['turn']=turn; P['med20']=med20
pd.to_pickle((cal,syms,P),"panel.pkl")
gate=(med20>=1e10)
print("gate pass per session (median):",gate.sum(axis=1).median(), "name-sessions",gate.values.sum())
m=cal>=pd.Timestamp("2023-09-11")
print("from 1m start: name-sessions",gate.values[m].sum(),"distinct symbols",gate.loc[m].any().sum(), "median pass/sess",gate.loc[m].sum(axis=1).median())
print("all-period distinct symbols",gate.any().sum())
