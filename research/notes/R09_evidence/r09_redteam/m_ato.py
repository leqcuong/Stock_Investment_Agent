import sqlite3, numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); exg=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
conn=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/intraday_1m.sqlite?mode=ro",uri=True)
i0=np.searchsorted(cal,pd.Timestamp('2024-01-01'))
rows=[]
for ex_,lim in (('HOSE',80),('HNX',40)):
  jj=[j for j in np.where(exg==ex_)[0] if np.nanmedian(M[i0:,j])>=1e10][:lim]
  for j in jj:
    b=pd.read_sql("select ts,volume from bars_1m where symbol=? and ts>=? order by ts",conn,params=(syms[j],int(pd.Timestamp('2024-01-01',tz='Asia/Ho_Chi_Minh').timestamp())))
    b['day']=(b.ts+25200)//86400; b['mn']=((b.ts+25200)%86400)//60
    tot=b.groupby('day').volume.sum()
    first=b[b.mn<=(556 if ex_=='HOSE' else 541)].groupby('day').volume.sum()   # HOSE: 09:15(+1) ; HNX 09:00
    atc=b[b.mn>=885].groupby('day').volume.sum()
    d=pd.DataFrame({'tot':tot,'first':first,'atc':atc}).fillna(0)
    d=d[d.tot>0]
    for dd,r in d.iterrows():
        dt=pd.Timestamp(dd*86400,unit='s'); i=np.searchsorted(cal,dt)
        if i>=len(cal) or cal[i]!=dt or i<1: continue
        rows.append((ex_,syms[j],dt,r['first']/r.tot,r.atc/r.tot,M[i-1,j], V[i,j]*C[i,j]*1000))
r=pd.DataFrame(rows,columns=['ex','s','d','ato_sh','atc_sh','med','turn'])
r['cap']=0.001*r.med
r['cap_over_ato']=r.cap/(r.ato_sh*r.turn).replace(0,np.nan)
for ex_,g in r.groupby('ex'):
    print(ex_,len(g),"first-bar share of day volume q10/50/90:",g.ato_sh.quantile([.1,.5,.9]).round(4).tolist(),"; ATC-bar share q50:",g.atc_sh.median().round(4),"; order cap / first-bar turnover q50/q90:",g.cap_over_ato.quantile([.5,.9]).round(3).tolist(),"; share cap>25% of first bar:",(g.cap_over_ato>0.25).mean().round(3),"; cap>100%:",(g.cap_over_ato>1).mean().round(3))
