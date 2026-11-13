from common import *
import itertools
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
icb=sy.icb_code_lv2.reindex(syms)
vn=P['idx_close']['VNINDEX']; vr=vn.pct_change()
R=ret.where(consec&traded).clip(-.2,.2)
# liquid HOSE membership in window: share of days in sample >=70%
def avgcorr(mask_days,label,minfrac=.7,rets=R):
    d=rets[mask_days]; elig=sample[mask_days].mean()>=minfrac
    cols=elig[elig].index
    X=d[cols]
    # require >=70% non-null
    keep=X.notna().mean()>=.7; X=X.loc[:,keep]
    C_=X.corr(min_periods=int(.6*len(X))).values
    n=C_.shape[0]; g=np.asarray(icb[X.columns].astype(str).tolist(),dtype=object)
    same=(g[:,None]==g[None,:])&~np.eye(n,dtype=bool); diff=(g[:,None]!=g[None,:])
    iu=np.triu(np.ones((n,n),bool),1)
    cs=C_[same&iu]; cd=C_[diff&iu]
    log(f'  {label:34s} days={mask_days.sum():4d} names={n:3d} | mean pair corr: same-ICB={np.nanmean(cs):.3f} (pairs {np.isfinite(cs).sum()}), cross-ICB={np.nanmean(cd):.3f}, all={np.nanmean(C_[iu]):.3f}')
    return np.nanmean(cs),np.nanmean(cd),np.nanmean(C_[iu])
log('=== Average pairwise correlation of DAILY returns among liquid HOSE names (>=70% of days in the liquid sample)')
res={}
for pn in ['2023-2026 calm','2021','2022 Q2-Q4','covid(2020-01..06)','2020-03 only']:
    res[pn]=avgcorr(pmask(pn),pn)
# market-stress days: VNINDEX daily <= -2% (all years); and 5-day sums
sd=(vr<=-.02).values
res['mkt down>=2% days']=avgcorr(sd,'VNINDEX day <= -2% (all years)')
sd2=(vr<=-.03).values
res['mkt down>=3% days']=avgcorr(sd2,'VNINDEX day <= -3% (all years)')
cd_=((vr>-.005)&(vr<.005)).values
res['quiet days']=avgcorr(cd_,'VNINDEX |day|<0.5% (quiet)')
# 5-session non-overlap returns
R5=(Cf/Cf.shift(5)-1).where(sample.rolling(5).min()>=0)  # fine; correlation on every 5th day
R5s=R5.iloc[::5]
log('\n=== Average pairwise correlation of 5-session returns (every 5th day)')
for pn in ['2023-2026 calm','2022 Q2-Q4']:
    m=pmask(pn)[::5]; 
    d=R5s[m]; elig=(sample.iloc[::5][m].mean()>=.7); X=d[elig[elig].index]; X=X.loc[:,X.notna().mean()>=.7]
    Cc=X.corr(min_periods=int(.6*len(X))).values; n=Cc.shape[0]; g=np.asarray(icb[X.columns].astype(str).tolist(),dtype=object)
    same=(g[:,None]==g[None,:])&~np.eye(n,dtype=bool); diff=(g[:,None]!=g[None,:]); iu=np.triu(np.ones((n,n),bool),1)
    log(f'  {pn}: periods={m.sum()} names={n} same-ICB={np.nanmean(Cc[same&iu]):.3f} cross={np.nanmean(Cc[diff&iu]):.3f} all={np.nanmean(Cc[iu]):.3f}')
# ---- stress beta: stock 10-session close return vs VNINDEX 10-session return, windows where VNINDEX 10d <= x
log('\n=== Conditional on VNINDEX 10-session return window (entry t, close to t+10): mean/median/p5 of liquid HOSE stock 10-session return and ratio to index')
h=10
vn10=(vn.shift(-h)/vn-1)
stk10=(Cf.shift(-h)/Cf-1).where(sample)
for lo,hi in ((-1,-.15),(-.15,-.10),(-.10,-.07),(-.07,-.03),(-.03,.03),(.03,1)):
    m=((vn10>lo)&(vn10<=hi)).values
    x=stk10[m]; v=x.values[~np.isnan(x.values)]
    idxr=vn10[m].mean()
    # median ratio by name-date
    ratio=(x.sub(vn10[m],axis=0)).values  # excess
    if len(v)<50: log(f' index10 in ({lo},{hi}]: n windows={m.sum()} (too few)'); continue
    log(f' index10 in ({lo:+.2f},{hi:+.2f}]: windows={m.sum():4d} stock obs={len(v):6d} mean idx={idxr*100:6.1f}% | stock mean={v.mean()*100:6.1f}% (ratio {v.mean()/idxr:4.2f}) med={np.median(v)*100:6.1f}% p5={np.quantile(v,.05)*100:6.1f}% p1={np.quantile(v,.01)*100:6.1f}%  P(stock<=-19.6%)={(v<=-.1956).mean()*100:5.1f}%')
