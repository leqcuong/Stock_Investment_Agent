import sys; sys.path.insert(0,'..')
from common import *
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
N=len(cal); h=10
Ov,Lv,Cv=O.values,L.values,C.values
lr=np.log(C/C.shift(1)).where(consec); sig=lr.rolling(20,min_periods=15).std().values
smp=sample.values
rows=[]
ti,si=np.where(smp&(np.arange(N)<N-h-2)[:,None]); keep=np.arange(len(ti))%3==0
for t,s in zip(ti[keep],si[keep]):
    o0=Ov[t,s]; sg=sig[t,s]
    if np.isnan(o0) or np.isnan(sg): continue
    for x in (.03,.05,.07):
        S=o0*(1-x)
        for d in range(0,h):
            j=t+d
            if np.isnan(Cv[j,s]): continue
            if Cv[j,s]<=S:
                nj=j+1
                if nj<N and not np.isnan(Ov[nj,s]): rows.append((cal[t],x,sg,1-Ov[nj,s]/o0))
                break
D=pd.DataFrame(rows,columns=['d','x','sig','loss']); D['ex']=D.loss-D.x
D.to_pickle('eod_exits.pkl')
log('EOD-latched stop exits: n',len(D))
def per(name,m):
    d=D[m]
    log(f'--- {name}')
    for x in (.03,.05,.07):
        e=d[d.x==x]; 
        # fit through origin ex = g*sig*... and ex = a + b*x
        g=(e.ex*e.sig).sum()/(e.sig**2).sum()
        log(f'  stop {x*100:.0f}%: n={len(e)} mean exit loss={e.loss.mean()*100:.2f}% mean excess={e.ex.mean()*100:.2f}pp  median excess={e.ex.median()*100:.2f}  mean excess/sigma20={ (e.ex/e.sig).mean():.2f} gamma(LS thru origin)={g:.2f}  mean sigma at entry={e.sig.mean()*100:.2f}%')
yr=D.d.dt.year
per('all',D.d>=D.d.min()); per('2023+',D.d>='2023-01-01'); per('2022 Q2-Q4',(D.d>='2022-04-01')&(D.d<='2022-12-31'))
# pooled formula: excess = a*x + g*sigma  (LS, with intercept 0)
import numpy.linalg as la
for nm,m in (('all',D.d>=D.d.min()),('2023+',D.d>='2023-01-01'),('2022 Q2-Q4',(D.d>='2022-04-01')&(D.d<='2022-12-31'))):
    d=D[m]; X=np.c_[d.sig.values,d.x.values]; b=la.lstsq(X,d.ex.values,rcond=None)[0]
    X1=np.c_[np.ones(len(d)),d.sig.values,d.x.values]; b1=la.lstsq(X1,d.ex.values,rcond=None)[0]
    pred=X@b; r2=1-((d.ex-pred)**2).sum()/((d.ex-d.ex.mean())**2).sum()
    c=2.5/100; r2c=1-((d.ex-c)**2).sum()/((d.ex-d.ex.mean())**2).sum()
    log(f'excess = g*sigma20 + a*x [{nm}]: g={b[0]:.2f}, a={b[1]:.3f}, R2={r2:.3f}; with intercept: c={b1[0]*100:.2f}pp g={b1[1]:.2f} a={b1[2]:.3f}; R2 of constant 2.5pp={r2c:.3f}')
# by sigma tercile x stop
D['q']=pd.qcut(D.sig,3,labels=['low','mid','high'])
log('\nmean excess (pp of entry) by sigma tercile (all period):')
log(D.pivot_table(index='q',columns='x',values='ex',aggfunc='mean',observed=True).mul(100).round(2).to_string())
log(D.groupby('q',observed=True).sig.median().mul(100).round(2).to_string())
# simple allowance gamma*sigma20: g_all about mean excess/sigma
for nm,m in (('all',D.d>=D.d.min()),('2023+',D.d>='2023-01-01')):
    d=D[m]; log(f'[{nm}] mean(ex)/mean(sigma) = {d.ex.mean()/d.sig.mean():.2f}; p90 ex={d.ex.quantile(.9)*100:.1f}pp; p99 ex={d.ex.quantile(.99)*100:.1f}pp')
open('r1_gap_out.txt','w',encoding='utf-8').write('\n'.join(out))
