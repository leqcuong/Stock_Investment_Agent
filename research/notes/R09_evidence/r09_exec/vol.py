import numpy as np, pandas as pd
ev=pd.read_pickle("ev.pkl"); cal,syms,P=pd.read_pickle("panel.pkl")
C=P['close'].values; V=P['volume'].values
Cn=np.where(V>0,C,np.nan)
r=np.log(pd.DataFrame(Cn).ffill(limit=5)).diff()   # return between traded closes (ffill up to 5 sessions)
sig=r.rolling(20,min_periods=15).std().values
ev['sig']=sig[ev.i.values,ev.j.values]
s=ev[ev.p1m].dropna(subset=['sig'])
print("n",len(s),"sigma20 daily (%) q:",(s.sig.quantile([.05,.25,.5,.75,.95])*100).round(2).to_dict())
print(s.groupby('ex').sig.median().mul(100).round(2).to_dict())
for qv in (0.001,0.005,0.01,0.05):
    imp=s.sig*np.sqrt(qv)*1e4
    print(f"Q/V={qv:.3%}: Y=1 impact bps q25/50/75/95 {np.percentile(imp,[25,50,75,95]).round(1)}")
# actual cap relative to med20 is 0.1% by construction; relative to entry-day volume computed earlier
