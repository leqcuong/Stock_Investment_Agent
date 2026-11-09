import numpy as np, pandas as pd
ev=pd.read_pickle("ev.pkl")
cal,syms,P=pd.read_pickle("panel.pkl")
T=P['turn'].values; V=P['volume'].values; C=P['close'].values; O=P['open'].values
def q(x,ps=(5,25,50,75,95)): return {p:round(float(np.nanpercentile(x,p)),2) for p in ps}
ev['cap']=0.001*ev.med                       # VND
ev['lotv']=100*ev.close_t*1000               # VND value of one 100-share lot at close_t
ev['lots_cap']=ev.cap/ev.lotv
for lab,sub in [("ALL",ev),("1m-era",ev[ev.p1m])]:
    print("====",lab,len(sub))
    print("med20 turnover (bn VND) q:",q(sub.med/1e9,(5,25,50,75,95)))
    print("cap=0.1% (million VND) q:",q(sub.cap/1e6,(5,25,50,75,95)))
    print("lots allowed by cap q:",q(sub.lots_cap,(5,25,50,75,95)))
    for t in (1,2,3,5):
        print(f" share cap < {t} lot(s): {np.mean(sub.lots_cap<t):.4f}",end=';')
    print()
    for amt in (10e6,50e6,100e6):
        print(f" share cap >= VND {amt/1e6:.0f}m: {np.mean(sub.cap>=amt):.4f}",end=';')
    print()
    for ex,g in sub.groupby('ex'):
        print(f" {ex}: median med20 {g.med.median()/1e9:.1f}bn cap {g.cap.median()/1e6:.1f}m lots_cap median {g.lots_cap.median():.2f} share<1lot {np.mean(g.lots_cap<1):.3f}")
# entry-day actual turnover vs med20
i1=ev.i.values+1; j=ev.j.values
ev['t_entry']=T[i1,j]
r=ev.t_entry/ev.med
print("entry-day turnover / med20 (signal day) q:",q(r,(5,25,50,75,95)))
for pct in (0.001,0.01,0.05):
    print(f"order at {pct:.1%} of med20 = share of actual entry-day turnover q:",q(pct*ev.med/np.maximum(ev.t_entry,1)*100,(50,90,99)),"(%)")
# positive volume sessions per name
gate=P['med20'].values>=1e10
V0=V>0
gs=gate.sum(0); idx=gs>0
share=(gate&V0).sum(0)[idx]/gs[idx]
print("per-name share of gate-pass sessions with volume>0: q",q(share,(1,5,25,50)), "names",idx.sum())
# per name number of sessions positive volume (whole period, names that ever pass gate)
npos=V0[:,idx].sum(0); ntot=np.sum(~np.isnan(P['close'].values[:,idx]),0)
print("per-name positive-volume sessions (names ever in gate), q:",q(npos,(5,25,50,75,95)),"rows q",q(ntot,(5,25,50,75,95)))
print("sessions with no row for gate-names within span:",)
# within gate-pass sessions, row missing?
miss=(gate&np.isnan(C)).sum(); print("gate-pass name-sessions with NO row:",miss,"of",gate.sum())
print("gate-pass name-sessions with row but volume 0:",(gate&(V==0)).sum())
