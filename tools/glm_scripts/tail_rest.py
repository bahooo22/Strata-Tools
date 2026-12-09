import io, json, os, sys, time, traceback
from types import SimpleNamespace
sys.path.insert(0, "E:/tmp/log2md")
sys.path.insert(0, "C:/Projects/Strata-3060Ti/docs")
import log2md
import parse_inbox as pi

LIST = "E:/tmp/log2md/list-tail.txt"
OUT = "E:/tmp/log2md/out-tail"
opts = SimpleNamespace(docs_root="C:/Projects/Strata-3060Ti/docs", top=8, notices=20,
                       line=200, max_seg=90000)
paths = [l.strip() for l in io.open(LIST, encoding="utf-8") if l.strip()]
print("всего в списке: %d, готовых выходов: %d" % (len(paths), len(os.listdir(OUT))))
for idx, p in enumerate(paths):
    name = os.path.basename(os.path.dirname(p))
    out = os.path.join(OUT, name + ".md")
    if os.path.exists(out):
        print("%2d %s уже готов (%d Б)" % (idx + 1, name[:34], os.path.getsize(out)), flush=True)
        continue
    t0 = time.time()
    try:
        o, st = log2md.convert_file(p, OUT, opts)
        parsed, counters, _fm, _z = pi.parse_export(o)
        print("%2d %s вход=%d выход=%d сек=%.1f сегм=%d" % (
            idx + 1, name[:34], os.path.getsize(p), os.path.getsize(o),
            time.time() - t0, len(parsed)), flush=True)
    except Exception:
        print("%2d %s ИСКЛЮЧЕНИЕ:" % (idx + 1, name[:34]), flush=True)
        traceback.print_exc()
