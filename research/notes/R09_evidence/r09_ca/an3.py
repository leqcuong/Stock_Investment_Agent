import pandas as pd, glob
pd.set_option("display.width",250); pd.set_option("display.max_colwidth",80)
for sym in ["HPG","SSI","VNM","VND","STB"]:
    e=pd.read_csv(f"probe/events_{sym}.csv")
    x=e[(e.exright_date.notna())&(e.exright_date>="2019-12-01")&(e.event_code.isin(["DIV","ISS"]))]
    print("==",sym,len(e),"rows; ex-date rows since 2019-12:",len(x), "types:",x.groupby(["event_code",x.issue_type.fillna('-')]).size().to_dict())
    print("event_codes:",e.event_code.value_counts().to_dict())
    print("exercise_ratio notna:",e.exercise_ratio.notna().sum(),"value_per_share notna:",e.value_per_share.notna().sum(), "min public", e.public_date.min()[:10])
    y=x[x.issue_type.isin(["right","rights","private_placement","stock_dividend","bonus_share"])|x.event_code.eq("DIV")==False]
    print(y[["exright_date","event_code","issue_type","exercise_ratio","value_per_share","event_title_en"]].assign(exright_date=lambda d:d.exright_date.str[:10]).sort_values("exright_date").to_string(max_colwidth=70))
