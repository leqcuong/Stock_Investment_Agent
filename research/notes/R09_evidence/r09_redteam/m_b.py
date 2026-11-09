import json,glob,numpy as np,pandas as pd
base='../r09_ca/'
F={}
for f in glob.glob(base+'gate_*.json'):
    for s,v in json.load(open(f)).items():
        if isinstance(v,list):
            a=[(pd.Timestamp(x['d0']),x['f']) for x in v if x['f']]
            if a: F[s]=pd.Series(dict(a)).sort_index()
print("symbols resolved",len(F))
# f at ~ each year start (nearest sample at or after)
def fat(s,dt):
    x=F[s]; y=x[x.index>=pd.Timestamp(dt)]
    return y.iloc[0] if len(y) else np.nan
yrs=['2021-01-01','2022-01-01','2023-01-01','2024-01-01','2025-01-01','2026-01-01']
T=pd.DataFrame({y:{s:fat(s,y) for s in F} for y in yrs})
print(T.describe().round(3))
for y in yrs:
    m=1-T[y]
    print(y,"median move of adjusted close vs as-then raw: %.1f%%, p75 %.1f%%, p90 %.1f%%, share moved>5%%: %.2f, >10%%: %.2f"%(100*m.median(),100*m.quantile(.75),100*m.quantile(.9),(m>.05).mean(),(m>.10).mean()))
# annual step between consecutive year starts
for a,b in zip(yrs[:-1],yrs[1:]):
    step=1-T[b]/T[a]
    print(a,'->',b,"symbols with any step>0.2%%: %.2f; median step among those %.1f%%; p90 %.1f%%; step>3%%: %.2f"%((step>0.002).mean(),100*step[step>0.002].median(),100*step.quantile(.9),(step>.03).mean()))
print("---- corrected annual step (events between year starts), excluding f==0.1 (clipped)")
ok=(T>0.101).all(axis=1)
print("n not clipped",ok.sum())
for a,b in zip(yrs[:-1],yrs[1:]):
    step=(1-T[a]/T[b])[ok].dropna()
    print(a,'->',b,"share with step>0.2%%: %.2f; >3%%: %.2f; >10%%: %.2f; median among moved %.1f%%; p90 all %.1f%%"%((step>0.002).mean(),(step>.03).mean(),(step>.10).mean(),100*step[step>0.002].median(),100*step.quantile(.9)))
