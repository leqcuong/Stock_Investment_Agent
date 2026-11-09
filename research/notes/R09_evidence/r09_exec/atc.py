import numpy as np, pandas as pd, sqlite3, pickle
ev=pd.read_pickle("ev.pkl"); cal,syms,P=pd.read_pickle("panel.pkl")
O,H,L,C,V=[P[k].values for k in['open','high','low','close','volume']]
n=len(cal); cal_ord=cal.values.astype('datetime64[D]').astype(np.int64)
conn=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/intraday_1m.sqlite?mode=ro",uri=True)
e0=ev[ev.p1m & ev.entry_traded].copy(); e0['e']=e0.i+1
band={'HOSE':.07,'HNX':.10,'UPCOM':.15}
rows=[]
for j,g in e0.groupby('j'):
    sym=syms[j]; ex=g.ex.iloc[0]
    b=pd.read_sql("select ts,open,high,low,close,volume from bars_1m where symbol=? order by ts",conn,params=(sym,))
    if len(b)==0: continue
    ts=b.ts.values; day=(ts+25200)//86400; mn=((ts+25200)%86400)//60
    ud,first=np.unique(day,return_index=True); last=np.append(first[1:],len(day)); dm={d:(a,z) for d,a,z in zip(ud,first,last)}
    bc,bh,bl,bv=b.close.values,b.high.values,b.low.values,b.volume.values
    for e,cap in zip(g.e.values,0.001*g.med.values):
        d=cal_ord[e]
        if d not in dm: continue
        a,z=dm[d]; m=mn[a:z]; v=bv[a:z]; c=bc[a:z]; tp=(bh[a:z]+bl[a:z]+bc[a:z])/3
        tot=v.sum()
        if tot<=0: continue
        dc=C[e,j]; pc=C[e-1,j]
        atc=(m>=885)       # 14:45 bar (ATC print)
        pre=(m>=855)&(m<885)   # 14:15-14:44 continuous
        last5=(m>=880)&(m<885)
        vw_pre=(tp[pre]*v[pre]).sum()/v[pre].sum() if v[pre].sum()>0 else np.nan
        vw5=(tp[last5]*v[last5]).sum()/v[last5].sum() if v[last5].sum()>0 else np.nan
        lastp=c[-1]
        rows.append(dict(ex=ex,sym=sym,date=cal[e],dc=dc,pc=pc,band=band.get(ex,np.nan),
          atc_vol=v[atc].sum(),atc_turn=(v[atc]*c[atc]).sum()*1000,tot=tot,cap=cap,
          last_hm=int(m[-1]),vw_pre=vw_pre,vw5=vw5,lastp=lastp,
          hi=H[e,j],lo=L[e,j],op=O[e,j],nbars_atc=int(atc.sum())))
r=pd.DataFrame(rows); r.to_pickle("atc_rows.pkl"); print(len(r))
