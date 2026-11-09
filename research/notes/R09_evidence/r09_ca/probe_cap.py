import sys, warnings
warnings.filterwarnings("ignore")
sys.stdout.reconfigure(encoding="utf-8")
from vnstock import Reference
try:
    df = Reference().company("FPT").capital_history()
    df.to_csv("probe/capital_history_FPT.csv", index=False, encoding="utf-8")
    print("OK", df.shape); print(list(df.columns)); print(df.head(4).to_string()[:1200]); print(df.tail(2).to_string()[:600])
except Exception as e:
    print("ERR", type(e).__name__, getattr(e,"code",None), getattr(e,"action",None))
