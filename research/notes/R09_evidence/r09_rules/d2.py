import pandas as pd, numpy as np
tr=pd.read_pickle('tr4.pkl')
D=tr[(tr.liq=='>=10bn')&(tr.close_v<10000)&tr.grid&tr.exchange.isin(['HNX','UPCOM'])].copy()
D['rt']=(D.high_v-D.low_v)/100
for e,g in D.groupby('exchange'):
    print(e,len(g),(g.rt<=3).sum(),(g.rt<=3).mean(),g.rt.median(),g.rt.quantile(.1),(100/g.close_v).median(),(100/g.close_v).quantile(.9), g.symbol.nunique(), g.d.min(), g.d.max())
# HOSE price<10k, liquid, 2025-11+ rows share (recent, mostly raw)
H=tr[(tr.liq=='>=10bn')&(tr.exchange=='HOSE')&(tr.d>='2025-11-01')]
print('HOSE liquid recent rows',len(H),'price<10k',(H.close_v<10000).mean(), 'symbols',H[H.close_v<10000].symbol.nunique(), 'of', H.symbol.nunique())
for e in ['HNX','UPCOM']:
    H=tr[(tr.liq=='>=10bn')&(tr.exchange==e)&(tr.d>='2025-11-01')]
    print(e,'liquid recent rows',len(H),'price<10k',(H.close_v<10000).mean(),'symbols',H[H.close_v<10000].symbol.nunique(),'of',H.symbol.nunique())
# 1 tick adverse cost as % for HOSE price<10k, grid rows: median
G=tr[(tr.liq=='>=10bn')&(tr.exchange=='HOSE')&tr.grid&(tr.close_v<10000)]
print('HOSE <10k grid: open-to-close |ret| median %.2f%%; tick/price median %.3f%%'%(100*np.median(np.abs(G.close/G.open-1)),100*np.median(10/G.close_v)))
# share of low<10k price level: price<2000?
print((G.close_v<2000).mean(), (G.close_v<5000).mean())
