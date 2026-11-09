import sys, time, warnings
warnings.filterwarnings("ignore")
from vnstock import Reference
for i,sym in enumerate(sys.argv[1:]):
    if i: time.sleep(12)
    try:
        df = Reference().company(sym).events()
        df.to_csv(f"probe/events_{sym}.csv", index=False, encoding="utf-8")
        print("OK", sym, df.shape, flush=True)
    except Exception as e:
        print("ERR", sym, type(e).__name__, getattr(e,"code",None), getattr(e,"action",None), flush=True)
        break
