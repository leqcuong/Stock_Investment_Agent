import sqlite3, sys
con=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro", uri=True)
print(con.execute("select name, sql from sqlite_master").fetchall())
print(con.execute("select count(*), count(distinct symbol), min(d), max(d) from daily_bars").fetchall())
for r in con.execute("select * from daily_bars where symbol='FPT' order by d limit 3"): print(r)
for r in con.execute("select * from daily_bars where symbol='FPT' order by d desc limit 3"): print(r)
