import sqlite3, pandas as pd, numpy as np, time
con=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/intraday_1m.sqlite?mode=ro",uri=True)
syms=[r[0] for r in con.execute("select distinct symbol from bars_1m")]
out=[];t0=time.time()
for i,s in enumerate(syms):
    b=pd.read_sql("select ts,open,high,low,close,volume from bars_1m where symbol=?",con,params=(s,))
    lt=b.ts.values+7*3600
    b['dkey']=pd.to_datetime(lt,unit='s').strftime('%Y-%m-%d'); b['m']=(lt%86400)//60
    g=b.groupby('dkey')
    r=pd.DataFrame({'first_m':g.m.min(),'last_m':g.m.max(),'nbar':g.size(),'vol':g.volume.sum(),'n_pre0915':g.m.apply(lambda x:(x<555).sum())})
    pre=b[b.m<870]  # continuous phase ends 14:30 (HOSE/HNX)
    r['pre_close']=pre.sort_values('m').groupby('dkey').close.last()
    r['pre_vol']=pre.groupby('dkey').volume.sum()
    atc=b[b.m==885]; r['atc_vol']=atc.groupby('dkey').volume.sum(); r['atc_close']=atc.groupby('dkey').close.last()
    mid=b[(b.m>=870)&(b.m<885)]; r['mid_vol']=mid.groupby('dkey').volume.sum()
    post=b[b.m>885]; r['post_vol']=post.groupby('dkey').volume.sum(); r['post_close']=post.sort_values('m').groupby('dkey').close.last()
    # first bar
    fb=b.sort_values('m').groupby('dkey').first(); r['fb_vol']=fb.volume; r['fb_m']=fb.m
    r['symbol']=s; out.append(r.reset_index())
    if i%300==0: print(i,len(syms),time.time()-t0,flush=True)
pd.concat(out).to_pickle('m2res.pkl'); print('done')
