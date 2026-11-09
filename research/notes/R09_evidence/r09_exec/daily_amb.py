import numpy as np, pandas as pd
ev=pd.read_pickle("ev.pkl"); cal,syms,P=pd.read_pickle("panel.pkl")
O,H,L,C,V=[P[k].values for k in['open','high','low','close','volume']]
n=len(cal)
e=ev[ev.entry_traded].copy(); e['e']=e.i+1; e=e[e.e+10<=n-1]
K=10
idx=e.e.values[:,None]+np.arange(K)[None,:]; j=e.j.values[:,None]
oo,hh,ll,cc,vv=O[idx,j],H[idx,j],L[idx,j],C[idx,j],V[idx,j]
valid=(vv>0)&~np.isnan(hh); E=O[e.e.values,e.j.values][:,None]
e['yr']=cal[e.e.values].year
print("N events full period",len(e))
print("year | share of events with an ambiguous (both-hit, non-gap) bar in first-event day, combos s3/t5 and s5/t5")
kk=np.arange(K)[None,:]
for (s,t) in [(.03,.05),(.05,.05),(.05,.10)]:
    stop=E*(1-s); tgt=E*(1+t)
    gapS=(kk>=1)&(oo<=stop)&valid; gapT=(kk>=1)&(oo>=tgt)&valid
    hs=(ll<=stop)&valid&~gapS&~gapT; ht=(hh>=tgt)&valid&~gapS&~gapT
    any_=gapS|gapT|hs|ht; has=any_.any(1); k1=np.argmax(any_,1); r=np.arange(len(e))
    both=has&hs[r,k1]&ht[r,k1]
    e['b']=both
    print(f"s={s} t={t} all-period ambiguous share {both.mean():.5f}; entry-day both {np.mean(hs[:,0]&ht[:,0]):.5f}; by year:",e.groupby('yr').b.mean().round(5).to_dict())
    print("   by exchange:",e.groupby('ex').b.mean().round(5).to_dict())
# exit-day (day e+10 open) statistics
x=e.e.values+10
ex_tr=(V[x,e.j.values]>0)&~np.isnan(C[x,e.j.values])
print("\nEXIT day e+10: no row or zero volume share %.5f"%(1-ex_tr.mean()))
prev=C[x-1,e.j.values]; op=O[x,e.j.values]; hi=H[x,e.j.values]; lo=L[x,e.j.values]; cl=C[x,e.j.values]
band=e.band.values
with np.errstate(all='ignore'):
    gap=op/prev-1
fl=ex_tr&(gap<=-(band-0.0015))
print("exit-day open at floor edge (gap<=-(band-0.15pp)) share: %.5f (n=%d); ceiling-edge %.5f"%(fl.mean(),fl.sum(),np.mean(ex_tr&(gap>=band-0.0015))))
lock=fl&(hi==lo)
print("   of which one-price day (high==low) :",lock.sum(),"= %.5f of events"%lock.mean(), "; open==low==high==close:",np.mean(fl&(op==cl)&(hi==lo)))
# prior-close-missing issue: prev row may be NaN
print("prev close missing for exit day:",np.isnan(prev).mean())
# per exchange
for ex in ['HOSE','HNX','UPCOM']:
    m=(e.ex.values==ex); print(ex,"floor-edge open",round(float(fl[m].mean()),5),"one-price floor",round(float(lock[m].mean()),5))
# floor edge on any day inside window (stop exit blocked on gap day)
with np.errstate(all='ignore'):
    pc=np.concatenate([C[idx[:,0]-1,j[:,0]][:,None],cc[:,:-1]],1)
    gp=oo/pc-1
fl_any=valid&(gp<=-(band[:,None]-0.0015))
print("share of events with >=1 floor-edge open in the 10-day window: %.4f"%fl_any.any(1).mean(),"; with one-price floor day: %.4f"%(fl_any&(hh==ll)).any(1).mean())
