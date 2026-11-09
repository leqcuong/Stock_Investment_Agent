import pandas as pd
pd.set_option("display.width",250); pd.set_option("display.max_colwidth",90)
df=pd.read_csv("probe/events_FPT.csv")
print(df.groupby("event_code").agg(n=("id","count"),name=("event_name_en","first"),ex=("exright_date",lambda s:s.notna().sum())))
print(df[df.event_code=="AIS"][["public_date","event_title_en","exright_date","record_date"]].head(5))
print(df[df.event_code=="DDRP"][["public_date","event_title_en"]].head(3))
print(df.public_date.min(), df.public_date.max())
print(df[["public_date","exright_date","record_date","payout_date","issue_date"]].head(5))
