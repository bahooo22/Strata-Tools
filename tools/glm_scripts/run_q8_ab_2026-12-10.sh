#!/bin/bash
# Q8 A/B: STRATA_Q4_SPEC_ADAPT on/off, 32k x3 пары, 160k/200k одиночные
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-q8"
EXE="G:/tmp/build-q4imp/strata.exe"
mkdir -p "$OUT"
run(){ local tag=$1 win=$2 ad=$3; if [ "$ad" = 1 ]; then export STRATA_Q4_SPEC_ADAPT=1; else unset STRATA_Q4_SPEC_ADAPT; fi
  python -X utf8 "$S/ctx_bench.py" --model abiray --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
unset STRATA_Q4_SPEC_ADAPT
run warm 32k 0
for i in 1 2 3; do run "off-32k-$i" 32k 0; run "on-32k-$i" 32k 1; done
for w in 160k 200k; do run "off-$w" $w 0; run "on-$w" $w 1; done
unset STRATA_Q4_SPEC_ADAPT
echo Q8_AB_DONE
