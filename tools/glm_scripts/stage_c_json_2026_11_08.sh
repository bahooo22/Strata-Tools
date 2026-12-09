#!/bin/bash
# Полные pp/tg шести повторов этапа C из двух журналов очереди.
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
"$PY" -X utf8 - <<'PYEOF'
import json
for f in (r"E:\tmp\gpu-queue-2026-11-08.log", r"E:\tmp\gpu-queue-2026-11-08b.log"):
    print("==", f)
    for ln in open(f, encoding="utf-8", errors="replace"):
        ln = ln.strip()
        if not ln.startswith("{"):
            continue
        try:
            d = json.loads(ln)
        except Exception:
            continue
        if d.get("cfg") != "strata-kat-iq4xs-96k-n8":
            continue
        keys = {k: v for k, v in d.items() if k not in ("usage", "response", "text")}
        print(json.dumps(keys, ensure_ascii=False))
        u = d.get("usage") or {}
        print("   usage:", json.dumps(u, ensure_ascii=False)[:300])
PYEOF
