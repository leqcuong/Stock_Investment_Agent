import sqlite3, pandas as pd, numpy as np
c=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/intraday_1m.sqlite?mode=ro",uri=True)
for s in ['FPT','HPG','SHB','VND']:
    b=pd.read_sql("select * from bars_1m where symbol=?",c,params=(s,))
    t=pd.to_datetime(b.ts,unit='s',utc=True).dt.tz_convert('Asia/Ho_Chi_Minh')
    b['t']=t; b['day']=t.dt.date; b['hm']=t.dt.strftime('%H:%M')
    print(s,len(b),b.t.min(),b.t.max(),'days',b.day.nunique())
    print(b.groupby('day').size().describe()[['mean','min','max']].to_dict())
    print(b.hm.value_counts().head(5).to_dict(), 'first-bars hm:',b.groupby('day').hm.first().value_counts().head(4).to_dict(),'last',b.groupby('day').hm.last().value_counts().head(4).to_dict())
    # first bar volume share
    fv=b.groupby('day').apply(lambda g: g.volume.iloc[0]/g.volume.sum())
    print('first bar vol share median',fv.median())
    print(b[b.hm.isin(['09:00','09:15'])].groupby('hm').volume.median().to_dict())
    print(c.execute("select symbol,min(ts),max(ts) from bars_1m where symbol=?",(s,)).fetchall())
