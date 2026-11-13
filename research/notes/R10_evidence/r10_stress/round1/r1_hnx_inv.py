import sys; sys.path.insert(0,'..')
from common import *
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
N=len(cal); h=10; sq=np.sqrt(h)
lr=np.log(C/C.shift(1)).where(consec); sig=lr.rolling(20,min_periods=15).std().values
vn=P['idx_close']['VNINDEX']; vs=np.log(vn/vn.shift(1)).rolling(20,min_periods=15).std().values
cm=np.minimum.reduce([Cf.shift(-j).values for j in range(1,h+1)]); cmin=cm/Cf.values-1
hn=(exch=='HNX').values
for gate in (3e9,1e9):
    smp=(traded&(med20>=gate)).values&hn[None,:]
    ok=smp&~np.isnan(cmin)&~np.isnan(sig)&(np.arange(N)<N-h)[:,None]
    for m in (3,4):
        chain=.271
        s=np.maximum(chain,m*np.fmax(sig,2*vs[:,None])*sq)
        for pn in ['all','2022 Q2-Q4','2023-2026 calm']:
            mm=ok&pmask(pn)[:,None]
            log(f'HNX proxy gate {gate/1e9:.0f}bn m={m} {pn}: n={mm.sum()} mean s={s[mm].mean()*100:.1f}% exceedance={(cmin[mm]<=-s[mm]).mean()*100:.2f}% | chain-only 27.1%: {(cmin[mm]<=-.271).mean()*100:.2f}% | vol-only: {(cmin[mm]<=-(m*np.fmax(sig,2*vs[:,None])*sq)[mm]).mean()*100:.2f}%')
log('\nInvested capacity at 1% position stress, 3% joint cap (A: s fixed per scenario)')
log('s | per-name % equity (=1%/s) | 3 full names invested (any rho>=0.5; = additive 3%/s) | many small names, rho_x=.5 upper bound 4.24%/s | rho=0 (9 names) 9%/s')
for lab,s in (('chain 19.56%',.1956),('m=3 sigma2.3% ->21.8%',max(.1956,3*.023*sq)),('m=4 sigma2.3% ->29.1%',4*.023*sq),('m=3 sigma3.5% ->33.2%',3*.035*sq),('m=4 sigma3.5% ->44.3%',4*.035*sq),('mean m=4 all 31.7%',.317),('mean m=3 all 25.3%',.253)):
    log(f'{lab:26s} s={s*100:4.1f}% | {1/s:5.2f}% | {3/s:5.1f}% | {4.24/s:5.1f}% | {9/s:5.1f}%')
# multiple themes: pairs sharing a theme count rho=1; 6 names in 6 sectors, 1% each, f = share of the 15 pairs sharing a theme
log('\n6 names, ICB lv2 distinct (one theme each) vs overlapping tags: J for 1% positions; share f of 15 pairs treated as same-theme (rho 1), rest rho_cross')
for rx in (0.5,0.35):
  for f in (0,0.2,0.4,0.6,1.0):
    J=np.sqrt(6+2*15*(f*1+(1-f)*rx)); log(f' rho_cross={rx}: f={f:.1f} -> J={J:.2f}%  additive={6:.2f}%')
log('names admitted under 3% cap, rho_cross=.5, f of pairs sharing a theme:')
for f in (0,.2,.4,.6,1.0):
    k=max(n for n in range(1,20) if np.sqrt(n+n*(n-1)*(f+(1-f)*.5))<=3.0+1e-9); log(f'  f={f:.1f}: {k} names')
open('r1_hnx_inv_out.txt','w',encoding='utf-8').write('\n'.join(out))
