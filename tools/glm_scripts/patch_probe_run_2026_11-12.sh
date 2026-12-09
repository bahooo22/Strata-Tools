#!/usr/bin/env bash
# Разведка: живы ли наши патчи движков в текущих сборках.
#  1) test-cuda-upload-stream.exe  -> наш H2D upload-stream в комплекте kit-all-sync
#  2) strata-q36.exe с неподъёмным --max-context -> чьё сообщение о нехватке печатается
set -u
RAW="E:/tmp/patch-probes-2026-11-12.txt"
: > "$RAW"

S_ROOT="C:/Projects/Strata-3060Ti"
EXE_UPLOAD="$S_ROOT/llama-kit/build-kit-cold/bin/test-cuda-upload-stream.exe"
EXE_STRATA="$S_ROOT/engine/build/strata-q36.exe"
GGUF="D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"

say() { echo "$@" | tee -a "$RAW"; }

say "== 0. окружение $(date -Is) =="
ls -l --time-style=long-iso "$EXE_UPLOAD" "$EXE_STRATA" 2>&1 | tee -a "$RAW"
ls -l --time-style=long-iso "$GGUF" 2>&1 | tee -a "$RAW"
nvidia-smi --query-gpu=memory.used,memory.free --format=csv 2>&1 | tee -a "$RAW"

say ""
say "== 1. test-cuda-upload-stream.exe =="
if [ -x "$EXE_UPLOAD" ]; then
  timeout 300 "$EXE_UPLOAD" > E:/tmp/upload-stream-out.txt 2>&1
  rc=$?
  say "rc=$rc"
  sed -e 's/^/| /' E:/tmp/upload-stream-out.txt | tail -n 40 | tee -a "$RAW"
else
  say "EXE MISSING"
fi

say ""
say "== 2. strata-q36 --max-context 400000 (заведомо неподъёмное) =="
FREE_MIB=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits 2>/dev/null | head -n 1 | tr -d ' ')
say "free VRAM = ${FREE_MIB:-?} MiB"
if [ -x "$EXE_STRATA" ] && [ -f "$GGUF" ] && [ "${FREE_MIB:-0}" -ge 6000 ]; then
  export STRATA_Q36_FA_LAYER=all
  export STRATA_Q36_SUPER_CHUNK=8
  timeout 240 "$EXE_STRATA" --serve --native "$GGUF" \
    --max-context 400000 --chunk 128 --batch 1 --no-graph --prefill 2048 \
    --mtp 0 --draft-vocab 8192 --kv-type q4_0 --vram-reserve-mib 512 --att-mb 256 \
    > E:/tmp/strata-huge-ctx.txt 2>&1
  rc=$?
  say "rc=$rc  (124 = таймаут 240 с, т.е. движок не упал сам)"
  say "--- всего строк вывода: $(wc -l < E:/tmp/strata-huge-ctx.txt)"
  say "--- строки про контекст/VRAM:"
  grep -n -i -E 'context|MiB|free|need|fit|cannot|exceed|OOM|allocat' E:/tmp/strata-huge-ctx.txt \
    | tail -n 40 | tee -a "$RAW"
  say "--- первые 25 строк:"
  sed -e 's/^/| /' E:/tmp/strata-huge-ctx.txt | head -n 25 | tee -a "$RAW"
else
  say "ПРОПУЩЕНО: нет exe, нет GGUF или free VRAM < 6000 MiB (free=${FREE_MIB:-?})"
fi

say ""
say "== 3. маркеры в выводе Страты =="
for m in 'need %.1f MiB, free %.1f MiB' 'free' 'MiB' 'context'; do
  c=$(grep -c -F "$m" E:/tmp/strata-huge-ctx.txt 2>/dev/null); rc=$?
  say "marker [$m] -> rc=$rc hits=$c"
done
say "raw: $RAW"
