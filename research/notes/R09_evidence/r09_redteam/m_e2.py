import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); exg=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
n,m=C.shape
tr=(V>0)&np.isfinite(C)
gate=(M>=1e10)&tr
rows=[]
for ex_ in ('HOSE','HNX','UPCOM'):
    jj=np.where(exg==ex_)[0]
    tot=0;pend=0;pend_by={}
    for j in jj:
        for i in np.where(gate[:,j])[0]:
            e=i+1
            if e+10>=n or not tr[e,j]: continue
            tot+=1
            if not tr[e+10,j]: pend+=1
    print(ex_,"entries",tot,"exit-day (e+10) no trade row/zero vol:",pend,f"{pend/max(tot,1):.3%}")
# by year HOSE: how many days to next tradable session after e+10 when missing
jj=np.where(exg=='HOSE')[0]
gaps=[]
for j in jj:
    for i in np.where(gate[:,j])[0]:
        e=i+1
        if e+30>=n or not tr[e,j]: continue
        if not tr[e+10,j]:
            k=0
            while e+10+k<n-1 and not tr[e+10+k,j]: k+=1
            gaps.append(k)
g=np.array(gaps); print("HOSE pending exits: n",len(g),"days pending median",np.median(g),"p90",np.quantile(g,.9),"max",g.max(), "share>=5",(g>=5).mean().round(3))
