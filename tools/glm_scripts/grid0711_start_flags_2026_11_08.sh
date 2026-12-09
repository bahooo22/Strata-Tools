#!/bin/bash
# Дословная печать флагов MTP/att/reserve из строк запуска журналов сетки 07.11.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
python - <<'PY'
import re
pairs = [
    ("64k", r"C:/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-64k-super.log", 17),
    ("80k", r"C:/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-80k.log", 23),
    ("96k", r"C:/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-96k-super-main-fa.log", None),
    ("128k", r"C:/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-128k-super-main-fa.log", None),
    ("160k", r"C:/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-160k.log", None),
]
for tag, path, n in pairs:
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError as e:
        print("%-5s ОТКАЗ %s" % (tag, e))
        continue
    idx = (n - 1) if n else next((i for i, l in enumerate(lines) if "--mtp" in l), None)
    if idx is None or idx >= len(lines):
        print("%-5s строка с флагами не найдена (всего %d)" % (tag, len(lines)))
        continue
    l = lines[idx]
    got = {}
    for f in ("--mtp", "--att-mb", "--vram-reserve-mib", "--kv-type", "--prefill"):
        m = re.search(re.escape(f) + r"\s+(\S+)", l)
        got[f] = m.group(1) if m else "нет"
    print("%-5s log:%d  %s" % (tag, idx + 1, "  ".join("%s=%s" % (k, v) for k, v in got.items())))
PY
