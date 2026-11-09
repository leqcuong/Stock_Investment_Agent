import numpy as np, pandas as pd
r=pd.read_pickle("atc_rows.pkl"); h=r[r.ex=='HOSE'].copy()
h['ret']=h.dc/h.pc-1
fl=h[h.ret<=-(h.band-0.0025)]
print("HOSE floor-close days (tol 0.25pp) n",len(fl),"open also at floor",np.mean(fl.op/fl.pc-1<=-(fl.band-0.0025)).round(3),"high==low",np.mean(fl.hi==fl.lo).round(3),"ATC vol>0",np.mean(fl.atc_vol>0).round(3),"order/ATC turnover q50/90",fl.ord_atc.quantile([.5,.9]).round(3).tolist() if 'ord_atc' in fl else None)
h['ord_atc']=h.cap/h.atc_turn.replace(0,np.nan)
fl=h[h.ret<=-(h.band-0.0025)]; ce=h[h.ret>=(h.band-0.0025)]
print("floor-close: order/ATC turnover q50/90",fl.ord_atc.quantile([.5,.9]).round(3).tolist(),"ceiling-close:",ce.ord_atc.quantile([.5,.9]).round(3).tolist(), "n",len(fl),len(ce))
print("close-at-limit shares with 0.25pp tol: ceil %.4f floor %.4f"%((h.ret>=h.band-0.0025).mean(),(h.ret<=-(h.band-0.0025)).mean()))
# lock run lengths: daily-only, full period, HOSE gate-pass names
cal,syms,P=pd.read_pickle("panel.pkl"); sy=pd.read_pickle("sy.pkl").set_index('symbol'); ex=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
pc=np.vstack([np.full((1,C.shape[1]),np.nan),C[:-1]])
ret=C/pc-1
tr=(V>0)&~np.isnan(C)
rig=tr&(H==L)&(ret<=-(0.07-0.0025))&(M>=1e10)   # HOSE-band one-price floor day (rigid), liquid
rig&=(ex=='HOSE')[None,:]
runs=[]
for j in np.where(rig.any(0))[0]:
    x=rig[:,j]; i=0
    while i<len(x):
        if x[i]:
            k=i
            while k+1<len(x) and x[k+1]: k+=1
            runs.append(k-i+1); i=k+1
        else: i+=1
runs=np.array(runs); print("HOSE liquid rigid-floor runs: n",len(runs),"run length distribution:",{k:int((runs==k).sum()) for k in range(1,8)},">=8:",int((runs>=8).sum()))
for k in (2,3,4,5): print(f"P(run>={k})={np.mean(runs>=k):.3f}",end='; ')
print()
# also, any consecutive floor-edge close (not nec. one-price) runs
fc=tr&(ret<=-(0.07-0.0025))&(M>=1e10)&(ex=='HOSE')[None,:]
runs2=[]
for j in np.where(fc.any(0))[0]:
    x=fc[:,j]; i=0
    while i<len(x):
        if x[i]:
            k=i
            while k+1<len(x) and x[k+1]: k+=1
            runs2.append(k-i+1); i=k+1
        else: i+=1
runs2=np.array(runs2); print("floor-edge CLOSE runs n",len(runs2),{k:int((runs2==k).sum()) for k in range(1,8)})
for k in (2,3,4,5): print(f"P(run>={k})={np.mean(runs2>=k):.3f}",end='; ')
