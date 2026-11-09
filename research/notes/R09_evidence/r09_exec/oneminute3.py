import numpy as np, pandas as pd, sqlite3, pickle, time
ev=pd.read_pickle("ev.pkl"); cal,syms,P=pd.read_pickle("panel.pkl")
O,H,L,C,V,Tn=[P[k].values for k in['open','high','low','close','volume','turn']]
n=len(cal)
Cn=np.where(V>0,C,np.nan)
rr=np.log(pd.DataFrame(Cn).ffill(limit=5)).diff()
SIG=rr.rolling(20,min_periods=15).std().values
cal_ord=(cal.values.astype('datetime64[D]').astype(np.int64))
conn=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/intraday_1m.sqlite?mode=ro",uri=True)
e0=ev[ev.p1m & ev.entry_traded].copy(); e0['e']=e0.i+1
e0=e0[e0.e+10<=n-1]            # need full window incl. exit open day
SS=[.03,.05,.07]; TT=[.05,.10,.15]
K=10
def tick(px):  # px in VND, HOSE tiers; HNX/UPCOM 100 handled by caller
    return np.where(px<10000,10,np.where(px<50000,50,100))
recs=[]      # combo outcome records
cons=[]      # consistency per entry day
tch=[]       # target touch records
stp=[]       # stop overshoot records
t0=time.time()
for jn,(j,g) in enumerate(e0.groupby('j')):
    sym=syms[j]
    b=pd.read_sql("select ts,open,high,low,close,volume from bars_1m where symbol=? order by ts",conn,params=(sym,))
    if len(b)==0: continue
    ts=b.ts.values; day=(ts+25200)//86400
    ud,first=np.unique(day,return_index=True); last=np.append(first[1:],len(day))
    dmap={d:(a,z) for d,a,z in zip(ud,first,last)}
    bo,bh,bl,bc,bv=[b[x].values for x in['open','high','low','close','volume']]
    ex=g.ex.iloc[0]
    e=g.e.values; N=len(e)
    idx=e[:,None]+np.arange(K)[None,:]
    oo,hh,ll,cc,vv=O[idx,j],H[idx,j],L[idx,j],C[idx,j],V[idx,j]
    E=O[e,j][:,None]
    valid=(vv>0)&~np.isnan(hh)
    # entry-day consistency & ATO/ATC & VWAP
    for r in range(N):
        d=cal_ord[e[r]]
        if d not in dmap: continue
        a,z=dmap[d]
        tp=(bh[a:z]+bl[a:z]+bc[a:z])/3; vol=bv[a:z]
        sv=vol.sum()
        if sv<=0: continue
        vw=(tp*vol).sum()/sv
        fo=bo[a]; single=(bo[a]==bh[a]==bl[a]==bc[a])
        cons.append(dict(sym=sym,ex=ex,date=cal[e[r]],d_open=O[e[r],j],d_high=H[e[r],j],d_low=L[e[r],j],d_close=C[e[r],j],d_vol=V[e[r],j],
            m_open=fo,m_high=bh[a:z].max(),m_low=bl[a:z].min(),m_close=bc[z-1],m_vol=sv,vwap=vw,
            first_single=single,first_vol=vol[0],first_turn=vol[0]*bc[a]*1000,first_hm=int(((ts[a]+25200)%86400)//60),
            last_vol=vol[-1],last_hm=int(((ts[z-1]+25200)%86400)//60),last_single=(bo[z-1]==bh[z-1]==bl[z-1]==bc[z-1]),
            nb=z-a,cap=g.cap.iloc[r] if 'cap' in g else 0.001*g.med.iloc[r]))
    for s in SS:
        for t in TT:
            stop=E*(1-s); tgt=E*(1+t)
            kk=np.arange(K)[None,:]
            gapS=(kk>=1)&(oo<=stop)&valid
            gapT=(kk>=1)&(oo>=tgt)&valid
            hitS=(ll<=stop)&valid&~gapS&~gapT
            hitT=(hh>=tgt)&valid&~gapS&~gapT
            anyev=gapS|gapT|hitS|hitT
            has=anyev.any(1); k1=np.argmax(anyev,1)
            # entry-day-only flags
            both0=hitS[:,0]&hitT[:,0]; 
            recs.append(('entryday',s,t,N,int(hitS[:,0].sum()),int(hitT[:,0].sum()),int(both0.sum())))
            # also all days ever both in window (any day, not just first event day)
            bothany=(hitS&hitT)
            recs.append(('allbars',s,t,int(valid.sum()),int(hitS.sum()),int(hitT.sum()),int(bothany.sum())))
            # first-event classification
            for r in np.where(has)[0]:
                k=k1[r]
                typ='gapS' if gapS[r,k] else 'gapT' if gapT[r,k] else ('both' if (hitS[r,k] and hitT[r,k]) else 'S' if hitS[r,k] else 'T')
                truth=''
                h_={}
                if typ=='both':
                    d=cal_ord[idx[r,k]]
                    if d in dmap:
                        a,z=dmap[d]
                        sl=bl[a:z]<=stop[r,0]; th=bh[a:z]>=tgt[r,0]
                        iS=np.argmax(sl) if sl.any() else -1; iT=np.argmax(th) if th.any() else -1
                        if iS<0 or iT<0: truth='1m_missing'
                        elif ts[a+iS]<ts[a+iT]: truth='S_first'
                        elif ts[a+iS]>ts[a+iT]: truth='T_first'
                        else: truth='same_min'
                        # the 'same minute' bar: record whether it is the 09:15 bar
                        samemin_open=(truth=='same_min' and iS==0)
                    else: truth='no_1m_day'; samemin_open=False
                    o_,h_,l_,c_=oo[r,k],hh[r,k],ll[r,k],cc[r,k]
                    H3='T' if (h_-o_)<(o_-l_) else 'S'
                    H4='S' if c_>=o_ else 'T'
                    recs.append(('first',s,t,typ,truth,H3,H4,int(k),bool(samemin_open),ex,cal[idx[r,k]],SIG[e[r]-1,j],(hh[r,k]-ll[r,k])/oo[r,k]))
                else:
                    recs.append(('first',s,t,typ,'','','',int(k),False,ex,None,np.nan,np.nan))
            recs.append(('first_none',s,t,int((~has).sum())))
    # target touch / trade-through, stop overshoot (ignoring the other level)
    capv=0.001*g.med.values
    for t in TT:
        tgt=E*(1+t)
        gapT=(np.arange(K)[None,:]>=1)&(oo>=tgt)&valid
        hit=(hh>=tgt)&valid&~gapT
        hs=hit.any(1); k1=np.argmax(hit,1)
        for r in np.where(hs)[0]:
            k=k1[r]; px=tgt[r,0]*1000
            tk=100 if ex!='HOSE' else int(tick(px))
            d=cal_ord[idx[r,k]]
            # upper bound volume traded at or above target on that day
            ub=np.nan; dayv=np.nan
            if d in dmap:
                a,z=dmap[d]; m=bh[a:z]>=tgt[r,0]
                ub=(bv[a:z][m]*tgt[r,0]*1000).sum(); dayv=(bv[a:z]*bc[a:z]*1000).sum()
            tch.append(dict(ex=ex,t=t,touch_only=bool(hh[r,k]*1000<px+tk-1e-6),ub_val=ub,day_val=dayv,cap=capv[r],k=int(k)))
    for s in SS:
        stop=E*(1-s)
        gapS=(np.arange(K)[None,:]>=1)&(oo<=stop)&valid
        hit=(ll<=stop)&valid&~gapS
        anyS=hit|gapS
        for r in np.where(anyS.any(1))[0]:
            k=np.argmax(anyS[r])
            if gapS[r,k]: stp.append(dict(ex=ex,s=s,kind='gap',over=(stop[r,0]-oo[r,k])/stop[r,0],close_over=(stop[r,0]-cc[r,k])/stop[r,0]))
            else: stp.append(dict(ex=ex,s=s,kind='intraday',over=(stop[r,0]-ll[r,k])/stop[r,0],close_over=(stop[r,0]-cc[r,k])/stop[r,0]))
    if jn%25==0: print(jn,sym,len(b),round(time.time()-t0),flush=True)
pickle.dump(dict(recs=recs,cons=cons,tch=tch,stp=stp),open("om_out3.pkl","wb"))
print("done",len(e0),time.time()-t0)
