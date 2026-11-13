import sys; sys.path.insert(0,'..')
from common import *
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
N=len(cal); h=10
rng=np.random.default_rng(7)
icb=np.asarray(sy.icb_code_lv2.reindex(syms).astype(str).tolist(),dtype=object)
lr=np.log(C/C.shift(1)).where(consec); sig=lr.rolling(20,min_periods=15).std().values
Cv=Cf.values; smp=sample.values
chain=.1956; sq=np.sqrt(h)
def s_of(m,t,s): return np.maximum(chain,m*sig[t,s]*sq)
def portfolio(period,n,mode,m,ndraw=4000):
    pm=pmask(period); days=[t for t in range(N-h) if pm[t] and smp[t].sum()>=n]
    res=[]
    for _ in range(ndraw):
        t=days[rng.integers(len(days))]
        cand=np.where(smp[t]&~np.isnan(sig[t]))[0]
        if len(cand)<n: continue
        if mode=='diff':
            g={}
            for c in rng.permutation(cand): g.setdefault(icb[c],c)
            pick=list(g.values())
            if len(pick)<n: continue
            pick=pick[:n]
        else:  # same sector
            gg=pd.Series(icb[cand]).value_counts(); ok=gg[gg>=n].index
            if len(ok)==0: continue
            gsel=ok[rng.integers(len(ok))]; pool=cand[icb[cand]==gsel]; pick=list(rng.choice(pool,n,replace=False))
        pick=np.array(pick)
        if np.isnan(Cv[t+h,pick]).any(): continue
        path=np.mean(Cv[t+1:t+h+1,pick]/Cv[t,pick],axis=1)
        loss=1-path.min()
        sv=s_of(m,t,pick); w=np.full(n,1/n)
        L_=w*sv; same=(icb[pick][:,None]==icb[pick][None,:])
        def Jq(rx,rs):
            R=np.where(same,rs,rx); np.fill_diagonal(R,1); return np.sqrt(L_@R@L_)
        res.append((loss,L_.sum(),Jq(.5,1.0),Jq(0,1.0),Jq(.5,.5)))
    return np.array(res)
log('Random equally weighted portfolios of liquid HOSE names, buy at close t, worst portfolio close over 10 sessions; per-position s=max(19.56%,m*sigma20*sqrt10)')
log('exceedance = share of portfolios whose realised loss path exceeds J (J as fraction of portfolio value)')
for m in (3,4):
  for mode,n in (('diff',3),('diff',6),('same',3)):
    for per in ('all','2022 Q2-Q4','2023-2026 calm'):
        r=portfolio(per,n,mode,m,3000 if per=='all' else 2000)
        if len(r)<200: log(m,mode,n,per,'too few'); continue
        loss=r[:,0]
        log(f' m={m} {mode:4s} n={n} {per:15s} draws={len(r)} mean J_add={r[:,1].mean()*100:5.1f}% (exc {np.mean(loss>r[:,1])*100:5.2f}%) | J rho_x=.5,rho_s=1={r[:,2].mean()*100:5.1f}% (exc {np.mean(loss>r[:,2])*100:5.2f}%) | J rho=0={r[:,3].mean()*100:5.1f}% (exc {np.mean(loss>r[:,3])*100:5.2f}%) | J .5/.5={r[:,4].mean()*100:5.1f}% (exc {np.mean(loss>r[:,4])*100:5.2f}%) | q99 loss {np.quantile(loss,.99)*100:.1f}%')
open('r1_joint_out.txt','w',encoding='utf-8').write('\n'.join(out))
