import sqlite3, pandas as pd, numpy as np
DB = r"D:\AI\VN_Stock_Scanner\data\market_daily.sqlite"
def load():
    c = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
    sy = pd.read_sql("select symbol,exchange,tier from symbols where exchange='HOSE'", c)
    bars = pd.read_sql("select symbol,d,open,high,low,close,volume from daily_bars where symbol in (select symbol from symbols where exchange='HOSE')", c)
    idx = pd.read_sql("select symbol,d,close from daily_bars where symbol in ('VNINDEX','VN30')", c)
    c.close()
    return sy, bars, idx
