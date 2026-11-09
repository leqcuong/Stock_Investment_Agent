import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); ex=sy.exchange.reindex(syms).values
C,V,M=[P[k].values for k in['close','volume','med20']]
n,m=C.shape
tr=(V>0)&np.isfinite(C)
Cf=pd.DataFrame(np.where(tr,C,np.nan)).ffill(limit=5).values
r20=Cf/np.roll(Cf,20,axis=0)-1
sma50=pd.DataFrame(Cf).rolling(50,min_periods=40).mean().values
gate=(M>=1e10)&(ex=='HOSE')[None,:]&tr
S=np.zeros((n,m),bool)
for i in range(60,n):
    g=np.where(gate[i])[0]
    if len(g)<20: continue
    rk=pd.Series(r20[i,g]).rank(pct=True).values
    S[i,g]=(rk>=0.9)&(Cf[i,g]>sma50[i,g])
tot=S.sum()
# repeat within previous 10 sessions
cs=np.cumsum(S,axis=0)
prev=np.vstack([np.zeros((1,m),int),cs[:-1]])
prev10=prev-np.vstack([np.zeros((10,m),int),prev[:-10]])
rep=(S&(prev10>0)).sum()
print("top-decile+trend signals",tot,"with same-name signal in previous 10 sessions:",rep,f"= {rep/tot:.1%}")
# avg simultaneous signals per day
print("signals per day mean",S.sum(axis=1)[60:].mean().round(1),"median",np.median(S.sum(axis=1)[60:]))
