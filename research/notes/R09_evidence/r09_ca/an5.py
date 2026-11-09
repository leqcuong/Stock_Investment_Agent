import sys; sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd
pd.set_option("display.width",250); pd.set_option("display.max_colwidth",90)
for s in ["BLU","VIS"]:
    e=pd.read_csv(f"probe/events_{s}.csv")
    print(s,len(e),e.event_code.value_counts().to_dict(), "public range",e.public_date.min()[:10] if len(e) else None,e.public_date.max()[:10] if len(e) else None)
    print(e[e.event_code.isin(["SUSP","MOVE","OTHE","DELI"])|e.event_title_en.fillna("").str.contains("elist|uspen|ancel",case=False)][["public_date","event_code","event_title_en","display_date1"]].head(8).to_string())
    print(e.sort_values("public_date",ascending=False)[["public_date","event_code","event_title_en"]].head(4).to_string())
