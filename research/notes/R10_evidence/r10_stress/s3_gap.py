from common import *
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
N=len(cal)
smp=sample.values
Ov,Hv,Lv,Cv,Vv=O.values,H.values,L.values,C.values,V.values
# ---- 1. overnight gap distribution
gap=(O/C.shift(1)-1).where(consec)
r1=ret.shift(1).where(consec.shift(1,fill_value=False))   # prior-day return (needs rows t-1,t-2)
g=gap.values; rp=r1.values
yrs=cal.year.values
log('=== Overnight gap = open_t / close_(t-1) - 1, liquid HOSE (adj-turnover gate proxy), t with consecutive rows, by prior-day return bucket')
def rowstats(m,label):
    v=g[m]; v=v[~np.isnan(v)]
    if len(v)<20: log(f'  {label}: n={len(v)} (too few)'); return
    log(f'  {label:22s} n={len(v):6d} mean={v.mean()*100:6.2f}% med={np.median(v)*100:6.2f}% p10={np.quantile(v,.1)*100:6.2f}% p5={np.quantile(v,.05)*100:6.2f}% p1={np.quantile(v,.01)*100:6.2f}% | P(gap<=-1%)={(v<=-.01).mean()*100:5.1f}% P(<=-3%)={(v<=-.03).mean()*100:5.1f}% P(<=-5%)={(v<=-.05).mean()*100:5.1f}% min={v.min()*100:.1f}%')
base=smp&~np.isnan(g)
for nm,cond in (('all days',np.ones_like(base)),('prior day <=-3%',rp<=-.03),('prior day <=-5%',rp<=-.05),('prior day floor(<=-6.7%)',rp<=-.067)):
    log(f'-- {nm}')
    rowstats(base&cond,'all years')
    for y in range(2020,2027): rowstats(base&cond&(yrs==y)[:,None],str(y))
    for pn in ['2022 Q2-Q4','2023-2026 calm','2020-03 only']:
        rowstats(base&cond&pmask(pn)[:,None],pn)
# ---- 2. stops
log('\n=== Stop gap-through. Entry at open of day 0 (liquid HOSE), stop S=open0*(1-x); horizon 10 sessions; first trigger')
h=10
def stops(x,variant,mask_t):
    ti,si=np.where(mask_t)
    n=0; gapped=0; exc=[]; excg=[]; ext=[]
    for t,s in zip(ti,si):
        if t+h+1>=N: continue
        o0=Ov[t,s]; 
        if np.isnan(o0): continue
        S=o0*(1-x)
        for d in range(0,h):
            j=t+d
            if np.isnan(Cv[j,s]): continue
            if variant=='intraday':
                if Lv[j,s]<=S:
                    n+=1
                    if d>=1 and Ov[j,s]<S:
                        gapped+=1; excg.append((S-Ov[j,s])/o0)
                        exc.append((S-Ov[j,s])/o0)
                    else: exc.append(0.0)
                    break
            else:  # close-basis, exit next open
                if Cv[j,s]<=S:
                    # next open exists?
                    nj=j+1
                    if nj>=N or np.isnan(Ov[nj,s]): break
                    n+=1; ex=Ov[nj,s]
                    if ex<S: gapped+=1; excg.append((S-ex)/o0)
                    exc.append((S-ex)/o0)   # excess loss beyond stop (can be negative: exit above stop)
                    ext.append(1-ex/o0)
                    break
    return n,gapped,np.array(exc),np.array(excg),np.array(ext)
rng=np.random.default_rng(0)
for pn in ['all','2022 Q2-Q4','2023-2026 calm','covid(2020-01..06)']:
    m=smp&pmask(pn)[:,None]
    # subsample every 3rd entry for speed (deterministic)
    ti,si=np.where(m); keep=np.arange(len(ti))%3==0
    mm=np.zeros_like(m); mm[ti[keep],si[keep]]=True
    log(f'-- period {pn}: entries (1/3 subsample) {mm.sum()}')
    for var in ('intraday','close'):
        for x in (.03,.05,.07):
            n,gp,exc,excg,ext=stops(x,var,mm)
            if n==0: continue
            s=f'   {var:8s} stop {x*100:.0f}%: triggers={n:6d} ({n/mm.sum()*100:4.1f}% of entries) gapped-through(exit open < stop)={gp/n*100:5.1f}%'
            if len(excg): s+=f' | mean excess loss | gapped = {excg.mean()*100:.2f}pp of entry (median {np.median(excg)*100:.2f}, p95 {np.quantile(excg,.95)*100:.2f}) | mean excess over ALL triggers = {exc.mean()*100:.2f}pp'
            if var=='close': s+=f' | mean realised exit loss {ext.mean()*100:.2f}% (stop {x*100:.0f}%) p95 {np.quantile(ext,.95)*100:.1f}% p99 {np.quantile(ext,.99)*100:.1f}%'
            log(s)
open('s3_out.txt','w',encoding='utf-8').write('\n'.join(out))
