import pandas as pd, numpy as np
tr=pd.read_pickle(r"..\r09_rules\tr.pkl")
tr=tr[tr.exchange=='HOSE'].sort_values(['symbol','sidx']).copy()
band=.07; tol=.003
tr['ret']=tr.close/tr.prev_close-1
tr['fc']=(tr.gap_sess==1)&(tr.ret<=-band+tol)
rows=set(zip(tr.symbol,tr.sidx)); 
L=tr[(tr.med20>=1e10)]
fc=L[L.fc]
nxt_missing=np.mean([(s,t+1) not in rows for s,t in zip(fc.symbol,fc.sidx)])
# baseline: any liquid-name traded day -> next session missing
base=np.mean([(s,t+1) not in rows for s,t in zip(L.symbol.values[::7],L.sidx.values[::7])])
print("liquid HOSE: next session has NO row after floor-close day:",round(nxt_missing,3),"| baseline after any traded day:",round(base,4))
# exit-timing statistic: first close-basis breach of a stop S below entry open within 10 sessions; where in the horizon (entry-day = d0)
rng=np.random.default_rng(1)
res={}
byS={s:g for s,g in L.groupby('symbol')}
for stop in (.05,.07):
    cnt={0:0,1:0,2:0}; n=0; tot=0
    for sym,g in byS.items():
        o=g.open.values; c=g.close.values; s=g.sidx.values
        for i in range(0,len(g)-11,3):
            if s[i+10]-s[i]!=10: continue    # require consecutive 10 sessions with rows (execution-clean path)
            tot+=1; S=o[i]*(1-stop)
            for d in range(0,10):
                if c[i+d]<=S:
                    n+=1
                    if d<=1: cnt[d]+=1
                    break
    print(f"stop {stop:.0%} close-basis: paths {tot}, paths with a breach in 10 sessions {n} ({n/tot:.1%}); breach known at close d0: {cnt[0]/n:.1%}, d1: {cnt[1]/n:.1%} -> first exit blocked by T+2 rule in {(cnt[0]+cnt[1])/n:.1%} of breaches")
