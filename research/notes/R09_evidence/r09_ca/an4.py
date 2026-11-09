import sys; sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd
pd.set_option("display.width",250); pd.set_option("display.max_colwidth",100)
e=pd.read_csv("probe/events_VND.csv")
print(e[e.event_code.isin(["MOVE","SUSP"])][["public_date","event_code","event_title_en","display_date1","display_date2","exright_date","start_date","end_date"]].to_string())
s=pd.read_csv("probe/events_SSI.csv")
r=s[s.issue_type=="rights_issue"]
print(r.iloc[0].dropna().to_string())
print(s[s.event_code=="AIS"][["public_date","event_title_en","issue_date","listing_date"]].head(6).to_string())
