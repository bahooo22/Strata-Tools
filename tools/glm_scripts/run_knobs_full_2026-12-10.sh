#!/bin/bash
# Полный A/B knob'ов Q1/Q2/Q3/Q5: 32k x3 пары + 160k/200k пары (каталог q4-improvements).
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
EXE="G:/tmp/build-sync7db/strata.exe"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-knobs-full"
mkdir -p "$OUT"
run(){ local tag=$1 win=$2 knob=$3; unset STRATA_PF_FUSED_TILE STRATA_Q4_SPECMOEOFF STRATA_Q4_MONOMOE STRATA_ADAPT_FETCH
  case "$knob" in
    q1) export STRATA_PF_FUSED_TILE=128;; q2) export STRATA_Q4_SPECMOEOFF=1;;
    q3) export STRATA_Q4_MONOMOE=1;; q5) export STRATA_ADAPT_FETCH=1;; esac
  python -X utf8 "$S/ctx_bench.py" --model abiray --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
run warm 32k off
for knob in q1 q2 q3 q5; do
  for i in 1 2 3; do run "$knob-off-32k-$i" 32k off; run "$knob-on-32k-$i" 32k $knob; done
  for w in 160k 200k; do run "$knob-off-$w" $w off; run "$knob-on-$w" $w $knob; done
done
unset STRATA_PF_FUSED_TILE STRATA_Q4_SPECMOEOFF STRATA_Q4_MONOMOE STRATA_ADAPT_FETCH
echo KNOBS_FULL_DONE
