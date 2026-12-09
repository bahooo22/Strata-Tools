#!/usr/bin/env bash
# J. Прогон #337, шаг 1: usage живого q36 + тест upload-stream + наличие модели.
#    Аргументы шага 2 собираются по фактическому usage, а не по памяти.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
RAW="E:/tmp/patch-probes-2026-11-12.txt"
: > "$RAW"
S="C:/Projects/Strata-3060Ti"
EXE_Q36="$S/engine/build-kit/strata-q36.exe"
EXE_UP="$S/llama-kit/build-kit-cold/bin/test-cuda-upload-stream.exe"
DLL="$S/llama-kit/build-kit-cold/bin/ggml-cuda.dll"

echo "== J0. железо и носители ($(date -Is)) ==" | tee -a "$RAW"
ls -l --time-style=long-iso "$EXE_Q36" "$EXE_UP" "$DLL" 2>&1 | sed 's/^/  /' | tee -a "$RAW"
nvidia-smi --query-gpu=memory.used,memory.free --format=csv 2>&1 | sed 's/^/  /' | tee -a "$RAW"

echo | tee -a "$RAW"
echo "== J1. usage q36 (без аргументов, ожид rc!=0) ==" | tee -a "$RAW"
"$EXE_Q36" --help > E:/tmp/q36-help.txt 2>&1; rc=$?
echo "  rc=$rc строк=$(wc -l < E:/tmp/q36-help.txt)" | tee -a "$RAW"
grep -n -i -E 'usage|--serve|--max-context|--model|--kv-type|--chunk|--att-mb|--vram-reserve|--native|--mtp|--batch|--prefill|--draft' E:/tmp/q36-help.txt | head -40 | sed 's/^/  /' | tee -a "$RAW"

echo | tee -a "$RAW"
echo "== J2. тест upload-stream (наш H2D-патч) ==" | tee -a "$RAW"
if [ -f "$EXE_UP" ]; then
  cd "$(dirname "$EXE_UP")" || exit 1
  timeout 300 "$EXE_UP" > E:/tmp/upload-stream-out.txt 2>&1; rc=$?
  echo "  rc=$rc (0 = патч работает)" | tee -a "$RAW"
  echo "  строк вывода: $(wc -l < E:/tmp/upload-stream-out.txt)" | tee -a "$RAW"
  tail -30 E:/tmp/upload-stream-out.txt | sed 's/^/  | /' | tee -a "$RAW"
else
  echo "  НЕТ exe" | tee -a "$RAW"
fi

echo | tee -a "$RAW"
echo "== J3. модели на D: для прогона огромного окна ==" | tee -a "$RAW"
ls -l --time-style=long-iso /d/Strata/models/katcoder/*.gguf 2>/dev/null | sed 's/^/  /' | head -5 | tee -a "$RAW"
python -X utf8 - "$S/harness/config" <<'PY'
import json, os, sys, glob
rows = []
for p in glob.glob(os.path.join(sys.argv[1], "*.json")):
    try: d = json.load(open(p, encoding="utf-8-sig"))
    except Exception: continue
    s = json.dumps(d)
    for g in set(x.replace("\\\\", "\\").replace("\\", "/") for x in __import__("re").findall(r'"[A-Za-z]:[^"]*\.gguf"', s)):
        rows.append((os.path.basename(p), g, os.path.exists(g)))
live = [r for r in rows if r[2]]
print(f"  ссылок на gguf: {len(rows)}, живых: {len(live)}")
for name, g, ok in sorted(set(live))[:6]:
    print(f"   [есть] {name}: {g}")
PY
