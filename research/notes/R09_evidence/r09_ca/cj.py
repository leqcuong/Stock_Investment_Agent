import sqlite3, pandas as pd
con=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro", uri=True)
sy=pd.read_sql("select * from symbols",con).set_index("symbol")
priced=set(r[0] for r in con.execute("select distinct symbol from daily_bars"))
unp=[s for s in sy.index if s not in priced]
print("symbols total",len(sy),"priced",len(priced),"unpriced",len(unp),sy.loc[unp,"exchange"].value_counts().to_dict())
cj=pd.read_sql("select kind,symbol,status,rows,error_code from crawl_job",con)
print(cj.groupby(["kind","status"]).size().to_dict())
x=cj[cj.symbol.isin(unp)]
print(x.groupby(["kind","status","error_code"],dropna=False).size())
print("unpriced exchange=DELISTED w/ daily job error codes:",x[x.kind.str.contains("daily",case=False)].groupby("error_code",dropna=False).symbol.nunique().to_dict())
print(sy.loc[unp].index.tolist())
print("INDEX symbols:",sy[sy.exchange=="INDEX"].index.tolist())
