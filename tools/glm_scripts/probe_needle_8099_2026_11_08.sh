#!/usr/bin/env bash
# Зонд состояния lazy-сервера Страты на 8099: что отвечает /health, /props, и жив ли носитель.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
"$PY" -X utf8 - <<'PYEOF'
import json, urllib.request, urllib.error, time
for path in ("/health", "/props", "/v1/models"):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:8099{path}", timeout=10) as r:
            body = r.read(1500).decode("utf-8", "replace")
        print(f"{path}: HTTP {r.status} {body[:600]}")
    except urllib.error.HTTPError as e:
        print(f"{path}: HTTP {e.code} {e.read(400).decode('utf-8','replace')}")
    except Exception as e:
        print(f"{path}: {type(e).__name__}: {e}")
PYEOF
echo "--- процессы q36/strata:"
ps -W 2>/dev/null | grep -Ei 'strata|q36' || echo "нет процессов strata/q36"
echo "--- nvidia-smi:"
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>&1
