import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); exg=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
n,m=C.shape
tr=(V>0)&np.isfinite(C)
dl=np.where(exg=='DELISTED')[0]
print("delisted symbols in panel",len(dl))
rows=[]
for j in dl:
    idx=np.where(np.isfinite(C[:,j]))[0]
    if len(idx)==0: continue
    t=np.where(tr[:,j])[0]
    if len(t)==0: rows.append((syms[j],len(idx),None,None,None,None,None,None,None));continue
    lt=t[-1]; lastrow=idx[-1]
    tail=lastrow-lt
    c=C[lt,j]
    r20=c/C[t[-21],j]-1 if len(t)>21 else np.nan
    r60=c/C[t[-61],j]-1 if len(t)>61 else np.nan
    r5=c/C[t[-6],j]-1 if len(t)>6 else np.nan
    # was gate-pass in the last 120 sessions before last trade?
    liq=np.nanmax(M[max(0,lt-120):lt+1,j]) if lt>=0 else np.nan
    rows.append((syms[j],len(idx),cal[lt],cal[lastrow],tail,r5,r20,r60,liq))
r=pd.DataFrame(rows,columns=['s','nrows','lasttrade','lastrow','tl','r5','r20','r60','maxmed'])
r=r.dropna(subset=['lasttrade'])
print(len(r),"with trades; last trade year:",pd.to_datetime(r.lasttrade).dt.year.value_counts().sort_index().to_dict())
print("stale tail rows>0:",(r.tl>0).sum(), "tail>=5:",(r.tl>=5).sum(), "tail median among >0:",r[r.tl>0].tl.median())
print("r5/r20/r60 to last trade quantiles")
print(r[['r5','r20','r60']].describe(percentiles=[.1,.25,.5,.75,.9]).round(3))
print("share last-20d return <-30%:",(r.r20<-0.3).mean().round(3)," share >+0%:",(r.r20>0).mean().round(3))
li=r[r.maxmed>=1e9]
print("symbols with maxmed20>=1bn:",len(li),"; gate (>=10bn):",(r.maxmed>=1e10).sum())
print(li[['r5','r20','r60']].describe(percentiles=[.1,.5,.9]).round(3))
# events: gate-pass name-sessions (adj>=1e10), entry e, delisting last-trade within hold horizon
cnt_all=0;cnt_del=0;cnt_win=0;rets=[];rets_open=[]
gate=(M>=1e10)&tr
G=np.sum(gate)
Gd=np.sum(gate[:,dl])
print("gate name-sessions total",G,"in delisted symbols",Gd, f"({Gd/G:.3%})")
# for entry at i+1 open, window 11 sessions, delisted last-trade in (e, e+11]
win=0;tot=0; rr=[]; neg=0
for j in dl:
    t=np.where(tr[:,j])[0]
    if len(t)==0: continue
    lt=t[-1]
    for i in np.where(gate[:,j])[0]:
        e=i+1
        if e>=n or not tr[e,j]: continue
        tot+=1
        if e<lt<=e+11 and lt<n-5:
            win+=1; rr.append(C[lt,j]/O[e,j]-1)
rr=np.array(rr)
print("gate-pass entries in delisted symbols with last trade within 11 sessions of entry:",win,"of all gate entries",G,f"= {win/G:.4%}; mean return entry-open -> last traded close {rr.mean():.3f}, median {np.median(rr):.3f}, p10 {np.quantile(rr,.1):.3f}")
