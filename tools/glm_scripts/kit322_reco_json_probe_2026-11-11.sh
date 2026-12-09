#!/usr/bin/env bash
# Разбор ложного «в подборе нет строки запуска»: старт-обвязка пишет run/recommend.json вторым
# вызовом recommend.py с --json, файл вышел 0 байт. Вопрос: что именно делает второй вызов -
# печатает JSON, печатает его в stderr, или падает с кодом 2 (и тогда 2>$null это скрывает).
# Ничего не меняется: только снятие фактов, stdout и stderr отдельно, код возврата.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
K='C:/Projects/Strata-3060Ti/harness/kit'
CFG="$K/run/config.json"
MODEL='D:/Strata/models/Qwen3.6-35B-A3B-UD-IQ3_S.gguf'
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
PY='C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe'
[ -x "$PY" ] || PY=python

COMMON=("$K/recommend.py" --gguf "$MODEL" --config "$CFG" --engine auto
        --exe-strata "$K/bin/strata-q36.exe" --exe-llama "$K/bin/llama-server.exe")

echo "=== 1) вызов БЕЗ --json (как печатает человекочитаемый подбор) ==="
"$PY" -X utf8 "${COMMON[@]}" > "$G/reco-plain.out" 2> "$G/reco-plain.err"
echo "  rc=$?  stdout=$(wc -c < "$G/reco-plain.out") байт, stderr=$(wc -c < "$G/reco-plain.err") байт"
tail -3 "$G/reco-plain.err" | sed 's/^/    err: /'

echo
echo "=== 2) тот же вызов С --json ==="
"$PY" -X utf8 "${COMMON[@]}" --json > "$G/reco-json.out" 2> "$G/reco-json.err"
rc2=$?
echo "  rc=$rc2  stdout=$(wc -c < "$G/reco-json.out") байт, stderr=$(wc -c < "$G/reco-json.err") байт"
echo "  первые 200 байт stdout:"; head -c 200 "$G/reco-json.out"; echo
echo "  stderr целиком:"; cat "$G/reco-json.err" | sed 's/^/    /'

echo
echo "=== 3) есть ли в выдаче ключ launch и window ==="
python -X utf8 - "$G/reco-json.out" <<'PY'
import json, pathlib, sys
raw = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8-sig")
if not raw.strip():
    print("  stdout пуст - сравнивать не с чем"); raise SystemExit(1)
d = json.loads(raw)
print("  ключи:", ", ".join(sorted(d.keys())))
print("  window:", d.get("window"))
print("  launch:", json.dumps(d.get("launch"), ensure_ascii=False)[:240])
PY
echo "  печать rc=$?"
