import numpy as np, pandas as pd, sqlite3
ev=pd.read_pickle("ev.pkl")
ev['yr']=ev.date.dt.year
g=ev[ev.entry_traded]
print((g.assign(z=(g.gap.abs()<1e-9)).groupby(['yr','ex']).z.mean().unstack().round(3)))
cal,syms,P=pd.read_pickle("panel.pkl")
O,H,L,C,V=[P[k].values for k in['open','high','low','close','volume']]
# daily open==high, open==low, among traded, gate sample entry days
i=ev.i.values+1; j=ev.j.values; m=ev.entry_traded.values
o,h,l,c,v=O[i,j],H[i,j],L[i,j],C[i,j],V[i,j]
tr=m&(h>l)
print("range>0 share among traded entry days",tr.sum()/m.sum())
for era,msk in [("all",np.ones(len(ev),bool)),("1m",ev.p1m.values)]:
    s=tr&msk
    print(era,"open==high",np.mean(np.isclose(o[s],h[s],rtol=1e-6)),"open==low",np.mean(np.isclose(o[s],l[s],rtol=1e-6)),"close==high",np.mean(np.isclose(c[s],h[s],rtol=1e-6)),"close==low",np.mean(np.isclose(c[s],l[s],rtol=1e-6)))
# open==prev close exactly vs 1m first bar
