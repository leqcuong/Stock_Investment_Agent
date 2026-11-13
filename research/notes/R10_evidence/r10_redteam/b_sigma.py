"""Red team (b): sigma20 stability, thin/stale names, 'sigma=0 -> chain only' loophole. Uses r10_stress panel (read-only DB copy)."""
import sys; sys.path.insert(0, r'../r10_stress/round1')
import numpy as np, pandas as pd
exec(open(r'../r10_stress/round1/common.py').read())
lr = np.log(C/C.shift(1)).where(consec & (V>0) & (V.shift(1)>0))   # returns only between traded consecutive rows (as in stress analyst)
n_ret20 = lr.rolling(20, min_periods=1).count()
sig = lr.rolling(20, min_periods=10).std()                           # variants below
sig_min15 = lr.rolling(20, min_periods=14).std()
idx = P['idx_close']['VNINDEX']; sidx = np.log(idx/idx.shift(1)).rolling(20).std()
# forward 10-session worst close-path loss (consecutive calendar sessions, carried mark)
Cf = C.ffill()
fwd = pd.concat([Cf.shift(-k)/Cf for k in range(1,11)]).groupby(level=0).min() if False else None
mins = None
for k in range(1,11):
    x = Cf.shift(-k)/Cf-1
    mins = x if mins is None else np.minimum(mins, x)
loss = -mins    # worst close-path loss in next 10 sessions
chain = 1-0.93**3
datem = pd.DataFrame(np.repeat((cal>=pd.Timestamp('2020-06-01'))[:,None],len(syms),axis=1),index=cal,columns=syms)
ok = sample & loss.notna() & sig.notna() & datem
print('sample name-days', int(ok.sum().sum()))
# 1. how many liquid names have fewer than 18 return observations in 20 (thin/stale)?
nr = n_ret20.where(ok)
for lo,hi in [(0,13),(14,15),(16,17),(18,19),(20,20)]:
    m=(nr>=lo)&(nr<=hi)
    print(f"n_ret20 in [{lo},{hi}]: {int(m.sum().sum())} name-days ({m.sum().sum()/ok.sum().sum():.2%})")
# 2. exceedance of the chain (19.56%) by sigma bucket and by n_ret bucket
s_flat = sig.where(ok)
def exc(mask, thr=chain):
    l = loss.where(mask); return (l>=thr).sum().sum()/max(1,l.notna().sum().sum()), int(l.notna().sum().sum())
print('\nexceedance of 19.56% (10-sess path) by sigma20 bucket:')
for a,b in [(0,0.005),(0.005,0.01),(0.01,0.0125),(0.0125,0.015),(0.015,0.02),(0.02,0.03),(0.03,1)]:
    m = ok & (sig>=a)&(sig<b); e,n=exc(m); print(f"  sigma20 [{a:.4f},{b:.4f}): exceed {e:.2%} n={n}")
print('\nby n_ret20 bucket (thin/stale):')
for lo,hi in [(10,13),(14,15),(16,17),(18,19),(20,20)]:
    m = ok&(n_ret20>=lo)&(n_ret20<=hi); e,n=exc(m); 
    # design m=3 s with index floor
    se = np.maximum(chain, 3*np.maximum(sig, 2*sidx.values[:,None] if False else 0)*np.sqrt(10))
    print(f"  n_ret in [{lo},{hi}]: exceed {e:.2%} n={n}  mean sigma {float(sig.where(m).stack().mean()):.4f}")
# 3. sigma20 relative to sigma over longer window: low sigma20 / high sigma60 (stale-calm then regime break)
sig60 = lr.rolling(60, min_periods=40).std()
r = (sig/sig60)
print('\nexceedance by sigma20/sigma60 ratio:')
for a,b in [(0,0.5),(0.5,0.7),(0.7,1.0),(1.0,1.5),(1.5,9)]:
    m = ok&(r>=a)&(r<b); e,n=exc(m); print(f"  ratio [{a},{b}): exceed {e:.2%} n={n}")
# 4. Design s with index floor m=3 : exceedance for low-sigma names where s==chain (floor binds) vs overall
sidx_df = pd.DataFrame(np.repeat(sidx.values[:,None],len(syms),axis=1),index=cal,columns=syms)
sig_eff = np.maximum(sig, 2*sidx_df)
s_d = np.maximum(chain, 3*sig_eff*np.sqrt(10))
cov = ok & s_d.notna()
bound = cov & (s_d<=chain+1e-12)
ex_all = ((loss>=s_d)&cov).sum().sum()/cov.sum().sum()
ex_floor = ((loss>=s_d)&bound).sum().sum()/bound.sum().sum()
print(f"\nDesign s (m=3, idx floor): overall exceed {ex_all:.2%}; where the chain floor binds ({bound.sum().sum()/cov.sum().sum():.1%} of name-days) exceed {ex_floor:.2%}; where vol term binds {(((loss>=s_d)&cov&~bound).sum().sum()/(cov&~bound).sum().sum()):.2%}")
# 5. estimation noise of sigma: 14 vs 20 returns
rows=[]
for s in syms[::7]:
    x = lr[s].dropna().values
    if len(x)<400: continue
    for i in range(30,len(x)-1,5):
        w=x[i-20:i]; rows.append((w.std(ddof=1), w[-14:].std(ddof=1)))
A=np.array(rows); A=A[np.isfinite(A).all(axis=1)&(A[:,0]>0)]; q=A[:,1]/A[:,0]
print('\nsigma(14 returns)/sigma(20 returns) quantiles q05,q25,q50,q75,q95:', np.round(np.quantile(q,[.05,.25,.5,.75,.95]),2))
print('q ratio -> sizing error: size prop to 1/s, so 5%/95% = ',np.round(1/np.quantile(q,[.95,.05]),2))
# 6. thinnest liquid names: size ordering. q prop to 1/s; liquidity cap binds first for thin names? compare turnover rank vs s
last=cal[-1]
