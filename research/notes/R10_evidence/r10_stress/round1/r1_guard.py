import sys; sys.path.insert(0,'..'); 
from common import *
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
N=len(cal); h=10
Lf=L.where(L.notna(),Cf)
lr=np.log(C/C.shift(1)).where(consec)
sig20=lr.rolling(20,min_periods=15).std()
sig60=lr.rolling(60,min_periods=40).std()
ew=lr.fillna(0)
sigE=np.sqrt((lr**2).ewm(alpha=0.06,min_periods=15,adjust=False).mean())   # lambda 0.94, zero-mean
vn=P['idx_close']['VNINDEX']; vlr=np.log(vn/vn.shift(1))
vs20=vlr.rolling(20,min_periods=15).std()
dd60=vn/vn.rolling(60,min_periods=20).max()-1
r20=vn/vn.shift(20)-1
flag=((dd60<=-0.08)|(r20<=-0.07))      # regime-break flag from the index only
cm=np.minimum.reduce([Cf.shift(-j).values for j in range(1,h+1)]); cmin=pd.DataFrame(cm/Cf.values-1,index=cal,columns=syms)
ok=(sample&cmin.notna()&sig20.notna()).values&(np.arange(N)<N-h)[:,None]
F=np.repeat(flag.values[:,None],len(syms),1)
VS=np.repeat(vs20.values[:,None],len(syms),1)
log('regime flag days:',int(flag.sum()),'of',N,'; in 2020-03:',int(flag[pmask('2020-03 only')].sum()),'of',int(pmask('2020-03 only').sum()),' 2022Q2-Q4:',int(flag[pmask('2022 Q2-Q4')].sum()),'of',int(pmask('2022 Q2-Q4').sum()),' 2023-26:',int(flag[pmask('2023-2026 calm')].sum()),'of',int(pmask('2023-2026 calm').sum()))
chain=.1956; sq=np.sqrt(h)
S20=sig20.values; S60=sig60.values; SE=sigE.values
def mk(m):
    d={}
    d[f'A  max(chain,{m}s20)']=np.maximum(chain,m*S20*sq)
    d[f'B  +sigma=max(s20,s60)']=np.maximum(chain,m*np.fmax(S20,S60)*sq)
    d[f'C  +sigma=max(s20,EWMA.94)']=np.maximum(chain,m*np.fmax(S20,SE)*sq)
    d[f'D  +idx flag m*1.5']=np.maximum(chain,m*S20*sq*np.where(F,1.5,1.0))
    d[f'E  +sigma floor 2*idx_s20']=np.maximum(chain,m*np.fmax(S20,2*VS)*sq)
    d[f'F  C and D']=np.maximum(chain,m*np.fmax(S20,SE)*sq*np.where(F,1.5,1.0))
    return d
pl=['all','2020-03 only','covid(2020-01..06)','2022 Q2-Q4','2023-2026 calm']
for m in (3,4,5):
    log(f'\n=== m={m}: exceedance of 10-session close-path loss | mean s (all) | mean s (calm) | mean s (2022)')
    log(' variant | '+' | '.join(pl))
    for nm,s in mk(m).items():
        row=[]
        for pn in pl:
            mm=ok&pmask(pn)[:,None]; row.append(f'{(cmin.values[mm]<=-s[mm]).mean()*100:5.2f}%')
        ms=[s[ok&pmask(p)[:,None]].mean()*100 for p in ('all','2023-2026 calm','2022 Q2-Q4')]
        log(f' {nm:28s} | '+' | '.join(row)+f' || {ms[0]:.1f}% | {ms[1]:.1f}% | {ms[2]:.1f}%')
# coverage of floor-only
mm_=lambda pn: ok&pmask(pn)[:,None]
log('\nfloor-only chain 19.56%: '+' | '.join(f'{pn}: {(cmin.values[mm_(pn)]<=-chain).mean()*100:.2f}%' for pn in pl))
open('r1_guard_out.txt','w',encoding='utf-8').write('\n'.join(out))
