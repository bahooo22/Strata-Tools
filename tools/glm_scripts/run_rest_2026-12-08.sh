#!/bin/bash
# Остаток сетки после HE+: ждём завершения heplus_runner, затем MATH-500 x4 и отказы x4.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session"
mkdir -p "$OUT/math500" "$OUT/refusal"
DONE="$OUT/rest-done.txt"
rm -f "$DONE"

cnt_heplus() {
  powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -match 'heplus_runner' } | Measure-Object).Count" 2>/dev/null | tr -d '\r'
}

echo "[$(date +%H:%M)] wait heplus..."
n=0
while [ "$(cnt_heplus)" != "0" ]; do
  n=$((n+1)); [ "$n" -gt 180 ] && { echo "heplus wait timeout"; break; }
  sleep 60
done
echo "[$(date +%H:%M)] heplus done, start math"

for m in abiray heretic; do
  python -X utf8 "$S/math_bench.py" --model "$m" --limit 50 --out "$OUT/math500" 2>&1 | tail -1
done
for m in kat huihui; do
  python -X utf8 "$S/math_bench.py" --model "$m" --limit 50 --out "$OUT/math500" --exe "G:/tmp/build-r2/strata-q36.exe" 2>&1 | tail -1
done
echo "[$(date +%H:%M)] math done, start refusal"

python -X utf8 "$S/refusal_bench_2026-12-07.py" --mode qwen4 --model abiray  --port 8185 --out "$OUT/refusal" 2>&1 | tail -1
python -X utf8 "$S/refusal_bench_2026-12-07.py" --mode qwen4 --model heretic --port 8186 --out "$OUT/refusal" 2>&1 | tail -1
python -X utf8 "$S/refusal_bench_2026-12-07.py" --mode q36 --model kat     --port 8187 --out "$OUT/refusal" 2>&1 | tail -1
python -X utf8 "$S/refusal_bench_2026-12-07.py" --mode q36 --model huihui  --port 8188 --out "$OUT/refusal" 2>&1 | tail -1

echo "REST_DONE $(date +%H:%M)" > "$DONE"
echo REST_DONE
