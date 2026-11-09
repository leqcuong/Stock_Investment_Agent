import sys
p=sys.argv[1]
try:
    import fitz
    d=fitz.open(p); t="\n".join(pg.get_text() for pg in d)
except Exception as e:
    try:
        import pypdf
        t="\n".join(pg.extract_text() or "" for pg in pypdf.PdfReader(p).pages)
    except Exception as e2:
        print("no pdf lib",e,e2); sys.exit()
open(sys.argv[2],"w",encoding="utf-8").write(t); print(len(t))
