import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
ev=pd.read_pickle('../r09_exec/ev.pkl')
O,H,L,C,V=[P[k].values for k in['open','high','low','close','volume']]
ev=ev[(ev.ex=='HOSE')&ev.entry_traded].copy(); ev['e']=ev.i+1
n=len(cal); ev=ev[ev.e+12<n]; ev=ev[ev.date>=pd.Timestamp('2022-08-25')]
res=[]
for t in (0.03,0.05,0.10):
    for e,j in zip(ev.e.values,ev.j.values):
        o=O[e,j]
        if not o>0: continue
        tgt=o*(1+t); k=None
        for kk in range(0,10):
            if V[e+kk,j]>0 and H[e+kk,j]>=tgt: k=kk;break
        if k is None: continue
        naive=max(tgt, O[e+k,j]) if O[e+k,j]>tgt else tgt
        if k<=1: atc=C[e+2,j]; opn=O[e+3,j]
        else: continue
        res.append((t,naive/o-1,atc/o-1,opn/o-1))
r=pd.DataFrame(res,columns=['t','naive','atc','open3'])
tot={t:0 for t in (0.03,0.05,0.10)}
for t in tot:
    # all first-touch (any k) count
    c=0
    for e,j in zip(ev.e.values,ev.j.values):
        o=O[e,j]
        if not o>0: continue
        if any(V[e+kk,j]>0 and H[e+kk,j]>=o*(1+t) for kk in range(10)): c+=1
    tot[t]=c
for t,x in r.groupby('t'):
    print(f"target {t}: first touch at k<=1: {len(x)} of {tot[t]} touches ({len(x)/tot[t]:.1%}); naive fill mean {x.naive.mean():.4f}; ATC T+2 mean {x.atc.mean():.4f}; T+3 open mean {x.open3.mean():.4f}; ATC-naive p10 {(x.atc-x.naive).quantile(.1):.4f}, share ATC below entry {(x.atc<0).mean():.3f}")
