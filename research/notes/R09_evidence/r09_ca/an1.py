import pandas as pd, sys
pd.set_option("display.width",250); pd.set_option("display.max_columns",30); pd.set_option("display.max_colwidth",50)
df=pd.read_csv(sys.argv[1])
print(df.shape)
for c in ["category","action_type_en","event_code","issue_type"]: print(df[c].value_counts(dropna=False).head(15).to_dict())
print(df.notna().mean().round(2).to_dict())
d=df[df.exright_date.notna()].copy()
d["ex"]=d.exright_date.str[:10]
print(d[["ex","record_date","payout_date","issue_date","event_code","action_type_en","exercise_ratio","value_per_share","issue_type","event_title_en"]].sort_values("ex").assign(record_date=lambda x:x.record_date.str[:10],payout_date=lambda x:x.payout_date.str[:10],issue_date=lambda x:x.issue_date.str[:10]).query("ex>='2019-12-01'").to_string())
