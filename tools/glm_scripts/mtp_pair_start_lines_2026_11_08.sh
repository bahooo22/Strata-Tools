#!/bin/bash
# Полный разбор строк запуска 17, 62, 71 журнала 64k: MTP/att/reserve/SUPER_CHUNK/FA.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
python - <<'PY'
import re
L = r"C:/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-64k-super.log"
lines = open(L, encoding="utf-8", errors="replace").read().splitlines()
for n in (17, 62, 71):
    l = lines[n - 1]
    out = []
    for f in ("--mtp", "--att-mb", "--vram-reserve-mib", "--kv-type", "--prefill", "--max-context"):
        m = re.search(re.escape(f) + r"\s+(\S+)", l)
        out.append("%s=%s" % (f, m.group(1) if m else "нет"))
    env = re.findall(r"STRATA_Q36_[A-Z_]+=\S+", l)
    print(":%d  %s  env=%s" % (n, "  ".join(out), " ".join(env) if env else "в строке нет"))
PY
