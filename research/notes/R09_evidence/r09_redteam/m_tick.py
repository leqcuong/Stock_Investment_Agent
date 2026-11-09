import json,glob,numpy as np,pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol')
C=pd.DataFrame(P['close'].values,index=cal,columns=syms)
def tick(p):  # p in VND, HOSE
    return np.where(p<10000,10,np.where(p<50000,50,100))
rows=[]
for f in glob.glob('../r09_ca/gate_*.json'):
    for s,v in json.load(open(f)).items():
        if not isinstance(v,list) or s not in C.columns or sy.exchange.get(s)!='HOSE': continue
        for x in v:
            if not x['f'] or x['f']<=0.101: continue
            d=pd.Timestamp(x['d0']); i=C.index.searchsorted(d)
            if i>=len(C): continue
            c=C.iloc[i][s]
            if not np.isfinite(c): continue
            adj=c*1000; raw=adj/x['f']
            rows.append((s,d,adj,raw,x['f']))
r=pd.DataFrame(rows,columns=['s','d','adj','raw','f'])
r['yr']=r.d.dt.year
r['ta']=tick(r.adj); r['tr']=tick(r.raw)
r['bps_a']=r.ta/r.adj*1e4; r['bps_r']=r.tr/r.raw*1e4
print("HOSE symbol-dates",len(r))
print(r.groupby('yr').apply(lambda x: pd.Series({'n':len(x),'tier_differs':(x.ta!=x.tr).mean(),'median tick bps adj':x.bps_a.median(),'median tick bps raw':x.bps_r.median(),'ratio adj/raw median':(x.bps_a/x.bps_r).median()})).round(3))
