import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
ev=pd.read_pickle('../r09_exec/ev.pkl')
O,H,L,C,V=[P[k].values for k in['open','high','low','close','volume']]
ev=ev[(ev.ex=='HOSE')&ev.entry_traded].copy()
ev['e']=ev.i+1
n=len(cal)
ev=ev[ev.e+12<n]
print("events",len(ev), "by year", ev.date.dt.year.value_counts().sort_index().to_dict())
reg_cut=pd.Timestamp('2022-08-25')
rows=[]
for s in (0.03,0.05,0.07):
    for e,j,d in zip(ev.e.values,ev.j.values,ev.date.values):
        o=O[e,j]
        if not (o>0): continue
        stop=o*(1-s)
        k=None
        for kk in range(0,10):
            l=L[e+kk,j]; 
            if V[e+kk,j]>0 and l<=stop: k=kk;break
        if k is None: continue
        # naive fill: stop price, or open if gap
        op=O[e+k,j]
        naive=stop if op>stop or k==0 else min(op,stop)
        naive=min(op,stop) if (V[e+k,j]>0 and op<stop) else stop
        new=pd.Timestamp(d)>=reg_cut
        # earliest eligible sale: new regime T+2 close => day index 2 close; old T+3 open => day index 3 open
        if new:
            elig_day=2; elig_px=C[e+2,j]
            # triggered k; executes at next open k+1 if eligible else first eligible
            if k+1>=3: ex_px=O[e+k+1,j]; ex_k=k+1; kind='open'
            elif k+1==2: ex_px=C[e+2,j]; ex_k=2; kind='ATC_T2'   # T+2 open not allowed
            else: ex_px=C[e+2,j]; ex_k=2; kind='ATC_T2'
        else:
            if k+1>=3: ex_px=O[e+k+1,j]; ex_k=k+1; kind='open'
            else: ex_px=O[e+3,j]; ex_k=3; kind='open_T3'
        rows.append((s,k,pd.Timestamp(d).year,new,naive/o-1,ex_px/o-1,kind,V[e+ex_k,j]>0 if True else 0))
r=pd.DataFrame(rows,columns=['s','k','yr','new','naive','elig','kind','trd'])
print(len(r))
g=r.groupby(['s']).apply(lambda x: pd.Series({'n':len(x),'k0':(x.k==0).mean(),'k1':(x.k==1).mean(),'k2':(x.k==2).mean(),'k<=1':(x.k<=1).mean()}))
print(g.round(3))
r['delta']=r.elig-r.naive
for s,x in r.groupby('s'):
    early=x[x.k<=1]
    print(f"stop {s}: first-touch k<=1 n={len(early)}; mean naive {early.naive.mean():.4f}; mean eligible-exit {early.elig.mean():.4f}; mean delta {early.delta.mean():.4f}; p10 delta {early.delta.quantile(.1):.4f}; share eligible-px above stop (recovered) {(early.elig>-s).mean():.3f}; share where eligible exit >2pp worse than stop {(early.delta<-0.02).mean():.3f}")
    # as share of ALL events (need n events)
print("events total (stop-triggered subset only). Over-all-events avg cost: use n_ev")
# also compare new vs old regime for k<=1
for s,x in r.groupby('s'):
    for nw,y in x[x.k<=1].groupby('new'):
        print(s,'new' if nw else 'old',len(y),'delta mean',round(y.delta.mean(),4),'p10',round(y.delta.quantile(.1),4))
