import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
ev=pd.read_pickle('../r09_exec/ev.pkl')
O,H,L,C,V=[P[k].values for k in['open','high','low','close','volume']]
ev=ev[(ev.ex=='HOSE')&ev.entry_traded&(ev.date>=pd.Timestamp('2022-08-25'))].copy(); ev['e']=ev.i+1
n=len(cal); ev=ev[ev.e+12<n]
for s in (0.03,0.05,0.07):
    latch=[];reev=[];base=[]
    for e,j in zip(ev.e.values,ev.j.values):
        o=O[e,j]
        if not o>0: continue
        stop=o*(1-s); k=None
        for kk in range(0,10):
            if V[e+kk,j]>0 and L[e+kk,j]<=stop: k=kk;break
        if k is None or k>1: continue
        px2=C[e+2,j]; 
        o10=O[e+10,j]
        if not (V[e+10,j]>0): continue
        latch.append(px2/o-1)
        # re-evaluate at T+2 close: exit only if close <= stop else hold to day-10 open (ignoring further stops)
        reev.append(px2/o-1 if px2<=stop else o10/o-1)
        base.append(o10/o-1)
    latch,reev,base=map(np.array,(latch,reev,base))
    print(f"stop {s}: n={len(latch)} latched exit mean {latch.mean():.4f} sd {latch.std():.4f} p5 {np.quantile(latch,.05):.4f} | re-evaluated {reev.mean():.4f} sd {reev.std():.4f} p5 {np.quantile(reev,.05):.4f} | never-stop (day10 open) {base.mean():.4f} p5 {np.quantile(base,.05):.4f}")
