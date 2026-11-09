import sqlite3, numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); exg=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
conn=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/intraday_1m.sqlite?mode=ro",uri=True)
i0=np.searchsorted(cal,pd.Timestamp('2025-01-01')); 
jj=[j for j in np.where(exg=='HOSE')[0] if np.nanmedian(M[i0:,j])>=3e10][:60]
rows=[]
for j in jj:
    b=pd.read_sql("select ts,open,high,low,close,volume from bars_1m where symbol=? and ts>=? order by ts",conn,params=(syms[j],int(pd.Timestamp('2025-01-01',tz='Asia/Ho_Chi_Minh').timestamp())))
    if len(b)==0: continue
    b['day']=(b.ts+25200)//86400; b['mn']=((b.ts+25200)%86400)//60
    for d,g in b.groupby('day'):
        dt=pd.Timestamp(d*86400,unit='s')
        i=np.searchsorted(cal,dt)
        if i>=len(cal) or cal[i]!=dt or not (V[i,j]>0): continue
        f=g.iloc[0]
        rows.append((syms[j],dt,O[i,j],f.open,f.mn,C[i,j],g.iloc[-1].close, g.iloc[-1].mn, H[i,j],g.high.max(), L[i,j],g.low.min()))
r=pd.DataFrame(rows,columns=['s','d','dopen','mopen','mn0','dclose','mclose','mnl','dh','mh','dl','ml'])
print(len(r))
print("first bar minute-of-day quantiles",r.mn0.value_counts(normalize=True).head(5).round(3).to_dict())
print("daily open == first 1m open:",(np.abs(r.dopen-r.mopen)<1e-6).mean().round(4),"; abs diff>0.5%:",((r.dopen/r.mopen-1).abs()>0.005).mean().round(4))
print("daily close == last 1m close:",(np.abs(r.dclose-r.mclose)<1e-6).mean().round(4)," last bar minute dist",r.mnl.value_counts(normalize=True).head(4).round(3).to_dict())
print("daily high==max 1m high:",(np.abs(r.dh-r.mh)<1e-6).mean().round(4)," low:",(np.abs(r.dl-r.ml)<1e-6).mean().round(4))
x=r[np.abs(r.dopen-r.mopen)>1e-6]
print(x.head(8))
print("=== vintage mismatch daily vs 1m")
r['ratio']=r.dl/r.ml
r['mis']=(r.ratio-1).abs()>1e-4
print("rows with daily low != 1m min low beyond 1e-4:",r.mis.mean().round(4),"; symbols affected:",r[r.mis].s.nunique(),"of",r.s.nunique())
g=r[r.mis].groupby('s').agg(n=('d','size'),first=('d','min'),last=('d','max'),ratio_med=('ratio','median'),ratio_min=('ratio','min'),ratio_max=('ratio','max'))
print(g.head(15))
# Does the ratio flip at a date (ex-date between crawls)?
print(r[r.s=='BAF'].set_index('d')[['ratio']].iloc[::20].T.round(4).to_string()[:900] if (r.s=='BAF').any() else '')
for s in g.index[:3]:
    x=r[r.s==s].set_index('d').ratio; ch=x[(x.round(4).diff()!=0)]
    print(s,"ratio change dates",[(str(d.date()),round(v,4)) for d,v in ch.items()][:8])
