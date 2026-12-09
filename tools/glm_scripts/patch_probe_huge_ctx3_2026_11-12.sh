#!/usr/bin/env bash
# K3. Прогон #337, шаг 3: заведомо неподъёмный контекст, чтобы НАЗВАТЬ сообщение, а не гадать.
#
# Что уже известно из первичника (git blame + git grep по ref, а не из памяти):
#   - текст "need %.1f MiB, free %.1f MiB" - строка src/qwen35/q36_engine.cu:3562 внутри лямбды
#     alloc_vram, автор BaHooo, коммит 2033a9dca (02.11). В upstream/main этой строки НЕТ (git grep пуст).
#     Вызывается она только для аллокаций экспертных буферов/слотов/скретча (:3575 :3604 :3618 :3631 :3638),
#     а до них стоит пре-гейт need>fr (:3536, Niko1221 c2947a92) - т.е. на гибридном пути alloc_vram
#     достижим лишь когда пре-гейт просчитался, а не когда кончилась VRAM.
#   - текст гейта окна - one_session_fit / one_session_fit_line (include/strata/qwen35/context_fit.hpp:41,:60),
#     вызов в :1816-1823 при n_sess == 1. Он ЕСТЬ И В upstream/main (context_fit.hpp, q36_engine.cu,
#     tests/program/q36_context_fit_test.cpp) - т.е. #5715 принят апстримом и это уже «их» код.
#   - прогон K (--max-context 400000, q4_0) НЕ упал: движок поднялся с 0.94 GiB free и READY 400000.
#     Значит 400k q4_0 для этой модели подъёмен, и тот прогон ничего не различал.
#
# Отсюда два прогона: размер, который обязан вызвать refuse-текст гейта, и то же окно на f16-KV
# (вчетверо больше запрос на тот же контекст) - контроль, что сообщение меняется вместе с квантом.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S="C:/Projects/Strata-3060Ti"
EXE="$S/engine/build-kit/strata-q36.exe"
GGUF="D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
RAW="E:/tmp/strata-huge-ctx3-2026-11-12.txt"
: > "$RAW"

echo "== K3.0 префлайт =="
nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
for p in strata-q36 llama-server; do
  echo "  процесс $p: $(tasklist //FI "IMAGENAME eq $p.exe" 2>/dev/null | grep -c -i "$p.exe")"
done
FREE=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1 | tr -d ' ')
if [ "${FREE:-0}" -lt 6000 ] || [ ! -x "$EXE" ] || [ ! -f "$GGUF" ]; then
  echo "ПРОПУЩЕНО: free=$FREE MiB либо нет exe/модели"; exit 3
fi

run() {   # $1 - метка, $2 - контекст, $3 - квант KV
  local out="E:/tmp/k3-$1.txt"
  echo
  echo "== $1: --max-context $2 --kv-type $3 =="
  export STRATA_Q36_SUPER_CHUNK=8 STRATA_Q36_FA_LAYER=all
  timeout 600 "$EXE" --serve --model "$GGUF" \
    --max-context "$2" --chunk 128 --batch 1 --kv-type "$3" --att-mb 256 \
    --vram-reserve-mib 512 --mtp 0 --no-graph > "$out" 2>&1
  local rc=$?
  echo "  rc=$rc  строк вывода: $(wc -l < "$out")"
  for m in 'need %.1f MiB' 'allocation failed' 'not enough VRAM left' 'does not fit' 'one session' 'GiB each' 'READY'; do
    local c; c=$(grep -c -F "$m" "$out" 2>/dev/null)
    echo "  [$m] hits=${c:-0}"
  done
  echo "-- полные строки с текстом об отказе/окне:"
  grep -n -i -E 'need|fit|free|each|refus|context|READY|error' "$out" | sed 's/^/  | /'
  { echo "### $1 ctx=$2 kv=$3 rc=$rc"; cat "$out"; echo; } >> "$RAW"
}

run p1 1000000 q4_0
run p2 400000 f16

echo
echo "== итог: оба сырых лога в $RAW =="
