import sys, json, time
from vnstock import Reference
kind, sym = sys.argv[1], sys.argv[2]
c = Reference().company(sym)
try:
    df = getattr(c, kind)()
    df.to_csv(f"probe/{kind}_{sym}.csv", index=False, encoding="utf-8")
    print("OK", kind, sym, df.shape)
    print(list(df.columns))
    print(df.dtypes.astype(str).to_dict())
    print(df.head(3).to_string()[:1500])
except Exception as e:
    print("ERR", type(e).__name__, getattr(e,"code",None), getattr(e,"action",None), str(e)[:300])
