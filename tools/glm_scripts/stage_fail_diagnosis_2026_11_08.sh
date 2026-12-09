#!/bin/bash
# Разбор двух сбойных прогонов: #267 (queue-stock-gpu-256.log усыпан сообщениями cmd.exe про
# «не распознано» на обрывках русских слов) и #268 (needle_run.py упал на HTTP 503).
# Здесь: кто запускал, что в бате, кодировка бата, последние строки серверного журнала иглы
# и сам needle-8099.json.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
SC="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"

echo "===== кто пишет queue-stock-gpu-256 и queue-needle-heretic ====="
grep -rln "queue-stock-gpu-256\|queue-needle-heretic" "$SC" "C:/Projects/Strata-3060Ti/harness" 2>/dev/null

echo
echo "===== содержимое run-stock-llama-gpu.bat ====="
B="C:/Projects/Strata-3060Ti/harness/scripts/run-stock-llama-gpu.bat"
python -X utf8 - "$B" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
raw = p.read_bytes()
print("байт =", len(raw), "| CRLF =", raw.count(b"\r\n"), "| LF =", raw.count(b"\n"))
for enc in ("utf-8", "cp866", "cp1251"):
    try:
        raw.decode(enc); print("декодируется как", enc); break
    except UnicodeDecodeError as e:
        print("НЕ", enc, str(e)[:60])
print("--- как utf-8 (ошибки заменяются) ---")
print(raw.decode("utf-8", "replace"))
PY

echo
echo "===== последние 25 строк серверного журнала иглы ====="
python -X utf8 - <<'PY'
import pathlib
p = pathlib.Path(r"E:/tmp/needle-8099-server.log")
for ln in p.read_bytes().decode("utf-8", "replace").splitlines()[-25:]:
    print("  ", ln)
PY

echo
echo "===== needle-8099.json ====="
python -X utf8 - <<'PY'
import json, pathlib
raw = pathlib.Path(r"E:/tmp/needle-8099.json").read_bytes().decode("utf-8", "replace")
try:
    d = json.loads(raw)
except Exception as e:
    print("битый JSON:", e); print(raw[:1500]); raise SystemExit
def cut(o):
    if isinstance(o, dict):
        return {k: (str(v)[:120] + "..." if isinstance(v, str) and len(v) > 120 else cut(v))
                for k, v in o.items()}
    if isinstance(o, list):
        return [cut(v) for v in o]
    return o
print(json.dumps(cut(d), ensure_ascii=False, indent=1)[:4000])
PY
