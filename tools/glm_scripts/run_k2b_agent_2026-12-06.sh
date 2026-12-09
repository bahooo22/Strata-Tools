#!/bin/bash
# K2b: агентный S2-профиль с DF2-паком и правилом cache-heavy -> драфтер off.
# A) --k2b (правило включено) x3; B) контроль --k2b off (DF2 активен) x1.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="${1:-E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/k2b}"
mkdir -p "$OUT"
EXE="G:/tmp/build-k2b-df2/strata.exe"
COMMON=(--pack "D:/Strata/packs/qwen4-abiray-iq4" --trunk "D:/Strata/qwen4/trunk-abiray-iq4.gguf"
  --ple "D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf" --exe "$EXE" --mode qwen4
  --arch qwen4exp_q4_lite --ctx 32768 --kv q4_0 --chunk 4096 --spec 2 --gen 256 --turns 5 --prompt-tokens 12000
  --server-root "C:/Projects/Strata-3060Ti/tmp/wt-k2b-df2/terminal"
  --drafting dflash2 --draft-pack "C:/Strata/packs/qwen4-dflash2/qwen4-dflash2-q4-selq4.pack" --draft-conf-auto
  --arg=--vram-reserve-mib --arg 512 --arg=--conversation-cache-mib --arg 4096
  --arg=--prompt-cache-every --arg 512 --arg=--prompt-cache-tail
  --out "$OUT")
for i in 1 2 3; do
  python -X utf8 "$S/qwen4_agent_bench_2026-12-06.py" "${COMMON[@]}" --k2b --tag "k2b-on-$i" | tee -a "$OUT/k2b-on.log"
  rc=$?; [ $rc -ne 0 ] && { echo "k2b-on-$i rc=$rc" | tee -a "$OUT/k2b-on.log"; }
done
python -X utf8 "$S/qwen4_agent_bench_2026-12-06.py" "${COMMON[@]}" --tag "k2b-off-control" | tee -a "$OUT/k2b-off.log"
echo "done: $OUT"
