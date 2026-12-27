#!/bin/bash
# Knob A/B: Q1 tile128, Q2 SPECMOEOFF, Q3 MONOMOE, Q5 ADAPT_FETCH=1 (vs default 2).
# Скрин 32k x2 пары; при |dtg|>=2% ИЛИ dpp>=2% — полные 160k/200k пары.
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
EXE="G:/tmp/build-sync7db/strata.exe"
BASE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-knobs"
mkdir -p "$BASE"
run(){ local tag=$1 win=$2 knob=$3; unset STRATA_PF_FUSED_TILE STRATA_Q4_SPECMOEOFF STRATA_Q4_MONOMOE STRATA_ADAPT_FETCH
  case "$knob" in
    q1) export STRATA_PF_FUSED_TILE=128;; q2) export STRATA_Q4_SPECMOEOFF=1;;
    q3) export STRATA_Q4_MONOMOE=1;; q5) export STRATA_ADAPT_FETCH=1;; esac
  python -X utf8 "$S/ctx_bench.py" --model abiray --window "$win" --suite full --exe "$EXE" --out "$BASE" --tag "$tag" 2>&1 | tail -1; sleep 25; }
for knob in q1 q2 q3 q5; do
  for i in 1 2; do run "$knob-off-32k-$i" 32k off; run "$knob-on-32k-$i" 32k $knob; done
done
# полная проверка для knob'ов с сигналом
python -X utf8 - <<'PY'
import json,glob,statistics
B=r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-knobs"
def med(tag,key):
    v=[]
    for p in glob.glob(B+"/"+tag+"*.jsonl"):
        for l in open(p,encoding="utf-8"):
            l=l.strip()
            if l: v.append(json.loads(l)[key])
    return statistics.median(v) if v else 0
sig=[]
for k in ("q1","q2","q3","q5"):
    o=med(k+"-off-32k","tg_tok_s"); n=med(k+"-on-32k","tg_tok_s")
    op=med(k+"-off-32k","pp_tok_s"); np=med(k+"-on-32k","pp_tok_s")
    dtg=(n-o)/o*100 if o else 0; dpp=(np-op)/op*100 if op else 0
    print(k,"dtg",round(dtg,2),"dpp",round(dpp,2),flush=True)
    if abs(dtg)>=2 or abs(dpp)>=2: sig.append(k)
open(B+"/signal.txt","w").write(" ".join(sig))
PY
for knob in $(cat "$BASE/signal.txt" 2>/dev/null); do
  for w in 160k 200k; do run "$knob-off-$w" $w off; run "$knob-on-$w" $w $knob; done
done
unset STRATA_PF_FUSED_TILE STRATA_Q4_SPECMOEOFF STRATA_Q4_MONOMOE STRATA_ADAPT_FETCH
echo KNOBS_DONE
