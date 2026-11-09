import pandas as pd, numpy as np
pd.set_option('display.width',220); pd.set_option('display.max_columns',50)
tr=pd.read_pickle('tr3.pkl')
def tk(p,ex):
    t=np.where(p<10000,10,np.where(p<50000,50,100))
    return np.where(ex=='HOSE',t,100)
tr['tick_rel']=tk(tr.close_v.values,tr.exchange.values)/tr.prev_close_v.values
tr['open_c']=(tr.open/tr.prev_close-1)>=tr.b-tr.tick_rel-1e-6
tr['open_f']=(tr.open/tr.prev_close-1)<=-tr.b+tr.tick_rel+1e-6
tr['high_c']=(tr.high/tr.prev_close-1)>=tr.b-tr.tick_rel-1e-6
tr['low_f']=(tr.low/tr.prev_close-1)<=-tr.b+tr.tick_rel+1e-6
tr['rigid_c']=tr.lock_c&tr.lh&tr.open_c
tr['rigid_f']=tr.lock_f&tr.lh&tr.open_f
L=tr[(tr.liq=='>=10bn')]
print('=== (a) liquid gate rows (med20>=10bn), % of traded rows ===')
rows=[]
for e,gp in L.groupby('exchange'):
    rows.append(dict(ex=e,n=len(gp),close_c=100*gp.lock_c.mean(),close_f=100*gp.lock_f.mean(),open_c=100*gp.open_c.mean(),open_f=100*gp.open_f.mean(),
      high_c=100*gp.high_c.mean(),low_f=100*gp.low_f.mean(),lh=100*gp.lh.mean(),rigid_c=100*gp.rigid_c.mean(),rigid_f=100*gp.rigid_f.mean(),
      touchc_notclose=100*(gp.high_c&~gp.lock_c).mean(), touchf_notclose=100*(gp.low_f&~gp.lock_f).mean()))
print(pd.DataFrame(rows).round(3))
print('--- close at limit given touch of limit (liquid) ---')
for e,gp in L.groupby('exchange'):
    print(e,'P(close at ceil|high touched)',round(100*gp.lock_c[gp.high_c].mean(),1),' P(close at flo|low touched)',round(100*gp.lock_f[gp.low_f].mean(),1))
# stricter grid-verified
G=L[L.grid&(L.gap_sess==1)]
print('grid-verified liquid rows',len(G))
for e,gp in G.groupby('exchange'):
    print(e,len(gp),'close_c',round(100*gp.lock_c.mean(),3),'close_f',round(100*gp.lock_f.mean(),3),'rigid_c',round(100*gp.rigid_c.mean(),3),'rigid_f',round(100*gp.rigid_f.mean(),3))
print('=== (c) next-session gap after probable lock ===')
tr=tr.sort_values(['symbol','d']).reset_index(drop=True)
nx=tr.groupby('symbol')
tr['n_open']=nx.open.shift(-1); tr['n_sidx']=nx.sidx.shift(-1); tr['n_prev']=nx.prev_close.shift(-1)
tr['n_lockc']=nx.lock_c.shift(-1); tr['n_lockf']=nx.lock_f.shift(-1); tr['n_openc']=nx.open_c.shift(-1);tr['n_openf']=nx.open_f.shift(-1)
ok=(tr.n_sidx==tr.sidx+1)
tr['gap']=tr.n_open/tr.close-1
def gstats(gp,label):
    g=gp.gap
    return dict(grp=label,n=len(g),mean=100*g.mean(),med=100*g.median(),p10=100*g.quantile(.1),p90=100*g.quantile(.9),
       pos=100*(g>0.0005).mean(),neg=100*(g<-0.0005).mean(),flat=100*(g.abs()<=0.0005).mean(),
       abs_gt2=100*(g.abs()>0.02).mean(),abs_gt3=100*(g.abs()>0.03).mean(),abs_gt5=100*(g.abs()>0.05).mean())
