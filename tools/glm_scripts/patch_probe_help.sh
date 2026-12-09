#!/usr/bin/env bash
# Как именно звать strata-q36.exe: снимок usage и аргументов из рабочего профиля.
set -u
EXE="C:/Projects/Strata-3060Ti/engine/build/strata-q36.exe"
OUT="E:/tmp/strata-help.txt"
echo "== --help ==" | tee "$OUT"
timeout 60 "$EXE" --help > "$OUT" 2>&1
echo "rc=$?" | tee -a "$OUT"
sed -n '1,60p' "$OUT"
echo ""
echo "== профиль 96k: exe + args целиком =="
python -X utf8 - <<'PY' 2>&1 | tee -a "$OUT"
import json
p = "C:/Projects/Strata-3060Ti/harness/config/strata-coder-96k.json"
d = json.load(open(p, encoding="utf-8"))
for k in ("exe", "arguments", "args", "port", "env"):
    if k in d:
        print(f"{k}: {d[k]}")
print("keys:", sorted(d))
PY
