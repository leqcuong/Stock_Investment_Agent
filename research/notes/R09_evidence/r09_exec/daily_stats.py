import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle("panel.pkl"); sy=pd.read_pickle("sy.pkl").set_index('symbol')
exch=sy.exchange.reindex(syms).values
O,H,L,C,V,T,M=[P[k].values for k in ['open','high','low','close','volume','turn','med20']]
n,k=O.shape
traded=(V>0)&~np.isnan(C)
gate=M>=1e10
def q(x,ps=(1,5,25,50,75,95,99)): return {p:round(float(np.nanpercentile(x,p)),4) for p in ps}
# ---------- events ----------
i,j=np.where(gate[:-1] & traded[:-1])   # signal day i (traded), symbol j; entry day i+1
ev=pd.DataFrame({'i':i,'j':j}); ev['ex']=exch[j]; ev['date']=cal[i]
e1=i+1
ev['entry_traded']=traded[e1,j]
ev['gap']=np.where(ev.entry_traded, O[e1,j]/C[i,j]-1, np.nan)
ev['med']=M[i,j]; ev['close_t']=C[i,j]
ev['p1m']=(ev.date>=pd.Timestamp("2023-09-11")).values
band={'HOSE':.07,'HNX':.10,'UPCOM':.15}
ev['band']=ev.ex.map(band)
print("exchange counts events:",ev.ex.value_counts().to_dict())
for lab,sub in [("ALL 2020-2026",ev),("1m-era from 2023-09-11",ev[ev.p1m])]:
    print("\n=====",lab,"N events",len(sub),"symbols",sub.j.nunique())
    print("entry session no-trade (missing or vol=0): %.4f"%(1-sub.entry_traded.mean()))
    for ex,g in list(sub.groupby('ex'))+[("ALL",sub)]:
        gt=g[g.entry_traded]
        out=[f"{ex}: N={len(g)} notrade={1-g.entry_traded.mean():.4f}"]
        out.append("gap q "+str(q(gt.gap.values*100,(1,5,25,50,75,95,99))))
        for thr in (.01,.02,.03):
            out.append(f"|gap|>{thr:.0%}: traded-only {np.mean(np.abs(gt.gap)>thr):.4f}; incl-notrade-as-miss {1-np.mean((np.abs(g.gap)<=thr))  :.4f}")
        print(" | ".join(out))
    # asymmetric: gap up > x only (entry above interval for a buy) and gap down
    gt=sub[sub.entry_traded]
    print("share gap>+1/2/3%:",[round(float(np.mean(gt.gap>t)),4) for t in(.01,.02,.03)],"gap<-1/2/3%:",[round(float(np.mean(gt.gap<-t)),4) for t in(.01,.02,.03)])
    # open at band edge
    gb=gt.copy(); gb['edge']=np.abs(gb.gap)>=gb.band-0.0015
    print("open within 0.15pp of band edge (|gap|>=band-0.15pp): ",gb.groupby('ex').edge.mean().round(4).to_dict(), "all",round(float(gb.edge.mean()),4))
pd.to_pickle(ev,"ev.pkl")
