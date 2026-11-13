"""Red team (a): how many liquid HOSE names are sizeable at E=100m/500m/2bn under the defaults, with real stop distances.
Read-only: uses the cached panel.pkl produced by r10_stress (from the sqlite DB opened read-only). Last bar = raw price (no later CA).
"""
import sys, numpy as np, pandas as pd
from fractions import Fraction as F
sys.path.insert(0, r'../r10_sizing')
from sizing_ref import *
P = pd.read_pickle(r'../r10_stress/panel.pkl')
O,H,L,C,V = [P[k] for k in ['open','high','low','close','volume']]
sy = P['sym'].drop_duplicates('symbol').set_index('symbol')
idx = P['idx_close']['VNINDEX']
last = C.index[-1]
def wilder_atr(h,l,c,n=14):
    pc=c.shift(1); tr=pd.concat([h-l,(h-pc).abs(),(l-pc).abs()],axis=1).max(axis=1)
    return tr.ewm(alpha=1/n,adjust=False).mean()
lr = np.log(C/C.shift(1))
sig20 = lr.tail(20).std()
sidx = np.log(idx/idx.shift(1)).tail(20).std()
rows=[]
tv = (V*C*1000).tail(20).median()   # adjusted~raw in last 20 sessions
vol20 = V.tail(20).median()
for s in C.columns:
    if sy.exchange.get(s)!='HOSE': continue
    c = C[s]
    if pd.isna(c.iloc[-1]) or (V[s].tail(20)>0).sum()<18: continue
    if tv[s] < 1e10: continue
    atr = wilder_atr(H[s].dropna(),L[s].dropna(),c.dropna()).iloc[-1]
    d = float(np.clip(2*atr/c.iloc[-1],0.03,0.12))
    rows.append(dict(sym=s,px=c.iloc[-1]*1000,stopd=d,sig=sig20[s],tv=tv[s],vol=vol20[s]))
D=pd.DataFrame(rows); print('liquid HOSE names (median20 turnover>=10bn, traded >=18/20):',len(D), 'sidx20=%.4f'%sidx)
print(D.px.describe(), D.stopd.describe(), D.sig.describe())
D.to_pickle('a_names.pkl')
def run(D, E, cfgkw, use_idx_floor, m):
    cfg=Config(**cfgkw)
    out=[]
    for r in D.itertuples():
        px=int(round(r.px)); t=tick(px)
        entry=int(round(px/t)*t)
        stop=int(entry*(1-r.stopd))
        sg = None
        if m is not None:
            sg = max(r.sig, 2*sidx) if use_idx_floor else r.sig
            sg = F(sg).limit_denominator(100000)
        pl=Plan(r.sym,"HOSE",entry,stop,"RAW",0,("X",),0,None,sg)
        mk=Market(int(r.tv),"MATCHED",int(r.vol))
        a=Account(E,0,E,(),0,(),(),F(1))
        res=size_position(pl,a,mk,cfg)
        out.append((res.q_allowed, res.status, ','.join(res.binding), entry))
    return pd.DataFrame(out,columns=['q','status','bind','entry'])
variants = {
 'handoff-literal (chain only, g=0)': (dict(), False, None),
 'design (m=3, idx floor, g=2.5%)': (dict(vol_m=F(3), gap_allowance=F(25,1000)), True, 3),
 'design m=3 no idx floor, g=2.5%': (dict(vol_m=F(3), gap_allowance=F(25,1000)), False, 3),
 'design m=4 idx floor g=2.5%': (dict(vol_m=F(4), gap_allowance=F(25,1000)), True, 4),
}
for name,(kw,fl,m) in variants.items():
    print('\n==',name)
    for E in (100_000_000,500_000_000,2_000_000_000):
        R=run(D,E,kw,fl,m)
        q=R.q; val=(q*R.entry)/E
        print(f"E={E/1e6:>6.0f}m  ZERO={ (q==0).mean():.1%}  <3 lots={(q<300).mean():.1%}  >=1 lot={(q>=100).sum():>3}/{len(R)}  median q={q.median():.0f}  mean pos%E={val.mean()*100:.2f}  bind: "+str(R.bind[q<300].value_counts().head(3).to_dict()))
    R.to_pickle('a_last_%s.pkl'%name.split()[0])
