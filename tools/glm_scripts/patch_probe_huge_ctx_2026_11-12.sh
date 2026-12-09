#!/usr/bin/env bash
# K. Прогон #337, шаг 2: strata-q36 --serve с заведомо неподъёмным --max-context.
#    Цель - назвать, какой именно код печати откликается: наш need/free MiB (e74ccf1e, q36_engine.cu:3562)
#    или гейт окна #5715 (KV по кванту). Флаги взяты из git grep по q36_engine.cu, не из памяти.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S="C:/Projects/Strata-3060Ti"
EXE="$S/engine/build-kit/strata-q36.exe"
GGUF="D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
OUT="E:/tmp/strata-huge-ctx-2026-11-12.txt"

echo "== K0. префлайт =="
ls -l --time-style=long-iso "$EXE" "$GGUF" 2>&1 | sed 's/^/  /'
nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader 2>&1 | sed 's/^/  free\/used: /'
for p in strata-q36 llama-server; do
  echo "  процесс $p: $(tasklist //FI "IMAGENAME eq $p.exe" 2>/dev/null | grep -c -i "$p.exe")"
done

FREE=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1 | tr -d ' ')
if [ "${FREE:-0}" -lt 6000 ] || [ ! -x "$EXE" ] || [ ! -f "$GGUF" ]; then
  echo "ПРОПУЩЕНО: free=$FREE MiB либо нет exe/модели"; exit 3
fi

echo
echo "== K1. прогон: --max-context 400000 (нужно ~вдвое больше VRAM, чем есть) =="
# --native в q36 - алиас --model (q36_engine.cu:4414: `if (a == "--model" || a == "--native") model = next()`),
# поэтому оба сразу нельзя: второй токен съедается как значение и разбор падает на usage (проверено rc=2).
export STRATA_Q36_SUPER_CHUNK=8
export STRATA_Q36_FA_LAYER=all
timeout 600 "$EXE" --serve --model "$GGUF" \
  --max-context 400000 --chunk 128 --kv-type q4_0 --att-mb 256 \
  --vram-reserve-mib 512 --mtp 0 --no-graph > "$OUT" 2>&1
rc=$?
echo "  rc=$rc (124 = таймаут 600 с: движок не остановился сам)"
echo "  строк вывода: $(wc -l < "$OUT")"

echo
echo "== K2. чьё сообщение сработало =="
for m in 'allocation failed: need' 'free ' 'does not fit' 'need %.1f MiB' 'max-context' 'context' 'OOM' 'CUDA out of memory'; do
  c=$(grep -c -F "$m" "$OUT" 2>/dev/null); rc2=$?
  echo "  [$m] hits=${c:-0} rc=$rc2"
done
echo "-- строки-кандидаты (полные, дословно):"
grep -n -i -E 'need|fit|free|MiB|GiB|context|allocat|error|abort|refus' "$OUT" | tail -25 | sed 's/^/  /'
echo "-- хвост вывода:"
tail -12 "$OUT" | sed 's/^/  | /'
echo "raw: $OUT"
