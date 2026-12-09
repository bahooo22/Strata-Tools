#!/bin/bash
# Печать строк запуска и итоговых точек MTP-пары на 64k из журнала,
# чтобы цифры тела коммита были сняты с файла, а не из памяти.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
L="C:/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-64k-super.log"
python - <<'PY'
L = r"C:/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-64k-super.log"
lines = open(L, encoding="utf-8", errors="replace").read().splitlines()
print("всего строк:", len(lines))
for i, l in enumerate(lines, 1):
    if "--mtp" in l or "prompt" in l and "tok/s" in l:
        tag = "СТРОКА ЗАПУСКА" if "--mtp" in l else "ТОЧКА"
        print("%4d %s: %s" % (i, tag, l.strip()[:230]))
PY
