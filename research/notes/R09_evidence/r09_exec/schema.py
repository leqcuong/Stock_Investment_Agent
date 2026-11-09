import sqlite3
for f in ["market_daily","intraday_1m"]:
    c=sqlite3.connect(f"file:D:/AI/VN_Stock_Scanner/data/{f}.sqlite?mode=ro",uri=True)
    for r in c.execute("select name,sql from sqlite_master"): print(r)
    for t, in c.execute("select name from sqlite_master where type='table'").fetchall():
        print(t, c.execute(f"select count(*) from {t}").fetchone())
        print(str(c.execute(f"select * from {t} limit 3").fetchall()).encode("ascii","replace").decode())
