#!/bin/bash
# Остаток knob'ов: q2/q3/q5 — 32k x3 пары, полные окна только при сигнале |dtg|>=2% или |dpp|>=2%.
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
EXE="G:/tmp/build-sync7db/strata.exe"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-knobs-full"
mkdir -p "$OUT"
run(){ local tag=$1 win=$2 knob=$3; unset STRATA_PF_FUSED_TILE STRATA_Q4_SPECMOEOFF STRATA_Q4_MONOMOE STRATA_ADAPT_FETCH
  case "$knob" in
    q2) export STRATA_Q4_SPECMOEOFF=1;; q3) export STRATA_Q4_MONOMOE=1;; q5) export STRATA_ADAPT_FETCH=1;; esac
  python -X utf8 "$S/ctx_bench.py" --model abiray --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
for knob in q2 q3 q5; do
  for i in 1 2 3; do run "$knob-off-32k-$i" 32k off; run "$knob-on-32k-$i" 32k $knob; done
done
python -X utf8 - <<'PY'
import json,glob,statistics
B=r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-knobs-full"
def med(prefix,key):
    v=[]
    for p in glob.glob(B+"/"+prefix+"*.jsonl"):
        for l in open(p,encoding="utf-8"):
            l=l.strip()
            if l: v.append(json.loads(l)[key])
    return statistics.median(v) if v else 0
sig=[]
for k in ("q2","q3","q5"):
    o=med(k+"-off-32k","tg_tok_s"); n=med(k+"-on-32k","tg_tok_s")
    op=med(k+"-off-32k","pp_tok_s"); np=med(k+"-on-32k","pp_tok_s")
    dtg=(n-o)/o*100 if o else 0; dpp=(np-op)/op*100 if op else 0
    print(k,"dtg",round(dtg,2),"dpp",round(dpp,2),flush=True)
    if abs(dtg)>=2 or abs(dpp)>=2: sig.append(k)
open(B+"/signal.txt","w").write(" ".join(sig))
PY
for knob in $(cat "$OUT/signal.txt" 2>/dev/null); do
  for w in 160k 200k; do run "$knob-off-$w" $w off; run "$knob-on-$w" $w $knob; done
done
unset STRATA_PF_FUSED_TILE STRATA_Q4_SPECMOEOFF STRATA_Q4_MONOMOE STRATA_ADAPT_FETCH
echo KNOBS_REST_DONE