res=[]
for liqsel,lname in [(tr.liq=='>=10bn','liq'),(tr.liq.isin(['>=10bn','1-10bn']),'liq+mid'),(tr.liq!='zzz','all')]:
    for e in ['HOSE','HNX','UPCOM']:
        base=tr[ok&liqsel&(tr.exchange==e)&tr.gap.notna()]
        res.append(gstats(base,f'{lname}/{e}/ALLDAYS'))
        c=base[base.lock_c]; res.append(gstats(c,f'{lname}/{e}/after ceil-close'))
        res.append(dict(gstats(c[c.n_openc==True],f'{lname}/{e}/after ceil-close, next open at ceil')))
        f=base[base.lock_f]; res.append(gstats(f,f'{lname}/{e}/after floor-close'))
        cr=base[base.lock_c&base.lh]; res.append(gstats(cr,f'{lname}/{e}/after ceil rigid(close=ceil,lh)'))
        fr=base[base.lock_f&base.lh]; res.append(gstats(fr,f'{lname}/{e}/after floor rigid'))
R=pd.DataFrame(res).round(2); print(R.to_string())
# persistence
print('--- persistence: P(next close at same limit | close at limit) and P(next open at limit) ---')
for liqsel,lname in [(tr.liq=='>=10bn','liq'),(tr.liq!='zzz','all')]:
  for e in ['HOSE','HNX','UPCOM']:
    base=tr[ok&liqsel&(tr.exchange==e)]
    c=base[base.lock_c]; f=base[base.lock_f]
    print(lname,e,'ceil n',len(c),'next close ceil',round(100*c.n_lockc.mean(),1),'next open ceil',round(100*c.n_openc.mean(),1),'| floor n',len(f),'next close floor',round(100*f.n_lockf.mean(),1),'next open floor',round(100*f.n_openf.mean(),1))
tr.to_pickle('tr4.pkl')
print('=== (d) tick effects, liquid gate, price<10k (grid-verified raw-like rows) ===')
D=tr[(tr.liq=='>=10bn')]
for e,gp in D.groupby('exchange'):
    p=gp.close_v; low=gp[(p<10000)]
    lg=low[low.grid]
    print(e,'liquid rows',len(gp),'price<10k (adj proxy) share %',round(100*len(low)/len(gp),2),' grid-verified n',len(lg))
    if len(lg):
        tr_rel=tk(lg.close_v.values,lg.exchange.values)/lg.close_v.values
        rng_ticks=(lg.high_v-lg.low_v)/tk(lg.close_v.values,lg.exchange.values)
        print('   tick_rel median %.3f%% p90 %.3f%% max %.3f%%; share tick>=0.5%%: %.1f%%  >=1%%: %.1f%%; median day range in ticks %.1f, p10 %.1f; share range<=3 ticks %.1f%%'%(
          100*np.median(tr_rel),100*np.quantile(tr_rel,.9),100*tr_rel.max(),100*(tr_rel>=0.005).mean(),100*(tr_rel>=0.01).mean(),np.median(rng_ticks),np.quantile(rng_ticks,.1),100*(rng_ticks<=3).mean()))
    # all low rows in last year by symbol-level price proxy: not on grid
# tick_rel by price level table (HOSE), band shortfall due to rounding
print('rounding shortfall of ceiling vs nominal band, HOSE 7%, by ref price (VND)')
for ref in [1000,1500,2000,3000,5000,8000,9000,9500,10000,12650,15000,20000,30000,49000,50000,80000]:
    for ex,b in [('HOSE',.07),('HNX',.10)]:
        raw=ref*(1+b); t=tk(np.array([raw]),np.array([ex]))[0]; c=np.floor(raw/t+1e-9)*t
        rf=ref*(1-b); t2=tk(np.array([rf]),np.array([ex]))[0]; f=np.ceil(rf/t2-1e-9)*t2
        print(ex,ref,'tick',t,'ceil',c,'(%.2f%%)'%(100*(c/ref-1)),'floor',f,'(%.2f%%)'%(100*(f/ref-1)),'tick/ref %.2f%%'%(100*t/ref))
