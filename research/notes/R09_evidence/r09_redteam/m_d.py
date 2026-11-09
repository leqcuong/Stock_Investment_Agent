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
    for j in jj:
        for i in np.where(gate[:,j])[0]:
            if i+1>=n: continue
            rows.append((ex_,cal[i].year,M[i,j],C[i,j]*1000))
r=pd.DataFrame(rows,columns=['ex','yr','med','px'])
r['cap']=0.001*r.med
r['lots']=r.cap/(r.px*100)
print("cap quantiles VND m:",(r.cap.quantile([.05,.25,.5,.75,.95])/1e6).round(1).tolist())
print("share <1 lot (adj px):",(r.lots<1).mean().round(4)," <3 lots:",(r.lots<3).mean().round(4))
print(r.groupby('yr').apply(lambda x: pd.Series({'n':len(x),'<1lot':(x.lots<1).mean(),'<3lots':(x.lots<3).mean(),'median cap m':x.cap.median()/1e6})).round(3))
print(r.groupby('ex').apply(lambda x: pd.Series({'n':len(x),'<1lot':(x.lots<1).mean(),'<3lots':(x.lots<3).mean(),'median cap m':x.cap.median()/1e6})).round(3))
# if raw price is 1/f higher with f=0.69 (median 2021) -> lots at raw
for f in (1.0,0.69,0.31):
    print("f",f,"share <1 lot",((r.cap/(r.px/f*100))<1).mean().round(4),"<3",((r.cap/(r.px/f*100))<3).mean().round(4))
# equity scenarios: target position = 10% E (0.5% risk/5% stop = 10%E, name cap 10%) ; binding share of cap
for E in (2e8,5e8,1e9,5e9,2e10):
    tgt=0.10*E
    bind=(r.cap<tgt).mean()
    eff=np.minimum(r.cap,tgt).mean()/tgt
    print(f"E={E/1e6:.0f}m target pos {tgt/1e6:.0f}m: cap binds in {bind:.1%} of events; mean realised/target size {eff:.2f}")
# what E makes median event unconstrained: 10*cap => 
print("equity at which cap binds for median event: VND %.0f m"%(10*r.cap.median()/1e6))
# 3-position heat: max invested at 5% stop with 1.5% heat = 30% of E
