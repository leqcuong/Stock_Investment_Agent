import pandas as pd, numpy as np
tr=pd.read_pickle(r"..\r09_rules\tr.pkl")
tr=tr[tr.exchange.isin(['HOSE','HNX','UPCOM'])].sort_values(['symbol','sidx']).copy()
tr['lr']=np.log(tr.close/tr.prev_close)
tr['sig']=tr.groupby('symbol').lr.transform(lambda s:s.shift(1).rolling(20,min_periods=15).std())
tr=tr[(tr.sig>0)&tr.lr.notna()]
tr['zz']=tr.lr/(tr.sig*np.sqrt(tr.gap_sess))
tr['age']=tr.gap_sess-1     # missing sessions between traded rows = stale age at the first new trade
for name,m in (("liquid(med20>=10bn)",tr.med20>=1e10),("all traded rows",tr.med20.notna())):
    print("\n",name)
    for lo,hi in ((0,0),(1,1),(2,4),(5,19),(20,999)):
        s=tr[m&(tr.age>=lo)&(tr.age<=hi)].zz
        if len(s)>50: print(f" age {lo}-{hi}: n={len(s)}  downside z quantiles 5%,2.5%,1%: {s.quantile(.05):.2f} {s.quantile(.025):.2f} {s.quantile(.01):.2f} | upside 95%: {s.quantile(.95):.2f}")
# stale-age distribution among liquid names: how often does a liquid name have a missing row?
L=tr[tr.med20>=1e10]
print("\nliquid rows with age>=1 :",round((L.age>=1).mean(),4)," age>=5:",round((L.age>=5).mean(),5))
