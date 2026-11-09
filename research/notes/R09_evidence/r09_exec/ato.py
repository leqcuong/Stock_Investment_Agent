import pickle, numpy as np, pandas as pd
c=pd.DataFrame(pickle.load(open("om_out2.pkl","rb"))['cons'])
c['sh']=c.first_vol/c.m_vol
c['dayturn']=c.m_vol*c.vwap*1000
c['ord_vs_first']=c.cap/c.first_turn
c['ord_vs_day']=c.cap/c.dayturn
for ex,g in c.groupby('ex'):
    print(ex,len(g),"first-bar share of day volume q10/50/90",g.sh.quantile([.1,.5,.9]).round(4).tolist(),"| order(0.1%med20)/first-bar turnover q50/75/90",g.ord_vs_first.quantile([.5,.75,.9]).round(3).tolist(),"share >25%:",round(float((g.ord_vs_first>.25).mean()),3),">100%:",round(float((g.ord_vs_first>1).mean()),3))
h=c[c.ex=='HOSE']
print("HOSE: first-bar single-price (pure auction) days: first-bar share q50",h[h.first_single].sh.median().round(4),"; non-single:",h[~h.first_single].sh.median().round(4))
# price impact of 1m open vs daily open equality by first_single
print("HOSE open_eq when single:",np.isclose(h[h.first_single].d_open,h[h.first_single].m_open,rtol=1e-6).mean(), "when not single", np.isclose(h[~h.first_single].d_open,h[~h.first_single].m_open,rtol=1e-6).mean())
# last bar (ATC) share
for ex,g in c.groupby('ex'): print(ex,"last-bar share q50",round(float((g.last_vol/g.m_vol).median()),4))
