import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); exg=sy.exchange.reindex(syms).values
C,V,M=[P[k].values for k in['close','volume','med20']]
n,m=C.shape
tr=(V>0)&np.isfinite(C)
Cf=pd.DataFrame(np.where(tr,C,np.nan)).ffill(limit=5).values
ret=np.abs(C/np.vstack([np.full((1,m),np.nan),Cf[:-1]])-1)
ev=tr&(ret>0.0725)&(ret<=0.1025)
q=pd.PeriodIndex(cal,freq='Q')
res={}
for ex_ in ('HNX','UPCOM'):
    jj=np.where(exg==ex_)[0]
    for lab,(a,b) in {'2020Q1-2023Q3':('2020Q1','2023Q3'),'2023Q4-2026':('2023Q4','2026Q4')}.items():
        qs=[p for p in pd.period_range(a,b,freq='Q')]
        tot=0;det=0
        for p in qs:
            msk=(q==p)
            for j in jj:
                if (tr[msk,j]).sum()>=20 and np.nanmedian(M[msk,j])>=1e10*0+2e9:   # reasonably liquid quarter
                    tot+=1
                    if ev[msk,j].any(): det+=1
        print(ex_,lab,"liquid(>=2bn adj) symbol-quarters:",tot,"with a band-fit tell (|ret| in (7.25,10.25]%):",det,f"= {det/max(tot,1):.1%}")