# by-period stress beta: OLS slope of stock 10d on index 10d pooled in stress windows (idx10<=-8%)
m=(vn10<=-.08).values
x=stk10[m].values; y=np.repeat(vn10[m].values[:,None],x.shape[1],1)
ok=~np.isnan(x)
slope=np.sum((x[ok]-x[ok].mean())*(y[ok]-y[ok].mean()))/np.sum((y[ok]-y[ok].mean())**2)
log(f' pooled slope of stock10 on index10 in windows with idx10<=-8%: {slope:.2f} (n windows {m.sum()})')
m=((vn10>-.03)&(vn10<.03)).values
x=stk10[m].values; y=np.repeat(vn10[m].values[:,None],x.shape[1],1); ok=~np.isnan(x)
slope=np.sum((x[ok]-x[ok].mean())*(y[ok]-y[ok].mean()))/np.sum((y[ok]-y[ok].mean())**2)
log(f' pooled slope in calm windows |idx10|<3%: {slope:.2f}')
# ---- joint-stress numerics: n positions each with stress loss 1% of equity; cap 3%
log('\n=== Joint stress sqrt(sum_ij L_i L_j rho_ij), each L_i = 1% of equity (the position-stress limit); effect of rho')
def joint(nsame,ncross_groups,rs,rx):
    # nsame positions per group, ncross_groups groups
    n=nsame*ncross_groups; L=np.full(n,1.0); g=np.repeat(np.arange(ncross_groups),nsame)
    M=np.where(g[:,None]==g[None,:],rs,rx); np.fill_diagonal(M,1.0)
    return float(np.sqrt(L@M@L))
cases=[('6 names, 6 different sectors',1,6),('6 names, 2 sectors x 3',3,2),('6 names, one sector',6,1),('3 names, one sector',3,1),('3 names, 3 sectors',1,3),('9 names, 3 sectors x 3',3,3)]
ex=res['2022 Q2-Q4']; ca=res['2023-2026 calm']
log(f' empirical daily-return corr: calm same={ca[0]:.2f} cross={ca[1]:.2f}; 2022Q2-Q4 same={ex[0]:.2f} cross={ex[1]:.2f}; VNINDEX<=-2% days same={res["mkt down>=2% days"][0]:.2f} cross={res["mkt down>=2% days"][1]:.2f}; <=-3% days same={res["mkt down>=3% days"][0]:.2f} cross={res["mkt down>=3% days"][1]:.2f}')
sets={'rho=0':(0,0),'calm emp':(ca[0],ca[1]),'2022 emp':(ex[0],ex[1]),'mkt<=-2% days emp':(res['mkt down>=2% days'][0],res['mkt down>=2% days'][1]),'mkt<=-3% days emp':(res['mkt down>=3% days'][0],res['mkt down>=3% days'][1]),'rho=1':(1,1)}
log(' case | '+' | '.join(sets))
for nm,ns,ng in cases:
    log(f' {nm:30s} | '+' | '.join(f'{joint(ns,ng,*v):5.2f}%' for v in sets.values()))
log('\n Max number of 1%-stress positions admitted by a 3% joint cap (cross-sector all):')
for nm,v in sets.items():
    k=max(n for n in range(1,40) if joint(1,n,*v)<=3.0+1e-9); log(f'   {nm:22s}: {k} names (all different sectors)  | one sector: {max(n for n in range(1,40) if joint(n,1,*v)<=3.0+1e-9)} names')
open('s4_out.txt','w',encoding='utf-8').write('\n'.join(out))
