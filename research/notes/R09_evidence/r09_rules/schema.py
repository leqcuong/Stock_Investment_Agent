import sqlite3
for p in ["D:/AI/VN_Stock_Scanner/data/market_daily.sqlite","D:/AI/VN_Stock_Scanner/data/intraday_1m.sqlite"]:
    c=sqlite3.connect("file:"+p+"?mode=ro",uri=True)
    for n,s in c.execute("select name,sql from sqlite_master where type in ('table','index')"):
        print(s)
    print(p)
c=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro",uri=True)
print(c.execute("select * from symbols limit 3").fetchall())
print(c.execute("select * from daily_bars limit 3").fetchall())
print(c.execute("select exchange,count(*) from symbols group by 1").fetchall())
c=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/intraday_1m.sqlite?mode=ro",uri=True)
for t, in c.execute("select name from sqlite_master where type='table'").fetchall():
    print(t, c.execute(f"select * from {t} limit 2").fetchall())
